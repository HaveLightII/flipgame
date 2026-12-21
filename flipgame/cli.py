import argparse
import base64
import copy
import csv
import hashlib
import io
import json
import os
import queue
import random
import re
import sys
import threading
import time
import unicodedata
import uuid

from flipgame import __version__, history, npc

# --- 資料庫後端 ---

REQUEST_TIMEOUT = 15
POLL_SECONDS = 2
MAX_FAILURES = 5
MAX_STALE_READS = 30
KDF_SALT = b"flipgame-room-v2"
KDF_ROUNDS = 600000
DEFAULT_CSV_URL = "https://docs.google.com/spreadsheets/d/e/2PACX-1vQdRg6lxzZQVZ965aMBYyD8wZ8wbI1ueO8q95kqtSg09yARqO84c5HyYl5Aj5t_AgxO1OAsEvDHPG0s/pub?output=csv"
DEFAULT_FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLSez5cwDxqoi1PS76k7zqkqhwVbxOgOUPuBR38zjMwkI1jBpKQ/formResponse"
DEFAULT_FORM_ENTRIES = ("entry.1477496824", "entry.1953206184", "entry.2135558636")
DEFAULT_SHEET_ID = "1wBZuvonm2WYIg2oDPPI-G-vstymGHuZKciJmxRVy0o8"
DEFAULT_SHEET_NAME = "表單回覆 1"


class DBError(Exception):
    """資料庫連線或回應異常"""


def dependencyExit(package, error):
    install = f"{sys.executable} -m pip install {package}"
    if isinstance(error, ModuleNotFoundError) and error.name == package:
        return SystemExit(f"缺少 {package}，請先執行: {install}")
    if "com.termux" in sys.executable:
        advice = (
            f"Termux 上可預先載入 libpython 後再執行: "
            f'LD_PRELOAD="$LD_PRELOAD:$PREFIX/lib/libpython{sys.version_info[0]}.{sys.version_info[1]}.so" flipgame'
        )
    else:
        advice = f"可嘗試重新安裝: {install} --upgrade --force-reinstall"
    return SystemExit(
        f"{package} 已安裝但無法載入（{type(error).__name__}: {error}）\n"
        f"目前使用的 Python: {sys.executable}\n{advice}"
    )


def reexecWithLibpython(error):
    libName = f"libpython{sys.version_info[0]}.{sys.version_info[1]}.so"
    lib = os.path.join(os.environ.get("PREFIX", ""), "lib", libName)
    if isinstance(error, ModuleNotFoundError) and error.name == "cryptography":
        return
    if "com.termux" not in sys.executable or os.environ.get("FLIPGAME_PRELOADED") or not os.path.exists(lib):
        return
    preload = os.environ.get("LD_PRELOAD")
    env = dict(os.environ, FLIPGAME_PRELOADED="1", LD_PRELOAD=f"{preload}:{lib}" if preload else lib)
    os.execve(sys.executable, [sys.executable, "-m", "flipgame", *sys.argv[1:]], env)


class RoomCipher:
    """由房間密語導出公開的 roomId 與不公開的 AES-256-GCM 金鑰，格式與網頁版相同"""

    def __init__(self, secret):
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        except ImportError as e:
            raise dependencyExit("cryptography", e)
        password = unicodedata.normalize("NFC", secret).encode("utf-8")
        master = hashlib.pbkdf2_hmac("sha256", password, KDF_SALT, KDF_ROUNDS, 32)

        def expand(info):
            return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(master)

        self.roomId = expand(b"roomId").hex()
        self.aes = AESGCM(expand(b"encKey"))

    def seal(self, data):
        iv = os.urandom(12)
        plain = json.dumps(data, ensure_ascii=False).encode("utf-8")
        return "v1." + base64.b64encode(iv + self.aes.encrypt(iv, plain, self.roomId.encode())).decode()

    def unseal(self, text):
        if not text.startswith("v1."):
            return None
        try:
            raw = base64.b64decode(text[3:], validate=True)
            data = json.loads(self.aes.decrypt(raw[:12], raw[12:], self.roomId.encode()))
            return data if type(data.get("seq")) is int and data.get("state") else None
        except Exception:
            return None


class SheetDB:
    """公開為 CSV 的 Google Sheets 後端：以 CSV 網址讀取，經由綁定該試算表的 Google 表單寫入。

    表單需有三個必填簡答題，標題依序為 key、value、token。每次寫入都會新增一列，
    value 以房間密語加密，取可解密且序號最大的列（同序號取最早者）。
    """

    def __init__(self, csvUrl, formUrl, entries, liveUrl=None, sheetName=None):
        try:
            import requests
        except ImportError as e:
            raise dependencyExit("requests", e)
        self.requests = requests
        self.csvUrl = csvUrl
        self.liveUrl = liveUrl
        self.sheetName = sheetName
        self.formUrl = formUrl
        self.entries = entries
        self.ciphers = {}
        self.top = {}
        self.opened = {}
        self.lastRows = []
        self.staleReads = 0

    def readText(self, url, params):
        try:
            response = self.requests.get(url, params=params, headers={"Cache-Control": "no-cache"},
                                         timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            return response.content.decode("utf-8-sig")
        except self.requests.RequestException as e:
            raise DBError(f"連線失敗: {e}")
        except UnicodeDecodeError:
            raise DBError("CSV 不是 UTF-8 編碼")

    def parseRows(self, text):
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            return self.acceptRows([])
        header = [h.strip().lower() for h in rows[0]]
        try:
            idx = [header.index(n) for n in ("key", "value", "token")]
        except ValueError:
            raise DBError("CSV 缺少 key/value/token 欄位（網址可能未公開為 CSV，或表單題目標題不符）")
        return self.acceptRows([tuple(r[i] if i < len(r) else "" for i in idx) for r in rows[1:]])

    def fetchRows(self):
        if self.liveUrl:
            params = {"tqx": "out:csv", "headers": 1, "_": time.time_ns()}
            if self.sheetName:
                params["sheet"] = self.sheetName
            try:
                return self.parseRows(self.readText(self.liveUrl, params))
            except DBError:
                if not self.csvUrl:
                    raise
        return self.parseRows(self.readText(self.csvUrl, {"_": time.time_ns()}))

    def acceptRows(self, rows):
        if len(rows) < len(self.lastRows) and self.staleReads < MAX_STALE_READS:
            self.staleReads += 1
            return self.lastRows
        self.staleReads = 0
        self.lastRows = rows
        return rows

    def ping(self):
        self.fetchRows()

    def post(self, key, value, token):
        keyEntry, valueEntry, tokenEntry = self.entries
        try:
            response = self.requests.post(
                self.formUrl, data={keyEntry: key, valueEntry: value, tokenEntry: token}, timeout=REQUEST_TIMEOUT)
        except self.requests.RequestException as e:
            raise DBError(f"連線失敗: {e}")
        if response.status_code != 200:
            raise DBError(f"表單寫入失敗（HTTP {response.status_code}）：請確認表單公開、不限登入、不限填一次，且 entry 編號正確")

    def cipher(self, secret):
        if secret not in self.ciphers:
            self.ciphers[secret] = RoomCipher(secret)
        return self.ciphers[secret]

    def set(self, secret, state):
        room = self.cipher(secret)
        top = self.top.get(room.roomId)
        seq = top["seq"] + 1 if top else 1
        self.post(room.roomId, room.seal({"seq": seq, "state": state}), uuid.uuid4().hex)
        self.top[room.roomId] = {"seq": seq, "state": copy.deepcopy(state), "confirmed": False}
        return {"status": "success"}

    def get(self, secret):
        room = self.cipher(secret)
        best = None
        for key, value, _ in self.fetchRows():
            if key != room.roomId:
                continue
            if (key, value) not in self.opened:
                self.opened[(key, value)] = room.unseal(value)
            data = self.opened[(key, value)]
            if data and (best is None or data["seq"] > best["seq"]):
                best = {"seq": data["seq"], "state": data["state"], "confirmed": True}
        top = self.top.get(room.roomId)
        if best:
            if top is None or best["seq"] >= top["seq"]:
                top = self.top[room.roomId] = best
        elif top and top["confirmed"]:
            del self.top[room.roomId]
            top = None
        return copy.deepcopy(top["state"]) if top else None


class LocalDB:
    """本機 JSON 檔後端，供離線測試或同一台電腦對戰使用"""

    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            raise DBError(f"讀取 {self.path} 失敗: {e}")

    def dump(self, data):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as e:
            raise DBError(f"寫入 {self.path} 失敗: {e}")

    def ping(self):
        self.load()

    def set(self, key, value):
        data = self.load()
        data[str(key)] = json.loads(json.dumps(value))
        self.dump(data)
        return {"status": "success"}

    def get(self, key):
        return self.load().get(str(key))

    def get_all(self):
        return self.load()

    def delete(self, key):
        data = self.load()
        data.pop(str(key), None)
        self.dump(data)
        return {"status": "success"}


class MemoryDB:
    """記憶體資料庫，供單人模式使用，不連網、不寫檔"""

    def __init__(self):
        self.data = {}

    def ping(self):
        pass

    def set(self, key, value):
        self.data[str(key)] = json.loads(json.dumps(value))
        return {"status": "success"}

    def get(self, key):
        value = self.data.get(str(key))
        return None if value is None else json.loads(json.dumps(value))


# --- 遊戲常數與輔助函式 ---

GRID_SIZE = 4
TOTAL_CELLS = 16
DECIDE_DIFF = 2
SYMBOL_EMPTY = "　"
SYMBOL_SIDE_0 = "■" # 黑 (0)
SYMBOL_SIDE_1 = "□" # 白 (1)
ROW_LABELS = ["１", "２", "３", "４"]
COL_LABELS = "　Ａ　Ｂ　Ｃ　Ｄ"
RULE = "-" * 35


def enableAnsi():
    if os.name == "nt":
        os.system("")


def drawFrame(frame):
    """游標移到左上角後一次寫出整個畫面，並清除殘留內容，避免整頁清除造成的閃動"""
    sys.stdout.write("\033[H" + frame.replace("\n", "\033[K\n") + "\033[K\033[J")
    sys.stdout.flush()


def clearScreen():
    sys.stdout.write("\033[H\033[2J")
    sys.stdout.flush()


def parse_pos_and_side(input_str):
    """
    解析輸入，例如: "A1 0", "B2 w", "C3 white"
    回傳: (index, side) 或 (None, None)
    """
    parts = input_str.strip().split()
    if len(parts) < 2:
        return None, None

    pos_str = parts[0]
    side_str = parts[1].lower()

    idx = None
    try:
        col = ord(pos_str[0].upper()) - ord('A')
        row = int(pos_str[1:]) - 1
        if 0 <= col < GRID_SIZE and 0 <= row < GRID_SIZE:
            idx = row * GRID_SIZE + col
    except (ValueError, IndexError):
        return None, None

    side = None
    if side_str in ['0', 'b', 'black', '黑']:
        side = 0
    elif side_str in ['1', 'w', 'white', '白']:
        side = 1

    if idx is not None and side is not None:
        return idx, side
    return None, None


def index_to_coords(index):
    row = index // GRID_SIZE
    col = index % GRID_SIZE
    return f"{chr(col + ord('A'))}{row + 1}"


def currentPlayer(state):
    players = state["players"]
    return players[state["turn_index"] % len(players)]


LINES = (
    [[r * 4 + c for c in range(4)] for r in range(4)]
    + [[r * 4 + c for r in range(4)] for c in range(4)]
    + [[0, 5, 10, 15], [3, 6, 9, 12]]
)


def lineName(line):
    i = LINES.index(list(line))
    if i < 4:
        return f"第 {i + 1} 列"
    if i < 8:
        return f"{chr(61 + i)} 欄"
    return "A1-D4 斜線" if i == 8 else "D1-A4 斜線"


def completedLines(board):
    result = []
    for line in LINES:
        cards = [board[i] for i in line]
        if all(cards) and all(c["side"] == cards[0]["side"] for c in cards):
            result.append(line)
    return result


# --- 核心遊戲邏輯 ---

class GameManager:
    def __init__(self, cloud_db):
        self.db = cloud_db
        self.room_id = None
        self.solo = False

    def check_room_exists(self, room_id):
        """檢查密語是否已被使用"""
        return self.db.get(room_id) is not None

    def init_game(self, room_id, player_name, total_players):
        """建立新遊戲 (Key = room_id)"""
        initial_state = {
            "room_id": room_id,
            "status": "waiting",
            "max_players": total_players,
            "players": [player_name],
            "scores": {player_name: 0},
            "kings_held": {player_name: 0},
            "last_score": {player_name: -1},
            "moves": 0,
            "kings_taken_count": 0,
            "turn_index": 0,
            "setup_player_index": -1,
            "board": [None] * TOTAL_CELLS,
            "winner": None,
            "draw": False,
            "msg": "等待其他玩家加入..."
        }
        self.db.set(room_id, initial_state)
        self.room_id = room_id
        return initial_state

    def join_game(self, room_id, player_name):
        """加入遊戲"""
        self.room_id = room_id
        state = self.get_state()

        if not state:
            return None, "密語無效，找不到該遊戲。"

        if player_name in state["players"]:
            return state, "重連成功"

        if state["status"] != "waiting":
            return None, "遊戲已經開始或結束，無法加入。"

        if len(state["players"]) >= state["max_players"]:
            return None, "房間人數已滿。"

        state["players"].append(player_name)
        state["scores"][player_name] = 0
        state["kings_held"][player_name] = 0
        state.setdefault("last_score", {})[player_name] = -1

        if len(state["players"]) == state["max_players"]:
            state["status"] = "setup"
            state["setup_player_index"] = random.randint(0, state["max_players"] - 1)
            state["turn_index"] = state["setup_player_index"]
            state["msg"] = f"人滿了！由 {state['players'][state['setup_player_index']]} 進行王牌設置。"

        self.save_state(state)
        return state, "加入成功"

    def reset_game(self):
        """重新開始遊戲 (保留玩家與密語)。名單優先取淘汰前的 all_players"""
        state = self.get_state()
        if not state:
            return

        players = state.get("all_players") or state["players"]
        setup_idx = random.randint(0, len(players) - 1)

        new_state = {
            "room_id": self.room_id,
            "status": "setup",
            "max_players": state["max_players"],
            "players": list(players),
            "scores": {p: 0 for p in players},
            "kings_held": {p: 0 for p in players},
            "last_score": {p: -1 for p in players},
            "moves": 0,
            "kings_taken_count": 0,
            "turn_index": setup_idx,
            "setup_player_index": setup_idx,
            "board": [None] * TOTAL_CELLS,
            "winner": None,
            "draw": False,
            "msg": f"遊戲重新開始！由 {players[setup_idx]} 進行王牌設置。"
        }
        self.save_state(new_state)

    def get_state(self):
        return self.db.get(self.room_id)

    def save_state(self, state):
        self.db.set(self.room_id, state)

    def render_board(self, state):
        """回傳棋盤與分數畫面字串（不直接輸出）"""
        board = state["board"]
        out = [f"\n{COL_LABELS}"]
        for r in range(GRID_SIZE):
            line = f"{ROW_LABELS[r]} "
            for c in range(GRID_SIZE):
                cell = board[r * GRID_SIZE + c]
                if cell is None:
                    symbol = SYMBOL_EMPTY
                else:
                    symbol = SYMBOL_SIDE_1 if cell["side"] == 1 else SYMBOL_SIDE_0
                line += symbol + "　"
            out.append(line)

        out.append(RULE)
        out.append("【 王牌位置情報 】")
        kings_on_board = []
        for i, cell in enumerate(board):
            if cell and cell.get("king"):
                face = "白□" if cell["side"] == 1 else "黑■"
                kings_on_board.append(f"{index_to_coords(i)}({face})")

        if kings_on_board:
            out.append("  >>> " + ", ".join(kings_on_board))
        elif state["kings_taken_count"] == 2:
            out.append("  >>> 所有王牌皆已被取走！")
        else:
            out.append("  >>> (尚未設置 或 已被消除)")

        out.append(RULE)
        place = "單人模式" if self.solo else f"密語: {self.room_id}"
        out.append(f"{place} | 狀態: {state['status']}")
        out.append(f"訊息: {state['msg']}")
        out.append(RULE)
        out.append("【 玩家分數 】")
        turn = currentPlayer(state)
        for p in state["players"]:
            k_num = state['kings_held'].get(p, 0)
            k_txt = "👑" * k_num if k_num > 0 else ""
            s_txt = state['scores'].get(p, 0)
            indicator = " ▶" if turn == p else "  "
            out.append(f"{indicator} {p:<10} : {s_txt} 分 {k_txt}")
        out.append(RULE)
        return "\n".join(out)

    def print_board(self, state):
        print(self.render_board(state))

    # --- 動作邏輯 ---

    def place_king_setup(self, state, p_name, setup_inputs):
        """
        設置兩張王牌
        setup_inputs: list of strings ["A1 0", "B2 1"]
        """
        if len(setup_inputs) != 2:
            return False, "參數錯誤"

        idx1, side1 = parse_pos_and_side(setup_inputs[0])
        idx2, side2 = parse_pos_and_side(setup_inputs[1])

        if idx1 is None or idx2 is None:
            return False, "座標或顏色格式錯誤 (例: A1 0 或 B2 白)"

        if idx1 == idx2:
            return False, "位置不能相同"

        state["board"][idx1] = {"side": side1, "king": True}
        state["board"][idx2] = {"side": side2, "king": True}

        state["status"] = "playing"
        state["turn_index"] = (state["setup_player_index"] + 1) % len(state["players"])
        state["msg"] = f"王牌已設置！由 {state['players'][state['turn_index']]} 開始遊戲。"
        self.save_state(state)
        return True, "設置完成"

    def play_turn(self, state, p_name, input_str):
        """執行回合"""
        idx, side = parse_pos_and_side(input_str)

        if idx is None or side is None:
            return False, "格式錯誤，請輸入 '座標 顏色' (例如: C3 0 或 C3 黑)"

        if state.get("pending"):
            return False, "請先選擇要拿走的連線"
        if state["board"][idx] is not None:
            return False, "該位置已有卡牌"

        state["moves"] = state.get("moves", 0) + 1
        state["board"][idx] = {"side": side, "king": False}

        row, col = idx // GRID_SIZE, idx % GRID_SIZE
        for nr, nc in [(row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)]:
            if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
                n_idx = nr * GRID_SIZE + nc
                if state["board"][n_idx] is not None:
                    state["board"][n_idx]["side"] = 1 - state["board"][n_idx]["side"]

        lines = completedLines(state["board"])
        orderBefore = list(state["players"])
        color_txt = "白" if side == 1 else "黑"
        if len(lines) > 1:
            state["pending"] = {"player": p_name, "lines": [list(line) for line in lines]}
            state["msg"] = (f"{p_name} 在 {index_to_coords(idx)} 放了 {color_txt}，"
                            f"同時完成 {len(lines)} 條連線，請選擇一條拿走。")
            self.save_state(state)
            return True, "請選擇連線"
        scoreMsg = self.scoreLine(state, p_name, lines[0]) if lines else ""
        game_over = self.finishTurn(state, orderBefore, p_name, scoreMsg)
        if not game_over:
            state["msg"] = f"{p_name} 在 {index_to_coords(idx)} 放了 {color_txt}。 " + state["msg"]
        self.save_state(state)
        return True, "回合結束"

    def finishTurn(self, state, orderBefore, p_name, scoreMsg):
        game_over = self.check_end_condition(state)
        if not game_over and all(cell is not None for cell in state["board"]):
            self.finalize_game(state, state["players"])
            state["msg"] = "棋盤已滿，" + state["msg"]
            game_over = True
        if not game_over:
            state["turn_index"] = self.nextTurnIndex(state, orderBefore, p_name)
            parts = []
            if scoreMsg:
                parts.append(scoreMsg)
            if state.get("eliminated_msg"):
                parts.append(state.pop("eliminated_msg"))
            parts.append(f"輪到 {currentPlayer(state)}")
            state["msg"] = " ".join(parts)
        return game_over

    def choose_line(self, state, p_name, lineIndex):
        pending = state.get("pending")
        if not pending or pending["player"] != p_name:
            return False, "現在沒有待選擇的連線"
        if not 0 <= lineIndex < len(pending["lines"]):
            return False, "連線選擇無效"
        orderBefore = list(state["players"])
        line = pending["lines"][lineIndex]
        del state["pending"]
        scoreMsg = self.scoreLine(state, p_name, line)
        self.finishTurn(state, orderBefore, p_name, scoreMsg)
        self.save_state(state)
        return True, "已選擇連線"

    def nextTurnIndex(self, state, orderBefore, p_name):
        """依淘汰前的順序，找出 p_name 之後仍在場的下一位玩家"""
        start = orderBefore.index(p_name)
        for k in range(1, len(orderBefore) + 1):
            cand = orderBefore[(start + k) % len(orderBefore)]
            if cand in state["players"]:
                return state["players"].index(cand)
        return 0

    def scoreLine(self, state, p_name, line):
        """拿走一條連線並計分，回傳要顯示的訊息"""
        board = state["board"]
        state["scores"][p_name] += 1
        state.setdefault("last_score", {})[p_name] = state.get("moves", 0)
        king_found_count = 0
        for idx in line:
            if board[idx]["king"]:
                king_found_count += 1
            board[idx] = None
        if king_found_count > 0:
            state["kings_held"][p_name] += king_found_count
            state["kings_taken_count"] += king_found_count
            return f"{p_name} 拿走{lineName(line)}！獲得 1 分並拿走 {king_found_count} 張王牌！"
        return f"{p_name} 拿走{lineName(line)}！獲得 1 分。"

    def check_end_condition(self, state):
        if state["kings_taken_count"] < 2:
            return False

        active_players = [p for p in state["players"] if state["kings_held"][p] > 0]

        if len(active_players) <= 1:
            self.finalize_game(state, active_players)
            return True

        if len(active_players) == 2:
            p1, p2 = active_players
            diff = abs(state["scores"][p1] - state["scores"][p2])
            if diff >= DECIDE_DIFF:
                self.finalize_game(state, active_players)
                return True
            if len(state["players"]) != len(active_players):
                state.setdefault("all_players", list(state["players"]))
                state["eliminated_msg"] = "有人淘汰！繼續決戰！"
                state["players"] = active_players
            return False

        return False

    def finalize_game(self, state, active_players):
        state["status"] = "finished"
        state.setdefault("all_players", list(state["players"]))
        rank = lambda p: (
            state["scores"][p],
            state["kings_held"].get(p, 0),
            state.get("last_score", {}).get(p, -1),
        )
        ordered = sorted(active_players, key=rank, reverse=True)
        if len(ordered) > 1 and rank(ordered[0]) == rank(ordered[1]):
            state["winner"] = None
            state["draw"] = True
            state["msg"] = "遊戲結束！和局。任一玩家可輸入 r 重新開始。"
            return
        winner = ordered[0] if ordered else "無人"
        state["draw"] = False
        state["winner"] = winner
        state["msg"] = f"遊戲結束！獲勝者: {winner}。任一玩家可輸入 r 重新開始。"


# --- 非阻塞輸入 ---

class AsyncInput:
    """以背景執行緒讀取一行輸入，讓等待輸入期間仍可輪詢遠端狀態"""

    def __init__(self):
        self.lines = queue.Queue()
        self.busy = False

    def readLoop(self):
        try:
            self.lines.put(input())
        except EOFError:
            self.lines.put(None)

    def start(self, prompt):
        sys.stdout.write(prompt)
        sys.stdout.flush()
        if not self.busy:
            self.busy = True
            threading.Thread(target=self.readLoop, daemon=True).start()

    def poll(self, timeout):
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            return ""
        self.busy = False
        return line

    def ask(self, prompt):
        """阻塞式提問；若背景執行緒仍在等輸入則沿用它，避免兩個 input() 搶 stdin"""
        self.start(prompt)
        while True:
            line = self.poll(0.5)
            if line is None:
                raise KeyboardInterrupt
            if line or not self.busy:
                return line


# --- 主程式 ---

def discoverEntries(formUrl):
    try:
        import requests
    except ImportError as e:
        raise dependencyExit("requests", e)
    pageUrl = formUrl.rsplit("/", 1)[0] + "/viewform"
    try:
        response = requests.get(pageUrl, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        html = response.text
    except requests.RequestException as e:
        raise DBError(f"無法讀取表單以取得欄位編號: {e}")
    ids = list(dict.fromkeys(re.findall(r'name="entry\.(\d+)"', html)))
    if len(ids) < 3:
        match = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*(.*?);\s*</script>", html, re.S)
        try:
            items = json.loads(match.group(1))[1][1]
            ids = [str(item[4][0][0]) for item in items if item[4]]
        except (AttributeError, ValueError, IndexError, TypeError):
            ids = []
    if len(ids) != 3:
        raise DBError("無法自動解析表單欄位編號，請改用 --form-entries 指定")
    return tuple(f"entry.{i}" for i in ids)


def buildDb(args):
    if args.local:
        return LocalDB(args.local)
    customCsv = args.csv_url or os.environ.get("FLIP_SHEET_CSV")
    customForm = args.form_url or os.environ.get("FLIP_FORM_URL")
    csvUrl = customCsv or DEFAULT_CSV_URL
    formUrl = customForm or DEFAULT_FORM_URL
    sheetId = args.sheet_id or os.environ.get("FLIP_SHEET_ID") or (None if customCsv or customForm else DEFAULT_SHEET_ID)
    if args.no_live:
        sheetId = None
    sheetName = args.sheet_name or os.environ.get("FLIP_SHEET_NAME") or (DEFAULT_SHEET_NAME if sheetId == DEFAULT_SHEET_ID else None)
    liveUrl = f"https://docs.google.com/spreadsheets/d/{sheetId}/gviz/tq" if sheetId else None
    entries = args.form_entries or os.environ.get("FLIP_FORM_ENTRIES")
    if entries:
        parts = [e.strip() for e in entries.split(",")]
        if len(parts) != 3 or not all(parts):
            raise DBError("--form-entries 需為三個以逗號分隔的欄位編號，依序對應 key、value、token")
        parts = tuple(parts)
    elif formUrl == DEFAULT_FORM_URL:
        parts = DEFAULT_FORM_ENTRIES
    else:
        parts = discoverEntries(formUrl)
    return SheetDB(csvUrl, formUrl, parts, liveUrl, sheetName)


def parseArgs(argv):
    parser = argparse.ArgumentParser(description="雲端翻牌桌遊")
    parser.add_argument("--csv-url", help="公開為 CSV 的試算表網址（亦可用環境變數 FLIP_SHEET_CSV），預設為內建後端")
    parser.add_argument("--form-url", help="表單的 formResponse 網址（亦可用環境變數 FLIP_FORM_URL），預設為內建後端")
    parser.add_argument("--form-entries", metavar="KEY,VALUE,TOKEN",
                        help="key、value、token 三題的欄位編號，例 entry.1,entry.2,entry.3（亦可用環境變數 FLIP_FORM_ENTRIES），使用內建表單時為預設編號，自訂表單未指定時自動從表單解析")
    parser.add_argument("--sheet-id", help="試算表本身的 ID，設定後改用即時讀取，失敗時退回 CSV（亦可用環境變數 FLIP_SHEET_ID），預設為內建後端")
    parser.add_argument("--sheet-name", help="即時讀取的分頁名稱（亦可用環境變數 FLIP_SHEET_NAME），未指定時讀取第一個分頁")
    parser.add_argument("--no-live", action="store_true", help="停用即時讀取，只用公開 CSV")
    parser.add_argument("--solo", action="store_true", help="單人模式：離線對戰 NPC，不使用資料庫")
    parser.add_argument("--text", action="store_true", help="使用文字介面，不啟動 TUI")
    parser.add_argument("--version", action="version", version=f"flipgame {__version__}")
    parser.add_argument("--local", nargs="?", const="flipgame_local.json", metavar="PATH",
                        help="改用本機 JSON 檔當資料庫，供離線測試")
    return parser.parse_args(argv)


SOLO_CHOICE = object()
LEVEL_LABELS = {"easy": "簡單", "normal": "普通", "hard": "困難", "expert": "專家"}


def defaultHistoryName():
    return time.strftime("flipgame-history-%Y%m%d-%H%M%S.txt")


def exportHistoryFile(hist, path=None):
    path = path or defaultHistoryName()
    with open(path, "w", encoding="utf-8") as f:
        f.write(history.historyText(hist))
    return path


def printReview(hist, ask=None):
    lines = history.reviewLines(hist)
    print("\n=== 對局回顧 ===")
    for line in lines:
        print(line)
    print("=== 回顧結束 ===")


def importReview(path, ask=None):
    with open(path, encoding="utf-8") as f:
        hist = history.parseHistory(f.read())
    printReview(hist, ask)
    return hist


def lobby(gm, name):
    print("\n1. 建立新房間 (設定密語)\n2. 加入房間 (輸入密語)\n3. 單人模式 (對戰 NPC)\n4. 匯入對局紀錄回顧")
    choice = input("請選擇: ")

    if choice == "4":
        path = input("對局紀錄檔案路徑 (.txt): ").strip()
        try:
            importReview(path)
        except (OSError, ValueError) as e:
            print(f"匯入失敗: {e}")
        return None

    if choice == "3":
        return SOLO_CHOICE

    if choice == "1":
        while True:
            room_id = input("請設定房間密語 (作為識別碼): ").strip()
            if not room_id:
                continue
            if gm.check_room_exists(room_id):
                print("此密語已被使用，請換一個。")
            else:
                break
        try:
            num = max(2, min(4, int(input("遊戲人數 (2-4): "))))
        except ValueError:
            num = 2
        gm.init_game(room_id, name, num)
        print(f"房間 '{room_id}' 已建立！等待加入...")
        return room_id

    while True:
        room_id = input("請輸入房間密語: ").strip()
        print("連線中...")
        state, msg = gm.join_game(room_id, name)
        if state:
            print(msg)
            return room_id
        print(f"加入失敗: {msg}")
        if input("是否重試? (y/n): ").lower() != 'y':
            return None


def cloneBoard(board):
    return [dict(cell) if cell else None for cell in board]


def prevCacheUpdate(cache, state):
    """以本地快取追蹤上一步版面，不寫入房間狀態。

    cache 為 {"prev", "last", "moves", "status"}；觀察到棋盤變化時，
    上一步為變化前的棋盤。錯過兩步以上時上一步不明，設為 None。
    """
    board = cloneBoard(state["board"])
    moves = state.get("moves", 0)
    if not cache or not isinstance(cache.get("last"), list) or len(cache["last"]) != TOTAL_CELLS:
        return {"prev": None, "last": board, "moves": moves, "status": state["status"]}
    prev = cloneBoard(cache["prev"]) if isinstance(cache.get("prev"), list) and len(cache["prev"]) == TOTAL_CELLS else None
    if state["status"] == "setup" and moves == 0 and (cache.get("status") == "finished" or moves < cache.get("moves", 0)):
        prev = None
    elif cache["last"] != board:
        gap = moves - cache.get("moves", 0)
        if gap == 1 or (gap == 0 and cache.get("status") == "setup" and state["status"] == "playing"):
            prev = cloneBoard(cache["last"])
        else:
            prev = None
    return {"prev": prev, "last": board, "moves": moves, "status": state["status"]}


def prevCachePath():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "flipgame", "prev-board.json")


def prevCacheKey(roomId):
    """快取索引以密語的雜湊表示，不在快取檔保存密語明文。"""
    return hashlib.sha256(roomId.encode()).hexdigest() if roomId else None


def loadPrevCache(roomKey):
    if not roomKey:
        return None
    try:
        with open(prevCachePath(), encoding="utf-8") as f:
            entry = json.load(f).get(roomKey)
        return entry.get("cache") if isinstance(entry, dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def savePrevCache(roomKey, cache):
    if not roomKey or not cache:
        return
    path = prevCachePath()
    try:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data[roomKey] = {"cache": cache, "at": time.time()}
        for key in sorted(data, key=lambda k: data[k].get("at", 0) if isinstance(data[k], dict) else 0)[:-20]:
            del data[key]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmpPath = path + ".tmp"
        with open(tmpPath, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmpPath, path)
    except OSError:
        pass


def printPrevBoard(gm, state, cache, ask=None):
    if cache and cache.get("prev"):
        print("\n【上一步版面（唯讀）】")
        print(gm.render_board({**state, "board": cloneBoard(cache["prev"])}))
    else:
        print("\n尚無上一步版面。")
    if ask:
        ask("\n按 Enter 返回目前版面: ")


def statusHint(state, name):
    if state["status"] == "finished":
        return "\n遊戲結束！和局" if state.get("draw") else f"\n遊戲結束！冠軍是: {state['winner']}"
    if state["status"] == "waiting":
        return f"\n等待玩家中... ({len(state['players'])}/{state['max_players']})"
    if currentPlayer(state) == name:
        return "\n>>> 輪到你了！ <<<"
    if name not in state["players"]:
        return "\n你已被淘汰，觀戰中..."
    return f"\n現在是 {currentPlayer(state)} 的回合，請稍候..."


def gameLoop(gm, name, room_id):
    lastFrame = None
    failures = 0
    asyncInput = AsyncInput()
    cache = loadPrevCache(prevCacheKey(gm.room_id))
    hist, histPrev = None, None

    while True:
        try:
            state = gm.get_state()
        except DBError as e:
            failures += 1
            if failures >= MAX_FAILURES:
                print(f"\n連續 {MAX_FAILURES} 次連線失敗，結束: {e}")
                return
            print(f"\n連線異常 ({failures}/{MAX_FAILURES}): {e}")
            time.sleep(POLL_SECONDS)
            continue

        if not state:
            failures += 1
            if failures >= MAX_FAILURES:
                print("無法讀取房間資料，可能已被刪除。")
                return
            print(f"\n讀不到房間資料 ({failures}/{MAX_FAILURES})，重試中...")
            time.sleep(POLL_SECONDS)
            continue
        failures = 0
        hist = history.historyObserve(hist, histPrev, state, "連線")
        histPrev = copy.deepcopy(state)
        newCache = prevCacheUpdate(cache, state)
        if newCache != cache:
            cache = newCache
            savePrevCache(prevCacheKey(gm.room_id), cache)

        isMyTurn = state["status"] in ("setup", "playing") and currentPlayer(state) == name
        frame = f"我是: {name} | 房間: {room_id}\n" + gm.render_board(state) + statusHint(state, name)
        redrawn = frame != lastFrame
        if redrawn:
            drawFrame(frame)
            lastFrame = frame

        if state["status"] == "finished":
            prompt = "\n輸入 'r' 重新開始，'p' 查看上一步，'e' 匯出對局紀錄，'v' 對局回顧，或按 Ctrl+C 離開: "
            if redrawn:
                asyncInput.start(prompt)
            action = asyncInput.poll(POLL_SECONDS)
            if action is None:
                return
            if action.strip().lower() == 'r':
                gm.reset_game()
                lastFrame = None
            elif action.strip().lower() == 'p':
                printPrevBoard(gm, state, cache, asyncInput.ask)
                lastFrame = None
            elif action.strip().lower() == 'e':
                try:
                    print(f"已匯出對局紀錄: {exportHistoryFile(hist)}")
                except OSError as e:
                    print(f"匯出失敗: {e}")
                asyncInput.ask("按 Enter 繼續: ")
                lastFrame = None
            elif action.strip().lower() == 'v':
                try:
                    printReview(hist)
                except ValueError as e:
                    print(f"回顧失敗: {e}")
                asyncInput.ask("按 Enter 繼續: ")
                lastFrame = None
            elif action:
                lastFrame = None
            continue

        if state["status"] == "waiting" or not isMyTurn:
            time.sleep(POLL_SECONDS)
            continue

        if state["status"] == "setup":
            print("\n【設置階段】請輸入兩張王牌的 '位置+顏色' (例如: A1 0, B2 1)，輸入 'p' 查看上一步版面")
            print("顏色代號: 0/b=黑(■), 1/w=白(□)")
            in1 = asyncInput.ask("王牌 1: ")
            if in1.strip().lower() == 'p':
                printPrevBoard(gm, state, cache, asyncInput.ask)
                lastFrame = None
                continue
            in2 = asyncInput.ask("王牌 2: ")
            success, msg = gm.place_king_setup(state, name, [in1, in2])
        elif state.get("pending"):
            options = "、".join(
                f"{i + 1}={lineName(line)}" for i, line in enumerate(state["pending"]["lines"]))
            pick = asyncInput.ask(f"\n同時完成多條連線，請選擇一條拿走 ({options}): ").strip()
            try:
                success, msg = gm.choose_line(state, name, int(pick) - 1)
            except ValueError:
                success, msg = False, "請輸入連線編號"
        else:
            print("\n【出牌階段】請輸入 '位置+顏色' (例如: C3 b)，輸入 'p' 查看上一步版面")
            command = asyncInput.ask("指令: ")
            if command.strip().lower() == 'p':
                printPrevBoard(gm, state, cache, asyncInput.ask)
                lastFrame = None
                continue
            success, msg = gm.play_turn(state, name, command)

        if not success:
            print(f"錯誤: {msg}")
            time.sleep(2)
        lastFrame = None


def readLine(prompt):
    try:
        return input(prompt)
    except EOFError:
        raise KeyboardInterrupt


def npcNames(name, count):
    base = ["NPC"] if count == 1 else [f"NPC{i}" for i in range(1, count + 1)]
    return [n + "*" if n == name else n for n in base]


def askSoloOptions(ask):
    try:
        total = max(2, min(4, int(ask("遊戲人數 (2-4，其餘座位為 NPC): "))))
    except ValueError:
        total = 2
    print("難度: 1 簡單  2 普通  3 困難  4 專家")
    pick = ask("請選擇 (預設 2): ").strip()
    return total, npc.LEVELS[int(pick) - 1] if pick in ("1", "2", "3", "4") else "normal"


def startSolo(name, total):
    gm = GameManager(MemoryDB())
    gm.solo = True
    gm.init_game("solo", name, total)
    names = npcNames(name, total - 1)
    for npcName in names:
        gm.join_game("solo", npcName)
    return gm, names


def npcAct(gm, state, npcName, level, rng=None):
    if state["status"] == "setup":
        kings = npc.chooseKings(state, npcName, rng)
        return gm.place_king_setup(state, npcName, [f"{index_to_coords(k['idx'])} {k['side']}" for k in kings])
    if state.get("pending"):
        return gm.choose_line(state, npcName, npc.chooseLineNpc(state, npcName))
    move = npc.chooseMove(state, npcName, level, rng)
    return gm.play_turn(state, npcName, f"{index_to_coords(move['idx'])} {move['side']}")


def soloLoop(gm, name, npcList, level, ask=readLine, pause=time.sleep):
    levelText = LEVEL_LABELS[level]
    cache = None
    hist, histPrev = None, None
    while True:
        state = gm.get_state()
        hist = history.historyObserve(hist, histPrev, state, "單人")
        histPrev = copy.deepcopy(state)
        cache = prevCacheUpdate(cache, state)
        drawFrame(f"我是: {name} | 單人模式 NPC 難度: {levelText}\n" + gm.render_board(state) + statusHint(state, name))
        if state["status"] == "finished":
            action = ask("\n輸入 'r' 重新開始，'p' 查看上一步，'e' 匯出對局紀錄，'v' 對局回顧，或輸入 'q' 離開: ").strip().lower()
            if action == "r":
                gm.reset_game()
            elif action == "p":
                printPrevBoard(gm, state, cache, ask)
            elif action == "e":
                try:
                    print(f"已匯出對局紀錄: {exportHistoryFile(hist)}")
                except OSError as e:
                    print(f"匯出失敗: {e}")
            elif action == "v":
                try:
                    printReview(hist)
                except ValueError as e:
                    print(f"回顧失敗: {e}")
            elif action == "q":
                return
            continue

        cur = currentPlayer(state)
        if cur in npcList:
            pause(random.uniform(0.4, 0.8))
            success, msg = npcAct(gm, state, cur, level)
        elif state["status"] == "setup":
            print("\n【設置階段】請輸入兩張王牌的 '位置+顏色' (例如: A1 0, B2 1)，輸入 'p' 查看上一步版面")
            print("顏色代號: 0/b=黑(■), 1/w=白(□)")
            in1 = ask("王牌 1: ")
            if in1.strip().lower() == 'p':
                printPrevBoard(gm, state, cache, ask)
                continue
            in2 = ask("王牌 2: ")
            success, msg = gm.place_king_setup(state, name, [in1, in2])
        elif state.get("pending"):
            options = "、".join(
                f"{i + 1}={lineName(line)}" for i, line in enumerate(state["pending"]["lines"]))
            pick = ask(f"\n同時完成多條連線，請選擇一條拿走 ({options}): ").strip()
            try:
                success, msg = gm.choose_line(state, name, int(pick) - 1)
            except ValueError:
                success, msg = False, "請輸入連線編號"
        else:
            print("\n【出牌階段】請輸入 '位置+顏色' (例如: C3 b)，輸入 'p' 查看上一步版面")
            command = ask("指令: ")
            if command.strip().lower() == 'p':
                printPrevBoard(gm, state, cache, ask)
                continue
            success, msg = gm.play_turn(state, name, command)
        if not success:
            print(f"錯誤: {msg}")
            pause(2)


def runSolo(name):
    total, level = askSoloOptions(readLine)
    gm, npcList = startSolo(name, total)
    soloLoop(gm, name, npcList, level)


def askName():
    return readLine("請輸入你的暱稱: ").strip() or f"Player{random.randint(100, 999)}"


# --- TUI（curses）---

def textWidth(text):
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def wrapText(text, width):
    lines, line, used = [], "", 0
    for ch in str(text):
        if ch == "\n":
            lines.append(line)
            line, used = "", 0
            continue
        charWidth = textWidth(ch)
        if used + charWidth > width and line:
            lines.append(line)
            line, used = "", 0
        line += ch
        used += charWidth
    if line or not lines:
        lines.append(line)
    return lines


def moveCursor(index, direction):
    row, col = divmod(index, GRID_SIZE)
    # 邊界循環，避免游標被邊緣與已有牌面卡住而到不了某些位置。
    if direction == "up":
        row = (row - 1) % GRID_SIZE
    elif direction == "down":
        row = (row + 1) % GRID_SIZE
    elif direction == "left":
        col = (col - 1) % GRID_SIZE
    elif direction == "right":
        col = (col + 1) % GRID_SIZE
    return row * GRID_SIZE + col


def firstEmptyIndex(state, start=0):
    for offset in range(TOTAL_CELLS):
        index = (start + offset) % TOTAL_CELLS
        if state["board"][index] is None:
            return index
    return start


class FlipTui:
    """curses 互動介面；遊戲邏輯沿用 GameManager 與 npc，房間格式不變"""

    def __init__(self, screen, cursesModule):
        self.screen = screen
        self.curses = cursesModule

    def colorAttr(self, pair):
        try:
            return self.curses.color_pair(pair)
        except Exception:
            return 0

    def drawText(self, y, x, text, attr=0):
        height, width = self.screen.getmaxyx()
        if y < 0 or y >= height or x < 0 or x >= width:
            return
        available = width - x - (1 if y == height - 1 else 0)
        clipped, used = "", 0
        for ch in str(text):
            charWidth = textWidth(ch)
            if used + charWidth > available:
                break
            clipped += ch
            used += charWidth
        try:
            self.screen.addstr(y, x, clipped, attr)
        except self.curses.error:
            pass

    def drawHeader(self, title):
        height, width = self.screen.getmaxyx()
        self.screen.erase()
        self.drawText(0, 2, f"翻牌桌遊 v{__version__}", self.curses.A_BOLD | self.colorAttr(1))
        self.drawText(1, 2, title, self.curses.A_BOLD)
        self.drawText(2, 2, "─" * max(0, min(width - 4, 64)), self.curses.A_DIM)
        return height, width

    def drawFooter(self, text):
        height, _ = self.screen.getmaxyx()
        self.drawText(height - 1, 2, text, self.curses.A_DIM)

    def readKey(self, timeoutMs=-1):
        self.screen.timeout(timeoutMs)
        try:
            return self.screen.get_wch()
        except self.curses.error:
            return None

    def isEnter(self, key):
        return key in ("\n", "\r", 10, 13, getattr(self.curses, "KEY_ENTER", 343))

    def isEscape(self, key):
        return key in ("\x1b", 27)

    def isBackspace(self, key):
        return key in ("\x7f", "\b", 127, 8, getattr(self.curses, "KEY_BACKSPACE", 263))

    def keyDirection(self, key):
        directions = {
            getattr(self.curses, "KEY_UP", 259): "up",
            getattr(self.curses, "KEY_DOWN", 258): "down",
            getattr(self.curses, "KEY_LEFT", 260): "left",
            getattr(self.curses, "KEY_RIGHT", 261): "right",
            "k": "up", "j": "down", "h": "left", "l": "right",
        }
        return directions.get(key)

    def menu(self, title, options):
        selected = 0
        while True:
            self.drawHeader(title)
            for i, option in enumerate(options):
                attr = self.curses.A_REVERSE if i == selected else 0
                self.drawText(4 + i * 2, 4, f" {i + 1}. {option} ", attr)
            self.drawFooter("方向鍵或 j/k 選擇，Enter 確認，數字鍵直選，q 返回")
            self.screen.refresh()
            key = self.readKey()
            if key in ("q", "Q") or self.isEscape(key):
                return None
            if self.isEnter(key):
                return selected
            if isinstance(key, str) and key.isdigit() and 1 <= int(key) <= len(options):
                return int(key) - 1
            direction = self.keyDirection(key)
            if direction == "up":
                selected = (selected - 1) % len(options)
            elif direction == "down":
                selected = (selected + 1) % len(options)

    def textInput(self, title, prompt, secret=False):
        value, showSecret = "", False
        try:
            self.curses.curs_set(1)
            while True:
                _, width = self.drawHeader(title)
                display = value if showSecret or not secret else "*" * len(value)
                field = prompt + display
                while textWidth(field) > width - 6 and display:
                    display = display[1:]
                    field = prompt + "…" + display
                self.drawText(4, 4, field)
                hint = "Enter 確認，Esc 取消"
                if secret:
                    hint += "，Tab 顯示／隱藏密語"
                self.drawFooter(hint)
                try:
                    self.screen.move(4, 4 + textWidth(field))
                except self.curses.error:
                    pass
                self.screen.refresh()
                key = self.readKey()
                if self.isEnter(key):
                    return value
                if self.isEscape(key):
                    return None
                if key == "\t" and secret:
                    showSecret = not showSecret
                elif self.isBackspace(key):
                    value = value[:-1]
                elif isinstance(key, str) and len(key) == 1 and key >= " ":
                    value += key
        finally:
            try:
                self.curses.curs_set(0)
            except self.curses.error:
                pass

    def message(self, title, text):
        self.drawHeader(title)
        y = 4
        _, width = self.screen.getmaxyx()
        for line in wrapText(text, max(10, width - 6)):
            self.drawText(y, 4, line)
            y += 1
        self.drawFooter("按任意鍵繼續")
        self.screen.refresh()
        self.readKey()

    def connecting(self, text="連線中，請稍候…"):
        self.drawHeader(text)
        self.screen.refresh()

    def drawGame(self, gm, state, name, roomLabel, cursorIndex, side, selectedKings, message, viewBoard=None, footerText=None):
        height, width = self.screen.getmaxyx()
        self.screen.erase()
        board = viewBoard if viewBoard is not None else state["board"]
        myTurn = viewBoard is None and state["status"] in ("setup", "playing") and currentPlayer(state) == name
        self.drawText(0, 2, f"翻牌桌遊 v{__version__} | {roomLabel} | 我是：{name}",
                      self.curses.A_BOLD | self.colorAttr(1))
        boardTop, boardLeft, cellWidth, cellHeight = 3, 5, 6, 3
        for col in range(GRID_SIZE):
            self.drawText(boardTop - 1, boardLeft + col * cellWidth + 2, chr(ord("A") + col), self.curses.A_DIM)
        selectedMap = dict(selectedKings) if viewBoard is None else {}
        for index, cell in enumerate(board):
            row, col = divmod(index, GRID_SIZE)
            y, x = boardTop + row * cellHeight, boardLeft + col * cellWidth
            if col == 0:
                self.drawText(y + 1, boardLeft - 3, str(row + 1), self.curses.A_DIM)
            isKing = bool(cell and cell.get("king")) or index in selectedMap
            if cell is not None:
                symbol = SYMBOL_SIDE_1 if cell["side"] == 1 else SYMBOL_SIDE_0
            elif index in selectedMap:
                symbol = SYMBOL_SIDE_1 if selectedMap[index] == 1 else SYMBOL_SIDE_0
            elif myTurn and index == cursorIndex:
                symbol = SYMBOL_SIDE_1 if side == 1 else SYMBOL_SIDE_0
            else:
                symbol = "·"
            label = symbol + ("王" if isKing else "")
            attr = 0
            if index == cursorIndex and myTurn:
                attr |= self.curses.A_REVERSE
            if isKing:
                attr |= self.curses.A_BOLD | self.colorAttr(2)
            elif cell is None and index == cursorIndex and myTurn:
                attr |= self.curses.A_DIM
            for dy in range(cellHeight):
                self.drawText(y + dy, x, " " * cellWidth, attr if index == cursorIndex and myTurn else 0)
            self.drawText(y + 1, x + max(0, (cellWidth - textWidth(label)) // 2), label, attr)

        infoLeft = boardLeft + GRID_SIZE * cellWidth + 3 if width >= 74 else 2
        infoTop = boardTop - 1 if width >= 74 else boardTop + GRID_SIZE * cellHeight + 1
        infoWidth = max(16, width - infoLeft - 2)
        lines = []
        hint = "上一步版面（唯讀）" if viewBoard is not None else statusHint(state, name).strip()
        lines.extend((line, self.curses.A_BOLD) for line in wrapText(hint, infoWidth))
        lines.extend((line, 0) for line in wrapText(f"訊息：{state['msg']}", infoWidth))
        kingsOnBoard = [f"{index_to_coords(i)}({'白' if c['side'] == 1 else '黑'})"
                        for i, c in enumerate(board) if c and c.get("king")]
        lines.append((f"王牌：{', '.join(kingsOnBoard) if kingsOnBoard else '（無）'}", 0))
        lines.append(("", 0))
        turn = currentPlayer(state)
        for player in state["players"]:
            marker = ">" if player == turn else " "
            kings = state["kings_held"].get(player, 0)
            lines.append((f"{marker} {player}：{state['scores'].get(player, 0)} 分"
                          + (f" 王x{kings}" if kings else ""), self.curses.A_BOLD if player == turn else 0))
        if myTurn:
            sideText = "白□" if side == 1 else "黑■"
            lines.append(("", 0))
            lines.append((f"目前選擇：{index_to_coords(cursorIndex)} {sideText}", self.colorAttr(4)))
        for i, (line, attr) in enumerate(lines):
            if infoTop + i < height - 2:
                self.drawText(infoTop + i, infoLeft, line, attr)
        if message:
            self.drawText(height - 2, 2, message, self.colorAttr(3))
        if footerText:
            footer = footerText
        elif viewBoard is not None:
            footer = "p／Esc／q 返回目前版面"
        elif state["status"] == "finished":
            footer = "r 重新開始，p 查看上一步，e 匯出紀錄，v 對局回顧，q 返回"
        elif myTurn and state["status"] == "setup":
            footer = "方向鍵／hjkl，b 黑，w 白，空白切換，Enter 選定王牌，p 上一步，q 返回"
        elif myTurn:
            footer = "方向鍵／hjkl，b 黑，w 白，空白切換，Enter 落子，p 上一步，q 返回"
        else:
            footer = "等待中，畫面會自動更新，p 查看上一步，q 返回"
        self.drawFooter(footer)
        self.screen.refresh()

    def review(self, gm, hist, name):
        try:
            states, _ = history.replayHistory(hist)
            lines = history.reviewLines(hist)
        except ValueError as e:
            self.message("對局回顧", f"回顧失敗：{e}")
            return
        index, message = 0, ""
        while True:
            state = states[index]
            info = lines[index] if index < len(hist["moves"]) + 1 else ""
            if index >= len(hist["moves"]):
                info = "；".join(lines[len(hist["moves"]) + 1:])
            self.drawGame(gm, state, name, f"對局回顧 第 {index}/{len(hist['moves'])} 手",
                          5, 0, [], message or info, viewBoard=state["board"],
                          footerText="←／→ 或 h／l 逐步回顧，e 匯出紀錄，q 返回")
            key = self.readKey()
            message = ""
            direction = self.keyDirection(key)
            if key in ("q", "Q") or self.isEscape(key):
                return
            if direction == "left" or key in ("h", "H"):
                index = max(0, index - 1)
            elif direction == "right" or key in ("l", "L") or self.isEnter(key):
                index = min(len(hist["moves"]), index + 1)
            elif isinstance(key, str) and key.lower() == "e":
                try:
                    message = f"已匯出對局紀錄: {exportHistoryFile(hist)}"
                except OSError as e:
                    message = f"匯出失敗: {e}"

    def gameLoop(self, gm, name, roomLabel, npcList=(), level="normal"):
        cursorIndex, side, selectedKings, message = 5, 0, [], ""
        state, failures, nextPoll, npcReadyAt, lastTurnKey = None, 0, 0, None, None
        cache, viewBoard = (None if npcList else loadPrevCache(prevCacheKey(gm.room_id))), None
        hist, histPrev = None, None

        def togglePrev():
            nonlocal viewBoard, message
            if viewBoard is not None:
                viewBoard = None
            elif cache and cache.get("prev"):
                viewBoard = cloneBoard(cache["prev"])
            else:
                message = "尚無上一步版面。"
        while True:
            now = time.monotonic()
            if state is None or npcList or now >= nextPoll:
                try:
                    newState = gm.get_state()
                except DBError as e:
                    newState, message = None, f"連線異常：{e}"
                if newState:
                    state, failures = newState, 0
                else:
                    failures += 1
                    if failures >= MAX_FAILURES:
                        self.message(roomLabel, message or "無法讀取房間資料，可能已被刪除。")
                        return
                nextPoll = now + POLL_SECONDS
            if state is None:
                self.connecting()
                if self.readKey(200) in ("q", "Q"):
                    return
                continue

            hist = history.historyObserve(hist, histPrev, state, "單人" if npcList else "連線")
            histPrev = copy.deepcopy(state)
            newCache = prevCacheUpdate(cache, state)
            if newCache != cache:
                cache = newCache
                if not npcList:
                    savePrevCache(prevCacheKey(gm.room_id), cache)
            turnKey = (state["status"], state["moves"], state["turn_index"], len(state["players"]))
            myTurn = state["status"] in ("setup", "playing") and currentPlayer(state) == name
            if turnKey != lastTurnKey:
                lastTurnKey = turnKey
                if myTurn:
                    cursorIndex = firstEmptyIndex(state, cursorIndex)
                    if state["status"] == "setup":
                        selectedKings = []
            self.drawGame(gm, state, name, roomLabel, cursorIndex, side, selectedKings, message, viewBoard)
            cur = currentPlayer(state)

            if state["status"] == "finished":
                key = self.readKey(200)
                if isinstance(key, str) and key.lower() == "p":
                    togglePrev()
                    continue
                if key in ("q", "Q") or self.isEscape(key):
                    if viewBoard is not None:
                        viewBoard = None
                        continue
                    return
                if viewBoard is None and isinstance(key, str) and key.lower() == "e":
                    try:
                        message = f"已匯出對局紀錄: {exportHistoryFile(hist)}"
                    except OSError as e:
                        message = f"匯出失敗: {e}"
                    continue
                if viewBoard is None and isinstance(key, str) and key.lower() == "v":
                    self.review(gm, hist, name)
                    continue
                if viewBoard is None and isinstance(key, str) and key.lower() == "r":
                    try:
                        gm.reset_game()
                        message, nextPoll = "", 0
                    except DBError as e:
                        message = f"重新開始失敗：{e}"
                continue

            if npcList and cur in npcList and state["status"] in ("setup", "playing"):
                if npcReadyAt is None:
                    npcReadyAt = now + random.uniform(0.4, 0.8)
                key = self.readKey(50)
                if isinstance(key, str) and key.lower() == "p":
                    togglePrev()
                elif key in ("q", "Q") or self.isEscape(key):
                    if viewBoard is not None:
                        viewBoard = None
                    else:
                        return
                if time.monotonic() >= npcReadyAt:
                    success, msg = npcAct(gm, state, cur, level)
                    message = "" if success else f"錯誤：{msg}"
                    npcReadyAt = None
                continue

            key = self.readKey(200 if not myTurn else 500)
            if key is None:
                continue
            if isinstance(key, str) and key.lower() == "p":
                togglePrev()
                continue
            if key in ("q", "Q") or self.isEscape(key):
                if viewBoard is not None:
                    viewBoard = None
                    continue
                if selectedKings:
                    selectedKings, message = [], ""
                    continue
                return
            if viewBoard is not None or not myTurn:
                continue
            if state.get("pending") and isinstance(key, str) and key.isdigit():
                try:
                    success, msg = gm.choose_line(state, name, int(key) - 1)
                except DBError as e:
                    success, msg = False, f"連線異常：{e}"
                message = "" if success else f"錯誤：{msg}"
                nextPoll = 0
                continue
            direction = self.keyDirection(key)
            if direction:
                cursorIndex = moveCursor(cursorIndex, direction)
            elif key in ("b", "B"):
                side = 0
            elif key in ("w", "W"):
                side = 1
            elif key == " ":
                side = 1 - side
            elif self.isEnter(key):
                if state["board"][cursorIndex] is not None:
                    message = "此位置已有牌，請選空格。"
                    continue
                try:
                    if state["status"] == "setup":
                        if any(index == cursorIndex for index, _ in selectedKings):
                            message = "兩張王牌位置不能相同。"
                            continue
                        selectedKings.append((cursorIndex, side))
                        if len(selectedKings) < 2:
                            message = (f"已選定王牌 1：{index_to_coords(cursorIndex)} "
                                       f"{'白' if side else '黑'}，請選第二張。")
                            cursorIndex = firstEmptyIndex(state, cursorIndex + 1)
                            continue
                        inputs = [f"{index_to_coords(i)} {s}" for i, s in selectedKings]
                        selectedKings = []
                        success, msg = gm.place_king_setup(state, name, inputs)
                    else:
                        success, msg = gm.play_turn(state, name, f"{index_to_coords(cursorIndex)} {side}")
                except DBError as e:
                    success, msg = False, f"連線異常：{e}"
                message = "" if success else f"錯誤：{msg}"
                nextPoll = 0

    def solo(self, name):
        totalIndex = self.menu("單人模式（對戰 NPC）", ["2 人", "3 人", "4 人"])
        if totalIndex is None:
            return
        total = totalIndex + 2
        levelIndex = self.menu("NPC 難度", [LEVEL_LABELS[levelName] for levelName in npc.LEVELS])
        if levelIndex is None:
            return
        level = npc.LEVELS[levelIndex]
        gm, npcList = startSolo(name, total)
        self.gameLoop(gm, name, f"單人模式（NPC {LEVEL_LABELS[level]}）", npcList, level)

    def online(self, db, name):
        gm = GameManager(db)
        while True:
            choice = self.menu("雲端翻牌桌遊（連線版）",
                               ["建立新房間（設定密語）", "加入房間（輸入密語）", "單人模式（對戰 NPC）",
                                "匯入對局紀錄回顧", "離開"])
            if choice is None or choice == 4:
                return
            if choice == 2:
                self.solo(name)
                continue
            if choice == 3:
                path = self.textInput("匯入對局紀錄回顧", "紀錄檔案路徑 (.txt)：")
                if path and path.strip():
                    try:
                        with open(path.strip(), encoding="utf-8") as f:
                            hist = history.parseHistory(f.read())
                    except (OSError, ValueError) as e:
                        self.message("匯入對局紀錄回顧", f"匯入失敗：{e}")
                    else:
                        self.review(gm, hist, name)
                continue
            secret = self.textInput("建立新房間" if choice == 0 else "加入房間", "房間密語：", secret=True)
            if secret is None or not secret.strip():
                continue
            secret = secret.strip()
            try:
                self.connecting()
                if choice == 0:
                    if gm.check_room_exists(secret):
                        self.message("建立新房間", "此密語已被使用，請換一個。")
                        continue
                    totalIndex = self.menu("遊戲人數", ["2 人", "3 人", "4 人"])
                    if totalIndex is None:
                        continue
                    gm.init_game(secret, name, totalIndex + 2)
                else:
                    state, msg = gm.join_game(secret, name)
                    if not state:
                        self.message("加入房間", f"加入失敗：{msg}")
                        continue
            except DBError as e:
                self.message("連線錯誤", str(e))
                continue
            self.gameLoop(gm, name, f"房間：{secret}")

    def run(self, args, db):
        self.screen.keypad(True)
        try:
            self.curses.curs_set(0)
            if self.curses.has_colors():
                self.curses.start_color()
                self.curses.use_default_colors()
                for pair, color in ((1, self.curses.COLOR_CYAN), (2, self.curses.COLOR_YELLOW),
                                    (3, self.curses.COLOR_RED), (4, self.curses.COLOR_GREEN)):
                    self.curses.init_pair(pair, color, -1)
        except self.curses.error:
            pass
        title = "單人模式" if args.solo else "雲端翻牌桌遊（連線版）"
        name = self.textInput(title, "暱稱（留空隨機）：")
        if name is None:
            return
        name = name.strip() or f"Player{random.randint(100, 999)}"
        if args.solo:
            self.solo(name)
        else:
            self.online(db, name)


def cursesAvailable():
    try:
        import curses  # noqa: F401
    except ImportError:
        return False
    return True


def useTui(args):
    return (not args.text and sys.stdin.isatty() and sys.stdout.isatty()
            and bool(os.environ.get("TERM")) and cursesAvailable())


def runTui(args, db):
    import curses
    curses.wrapper(lambda screen: FlipTui(screen, curses).run(args, db))


def main(argv=None):
    args = parseArgs(argv)
    if not args.solo:
        try:
            import cryptography.hazmat.primitives.ciphers.aead
        except ImportError as e:
            reexecWithLibpython(e)
    if useTui(args):
        db = None
        if not args.solo:
            try:
                db = buildDb(args)
                db.ping()
            except DBError as e:
                print(f"\n無法使用資料庫: {e}")
                print("請檢查 --csv-url、--form-url、--form-entries 設定，或用 --local 進行本機測試。")
                return 1
        try:
            runTui(args, db)
        except KeyboardInterrupt:
            print("\n離開遊戲")
        except Exception as e:
            print(f"\nTUI 無法啟動（{type(e).__name__}: {e}），請改用 --text 文字介面。")
            return 1
        return 0
    if not args.text and sys.stdin.isatty() and sys.stdout.isatty() and not cursesAvailable():
        print("找不到 curses 模組（Windows 請安裝 windows-curses），改用文字介面。")
    enableAnsi()
    clearScreen()
    print("=== 翻牌桌遊 (單人模式) ===" if args.solo else "=== 雲端翻牌桌遊 (連線版) ===")
    print("提示：放置時請指定顏色，0/b=黑(■), 1/w=白(□)\n範例：A1 0")

    if args.solo:
        try:
            runSolo(askName())
        except KeyboardInterrupt:
            print("\n離開遊戲")
        return 0

    try:
        db = buildDb(args)
        db.ping()
    except DBError as e:
        print(f"\n無法使用資料庫: {e}")
        print("請檢查 --csv-url、--form-url、--form-entries 設定，或用 --local 進行本機測試。")
        return 1

    name = askName()
    gm = GameManager(db)

    try:
        room_id = lobby(gm, name)
        if room_id is None:
            return 0
        if room_id is SOLO_CHOICE:
            runSolo(name)
            return 0
        gm.room_id = room_id
        gameLoop(gm, name, room_id)
    except DBError as e:
        print(f"\n資料庫錯誤: {e}")
        return 1
    except KeyboardInterrupt:
        print("\n離開遊戲")
    return 0


if __name__ == "__main__":
    sys.exit(main())

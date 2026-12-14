import subprocess
import sys

def install(package):
    # 使用 subprocess 呼叫當前的 python (-m pip install package)
    subprocess.check_call([sys.executable, "-m", "pip", "install", package])

# 使用範例
install('requests')

# 安裝完後再 import
import requests

import time
import random
import os
import sys

import json

class CloudDB:
    def __init__(self, script_url):
        self.url = script_url

    def set(self, key, value):
        if isinstance(value, (dict, list)):
            value = json.dumps(value)
            
        payload = {
            "action": "set",
            "key": str(key),
            "value": value
        }
        
        try:
            response = requests.post(self.url, json=payload)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def get(self, key):
        params = {
            "action": "get",
            "key": str(key)
        }
        try:
            response = requests.get(self.url, params=params)
            response.raise_for_status()
            data = response.json()
            
            val = data.get("value")
            try:
                if isinstance(val, str):
                    return json.loads(val)
            except (json.JSONDecodeError, TypeError):
                pass
                
            return val
        except Exception as e:
            print(f"Error getting key: {e}")
            return None

    def get_all(self):
        params = {"action": "getAll"}
        try:
            response = requests.get(self.url, params=params)
            return response.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def delete(self, key):
        payload = {
            "action": "delete",
            "key": str(key)
        }
        try:
            response = requests.post(self.url, json=payload)
            return response.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}


# 設定你的 Google Script URL
SCRIPT_URL = "https://script.google.com/macros/s/AKfycbx3CV2tVaT0En2uRf6himNY_75_fQuoyDRl7qkLqTw2AQXFUTWwITAvXEXohW38LSCz/exec"
db = CloudDB(SCRIPT_URL)

# --- 遊戲常數與輔助函式 ---

GRID_SIZE = 4
TOTAL_CELLS = 16
SYMBOL_EMPTY = "　"
SYMBOL_SIDE_0 = "■" # 黑 (0)
SYMBOL_SIDE_1 = "□" # 白 (1)
ROW_LABELS = ["１", "２", "３", "４"]
COL_LABELS = "　Ａ　Ｂ　Ｃ　Ｄ" 

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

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
    
    # 解析座標
    idx = None
    try:
        col = ord(pos_str[0].upper()) - ord('A')
        row = int(pos_str[1:]) - 1
        if 0 <= col < GRID_SIZE and 0 <= row < GRID_SIZE:
            idx = row * GRID_SIZE + col
    except:
        return None, None

    # 解析顏色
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

# --- 核心遊戲邏輯 ---

class GameManager:
    def __init__(self, cloud_db):
        self.db = cloud_db
        self.room_id = None # 儲存當前密語
        
    def check_room_exists(self, room_id):
        """檢查密語是否已被使用"""
        data = self.db.get(room_id)
        return data is not None

    def init_game(self, room_id, player_name, total_players):
        """建立新遊戲 (Key = room_id)"""
        print("初始化遊戲資料庫中...")
        initial_state = {
            "room_id": room_id,
            "status": "waiting", 
            "max_players": total_players,
            "players": [player_name], 
            "scores": {player_name: 0},
            "kings_held": {player_name: 0}, 
            "kings_taken_count": 0, 
            "turn_index": 0, 
            "setup_player_index": -1,
            "board": [None] * TOTAL_CELLS,
            "winner": None,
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
        
        if state["status"] != "waiting" and player_name not in state["players"]:
            return None, "遊戲已經開始或結束，無法加入。"
            
        if player_name in state["players"]:
            return state, "重連成功"
            
        if len(state["players"]) >= state["max_players"]:
            return None, "房間人數已滿。"
            
        # 加入玩家
        state["players"].append(player_name)
        state["scores"][player_name] = 0
        state["kings_held"][player_name] = 0
        
        # 觸發設置階段
        if len(state["players"]) == state["max_players"]:
            state["status"] = "setup"
            state["setup_player_index"] = random.randint(0, state["max_players"] - 1)
            state["turn_index"] = state["setup_player_index"] 
            state["msg"] = f"人滿了！由 {state['players'][state['setup_player_index']]} 進行王牌設置。"
            
        self.save_state(state)
        return state, "加入成功"

    def reset_game(self):
        """重新開始遊戲 (保留玩家與密語)"""
        state = self.get_state()
        if not state: return
        
        players = state["players"]
        setup_idx = random.randint(0, len(players) - 1)
        
        new_state = {
            "room_id": self.room_id,
            "status": "setup", # 直接進入設置
            "max_players": state["max_players"],
            "players": players,
            "scores": {p: 0 for p in players},
            "kings_held": {p: 0 for p in players},
            "kings_taken_count": 0,
            "turn_index": setup_idx,
            "setup_player_index": setup_idx,
            "board": [None] * TOTAL_CELLS,
            "winner": None,
            "msg": f"遊戲重新開始！由 {players[setup_idx]} 進行王牌設置。"
        }
        self.save_state(new_state)

    def get_state(self):
        return self.db.get(self.room_id)

    def save_state(self, state):
        self.db.set(self.room_id, state)

    def print_board(self, state):
        board = state["board"]
        
        print(f"\n{COL_LABELS}")
        for r in range(GRID_SIZE):
            line = f"{ROW_LABELS[r]} "
            for c in range(GRID_SIZE):
                idx = r * GRID_SIZE + c
                cell = board[idx]
                if cell is None:
                    symbol = SYMBOL_EMPTY
                else:
                    symbol = SYMBOL_SIDE_1 if cell["side"] == 1 else SYMBOL_SIDE_0
                line += symbol + "　" 
            print(line)
        
        print("-" * 35)
        print("【 王牌位置情報 】")
        kings_on_board = []
        for i, cell in enumerate(board):
            if cell and cell.get("king"):
                pos = index_to_coords(i)
                face = "白□" if cell["side"] == 1 else "黑■"
                kings_on_board.append(f"{pos}({face})")
        
        if kings_on_board:
            print("  >>> " + ", ".join(kings_on_board))
        else:
            if state["kings_taken_count"] == 2:
                print("  >>> 所有王牌皆已被取走！")
            else:
                print("  >>> (尚未設置 或 已被消除)")

        print("-" * 35)
        print(f"密語: {self.room_id} | 狀態: {state['status']}")
        print(f"訊息: {state['msg']}")
        print("-" * 35)
        print("【 玩家分數 】")
        for p in state["players"]:
            k_num = state['kings_held'].get(p, 0)
            k_txt = "👑" * k_num if k_num > 0 else ""
            s_txt = state['scores'].get(p, 0)
            indicator = " ▶" if state['players'][state['turn_index']] == p else "  "
            print(f"{indicator} {p:<10} : {s_txt} 分 {k_txt}")
        print("-" * 35)

    # --- 動作邏輯 ---

    def place_king_setup(self, state, p_name, setup_inputs):
        """
        設置兩張王牌
        setup_inputs: list of strings ["A1 0", "B2 1"]
        """
        if len(setup_inputs) != 2:
            return False, "參數錯誤"

        # 解析兩組輸入
        idx1, side1 = parse_pos_and_side(setup_inputs[0])
        idx2, side2 = parse_pos_and_side(setup_inputs[1])

        if idx1 is None or idx2 is None:
            return False, "座標或顏色格式錯誤 (例: A1 0 或 B2 白)"
        
        if idx1 == idx2:
            return False, "位置不能相同"

        # 寫入狀態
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
        
        if state["board"][idx] is not None:
            return False, "該位置已有卡牌"

        # 1. 放置卡牌 (使用玩家選擇的 side)
        state["board"][idx] = {"side": side, "king": False}
        
        # 2. 翻轉周圍
        row, col = idx // GRID_SIZE, idx % GRID_SIZE
        neighbors = [
            (row - 1, col), (row + 1, col),
            (row, col - 1), (row, col + 1)
        ]
        
        for nr, nc in neighbors:
            if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
                n_idx = nr * GRID_SIZE + nc
                if state["board"][n_idx] is not None:
                    state["board"][n_idx]["side"] = 1 - state["board"][n_idx]["side"]

        # 3. 檢查連線
        self.check_matches_and_score(state, p_name)

        # 4. 檢查勝利
        game_over = self.check_end_condition(state)
        
        if not game_over:
            state["turn_index"] = (state["turn_index"] + 1) % len(state["players"])
            color_txt = "白" if side == 1 else "黑"
            pos_txt = index_to_coords(idx)
            state["msg"] = f"{p_name} 在 {pos_txt} 放了 {color_txt}。輪到 {state['players'][state['turn_index']]}"
        
        self.save_state(state)
        return True, "回合結束"

    def check_matches_and_score(self, state, p_name):
        board = state["board"]
        matched_indices = set()
        
        lines = []
        for r in range(4): lines.append([r*4 + c for c in range(4)])
        for c in range(4): lines.append([r*4 + c for r in range(4)])
        lines.append([0, 5, 10, 15])
        lines.append([3, 6, 9, 12])

        for line in lines:
            cards = [board[i] for i in line]
            if any(c is None for c in cards): continue
            
            first_side = cards[0]["side"]
            if all(c["side"] == first_side for c in cards):
                for i in line: matched_indices.add(i)

        if not matched_indices:
            return

        state["scores"][p_name] += 1 
        king_found_count = 0

        for idx in matched_indices:
            if board[idx]["king"]:
                king_found_count += 1
            board[idx] = None 

        if king_found_count > 0:
            state["kings_held"][p_name] += king_found_count
            state["kings_taken_count"] += king_found_count
            state["msg"] = f"{p_name} 觸發連線！獲得 1 分並拿走 {king_found_count} 張王牌！"
        else:
             state["msg"] = f"{p_name} 觸發連線！獲得 1 分。"

    def check_end_condition(self, state):
        if state["kings_taken_count"] < 2:
            return False

        active_players = [p for p in state["players"] if state["kings_held"][p] > 0]
        
        if len(active_players) <= 1:
            self.finalize_game(state, active_players)
            return True

        if len(active_players) == 2:
            p1, p2 = active_players[0], active_players[1]
            diff = abs(state["scores"][p1] - state["scores"][p2])
            threshold = (state["max_players"] / 2) + 1
            
            if diff > threshold:
                self.finalize_game(state, active_players)
                return True
            else:
                if len(state["players"]) != len(active_players):
                    state["msg"] = "有人淘汰！繼續決戰！"
                    state["players"] = active_players
                    state["turn_index"] = 0
                return False 

        return False

    def finalize_game(self, state, active_players):
        state["status"] = "finished"
        sorted_players = sorted(active_players, key=lambda p: state["scores"][p], reverse=True)
        winner = sorted_players[0] if sorted_players else "無人"
        state["winner"] = winner
        state["msg"] = f"遊戲結束！獲勝者: {winner}。主機可選擇重新開始。"

# --- 主程式 ---

def main():
    clear_screen()
    print("=== 雲端翻牌桌遊 (連線版) ===")
    print("提示：放置時請指定顏色，0/b=黑(■), 1/w=白(□)\n範例：A1 0")
    
    name = input("請輸入你的暱稱: ").strip()
    if not name: name = f"Player{random.randint(100,999)}"
    
    gm = GameManager(db)
    
    print("\n1. 建立新房間 (設定密語)\n2. 加入房間 (輸入密語)")
    choice = input("請選擇: ")
    
    room_id = ""
    my_state = None
    
    if choice == "1":
        while True:
            room_id = input("請設定房間密語 (作為識別碼): ").strip()
            if not room_id: continue
            if gm.check_room_exists(room_id):
                print("此密語已被使用，請換一個。")
            else:
                break
        
        try:
            num = int(input("遊戲人數 (2-4): "))
            num = max(2, min(4, num))
        except:
            num = 2
        my_state = gm.init_game(room_id, name, num)
        print(f"房間 '{room_id}' 已建立！等待加入...")
        
    else:
        while True:
            room_id = input("請輸入房間密語: ").strip()
            print("連線中...")
            my_state, msg = gm.join_game(room_id, name)
            if my_state:
                print(msg)
                break
            else:
                print(f"加入失敗: {msg}")
                retry = input("是否重試? (y/n): ")
                if retry.lower() != 'y': return

    # 遊戲主迴圈
    while True:
        try:
            state = gm.get_state()
            if not state:
                print("無法讀取房間資料，可能已被刪除。")
                break
                
            clear_screen()
            print(f"我是: {name} | 房間: {room_id}")
            gm.print_board(state)
            
            # 遊戲結束處理
            if state["status"] == "finished":
                print(f"\n遊戲結束！冠軍是: {state['winner']}")
                print("等待重新開始...")
                
                # 簡單判定：任何人都可以按重新開始，或者可以限制只有贏家/房主
                # 這裡為了方便，允許當前畫面的人輸入指令
                action = input("\n輸入 'r' 重新開始此房間遊戲，或按 Ctrl+C 離開: ").strip().lower()
                if action == 'r':
                    print("正在重置遊戲...")
                    gm.reset_game()
                    time.sleep(2) # 等待寫入
                else:
                    time.sleep(3) # 輪詢等待別人重置
                continue
                
            current_player = state["players"][state["turn_index"]]
            
            if state["status"] == "waiting":
                print(f"等待玩家中... ({len(state['players'])}/{state['max_players']})")
                time.sleep(2)
                continue
            
            # 輪到自己
            if current_player == name:
                print("\n>>> 輪到你了！ <<<")
                
                if state["status"] == "setup":
                    print("【設置階段】請輸入兩張王牌的 '位置+顏色' (例如: A1 0, B2 1)")
                    print("顏色代號: 0/b=黑(■), 1/w=白(□)")
                    in1 = input("王牌 1: ")
                    in2 = input("王牌 2: ")
                    success, msg = gm.place_king_setup(state, name, [in1, in2])
                    if not success:
                        print(f"錯誤: {msg}")
                        time.sleep(2)
                        
                elif state["status"] == "playing":
                    print("【出牌階段】請輸入 '位置+顏色' (例如: C3 b)")
                    inp = input("指令: ")
                    success, msg = gm.play_turn(state, name, inp)
                    if not success:
                        print(f"錯誤: {msg}")
                        time.sleep(2)
            else:
                print(f"\n現在是 {current_player} 的回合，請稍候...")
                time.sleep(2)
                
        except KeyboardInterrupt:
            print("\n離開遊戲")
            break
        except Exception as e:
            print(f"連線異常: {e}")
            time.sleep(3)

if __name__ == "__main__":
    main()

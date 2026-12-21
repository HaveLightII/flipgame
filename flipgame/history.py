"""對局紀錄（.txt）匯出／匯入與對局回顧評估，格式與 App 共用。"""
import copy
import json
import re
from datetime import datetime, timezone

from flipgame import npc

HISTORY_VERSION = "0.7.2"


def coord(idx):
    return chr(65 + idx % 4) + str(idx // 4 + 1)


def sideText(side):
    return "白" if side else "黑"


def lineName(line):
    i = npc.LINES.index(list(line))
    if i < 4:
        return f"第 {i + 1} 列"
    if i < 8:
        return f"{chr(61 + i)} 欄"
    return "A1-D4 斜線" if i == 8 else "D1-A4 斜線"


def parseCoord(text):
    return (ord(text[0]) - 65) + (int(text[1]) - 1) * 4


def newHistory(players, mode=""):
    return {
        "version": HISTORY_VERSION,
        "date": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "mode": mode,
        "players": list(players),
        "setupBy": None,
        "kings": [],
        "moves": [],
        "result": None,
        "partial": False,
    }


def historyText(hist):
    lines = ["flipgame 對局紀錄 v1", f"版本：{hist.get('version') or HISTORY_VERSION}"]
    if hist.get("date"):
        lines.append(f"日期：{hist['date']}")
    if hist.get("mode"):
        lines.append(f"模式：{hist['mode']}")
    lines.append("玩家：" + " ".join(json.dumps(p, ensure_ascii=False) for p in hist["players"]))
    if hist.get("partial"):
        lines.append("紀錄完整：否（中途加入或錯過著法）")
    if hist.get("setupBy") and len(hist.get("kings") or []) == 2:
        kings = " ".join(coord(k["idx"]) + sideText(k["side"]) for k in hist["kings"])
        lines.append(f"王牌設置：{json.dumps(hist['setupBy'], ensure_ascii=False)} {kings}")
    lines.append("著法：")
    for i, m in enumerate(hist["moves"], 1):
        choice = f" 選線{lineName(npc.LINES[m['choice']])}" if m.get("choice") is not None else ""
        lines.append(f"{i}. {json.dumps(m['player'], ensure_ascii=False)} {coord(m['idx'])}{sideText(m['side'])}{choice}")
    result = hist.get("result")
    if result:
        lines.append("結果：" + ("和局" if result["draw"] else f"{json.dumps(result['winner'], ensure_ascii=False)} 獲勝"))
        lines.append("分數：" + "、".join(
            f"{json.dumps(p, ensure_ascii=False)} {result['scores'].get(p, 0)}" for p in hist["players"]))
        lines.append("持有王牌：" + "、".join(
            f"{json.dumps(p, ensure_ascii=False)} {result['kingsHeld'].get(p, 0)}" for p in hist["players"]))
    return "\n".join(lines) + "\n"


def parseHistory(text):
    lines = [line.strip() for line in str(text).splitlines() if line.strip()]
    if not lines or not lines[0].startswith("flipgame 對局紀錄"):
        raise ValueError("不是 flipgame 對局紀錄")
    hist = newHistory([])
    quoted = lambda s: [json.loads(m) for m in re.findall(r'"(?:[^"\\]|\\.)*"', s)]
    for line in lines[1:]:
        if line.startswith("版本："):
            hist["version"] = line[3:]
        elif line.startswith("日期："):
            hist["date"] = line[3:]
        elif line.startswith("模式："):
            hist["mode"] = line[3:]
        elif line.startswith("玩家："):
            hist["players"] = quoted(line[3:])
        elif line.startswith("紀錄完整：否"):
            hist["partial"] = True
        elif line.startswith("王牌設置："):
            rest = line[5:]
            names = quoted(rest)
            hist["setupBy"] = names[0] if names else None
            hist["kings"] = [{"idx": parseCoord(m.group(1)), "side": 1 if m.group(2) == "白" else 0}
                             for m in re.finditer(r"([A-D][1-4])(黑|白)", rest)]
        else:
            m = re.match(r'^\d+\.\s+("(?:[^"\\]|\\.)*")\s+([A-D][1-4])(黑|白)(?:\s+選線(.+))?$', line)
            if m:
                move = {"player": json.loads(m.group(1)), "idx": parseCoord(m.group(2)),
                        "side": 1 if m.group(3) == "白" else 0}
                if m.group(4):
                    for ci, line in enumerate(npc.LINES):
                        if lineName(line) == m.group(4).strip():
                            move["choice"] = ci
                hist["moves"].append(move)
    if not 2 <= len(hist["players"]) <= 4:
        raise ValueError("紀錄的玩家人數不正確")
    if not hist["setupBy"] or len(hist["kings"]) != 2:
        raise ValueError("紀錄缺少王牌設置")
    return hist


def _snapshot(hist, sim, status):
    players = hist["players"]
    return {
        "status": status,
        "max_players": len(players),
        "players": [players[p] for p in sim.players],
        "all_players": list(players),
        "scores": {players[p]: sim.sc[p] for p in range(sim.n)},
        "kings_held": {players[p]: sim.kh[p] for p in range(sim.n)},
        "last_score": {players[p]: sim.last[p] for p in range(sim.n)},
        "moves": sim.moves,
        "kings_taken_count": sim.kt,
        "turn_index": sim.turn,
        "setup_player_index": players.index(hist["setupBy"]),
        "board": [None if sim.b[i] < 0 else {"side": sim.b[i], "king": sim.k[i]} for i in range(16)],
        "winner": players[sim.winner] if sim.winner is not None else None,
        "draw": bool(sim.over and sim.winner is None),
        "msg": "",
    }


def replayHistory(hist):
    """回傳 (states, final)：states[0] 為王牌設置後，states[i] 為第 i 手之後。"""
    players = hist["players"]
    if hist["setupBy"] not in players:
        raise ValueError("王牌設置者不在玩家名單中")
    if hist["kings"][0]["idx"] == hist["kings"][1]["idx"]:
        raise ValueError("兩張王牌位置不能相同")
    sim = npc.Sim()
    sim.n = len(players)
    sim.players = list(range(sim.n))
    sim.turn = (players.index(hist["setupBy"]) + 1) % sim.n
    sim.sc = [0] * sim.n
    sim.kh = [0] * sim.n
    sim.last = [-1] * sim.n
    sim.kt = 0
    sim.moves = 0
    sim.b = [-1] * 16
    sim.k = [False] * 16
    sim.over = False
    sim.winner = None
    sim.pending = None
    for king in hist["kings"]:
        sim.b[king["idx"]] = king["side"]
        sim.k[king["idx"]] = True
    states = [_snapshot(hist, sim, "playing")]
    for i, move in enumerate(hist["moves"], 1):
        if sim.over:
            raise ValueError("紀錄在對局結束後仍有著法")
        if players[sim.current()] != move["player"]:
            raise ValueError(f"第 {i} 手應由 {players[sim.current()]} 落子，紀錄卻是 {move['player']}")
        if sim.b[move["idx"]] >= 0:
            raise ValueError(f"第 {i} 手不合法：該位置已有卡牌")
        sim.play(sim.current(), move["idx"], move["side"])
        if sim.pending:
            ci = 0
            if move.get("choice") is not None:
                target = list(npc.LINES[move["choice"]])
                if target in sim.pending["lines"]:
                    ci = sim.pending["lines"].index(target)
            sim.chooseLine(ci)
        states.append(_snapshot(hist, sim, "finished" if sim.over else "playing"))
    return states, states[-1]


def reviewLabel(loss):
    if loss <= 0.5:
        return "最佳"
    if loss <= 3:
        return "良好"
    if loss <= 10:
        return "失誤"
    return "嚴重失誤"


def evaluateMove(state, chosen):
    sim = npc.Sim.fromState(state)
    me = sim.current()
    empties = len(npc.emptyMoves(sim)) // 2
    depth = 2 if sim.n > 2 else (3 if empties > 10 else 4)
    best, bestValue, chosenValue = None, -1e9, None
    for idx, side in npc.orderedMoves(sim):
        c = sim.clone()
        c.play(me, idx, side)
        value = npc.alphaBeta(c, me, depth - 1, -1e9, 1e9, ply=1)
        if idx == chosen["idx"] and side == chosen["side"]:
            chosenValue = value
        if value > bestValue:
            best, bestValue = {"idx": idx, "side": side}, value
    # 終局價值 ±1000，一步敗筆的原始損失可達 2000，會淹沒平均損失與總評；
    # 統計損失以 20 為上限（約兩分或一王加一分），評等門檻不變。
    loss = min(20, max(0, bestValue - (chosenValue if chosenValue is not None else bestValue)))
    return {"best": best, "bestValue": bestValue, "chosenValue": chosenValue,
            "loss": loss, "label": reviewLabel(loss), "depth": depth}


def inferMove(prev, nextState):
    if not prev or prev["status"] != "playing":
        return None
    sim = npc.Sim.fromState(prev)
    me = sim.current()
    player = (prev.get("all_players") or prev["players"])[me]
    nextBoard = [-1 if c is None else c["side"] for c in nextState["board"]]
    nextKings = [bool(c and c.get("king")) for c in nextState["board"]]
    for idx in range(16):
        if sim.b[idx] >= 0:
            continue
        for side in (0, 1):
            c = sim.clone()
            c.play(me, idx, side)
            names = prev.get("all_players") or prev["players"]
            def matches(st):
                return (st.b == nextBoard and st.k == nextKings
                        and all(st.sc[p] == nextState["scores"].get(name, 0)
                                for p, name in enumerate(names))
                        and all(st.kh[p] == nextState["kings_held"].get(name, 0)
                                for p, name in enumerate(names))
                        and st.over == (nextState["status"] == "finished"))
            if c.pending and nextState.get("pending"):
                if matches(c):
                    return {"player": player, "idx": idx, "side": side, "pending": True}
                continue
            if c.pending:
                for ci, line in enumerate(c.pending["lines"]):
                    c2 = c.clone()
                    c2.chooseLine(ci)
                    if matches(c2):
                        return {"player": player, "idx": idx, "side": side,
                                "choice": npc.LINES.index(list(line))}
                continue
            if matches(c):
                return {"player": player, "idx": idx, "side": side}
    return None


def historyObserve(hist, prev, nextState, mode=""):
    players = nextState.get("all_players") or nextState["players"]
    fresh = (nextState["status"] == "setup" and nextState.get("moves", 0) == 0
             and (prev is None or prev["status"] == "finished" or prev.get("moves", 0) > 0))
    if not hist or fresh or hist["players"] != list(players):
        hist = newHistory(players, mode)
        if nextState["status"] not in ("waiting", "setup"):
            hist["partial"] = True
    if prev and prev["status"] == "setup" and nextState["status"] == "playing":
        hist["setupBy"] = prev["players"][prev["turn_index"] % len(prev["players"])]
        hist["kings"] = [{"idx": i, "side": c["side"]}
                         for i, c in enumerate(nextState["board"]) if c and c.get("king")]
    if prev and prev.get("pending") and not nextState.get("pending") and hist.get("_pendingMove"):
        move = dict(hist.pop("_pendingMove"))
        move.pop("pending", None)
        for line in prev["pending"]["lines"]:
            if all(nextState["board"][i] is None for i in line):
                move["choice"] = npc.LINES.index(list(line))
                break
        hist["moves"].append(move)
    elif prev and nextState.get("moves", 0) > prev.get("moves", 0):
        if nextState.get("moves", 0) - prev.get("moves", 0) == 1:
            move = inferMove(prev, nextState)
            if move and move.get("pending"):
                hist["_pendingMove"] = move
            elif move:
                hist["moves"].append(move)
            else:
                hist["partial"] = True
        else:
            hist["partial"] = True
    if nextState["status"] == "finished":
        hist["result"] = {"winner": nextState.get("winner"), "draw": bool(nextState.get("draw")),
                           "scores": dict(nextState["scores"]), "kingsHeld": dict(nextState["kings_held"])}
    return hist


def reviewLines(hist):
    """逐手回顧文字行：每手價值、專家建議與評級。"""
    states, _ = replayHistory(hist)
    lines = [f"王牌設置：{hist['setupBy']} " + "、".join(
        coord(k["idx"]) + sideText(k["side"]) for k in hist["kings"])]
    evals = []
    for i, move in enumerate(hist["moves"], 1):
        ev = evaluateMove(states[i - 1], move)
        evals.append(ev)
        after = states[i]
        score = "、".join(f"{p} {after['scores'].get(p, 0)} 分/{after['kings_held'].get(p, 0)} 王"
                           for p in hist["players"])
        best = coord(ev["best"]["idx"]) + sideText(ev["best"]["side"])
        same = ev["best"]["idx"] == move["idx"] and ev["best"]["side"] == move["side"]
        lines.append(
            f"第 {i} 手：{move['player']} {coord(move['idx'])}{sideText(move['side'])}（{ev['label']}）"
            f" 本手價值 {ev['chosenValue']}，專家建議 {best}（價值 {ev['bestValue']}）"
            + ("，與本手相同" if same else f"，價值損失 {ev['loss']}")
            + f"。{score}。")
    summary = reviewSummary(hist, evals)
    lines.append("評等統計")
    lines.append("玩家 | 最佳 | 良好 | 失誤 | 嚴重失誤 | 平均損失")
    for p in hist["players"]:
        c = summary["counts"][p]
        lines.append(f"{p} | {c['最佳']} | {c['良好']} | {c['失誤']} | "
                     f"{c['嚴重失誤']} | {c['avgLoss']:.1f}")
    lines.extend(winrateChartLines(hist, summary["winrates"]))
    lines.append(summary["comment"])
    return lines


def winrateFromValue(value):
    if value >= 1000:
        return 1.0
    if value <= -1000:
        return 0.0
    import math
    return 1 / (1 + math.exp(-value / 6))


def reviewSummary(hist, evals):
    labels = ["最佳", "良好", "失誤", "嚴重失誤"]
    counts = {p: {"total": 0, "loss": 0, **{label: 0 for label in labels}} for p in hist["players"]}
    winrates = [0.5]
    turning = None
    for i, move in enumerate(hist["moves"]):
        if i >= len(evals) or not evals[i]:
            continue
        ev = evals[i]
        c = counts[move["player"]]
        c["total"] += 1
        c[ev["label"]] += 1
        c["loss"] += ev["loss"]
        value = ev["chosenValue"] if move["player"] == hist["players"][0] else -ev["chosenValue"]
        winrates.append(winrateFromValue(value))
        if turning is None or ev["loss"] > turning["loss"]:
            turning = {"index": i + 1, "player": move["player"], "loss": ev["loss"], "move": move}
    for p in hist["players"]:
        counts[p]["avgLoss"] = counts[p]["loss"] / counts[p]["total"] if counts[p]["total"] else 0
    parts = []
    result = hist.get("result")
    if result:
        parts.append("本局和局" if result["draw"] else f"{result['winner']} 獲勝")
    if turning and turning["loss"] > 3:
        move = turning["move"]
        parts.append(f"轉捩點為第 {turning['index']} 手 {turning['player']} "
                     f"{coord(move['idx'])}{sideText(move['side'])}，價值損失 {turning['loss']}")
    worst = max(counts[p]["avgLoss"] for p in hist["players"])
    parts.append("總評：雙方著法接近專家水準" if worst <= 1 else
                 "總評：整體穩定，少數著法可再斟酌" if worst <= 3 else
                 "總評：關鍵著法的價值損失較大，建議複盤轉捩點")
    return {"counts": counts, "winrates": winrates, "turning": turning,
            "comment": "。".join(parts) + "。"}


def winrateChartLines(hist, winrates):
    lines = [f"{hist['players'][0]} 勝率變動（每欄一手）："]
    for level in (1.0, 0.75, 0.5, 0.25, 0.0):
        row = "".join("*" if abs(v - level) < 0.125 else ("-" if level == 0.5 else " ")
                      for v in winrates)
        lines.append(f"{int(level * 100):3d}% |{row}")
    return lines

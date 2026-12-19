"""單人模式的 NPC：讀取遊戲狀態 JSON，回傳落子與王牌擺位。

搜尋時以內部的輕量模擬器 Sim 推演，規則與 cli.GameManager 一致（test_game.py 以隨機對局逐步比對）。
"""
import random

LEVELS = ("easy", "normal", "hard", "expert")
def searchDepth(level, empties):
    if level == "expert":
        return 6 if empties <= 9 else 4
    return 4 if empties <= 10 else 3
EASY_RANDOM_RATE = 0.35

GRID_CELLS = 16
SCORE_WEIGHT = 10
KING_WEIGHT = 6
WIN_VALUE = 1000
LINE_BASE_THREAT = 8
GREEDY_NOISE = 0.5
SEARCH_NOISE = 0.1
ROOT_WINDOW = 0.2
DECIDE_DIFF = 2

LINES = (
    [[r * 4 + c for c in range(4)] for r in range(4)]
    + [[r * 4 + c for r in range(4)] for c in range(4)]
    + [[0, 5, 10, 15], [3, 6, 9, 12]]
)
NEIGHBORS = [
    [j for j in (i - 4 if i > 3 else -1, i + 4 if i < 12 else -1, i - 1 if i % 4 else -1, i + 1 if i % 4 < 3 else -1) if j >= 0]
    for i in range(GRID_CELLS)
]


class Sim:
    """棋盤與計分的輕量副本。b 為 -1（空）、0、1；k 為該格是否為王牌；玩家以座位編號表示。"""

    def __init__(self):
        self.n = 0
        self.players = []
        self.turn = 0
        self.sc = []
        self.kh = []
        self.last = []
        self.kt = 0
        self.moves = 0
        self.b = []
        self.k = []
        self.over = False
        self.winner = None

    @classmethod
    def fromState(cls, state):
        names = list(state.get("all_players") or state["players"])
        seat = {name: i for i, name in enumerate(names)}
        sim = cls()
        sim.n = len(names)
        sim.players = [seat[p] for p in state["players"]]
        sim.turn = state["turn_index"] % len(sim.players)
        sim.sc = [state["scores"].get(p, 0) for p in names]
        sim.kh = [state["kings_held"].get(p, 0) for p in names]
        sim.last = [state.get("last_score", {}).get(p, -1) for p in names]
        sim.kt = state["kings_taken_count"]
        sim.moves = state.get("moves", 0)
        sim.b = [-1 if c is None else c["side"] for c in state["board"]]
        sim.k = [bool(c and c.get("king")) for c in state["board"]]
        return sim

    def clone(self):
        c = Sim.__new__(Sim)
        c.__dict__.update(self.__dict__)
        c.players = self.players[:]
        c.sc = self.sc[:]
        c.kh = self.kh[:]
        c.last = self.last[:]
        c.b = self.b[:]
        c.k = self.k[:]
        return c

    def current(self):
        return self.players[self.turn % len(self.players)]

    def finalize(self, active):
        self.over = True
        if not active:
            self.winner = None
            return
        order = sorted(active, key=lambda p: (-self.sc[p], -self.kh[p], -self.last[p]))
        rank = lambda p: (self.sc[p], self.kh[p], self.last[p])
        if len(order) > 1 and rank(order[0]) == rank(order[1]):
            self.winner = None
            return
        self.winner = order[0]

    def scoreLines(self, p):
        matched = completedCells(self.b)
        if not matched:
            return
        kings = 0
        for i in matched:
            if self.k[i]:
                kings += 1
            self.b[i] = -1
            self.k[i] = False
        self.sc[p] += 1
        self.last[p] = self.moves
        self.kh[p] += kings
        self.kt += kings

    def checkEnd(self):
        if self.kt < 2:
            return False
        active = [p for p in self.players if self.kh[p] > 0]
        if len(active) <= 1:
            self.finalize(active)
            return True
        if len(active) == 2:
            if abs(self.sc[active[0]] - self.sc[active[1]]) >= DECIDE_DIFF:
                self.finalize(active)
                return True
            self.players = active
        return False

    def play(self, p, idx, side):
        self.moves += 1
        self.b[idx] = side
        self.k[idx] = False
        for j in NEIGHBORS[idx]:
            if self.b[j] >= 0:
                self.b[j] ^= 1
        self.scoreLines(p)
        before = self.players[:]
        if not self.checkEnd() and all(x >= 0 for x in self.b):
            self.finalize(self.players)
        if self.over:
            return
        start = before.index(p)
        for step in range(1, len(before) + 1):
            q = before[(start + step) % len(before)]
            if q in self.players:
                self.turn = self.players.index(q)
                return
        self.turn = 0


def completedCells(board):
    cells = set()
    for line in LINES:
        v = board[line[0]]
        if v >= 0 and all(board[i] == v for i in line):
            cells.update(line)
    return cells


def emptyMoves(sim):
    return [(i, s) for i in range(GRID_CELLS) if sim.b[i] < 0 for s in (0, 1)]


def opponentThreat(sim, idx, side):
    """對手若在此落子能構成連線的威脅值（無連線為 0）"""
    b = sim.b[:]
    b[idx] = side
    for j in NEIGHBORS[idx]:
        if b[j] >= 0:
            b[j] ^= 1
    cells = completedCells(b)
    if not cells:
        return 0
    return LINE_BASE_THREAT + KING_WEIGHT * sum(1 for i in cells if sim.k[i])


def terminalValue(sim, me):
    if sim.winner == me:
        return WIN_VALUE
    return 0 if sim.winner is None else -WIN_VALUE


def evaluate(sim, me):
    best = max((q for q in range(sim.n) if q != me), key=lambda q: (sim.sc[q], sim.kh[q]))
    value = SCORE_WEIGHT * (sim.sc[me] - sim.sc[best]) + KING_WEIGHT * (sim.kh[me] - sim.kh[best])
    sign = 1 if sim.current() == me else -1
    for line in LINES:
        kings = black = white = 0
        for i in line:
            if sim.k[i]:
                kings += 1
            if sim.b[i] == 0:
                black += 1
            elif sim.b[i] == 1:
                white += 1
        if not kings:
            continue
        for same, opp in ((black, white), (white, black)):
            empty = 4 - same - opp
            if same == 3 and opp == 1:
                value += sign * (6 + 4 * kings)
            elif same == 3 and empty == 1:
                value += sign * (4 + 3 * kings)
            elif same == 2 and opp == 1 and empty == 1:
                value += sign * (2 + 2 * kings)
            elif same == 2 and empty == 2:
                value += sign * (1 + kings)
    return value


def orderedMoves(sim):
    scored = []
    for idx in range(GRID_CELLS):
        if sim.b[idx] >= 0:
            continue
        kingFlips = sum(1 for j in NEIGHBORS[idx] if sim.k[j])
        occupied = sum(1 for j in NEIGHBORS[idx] if sim.b[j] >= 0)
        base = kingFlips * 4 + occupied
        scored.append((base, idx, 0))
        scored.append((base, idx, 1))
    scored.sort(key=lambda item: -item[0])
    return [(idx, side) for _, idx, side in scored]


def greedyMove(sim, me, rng):
    best = None
    bestValue = -1e9
    for idx, side in emptyMoves(sim):
        c = sim.clone()
        score0, kings0 = c.sc[me], c.kh[me]
        c.play(me, idx, side)
        if c.over:
            value = terminalValue(c, me)
        else:
            value = (c.sc[me] - score0) * SCORE_WEIGHT + (c.kh[me] - kings0) * KING_WEIGHT
            value -= max((opponentThreat(c, j, s) for j, s in emptyMoves(c)), default=0)
        value += rng.random() * GREEDY_NOISE
        if value > bestValue:
            bestValue, best = value, (idx, side)
    return best


def alphaBeta(sim, me, depth, alpha, beta, tt=None):
    if sim.over:
        return terminalValue(sim, me)
    if depth == 0:
        return evaluate(sim, me)
    key = None
    if tt is not None:
        key = (depth, sim.turn, tuple(sim.b), tuple(sim.k), tuple(sim.sc),
               tuple(sim.kh), sim.kt, tuple(sim.last))
        hit = tt.get(key)
        if hit is not None:
            value, flag = hit
            if flag == 0:
                return value
            if flag == 1:
                alpha = max(alpha, value)
            else:
                beta = min(beta, value)
            if alpha >= beta:
                return value
    alpha0, beta0 = alpha, beta
    cur = sim.current()
    maximizing = cur == me
    value = -1e9 if maximizing else 1e9
    for idx, side in orderedMoves(sim):
        c = sim.clone()
        c.play(cur, idx, side)
        v = alphaBeta(c, me, depth - 1, alpha, beta, tt)
        if maximizing:
            value = max(value, v)
            alpha = max(alpha, value)
        else:
            value = min(value, v)
            beta = min(beta, value)
        if alpha >= beta:
            break
    if tt is not None:
        tt[key] = (value, 2 if value <= alpha0 else 1 if value >= beta0 else 0)
    return value


def searchMove(sim, me, depth, rng):
    moves = emptyMoves(sim)
    rng.shuffle(moves)
    best = None
    bestValue = -1e9
    alpha = -1e9
    tt = {}
    for idx, side in moves:
        c = sim.clone()
        c.play(me, idx, side)
        v = alphaBeta(c, me, depth - 1, alpha, 1e9, tt) + rng.random() * SEARCH_NOISE
        if v > bestValue:
            bestValue, best = v, (idx, side)
        alpha = max(alpha, bestValue - ROOT_WINDOW)
    return best


def randomMove(sim, rng):
    return rng.choice(emptyMoves(sim))


def requireTurn(state, me, status):
    players = state["players"]
    if state.get("status") != status or players[state["turn_index"] % len(players)] != me:
        raise ValueError(f"現在不是 {me} 的 {status} 回合")


def chooseMove(state, me, level="normal", rng=None):
    """回傳 {"idx": 0-15, "side": 0|1}。三人以上一律使用貪婪法（level 不影響）。"""
    if level not in LEVELS:
        raise ValueError(f"未知的難度: {level}")
    requireTurn(state, me, "playing")
    rng = rng or random.Random()
    sim = Sim.fromState(state)
    seat = sim.current()
    if sim.n > 2:
        level = "normal"
    if level == "easy" and rng.random() < EASY_RANDOM_RATE:
        idx, side = randomMove(sim, rng)
    elif level in ("hard", "expert"):
        depth = searchDepth(level, len(emptyMoves(sim)) // 2)
        idx, side = searchMove(sim, seat, depth, rng)
    else:
        idx, side = greedyMove(sim, seat, rng)
    return {"idx": idx, "side": side}


def kingPlacementScore(a, b):
    score = 0
    linesThrough = lambda idx: sum(1 for line in LINES if idx in line)
    score -= (linesThrough(a["idx"]) + linesThrough(b["idx"])) * 2
    score += (abs(a["idx"] // 4 - b["idx"] // 4) + abs(a["idx"] % 4 - b["idx"] % 4)) * 3
    for line in LINES:
        if a["idx"] in line and b["idx"] in line:
            score -= 36 if a["side"] == b["side"] else 12
    return score


def chooseKings(state, me, rng=None):
    """回傳兩個 {"idx", "side"}：避開同線同面王牌等易被一線奪走的擺法，帶少量隨機。"""
    requireTurn(state, me, "setup")
    rng = rng or random.Random()
    best, bestScore = None, -1e9
    for i in range(GRID_CELLS):
        for j in range(i + 1, GRID_CELLS):
            for si in (0, 1):
                for sj in (0, 1):
                    kings = [{"idx": i, "side": si}, {"idx": j, "side": sj}]
                    score = kingPlacementScore(kings[0], kings[1]) + rng.random() * 16
                    if score > bestScore:
                        best, bestScore = kings, score
    return best

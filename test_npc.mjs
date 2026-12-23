import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = fs.readFileSync(new URL("./src/index.html", import.meta.url), "utf8");
const start = html.indexOf("const LINES=");
const end = html.indexOf("const utf8=");
assert.ok(start >= 0 && end > start, "找不到 index.html 的規則與 NPC 區段");
const decide = Number(html.match(/DECIDE=(\d+)/)[1]);
const context = vm.createContext({ DECIDE: decide, performance, setTimeout, structuredClone });
const api = vm.runInContext(
  html.slice(start, end) +
    ";({cur,newState,joinState,placeKings,playTurn,chooseLine,Sim,chooseMove,chooseMoveAsync,chooseKings,prevCacheUpdate,cloneBoard,moveCursor,historyText,parseHistory,replayHistory,evaluateMove,historyObserve,reviewSummary})",
  context,
);

function rng32(seed) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function startGame(names, rng) {
  const state = api.newState(names[0], names.length);
  names.slice(1).forEach((name) => api.joinState(state, name));
  const setup = Math.floor(rng() * names.length);
  state.status = "setup";
  state.setup_player_index = setup;
  state.turn_index = setup;
  api.placeKings(state, api.chooseKings(state, api.cur(state), rng));
  return state;
}

function randomMove(state, rng) {
  const empty = state.board.map((cell, idx) => (cell ? -1 : idx)).filter((idx) => idx >= 0);
  return { idx: empty[Math.floor(rng() * empty.length)], side: Math.floor(rng() * 2) };
}

function assertLegalMove(state, move) {
  assert.ok(Number.isInteger(move.idx) && move.idx >= 0 && move.idx < 16);
  assert.ok(move.side === 0 || move.side === 1);
  assert.equal(state.board[move.idx], null);
}

function playMatch(strategyA, strategyB, games, seedBase) {
  const result = { a: 0, b: 0, draw: 0, unfinished: 0 };
  for (let game = 0; game < games; game++) {
    const rng = rng32(seedBase + game);
    const state = startGame(game % 2 ? ["B", "A"] : ["A", "B"], rng);
    for (let move = 0; move < 200 && state.status === "playing"; move++) {
      const player = api.cur(state);
      const strategy = player === "A" ? strategyA : strategyB;
      const chosen = strategy === "rand" ? randomMove(state, rng) : api.chooseMove(state, player, strategy, rng);
      api.playTurn(state, player, chosen.idx, chosen.side);
      if (state.pending) api.chooseLine(state, player, 0);
    }
    if (state.status !== "finished") result.unfinished++;
    else if (state.draw) result.draw++;
    else if (state.winner === "A") result.a++;
    else result.b++;
  }
  return result;
}

test("chooseKings 回傳兩個不同格與合法面，並檢查回合", () => {
  const state = api.newState("A", 2);
  api.joinState(state, "B");
  state.status = "setup";
  state.setup_player_index = 0;
  state.turn_index = 0;
  const kings = api.chooseKings(state, "A", rng32(1));
  assert.equal(kings.length, 2);
  assert.notEqual(kings[0].idx, kings[1].idx);
  kings.forEach((king) => {
    assert.ok(king.idx >= 0 && king.idx < 16);
    assert.ok(king.side === 0 || king.side === 1);
  });
  assert.throws(() => api.chooseKings(state, "B", rng32(1)), /現在不是 B 的 setup 回合/);
  api.placeKings(state, kings);
  assert.throws(() => api.chooseKings(state, api.cur(state), rng32(1)), /setup 回合/);
});

test("chooseKings 避開同線同面王牌，專家能一線奪雙王", () => {
  const lines = [
    ...[0, 1, 2, 3].map((r) => [0, 1, 2, 3].map((c) => r * 4 + c)),
    ...[0, 1, 2, 3].map((c) => [0, 1, 2, 3].map((r) => r * 4 + c)),
    [0, 5, 10, 15],
    [3, 6, 9, 12],
  ];
  for (let seed = 0; seed < 100; seed++) {
    const state = api.newState("A", 2);
    api.joinState(state, "B");
    state.status = "setup";
    state.setup_player_index = 0;
    state.turn_index = 0;
    const kings = api.chooseKings(state, "A", rng32(seed));
    for (const line of lines) {
      assert.ok(!(line.includes(kings[0].idx) && line.includes(kings[1].idx) && kings[0].side === kings[1].side));
    }
  }
  const state = api.newState("A", 2);
  api.joinState(state, "B");
  state.status = "playing";
  state.turn_index = 1;
  state.moves = 8;
  const sides = [0, 1, 1, 1, null, null, 1, 1, 1, 1, 1, 0, null, 1, null, null];
  state.board = sides.map((side, idx) => (side === null ? null : { side, king: idx === 8 || idx === 10 }));
  assert.equal(api.chooseMove(state, "B", "expert", rng32(1)).idx, 15);
});

test("chooseMove 四種難度皆回傳合法落子且不改動狀態", () => {
  const state = startGame(["A", "B"], rng32(7));
  const before = JSON.stringify(state);
  for (const level of ["easy", "normal", "hard", "expert"]) {
    assertLegalMove(state, api.chooseMove(state, api.cur(state), level, rng32(11)));
  }
  assert.equal(JSON.stringify(state), before);
  assert.throws(() => api.chooseMove(state, api.cur(state), "master", rng32(1)), /未知的難度/);
  const other = state.players.find((player) => player !== api.cur(state));
  assert.throws(() => api.chooseMove(state, other, "normal", rng32(1)), /playing 回合/);
});

test("easy 在隨機率命中時隨機落子", () => {
  const state = startGame(["A", "B"], rng32(3));
  const values = [0, 0];
  const move = api.chooseMove(state, api.cur(state), "easy", () => values.shift());
  const firstEmpty = state.board.findIndex((cell) => !cell);
  assert.deepEqual({ ...move }, { idx: firstEmpty, side: 0 });
});

test("三至四人時 NPC 亦可調策略", () => {
  for (const names of [["A", "B", "C"], ["A", "B", "C", "D"]]) {
    const state = startGame(names, rng32(13));
    const player = api.cur(state);
    for (const level of ["easy", "normal", "hard", "expert"]) {
      const move = api.chooseMove(state, player, level, rng32(17));
      assert.equal(state.board[move.idx], null);
    }
  }
});

test("同時完成兩條連線時由玩家選擇一條拿走", () => {
  const state = api.newState("A", 2);
  api.joinState(state, "B");
  state.status = "playing"; state.turn_index = 0;
  const set = (c, s, king = false) => { state.board[(c.charCodeAt(0) - 65) + (Number(c[1]) - 1) * 4] = { side: s, king }; };
  set("A1", 0); set("B1", 0); set("C1", 0);
  set("A2", 0); set("A3", 0); set("A4", 0, true);
  set("D4", 1, true);
  // D1 黑：翻 C1 白、C2 空，列1 與 A 欄不同時完成，改用交叉局面
  state.board.fill(null);
  set("B1", 1); set("C1", 0); set("D1", 0);
  set("A2", 1); set("A3", 0); set("A4", 0, true);
  set("D4", 1, true);
  const r = api.playTurn(state, "A", 0, 0);
  assert.equal(r[0], true);
  assert.ok(state.pending);
  assert.equal(state.pending.lines.length, 2);
  assert.equal(state.scores.A, 0);
  const ci = state.pending.lines.findIndex((l) => l.includes(12));
  api.chooseLine(state, "A", ci);
  assert.equal(state.scores.A, 1);
  assert.equal(state.kings_held.A, 1);
  assert.equal(state.board[1].side, 0);
});

test("chooseMoveAsync 與同步版同結果，且運算中讓出事件迴圈", async () => {
  const rng = rng32(1);
  const state = api.newState("A", 2);
  api.joinState(state, "B");
  state.status = "setup";
  state.setup_player_index = 0;
  state.turn_index = 0;
  api.placeKings(state, api.chooseKings(state, "A", rng));
  const player = api.cur(state);
  const expected = api.chooseMove(state, player, "expert", rng32(99));
  let timerFired = false;
  setTimeout(() => {
    timerFired = true;
  }, 0);
  const actual = await api.chooseMoveAsync(state, player, "expert", rng32(99));
  assert.deepEqual(actual, expected);
  assert.equal(timerFired, true);
});

test("Sim 與 index.html 規則在隨機對局中逐步一致", (t) => {
  const counts = { finished: 0, draw: 0, eliminated: 0, full: 0, unfinished: 0 };
  for (const playerCount of [2, 3, 4]) {
    for (let game = 0; game < 40; game++) {
      const rng = rng32(10000 * playerCount + game);
      const names = Array.from({ length: playerCount }, (_, i) => "P" + i);
      const state = startGame(names, rng);
      const sim = api.Sim.fromState(state);
      let sawElimination = false;
      for (let move = 0; move < 300 && state.status === "playing"; move++) {
        const player = api.cur(state);
        const chosen = rng() < 0.7 ? api.chooseMove(state, player, "normal", rng) : randomMove(state, rng);
        const beforeCount = state.players.length;
        api.playTurn(state, player, chosen.idx, chosen.side);
        sim.play(names.indexOf(player), chosen.idx, chosen.side);
        if (state.pending) { api.chooseLine(state, player, 0); sim.chooseLine(0); }
        if (state.players.length < beforeCount) sawElimination = true;
        assert.deepEqual([...sim.b], Array.from(state.board, (cell) => (cell ? cell.side : -1)));
        assert.deepEqual([...sim.k], Array.from(state.board, (cell) => !!(cell && cell.king)));
        assert.deepEqual([...sim.sc], names.map((name) => state.scores[name] || 0));
        assert.deepEqual([...sim.kh], names.map((name) => state.kings_held[name] || 0));
        assert.deepEqual([...sim.last], names.map((name) => state.last_score[name] ?? -1));
        assert.deepEqual([...sim.players].map((seat) => names[seat]), Array.from(state.players));
        assert.equal(sim.kt, state.kings_taken_count);
        assert.equal(sim.moves, state.moves);
        assert.equal(sim.over, state.status === "finished");
        if (state.status === "playing") assert.equal(names[sim.current()], api.cur(state));
        else assert.equal(sim.winner === null ? null : names[sim.winner], state.draw ? null : state.winner);
      }
      if (state.status === "finished") {
        counts.finished++;
        if (state.draw) counts.draw++;
        if (state.msg.startsWith("棋盤已滿")) counts.full++;
      } else counts.unfinished++;
      if (sawElimination) counts.eliminated++;
    }
  }
  t.diagnostic(JSON.stringify(counts));
  assert.ok(counts.finished >= 110, JSON.stringify(counts));
  assert.ok(counts.eliminated > 0, JSON.stringify(counts));
  assert.ok(counts.full > 0, JSON.stringify(counts));
});

test("NPC 強度：普通勝隨機、困難與專家勝普通", (t) => {
  const normalVsRandom = playMatch("normal", "rand", 30, 2000);
  const hardVsNormal = playMatch("hard", "normal", 20, 4000);
  const expertVsNormal = playMatch("expert", "normal", 10, 5000);
  t.diagnostic(JSON.stringify({ normalVsRandom, hardVsNormal, expertVsNormal }));
  assert.ok(normalVsRandom.a >= 25, JSON.stringify(normalVsRandom));
  assert.ok(hardVsNormal.a > hardVsNormal.b, JSON.stringify(hardVsNormal));
  assert.ok(expertVsNormal.a > expertVsNormal.b, JSON.stringify(expertVsNormal));
});

test("本機大廳每個座位都有類型與難度，預設座位2為 NPC", () => {
  assert.equal((html.match(/class="seat"/g) || []).length, 4);
  assert.equal((html.match(/class="lt"/g) || []).length, 4);
  assert.equal((html.match(/class="ll"/g) || []).length, 4);
  assert.match(html, /aria-label="座位2類型"><option value="human">玩家<\/option><option value="npc" selected>NPC<\/option>/);
  assert.match(html, /400\+Math\.random\(\)\*400/);
});

test("專家不放水：expertFailure 第 6 手局面選 B1 而非 D3／D4", () => {
  const board = Array(16).fill(null);
  const set = (c, s, king = false) => { board[(c.charCodeAt(0) - 65) + (Number(c[1]) - 1) * 4] = { side: s, king }; };
  set("C1", 1); set("D1", 1); set("C2", 1); set("D2", 0, true);
  set("B3", 1); set("C3", 1); set("A4", 0, true);
  const state = { status: "playing", players: ["牧臨", "NPC"], turn_index: 1, board,
    scores: { "牧臨": 0, NPC: 0 }, kings_held: { "牧臨": 0, NPC: 0 },
    kings_taken_count: 0, last_score: { "牧臨": -1, NPC: -1 }, moves: 5 };
  const move = api.chooseMove(state, "NPC", "expert", rng32(1));
  assert.equal(move.idx, 1);
});

test("App 版號一致為 0.7.3", () => {
  const read = (path) => fs.readFileSync(new URL(path, import.meta.url), "utf8");
  assert.equal(JSON.parse(read("./package.json")).version, "0.7.3");
  const lock = JSON.parse(read("./package-lock.json"));
  assert.equal(lock.version, "0.7.3");
  assert.equal(lock.packages[""].version, "0.7.3");
  assert.equal(JSON.parse(read("./src-tauri/tauri.conf.json")).version, "0.7.3");
  assert.match(read("./src-tauri/Cargo.toml"), /^version = "0\.7\.3"$/m);
  assert.match(read("./src-tauri/Cargo.lock"), /\[\[package\]\]\nname = "app"\nversion = "0\.7\.3"/);
});

test("prevCacheUpdate 以本地快取追蹤上一步版面", () => {
  const state = api.newState("A", 2);
  api.joinState(state, "B");
  let cache = api.prevCacheUpdate(null, state);
  assert.equal(cache.prev, null);
  state.status = "setup";
  state.setup_player_index = 0;
  state.turn_index = 0;
  cache = api.prevCacheUpdate(cache, state);
  assert.equal(cache.prev, null);
  api.placeKings(state, [{ idx: 0, side: 0 }, { idx: 5, side: 1 }]);
  cache = api.prevCacheUpdate(cache, state);
  assert.deepEqual(JSON.parse(JSON.stringify(cache.prev)), Array(16).fill(null));
  const kingsBoard = api.cloneBoard(state.board);
  api.playTurn(state, api.cur(state), 10, 0);
  cache = api.prevCacheUpdate(cache, state);
  assert.deepEqual(JSON.parse(JSON.stringify(cache.prev)), JSON.parse(JSON.stringify(kingsBoard)));
  assert.deepEqual(JSON.parse(JSON.stringify(api.prevCacheUpdate(cache, state).prev)), JSON.parse(JSON.stringify(kingsBoard)));
  const missed = { ...state, moves: state.moves + 2, board: api.cloneBoard(state.board) };
  missed.board[15] = { side: 1, king: false };
  assert.equal(api.prevCacheUpdate(cache, missed).prev, null);
  const finished = { ...state, status: "finished" };
  const reset = { ...state, status: "setup", moves: 0, board: Array(16).fill(null) };
  assert.equal(api.prevCacheUpdate(api.prevCacheUpdate(null, finished), reset).prev, null);
});

test("App 有查看上一步版面按鈕且不新增房間狀態欄位", () => {
  assert.match(html, /查看上一步版面/);
  assert.match(html, /返回目前版面/);
  assert.match(html, /flipPrevCache/);
  assert.doesNotMatch(html, /prev_board/);
});

test("moveCursor 方向鍵移動並在邊界循環", () => {
  assert.equal(api.moveCursor(5, "up"), 1);
  assert.equal(api.moveCursor(5, "down"), 9);
  assert.equal(api.moveCursor(5, "left"), 4);
  assert.equal(api.moveCursor(5, "right"), 6);
  assert.equal(api.moveCursor(0, "up"), 12);
  assert.equal(api.moveCursor(0, "left"), 3);
  assert.equal(api.moveCursor(15, "down"), 3);
  assert.equal(api.moveCursor(15, "right"), 12);
});

test("App 鍵盤操作：方向鍵移動、空白鍵換面、Enter 放置", () => {
  assert.match(html, /ArrowUp:"up",ArrowDown:"down",ArrowLeft:"left",ArrowRight:"right"/);
  assert.match(html, /app\.side=1-app\.side/);
  assert.match(html, /function kbEnter\(\)/);
  assert.match(html, /空白鍵換面，Enter 放置/);
});

test("重複點擊預放牌行為可切換，預設確認", () => {
  assert.match(html, /repeatConfirm:true/);
  assert.match(html, /flipRepeatByPlayer/);
  assert.match(html, /repeatConfirmFor\(cur\(s\)\)/);
  assert.match(html, /if\(repeatConfirmFor\(cur\(s\)\)\)return confirmMove\(\);\s+app\.sel=\[\];/);
});

test("對局紀錄匯出、匯入、重播與回顧評估", () => {
  const rng = rng32(42);
  const state = api.newState("玩家1", 2);
  api.joinState(state, "NPC");
  state.status = "setup";
  state.setup_player_index = 0;
  state.turn_index = 0;
  let hist = api.historyObserve(null, null, structuredClone(state), "單機");
  let prev = structuredClone(state);
  api.placeKings(state, api.chooseKings(state, "玩家1", rng));
  hist = api.historyObserve(hist, prev, structuredClone(state), "單機");
  let guard = 0;
  while (state.status === "playing" && guard++ < 100) {
    prev = structuredClone(state);
    const player = api.cur(state);
    const move = api.chooseMove(state, player, "normal", rng);
    api.playTurn(state, player, move.idx, move.side);
    hist = api.historyObserve(hist, prev, structuredClone(state), "單機");
  }
  assert.equal(state.status, "finished");
  assert.equal(hist.partial, false);
  assert.ok(hist.moves.length > 0);
  const text = api.historyText(hist);
  assert.ok(text.startsWith("flipgame 對局紀錄 v1"));
  const parsed = api.parseHistory(text);
  assert.deepEqual(parsed.moves, hist.moves);
  const replay = api.replayHistory(parsed);
  assert.equal(replay.final.status, "finished");
  assert.equal(replay.final.winner, state.winner);
  assert.equal(replay.states.length, hist.moves.length + 1);
  const ev = api.evaluateMove(replay.states[0], parsed.moves[0]);
  assert.ok(ev.best && ev.loss >= 0 && ev.label);
  const summary = api.reviewSummary(parsed, parsed.moves.map((m, i) => api.evaluateMove(replay.states[i], m)));
  assert.equal(summary.winrates.length, parsed.moves.length + 1);
  assert.ok(summary.comment.includes("總評"));
  for (const p of parsed.players) assert.ok(summary.counts[p].total > 0);
  assert.throws(() => api.parseHistory("hello"), /不是 flipgame 對局紀錄/);
});

test("敗筆損失上限 20，統計不被終局價值淹沒", () => {
  const hist = { players: ["甲", "乙"], moves: [{ player: "甲", idx: 0, side: 0 }], result: null };
  const summary = api.reviewSummary(hist, [{ label: "嚴重失誤", loss: 20, chosenValue: -1000 }]);
  assert.equal(summary.counts["甲"].avgLoss, 20);
  assert.match(html, /Math\.min\(20,Math\.max\(0,bestValue/);
});

test("對局紀錄持久保存於本機並可回顧", () => {
  assert.match(html, /flipHistories/);
  assert.match(html, /saveHistoryRecord\(app\.hist\)/);
  assert.match(html, /renderHistoryList/);
  assert.match(html, /openSavedHistory/);
});

test("必勝局面優先立即獲勝，不拖延數手", () => {
  // 2026-12-21 實局第 20 手前：A1 任一面立即完成第 2 列奪王獲勝，
  // B1 黑也必勝但拖延至第 22 手；終局價值須依距離衰減。
  const board = Array(16).fill(null);
  const set = (idx, side, king = false) => { board[idx] = { side, king }; };
  set(4, 1); set(5, 0); set(6, 0); set(7, 0, true);
  set(11, 0);
  set(12, 1); set(13, 0); set(14, 0); set(15, 0);
  const state = { status: "playing", players: ["HaveLight", "NPC"], all_players: ["HaveLight", "NPC"],
    turn_index: 1, board, scores: { HaveLight: 1, NPC: 2 },
    kings_held: { HaveLight: 0, NPC: 1 }, kings_taken_count: 1,
    last_score: { HaveLight: -1, NPC: -1 }, moves: 19, max_players: 2 };
  for (const level of ["hard", "expert"]) {
    for (let seed = 1; seed <= 20; seed++) {
      assert.equal(api.chooseMove(structuredClone(state), "NPC", level, rng32(seed)).idx, 0, level);
    }
  }
  const ev = api.evaluateMove(state, { player: "NPC", idx: 1, side: 0 });
  assert.equal(ev.best.idx, 0);
  assert.equal(ev.bestValue, 999);
  assert.equal(ev.chosenValue, 997);
  assert.equal(ev.loss, 2);
});

test("回顧與其他頁面控制區不覆蓋棋盤", () => {
  assert.match(html, /id="reviewSummary"/);
  assert.match(html, /id="ctlExtra"/);
  assert.match(html, /body\.reviewing #ctl,body\.finished #ctl\{position:static\}/);
  assert.match(html, /@media\(max-width:860px\) and \(max-height:720px\)\{\s*#ctl\{position:static\}/);
  assert.match(html, /const w=320,hh=64,pad=8/);
  assert.match(html, /summaryBox\.append\(h\("div",\{class:"review-summary"\}/);
  assert.doesNotMatch(html, /ctl\.append\(h\("div",\{class:"ctl"\}[^;]*winrateChart/);
});

test("開啟保存或匯入紀錄不另存不完整紀錄", () => {
  assert.equal((html.match(/enter\(replay\.final,hist\)/g) || []).length, 2);
  assert.match(html, /function replayableHistory\(hist\)/);
  assert.match(html, /if\(!replayableHistory\(hist\)\)return;/);
  assert.match(html, /const kept=list\.filter\(replayableHistory\);/);
});

test("圍棋木盤主題具立體棋子與木盤陰影", () => {
  assert.match(html, /html\[data-theme=go\] \.board\{/);
  assert.match(html, /html\[data-theme=go\] \.f0\{[^}]*inset -7px -11px 15px/);
  assert.match(html, /html\[data-theme=go\] \.f1\{[^}]*inset -7px -11px 15px/);
  assert.match(html, /html\[data-theme=go\] \.cell\{[^}]*inset 0 3px 7px/);
});

test("窄寬頂部工具列可換行且選單文字不截斷", () => {
  assert.doesNotMatch(html, /\.topr select\{max-width:6em/);
  assert.match(html, /\.top\{padding:8px;gap:6px 8px;flex-wrap:wrap\}/);
  assert.match(html, /\.topr select\{max-width:none;width:auto/);
  assert.match(html, /\.ghostbtn\{[^}]*white-space:nowrap;flex:none\}/);
});

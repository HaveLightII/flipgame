# HANDOFF：flipgame（CLI 0.6.1 已發布；單人模式 NPC 方案已接受，尚未實作）

## 專案
- flipgame：4x4 翻牌桌遊。網頁版與 Tauri 2 App 共用 `src/index.html`（JS 規則），CLI 為 `flipgame/cli.py`（Python 規則），測試為 `test_game.py`（56 項）。兩套規則各自實作，沒有共用程式碼。
- 版本：CLI `0.6.1`（`pyproject.toml`），App `0.3.0`（`package.json` 等，未變動）。
- 使用者路徑 `~/gits/flipgame`，分支 `main`，儲存庫 `HaveLightII/flipgame`，環境 Termux（Android，Python 3.14）。
- 慣例：繁體中文（台灣用語）、禁止表情符號；Git 變更以 `.patch` 交付（`git am`）；函數與變數 camelCase；實作前先交付 HANDOFF.md。

## 遊戲規則（以程式為準）
- 王牌：由設置者放兩張（位置與黑白面自選）；設置者的下一位先手。
- 落子：選空格與顏色（0 黑、1 白）；四鄰（上下左右）已有的牌翻面。
- 連線：4 列、4 行、2 條對角線；整條同色即消除並得 1 分；連線含王牌則該玩家持有該王牌（`kings_held`）。
- 終局（`check_end_condition`）：兩張王牌皆被取走後，持王牌者為存活者。存活者 ≤ 1 人即結束；恰 2 人且分差 ≥ `DECIDE_DIFF`（= 2，`cli.py` 第 264 行）即結束，否則淘汰未持王牌者並繼續。棋盤全滿則結算。
- 勝負排序（`finalize_game`）：(分數, 持王牌數, 最後得分手數) 由大到小，前兩名完全相同則和局。

## 已完成（皆已推送，除註明者）
- Termux 的 cryptography 載入失敗：`dependencyExit` 區分「缺少」與「載入失敗」；`reexecWithLibpython` 於 `main()` 內偵測失敗並以 `LD_PRELOAD=$PREFIX/lib/libpythonX.Y.so` 重新執行。自動預載只在 `main()` 內生效；直接匯入 cryptography 或 `python -m unittest` 不會預載（Termux 上測試需手動預載才能 56 項全過）。
- 發布：提交 `f647a45`，標籤 `cli-v0.6.1`，Release https://github.com/HaveLightII/flipgame/releases/tag/cli-v0.6.1
- 文件：`0005` patch 已套用（HANDOFF、README 的 Termux 測試預載與 `--version` 限制）。最新提交 `0a8cef9`「README」重新產生了 `README.pdf`；是否已推送未確認。
- `uv tool install --reinstall ./dist/flipgame-0.6.1-py3-none-any.whl` 成功。

## 未確認或待辦（非 NPC）
- 已安裝的 0.6.1 執行 `flipgame` 時自動預載是否生效：未確認。
- CLI 無 `--version`，是否新增：使用者未決定。
- `notes.md`（Release 說明）未納入版本控制，是否納入未確認。
- `pyproject.toml` 的 `project.license` 為 TOML 表格，2027-02-18 後 setuptools 將不再支援；尚未修改。

## 單人模式 NPC：已接受的方案（尚未實作）
使用者回覆「接受建議」。實作範圍（先做網頁與 App，或先做 CLI，或兩者）尚未回答：未確認，開工前須先問。

### 介面
- 純函式 `chooseMove(state, me, level)` 回傳 `{idx, side}`；`chooseKings(state, me)` 回傳兩個 `{idx, side}`。皆讀取現有狀態 JSON（`board[16]` 為 `null` 或 `{side, king}`、`scores`、`kings_held`、`last_score`、`moves`、`kings_taken_count`、`players`、`turn_index`）。JS 與 Python 各寫一份，各自加回歸測試。
- 網頁版熱座大廳（`src/index.html`，`.ln` 輸入列）每個座位加「玩家／NPC」與難度；NPC 回合延遲 400 至 800 ms，運算不得阻塞介面。單人模式僅限本機，不走線上房間。

### 演算法
評估函數 $h = 10\,(s_{me}-s_{opp}) + 6\,(k_{me}-k_{opp})$，對手取 (分數, 王牌數) 最高者；終局贏 +1000、輸 −1000、和局 0；同分步法以約 0.1 的隨機擾動打破。

雙人難度：
- 簡單：貪婪法，以機率 ε 改走隨機（ε 未測）。
- 普通：貪婪法（一步前瞻，扣除對手下一步最大威脅，即 `sim.py` 的 `move_greedy`）。
- 困難：alpha-beta 深度 3。
- 專家：alpha-beta 深度 4。

三至四人：全部先用貪婪法。

王牌擺位：隨機兩格、隨機兩面。

### 模擬證據（自行模擬，非 `cli.py`／`index.html` 本身；使用 `sim.py` 的 Python 規則實作，設定 `mode=classic, tie=chain_draw, thr=1`，單 CPU 沙箱，局數小、有數個百分點誤差）
- 貪婪對隨機：197 勝 0 負 3 和（200 局）。
- alpha-beta 深度 2 對貪婪：91 勝 66 負 43 和（200 局）。
- 深度 3 對貪婪：85 勝 10 負 5 和（100 局）。
- 深度 3 對深度 2：46 勝 13 負 1 和（60 局）。
- 深度 4 對深度 3：13 勝 0 負 1 和，另 2 局到 120 手上限未結束（16 局）。
- 蒙地卡羅（根節點平坦 UCB，隨機模擬，每步 200 與 800 次）對貪婪：0 勝 10 負、0 勝 20 負；未調校，結論僅為「這版不可用」。
- 耗時（沙箱 Python，8 個隨機中盤局面）：深度 2 平均 1 ms，深度 3 平均 5 ms（最大 13 ms），深度 4 平均 40 ms（最大 162 ms）。手機與 Termux 實際速度、JS 速度均未測。
- 三至四人局（1 個搜尋 NPC 對其餘貪婪，座位輪替）：alpha-beta（paranoid）三人深度 3 為 7/60 勝，深度 4 為 4/30 勝；四人深度 2 為 13/60 勝；max^n 三人深度 2 為 8/30 勝、深度 3 為 0/12 勝。隨機期望三人約 33%、四人 25%。結論：搜尋沒有勝過貪婪。原因未驗證；可能方向（假設）：評估函數納入淘汰風險、或以貪婪法做模擬的蒙地卡羅。
- 王牌擺位（雙人，貪婪對貪婪，各 300 局，9 種擺位）：設置者勝場 112 至 139，落在誤差內，沒有優於隨機的擺位。

### 重現
`npcExp/` 內有 `exp.py`（雙人對戰：`python exp.py <a> <b> <局數> <程序數>`，策略名 `rand greedy ab2 ab3 ab4 ab5 mcts200 mcts800`）、`exp2.py`（`timing`、`multi <人數> <局數> <策略>`、`king <局數>`）、`exp3.py`（`<人數> <深度> <局數>`，max^n）。三者須與專案根目錄的 `sim.py` 放在同一資料夾執行。腳本不在版本庫內。注意單一指令在沙箱有 300 秒上限，深度 4 以上與多人局要縮小局數。

### 驗證前提
- `sim.py` 為規則的 Python 重寫，與 `cli.py`、`index.html` 的一致性未交叉驗證；實作時應以 `test_game.py` 風格的案例對照 NPC 使用的規則函式。
- 同一份 `sim.py` 的 `G.play` 對「棋盤全滿」結算、淘汰與 `nextTurnIndex` 的行為，與 `cli.py` 相符程度未逐項核對。

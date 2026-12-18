# HANDOFF：flipgame（CLI 0.7.1 單人模式 NPC 已實作並通過測試，尚未發布；App 版 NPC 尚未開始）

## 專案
- flipgame：4x4 翻牌桌遊。網頁版與 Tauri 2 App 共用 `src/index.html`（JS 規則），CLI 為 `flipgame/cli.py`（Python 規則），NPC 為 `flipgame/npc.py`，測試為 `test_game.py`（82 項）。JS 與 Python 兩套規則各自實作，沒有共用程式碼。
- 版本：CLI `0.7.1`（`pyproject.toml`，由 0.6.1 升為 x.y+1.z），App `0.3.0`（`package.json` 等，未變動）。
- 使用者路徑 `~/gits/flipgame`，分支 `main`，儲存庫 `HaveLightII/flipgame`，環境 Termux（Android，Python 3.14）。
- 慣例：繁體中文（台灣用語）、禁止表情符號；Git 變更以 `.patch` 交付（`git am`）；函數與變數 camelCase；先 CLI 後 App，各自升一個次版本（x.y.z -> x.y+1.z）。

## 遊戲規則（以程式為準）
- 王牌：由設置者放兩張（位置與黑白面自選）；設置者的下一位先手。
- 落子：選空格與顏色（0 黑、1 白）；四鄰（上下左右）已有的牌翻面。
- 連線：4 列、4 行、2 條對角線；整條同色即消除並得 1 分；連線含王牌則該玩家持有該王牌（`kings_held`）。
- 終局（`check_end_condition`）：兩張王牌皆被取走後，持王牌者為存活者。存活者 ≤ 1 人即結束；恰 2 人且分差 ≥ `DECIDE_DIFF`（= 2）即結束，否則淘汰未持王牌者並繼續。棋盤全滿則結算。
- 勝負排序（`finalize_game`）：(分數, 持王牌數, 最後得分手數) 由大到小，前兩名完全相同則和局。

## 本次完成：CLI 0.7.1 單人模式（兩個 patch，尚未套用到使用者的儲存庫）
- `0007-CLI-0.7.1-NPC-single-player.patch`：`flipgame/npc.py`（新增）、`flipgame/cli.py`、`test_game.py`、`README.md`、`pyproject.toml`（版本 0.7.1）。
- `0008-HANDOFF-CLI-0.7.1-NPC.patch`：本檔。
- 套用：`git am 0007-*.patch 0008-*.patch`。patch 只含上列檔案；沙箱內解開的壓縮檔缺少 `src-tauri/`（`git status` 顯示刪除），patch 不含這些刪除。使用者實際儲存庫是否有該目錄：未確認。

### 介面（`flipgame/npc.py`，純函式，讀取現有狀態 JSON）
- `chooseMove(state, me, level="normal", rng=None)` 回傳 `{"idx": 0-15, "side": 0|1}`；`level` 為 `easy normal hard expert`。狀態非 `playing` 或不是 `me` 的回合會拋出 `ValueError`。
- `chooseKings(state, me, rng=None)` 回傳兩個 `{"idx", "side"}`（隨機兩格、隨機兩面）；狀態非 `setup` 或不是 `me` 的回合會拋出 `ValueError`。
- `Sim`：內部輕量模擬器（`Sim.fromState(state)`），搜尋用；規則與 `GameManager` 一致。座位編號依 `all_players`（若無則 `players`）的順序。
- 三人以上（座位數 > 2）時，`level` 一律被忽略，改用貪婪法。即使淘汰後只剩 2 人也維持貪婪法（遵照原定方案；改用搜尋未測試）。

### 演算法
- 評估 $h = 10\,(s_{me}-s_{opp}) + 6\,(k_{me}-k_{opp})$，對手取 (分數, 王牌數) 最高者；終局贏 +1000、輸 −1000、和局 0（`winner` 為空也算 0）。
- 簡單：`EASY_RANDOM_RATE = 0.35` 機率隨機落子，其餘貪婪。0.35 為自行設定，只量過自我對戰（見下表），未以真人調整；0.2 與 0.5 的量測：簡單對普通各 100 局為 11 勝 77 負 12 和、4 勝 93 負 3 和。
- 普通：貪婪（一步前瞻，扣除對手下一步最大威脅 `opponentThreat`，雜訊 0.5）。
- 困難：alpha-beta 深度 3；專家：深度 4（雜訊 0.1，根節點視窗 0.2）。

### CLI 介面
- 新增 `--solo`（離線，不建資料庫、不檢查 cryptography）；連線版大廳新增選項「3. 單人模式 (對戰 NPC)」。
- 單人模式：輸入暱稱、人數（2 至 4，其餘座位為 NPC，名稱 `NPC` 或 `NPC1`…；與暱稱相同時加 `*`）；2 人時選難度（1 簡單、2 普通、3 困難、4 專家，預設 2），3 至 4 人固定普通。
- 狀態存於記憶體 `MemoryDB`（`GameManager.solo = True`，畫面以「單人模式」取代「密語」）。NPC 每步等待 `random.uniform(0.4, 0.8)` 秒。結束後 `r` 重新開始、`q` 離開；EOF 與 Ctrl+C 皆離開。
- `gameLoop` 的提示文字抽成 `statusHint(state, name)`，連線版與單人模式共用，輸出不變。
- 新增 `readLine`（EOF 轉為 `KeyboardInterrupt`）、`askName`、`askSoloOptions`、`startSolo`、`npcAct`、`soloLoop`、`runSolo`、`SOLO_CHOICE`、`LEVEL_LABELS`。

### 驗證結果（沙箱：Python 3.13.18，單 CPU 份額，非 Termux）
- `python3 -m unittest test_game < /dev/null`：82 項全過（原 56 項 + 新增 26 項），約 12 秒。沙箱前景執行未重新導向 stdin 時會卡住（原 56 項在改動前即如此）；原因未查明。
- `Sim` 與 `GameManager` 差異測試：2、3、4 人各 60 局隨機對局（70% 貪婪、30% 隨機），每步比對盤面、分數、王牌、最後得分、玩家順序、輪次、終局與勝者。涵蓋：棋盤全滿結束 12／14／13 局、和局 3／3／3 局、淘汰發生 0／28／31 局（2 人不會淘汰）。改壞 `DECIDE_DIFF`、`last` 記錄、淘汰後 `players` 更新三種變異，測試皆會失敗。因此先前 HANDOFF 的疑慮「`sim.py` 與 `cli.py` 一致性未交叉驗證」，對 `npc.Sim` 已解決；`sim.py` 本身仍未交叉驗證。
- 實際執行 `python3 -m flipgame --solo`（管線輸入）可進入遊戲、NPC 落子，EOF 乾淨離開。
- `pip wheel . --no-build-isolation` 可建出 `flipgame-0.7.1-py3-none-any.whl`，內含 `npc.py`；wheel 未納入交付。
- 自我對戰（經 `chooseMove` 與 `GameManager`，2 人，座位輪流，隨機王牌，上限 120 手）：

| 對戰 | 局數 | 前者勝 | 後者勝 | 和局 | 未結束 |
| --- | --- | --- | --- | --- | --- |
| 普通 對 隨機 | 100 | 99 | 0 | 1 | 0 |
| 簡單 對 普通 | 100 | 6 | 90 | 4 | 0 |
| 簡單 對 隨機 | 100 | 94 | 4 | 2 | 0 |
| 困難 對 普通 | 200 | 172 | 19 | 6 | 3 |
| 專家 對 普通 | 100 | 79 | 9 | 11 | 1 |
| 專家 對 困難 | 60 | 46 | 5 | 8 | 1 |

- 每步耗時（沙箱）：困難平均 2.4 ms、最大 17.7 ms；專家平均 16 至 18 ms、95 百分位約 75 ms、最大約 200 ms。Termux 實際速度未測。

## 尚未完成
- 發布 CLI 0.7.1：建 wheel（`dist/` 仍為 0.6.1）、標籤 `cli-v0.7.1`、GitHub Release；`README.pdf` 未重新產生。以上皆未做。
- App 版（網頁與 Tauri）NPC：尚未開始，目標 App `0.3.0 -> 0.4.0`。已接受的方案：JS 端寫一份 `chooseMove(state, me, level)` 與 `chooseKings(state, me)`（輸入輸出與 `npc.py` 相同）；網頁版熱座大廳（`src/index.html`，`.ln` 輸入列）每個座位加「玩家／NPC」與難度；NPC 回合延遲 400 至 800 ms，運算不得阻塞介面；單人模式僅限本機，不走線上房間。移植時以 `npc.py` 為參考實作；JS 與 `index.html` 規則的一致性測試方法未決定。`src/index.html` 本次未閱讀。
- 搜尋法在三至四人局沒有勝過貪婪（模擬結果：paranoid alpha-beta 三人深度 3 為 7/60 勝，深度 4 為 4/30；四人深度 2 為 13/60；max^n 三人深度 2 為 8/30、深度 3 為 0/12；隨機期望三人約 33%、四人 25%）。原因未驗證。
- 蒙地卡羅（根節點平坦 UCB，隨機模擬）對貪婪 0 勝 10 負、0 勝 20 負，未調校，結論僅為「這版不可用」。
- 王牌擺位（雙人，貪婪對貪婪，各 300 局，9 種擺位）：設置者勝場 112 至 139，落在誤差內，沒有優於隨機的擺位。

## 其他未確認或待辦（非 NPC）
- 已安裝的 0.6.1 在 Termux 執行 `flipgame` 時，自動預載是否生效：未確認。
- CLI 無 `--version`，是否新增：使用者未決定。
- `notes.md`（Release 說明）未納入版本控制，是否納入未確認。
- `pyproject.toml` 的 `project.license` 為 TOML 表格，2027-02-18 後 setuptools 將不再支援；尚未修改。
- Termux 上直接匯入 cryptography 或 `python -m unittest` 不會自動預載；Termux 測試需手動預載 libpython 才能全過（`SheetDbTest` 12 項依賴 cryptography，NPC 相關測試不依賴）。

## 重現實驗
- `npcExp/exp.py`、`exp2.py`、`exp3.py`（版本庫內）使用專案根目錄的 `sim.py`（Python 規則重寫，非 `cli.py`），須與 `sim.py` 放同一資料夾執行。單一指令在沙箱有 300 秒上限。
- 本次自我對戰量測腳本在沙箱 `/tmp/h/match.py`，不在版本庫內：以 `chooseMove` 與 `GameManager`（`MemoryDB`）對戰，用法 `python3 match.py <策略> <策略> <局數>`，策略為 `rand`、`easy`（或 `easy0.2` 指定隨機率）、`normal`、`hard`、`expert`。

# HANDOFF：flipgame（App 與終端機 TUI 版統一為 0.4.0 並合併發行；標籤 `app-v0.4.0`，今後標籤用 `vX.Y.Z`）

## 專案
- flipgame：4x4 翻牌桌遊。網頁版與 Tauri 2 App 共用 `src/index.html`（JS 規則與 JS NPC），終端機 TUI 版為 `flipgame/cli.py`（Python 規則，含 curses TUI 與文字備援介面），NPC 為 `flipgame/npc.py`。JS 與 Python 兩套規則各自實作，沒有共用程式碼；JS NPC 移植自 `npc.py`。
- 版本：App 與終端機 TUI 版統一為 `0.4.0`。App 版號在 `package.json`、`package-lock.json`、`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml`、`src-tauri/Cargo.lock` 的 `app` 套件；TUI 版版號在 `flipgame/__init__.py` 的 `__version__`，`pyproject.toml` 以 dynamic version 讀取。TUI 版前身為 CLI 0.7.1，版號降至 0.4.0，已安裝舊版者需強制重新安裝（`uv tool install --force`）。
- 測試：Python `test_game.py` 90 項；JS `test_npc.mjs` 14 項（`node --test test_npc.mjs` 或 `npm test`）。
- 使用者路徑 `~/gits/flipgame`（裝置 `havelight-ubuntu-main`），分支 `main`，儲存庫 `HaveLightII/flipgame`；先前亦在 Termux（Android，Python 3.14）作業。
- 慣例：繁體中文（台灣用語）、禁止表情符號；Git 變更以 `.patch` 交付（`git am`），App 0.4.0 建置發布與其後的 TUI 改版依使用者指示直接 commit、push；函數與變數 camelCase；App 與終端機 TUI 版統一版號、合併發行，不再分開發行，今後標籤用 `vX.Y.Z`（0.4.0 標籤為既有的 `app-v0.4.0`）。

## 遊戲規則（以程式為準）
- 王牌：由設置者放兩張（位置與黑白面自選）；設置者的下一位先手。
- 落子：選空格與顏色（0 黑、1 白）；四鄰（上下左右）已有的牌翻面。
- 連線：4 列、4 行、2 條對角線；整條同色即消除並得 1 分；連線含王牌則該玩家持有該王牌（`kings_held`）。
- 終局（JS `checkEnd`／Python `check_end_condition`）：兩張王牌皆被取走後，持王牌者為存活者。存活者 ≤ 1 人即結束；恰 2 人且分差 ≥ `DECIDE`／`DECIDE_DIFF`（= 2）即結束，否則淘汰未持王牌者並繼續。棋盤全滿則結算。
- 勝負排序（JS `finalize`／Python `finalize_game`）：(分數, 持王牌數, 最後得分手數) 由大到小，前兩名完全相同則和局。

## 本次完成：終端機版改為 TUI 並與 App 統一發行（0.4.0）
- `flipgame/cli.py` 新增 curses TUI 互動層（`FlipTui`）：暱稱與房間密語輸入（密語預設遮罩，Tab 顯示／隱藏）、大廳選單、建立／加入房間、單人模式人數與難度選擇、棋盤畫面。落子以方向鍵或 `hjkl` 移動游標，`b`／`w`／空白鍵選顏色，Enter 落子或選定王牌，`q` 返回；等待對手時每 2 秒輪詢刷新，NPC 回合等待 0.4 至 0.8 秒。遊戲邏輯（`GameManager`、NPC、房間加密與資料庫）與房間格式未改。
- 啟動方式：stdin 與 stdout 皆為終端機且有 curses 時自動啟動 TUI；`--text` 強制原文字介面，非終端機環境自動使用文字介面。Windows 需另裝 `windows-curses`。新增 `--version`。
- 發行合併：TUI 版 wheel 與 sdist 加入 0.4.0 Release，與 `.deb`、`.apk` 同一 Release；標籤 `app-v0.4.0` 移至 TUI 改版 commit，Release 標題改為「flipgame 0.4.0」。資產與 SHA-256 見下方「驗證結果」。

## 本次完成：0.7.0 統計、紀錄保存與鍵盤修正（2026-12-21，已發布）
- 敗筆扣分過重：回顧評估終局價值 ±1000，一步嚴重失誤原始損失可達 2000，平均損失與總評被單步淹沒。`evaluateMove`（JS 與 Python `history.py`）單步損失上限改為 20（約兩分或一王加一分），評等門檻（0.5／3／10）不變。
- 對局紀錄持久保存：每局結束（`trackHistory` 偵測 finished 且有 result）自動存入 `localStorage` 的 `flipHistories`（App 為 WebView 私有目錄、網頁為瀏覽器快取），最多最近 50 局，含熱座與連線對局；首頁「對局回顧」面板列出保存紀錄，可開啟回顧或清除全部。紀錄物件格式同匯出 .txt 的內容。
- 熱座重複點擊設定各自獨立：`flipRepeatByPlayer` 依玩家名稱保存確認／取消，未設定者沿用舊全域 `flipRepeatConfirm` 為預設；按鈕標示目前玩家名稱，`cellClick` 以目前回合玩家設定判定。
- 鍵盤預選時機：render 以回合鍵（status、moves、目前玩家、pending）偵測換回合並關閉 `app.kb`，下一回合預選位不自動出現，按方向鍵或空白鍵才顯示；首次按空白鍵只顯示預選、不換面。
- 游標卡住：`moveCursor`（JS 與 TUI `cli.py`）邊界改為循環，可經過已有牌的格子到達所有位置；首次按方向鍵直接朝該方向移動，不再跳到第一空格。
- 版號統一升至 0.7.0（package.json、package-lock.json、tauri.conf.json、Cargo.toml、Cargo.lock、flipgame/__init__.py、metainfo、`HISTORY_VERSION`）；房間格式未變。發布：標籤 `v0.7.0`，GitHub Release https://github.com/HaveLightII/flipgame/releases/tag/v0.7.0 （latest、非 draft、非 prerelease），四個資產 digest 與本機 SHA-256 一致，說明存於 `release/notes-0.7.0.md`，雜湊已追加 `release/SHA256SUMS.txt`；README 下載表更新並重產 `README.pdf`。實機驗證（2026-12-21，SM-A076B Android 17，adb 安裝 0.7.0 APK，安裝時 Play 安全防護詢問選不要傳送）：雙 NPC 自動對局結束後紀錄自動保存，首頁清單顯示該局，開啟回顧評估完成、統計平均損失 3.7 與 1.9；熱座玩家1 設定改取消後玩家2 仍為確認，玩家2 重複點擊確認落子，玩家1 回合設定保留取消且重複點擊取消預選。鍵盤項目未在實機驗證（手機無鍵盤）。

## 本次完成：0.7.1 App 圖示 18% 圓角（2026-12-21，未發布）
- `app-icon.svg` 背景矩形加 `rx="184.32"`（1024 的 18%），四角透明；以 `tauri icon app-icon.svg --ios-color "#16363d"` 重新產生桌面 PNG／ICO／ICNS、Windows Square 系列、iOS 與 Android mipmap，`src-tauri/icons/android/` 與 `src-tauri/gen/android/app/src/main/res/` 同步一致。
- iOS 圖示底色與 Android 自適應圖示背景色（`ic_launcher_background`）改為圖示底色 `#16363D`，系統遮罩裁切後不露白角；桌面與 Windows 直接顯示 18% 圓角。Android 與 iOS 啟動器實際顯示未實機驗證。
- 版號統一升至 0.7.1（package.json、package-lock.json、tauri.conf.json、Cargo.toml、Cargo.lock、flipgame/__init__.py、metainfo、`HISTORY_VERSION`，含兩邊測試版號字串）；房間格式未變，可與 0.6.0 至 0.7.0 連線對戰。README 下載表更新並重產 `README.pdf`，metainfo 新增 0.7.1 release 條目。尚未建置發布資產。
- 驗證：JS 測試 20 項、Python 測試 94 項全過；512px 圖示四角 alpha 為 0、邊緣中點與中心不透明，iOS 1024px 圖示四角為底色不透明，Android 前景圖示四角透明且背景色為 `#16363D`。

## 先前完成：App 0.4.0 單機模式 NPC（已套用、建置並發布）
- 實作 commit：`bc0b9cd`（App 0.4.0：單機模式 NPC（每座位玩家／NPC），四種難度）；文件 commit：`f168f59`（文件：HANDOFF 記錄 App 0.4.0 單機模式 NPC 的實作、驗證與待辦）。`src-tauri/` 在使用者儲存庫中存在且完整。
- 2026-12-18 在 `havelight-ubuntu-main` 建置並發布 GitHub Release「App 0.4.0」，標籤 `app-v0.4.0`，網址 https://github.com/HaveLightII/flipgame/releases/tag/app-v0.4.0 。建置與發布細節見下方「驗證結果」。
- Release 說明存於 `release/notes-app.md`；`release/` 由 `.gitignore` 忽略，未納入版本控制。
- 連線房間格式未改：NPC 設定只存在本機 `app.npcs`（`Map`，名稱 -> 難度），不寫入遊戲狀態、不連網、不寫檔；進入連線模式時清空。README 已註明 App 0.4.0 可與 App 0.3.0 連線對戰；實際跨版本連線未實測。

### JS NPC 介面（`src/index.html`，純函式，讀取現有狀態物件）
- `chooseMove(state, me, level = "normal", rng = Math.random)` 回傳 `{idx: 0-15, side: 0|1}`；`level` 為 `easy normal hard expert`。狀態非 `playing`、不是 `me` 的回合、難度未知或無空格時拋出 `Error`。不改動傳入的 `state`。
- `chooseMoveAsync(state, me, level = "normal", rng = Math.random)` 回傳值與 `chooseMove` 相同，但搜尋分段讓出事件迴圈；介面流程使用此版。
- `chooseKings(state, me, rng = Math.random)` 回傳兩個 `{idx, side}`（隨機兩格、隨機兩面）；狀態非 `setup` 或不是 `me` 的回合時拋出 `Error`。
- `rng` 為回傳 [0, 1) 的函數，預設 `Math.random`，與 Python 版 `rng` 物件介面不同；測試以固定種子函數注入。
- `Sim`：內部輕量模擬器（`Sim.fromState(state)`），搜尋用；規則與 `src/index.html` 的 `playTurn`／`placeKings` 一致。座位編號依 `all_players`（若無或為空陣列則 `players`）的順序。
- 三人以上（座位數 > 2）時，`level` 一律被忽略，改用貪婪法。即使淘汰後只剩 2 人也維持貪婪法，與終端機版相同。

### 演算法（與 `flipgame/npc.py` 相同常數）
- 評估 $h = 10\,(s_{me}-s_{opp}) + 6\,(k_{me}-k_{opp})$，對手取 (分數, 王牌數) 最高者；終局贏 +1000、輸 −1000、和局 0（`winner` 為空也算 0）。
- 簡單：`EASY_RANDOM_RATE = 0.35` 機率隨機落子，其餘貪婪。0.35 為自行設定，未以真人調整。
- 普通：貪婪（一步前瞻，扣除對手下一步最大威脅 `opponentThreat`，雜訊 0.5）。
- 困難：alpha-beta 深度 3；專家：深度 4（雜訊 0.1，根節點視窗 0.2）。
- 非阻塞實作：`greedyMove`／`alphaBeta`／`searchMove`／`chooseMoveGen` 為 generator，運算累計約 6 ms 後 `yield`；`chooseMove` 同步驅動 generator，`chooseMoveAsync` 以 `setTimeout(..., 0)` 逐段驅動。未使用 Web Worker，未修改 Tauri CSP。

### App／網頁介面
- 本機大廳改名「單機模式」：每個座位一列，含名稱輸入（`.ln`）、類型選擇（`.lt`：玩家／NPC）、難度選擇（`.ll`：簡單／普通／困難／專家）。預設座位 1 為玩家，座位 2 至 4 為普通 NPC；預設 2 人即玩家對普通 NPC。
- 全部座位設為玩家即原熱座模式；全部設為 NPC 可觀戰，結束後仍需手動按「再來一局」。名稱可自訂；NPC 未填名稱時依序自動命名 `NPC`、`NPC1`、`NPC2`，並避開已用名稱；重複名稱仍顯示「玩家名稱不可重複」。
- 2 人時 NPC 難度可選；3 至 4 人時難度選擇停用，實際一律普通，大廳顯示說明文字。切回 2 人時保留先前選的難度。
- NPC 回合：棋盤與控制區停用，橫幅顯示「（NPC）思考中...」或「（NPC）設置王牌中...」，玩家列表標示 `(NPC・難度)`。等待 `400 + Math.random() * 400` ms 後運算，選定後以 ghost 預覽 320 ms 再確認；王牌設置同樣預覽兩格。鍵盤 Enter／Escape 在 NPC 回合不作用。
- 取消機制：`app.npcToken` 與狀態物件身分檢查；回首頁（`leave`）或進入新局（`enter`）會清除計時器並使進行中的 NPC 運算失效。結束後「再來一局」保留各座位玩家／NPC 與難度（`resetState` 只重置狀態，`app.npcs` 不變）。
- `package.json` 新增 `"test": "node --test test_npc.mjs"`。

### 驗證結果（沙箱：Node.js v24.22.1、Python 3.12.3，1.5 CPU 份額，非 Termux、非真機）
- `node --test test_npc.mjs`：14 項全過。涵蓋 `chooseKings` 合法性與回合檢查、四種難度合法落子且不改狀態、簡單隨機率命中、三至四人難度視為普通、`chooseMoveAsync` 與同步版同種子同結果且運算中 timer 能觸發、大廳座位控制項與預設值、App 版號五處一致、`prevCacheUpdate` 本地快取轉換、查看上一步按鈕存在且無 `prev_board` 房間狀態欄位、`moveCursor` 邊界與鍵盤操作處理。
- `Sim` 與 `index.html` 規則差異測試（在 `test_npc.mjs` 內）：以 `vm` 擷取 `src/index.html` 中 `const LINES=` 至 `const utf8=` 的區段執行；2、3、4 人各 40 局隨機對局（70% 普通 NPC、30% 隨機），每步比對盤面、王牌、分數、持有王牌、最後得分、玩家順序、輪次、終局與勝者。結果：120 局全結束、和局 2 局、淘汰發生 35 局、棋盤全滿結束 19 局、未結束 0 局。把 `Sim.checkEnd` 的 `>= DECIDE` 改壞為 `> DECIDE` 後，該測試會失敗（變異檢查通過，改壞處已還原）。
- 強度測試（在 `test_npc.mjs` 內，2 人、座位輪流、隨機王牌、上限 200 手）：普通對隨機 30 局為 30 勝 0 負 0 和；困難對普通 20 局為 18 勝 1 負 1 和；專家對普通 10 局為 9 勝 0 負 1 和。
- 額外自我對戰（沙箱腳本 `/tmp/probe.mjs`，不在版本庫內；2 人、座位輪流、隨機王牌、上限 200 手）：

| 對戰 | 局數 | 前者勝 | 後者勝 | 和局 | 未結束 |
| --- | --- | --- | --- | --- | --- |
| 普通 對 隨機 | 50 | 50 | 0 | 0 | 0 |
| 簡單 對 普通 | 50 | 3 | 46 | 1 | 0 |
| 困難 對 普通 | 50 | 46 | 2 | 2 | 0 |
| 專家 對 普通 | 30 | 25 | 1 | 4 | 0 |
| 專家 對 困難 | 30 | 24 | 3 | 2 | 1 |

- 每步耗時（沙箱同步 `chooseMove`，隨機王牌後再隨機走 8 手的局面各 30 個）：簡單平均 0.66 ms、最大 5.2 ms；普通平均 0.32 ms、最大 1.1 ms；困難平均 2.4 ms、最大 6.4 ms；專家平均 15.8 ms、最大 78.3 ms。專家在王牌剛設置、棋盤近空時較慢：10 個種子的第一手同步耗時約 54 至 143 ms；介面使用 `chooseMoveAsync` 分段執行，測試確認運算中事件迴圈可處理 timer。手機與 Tauri WebView 實際速度未測。
- 介面流程以 DOM stub 腳本驗證（沙箱 `/tmp/ui_harness.mjs`，不在版本庫內）：預設 2 人開始、NPC 設置王牌、玩家落子後 NPC 回應、4 人時難度停用且自動命名 `NPC`／`NPC1`／`NPC2`、全 NPC 觀戰可推進、回首頁取消。未以真實瀏覽器驗證版面與觸控。
- Python 測試：`python3 -m unittest test_game < /dev/null` 共 82 項，70 項通過、12 項 `SheetDbTest` 因沙箱未安裝 `cryptography` 而錯誤（與本次改動無關，Python 程式未修改）；`LogicTest`、`NpcRulesTest`、`NpcChoiceTest`、`SoloModeTest` 合計 32 項全過。
- 其他檢查：擷取 `src/index.html` 的 `<script>` 以 `node --check` 通過；`package.json`、`package-lock.json`、`src-tauri/tauri.conf.json` 以 `python3 -m json.tool` 解析通過；`git diff --check` 通過。
- 建置與發布驗證（2026-12-18，`havelight-ubuntu-main`）：`npm test` 9 項全過；`npm run tauri build -- --bundles deb --ci` 產出 `flipgame_0.4.0_amd64.deb`（3,057,620 bytes，SHA-256 `39d29d14dbfb88a0dc450bae901d30a6fc0c677b18a034a6b838537028be0b1f`，`dpkg-deb` 確認 Package `flipgame`、Version `0.4.0`、Architecture `amd64`）；`npm run tauri -- android build --apk --split-per-abi --target aarch64 --ci`（`ANDROID_HOME=~/Android/Sdk`、NDK `27.2.12479018`）產出未簽章 APK，以 `~/bin/uber-apk-signer-1.3.0.jar` 以公用除錯金鑰簽章為 `flipgame-0.4.0-arm64-v8a-debugSigned.apk`（11,270,734 bytes，SHA-256 `bbab59b3f85de8ed4a53ad0e6f0edeafea126ae3533ff2ae22ab758ff83e1613`，zipalign 與 v2、v3 簽章驗證通過，`aapt` 確認 `versionName` 為 `0.4.0`）。兩檔已上傳至 `app-v0.4.0` Release，GitHub 資產 digest 與本機 SHA-256 一致。未簽章 APK 另存於 `release/flipgame-0.4.0-arm64-v8a.apk`，`.idsig` 於 `release/signed/`。
- TUI 改版驗證（2026-12-18）：`havelight-ubuntu-main` 上 Python 3.14.4 執行 `python3 -m unittest test_game`，87 項全過；`npm test` 9 項全過。虛擬終端機（80x24，`TERM=xterm-256color`）實測 `--solo` TUI：暱稱輸入、人數與難度選單、王牌設置、落子、`q` 離開，exit 0；`--local` TUI 實測建立房間（密語遮罩輸入）與等待畫面，`q` 返回大廳再離開，exit 0。`python3 -m build --wheel --sdist --outdir release .` 產出 `flipgame-0.4.0-py3-none-any.whl`（39,628 bytes，SHA-256 `e3b3c7f5b418e7143146d4da59ce896c52725649346ec66d8f8fd2761fc53275`）與 `flipgame-0.4.0.tar.gz`（54,071 bytes，SHA-256 `2579603053618bceb68227f3c9726b1e72c3f34562ff3b555903ded24ff764d1`）；wheel 以 venv `--no-deps` 安裝後 `flipgame --version` 輸出 `flipgame 0.4.0`。
- 文件同步（2026-12-18）：`README.md` 的 Termux 測試總數修正為 87 項（`SheetDbTest` 錯誤仍為 12 項）；`README.pdf` 以 `mdtopdf README.md`（pandoc 加 xelatex）依目前 `README.md` 重新產生；GitHub 儲存庫簡介改為「Python 終端機 TUI」，topics 以 `tui` 取代 `cli`。本次僅修正文件與儲存庫中繼資料，未重建 0.4.0 資產、未移動 `app-v0.4.0` 標籤、未修改 Release。
- 查看上一步版面（2026-12-18）：App 與終端機版新增唯讀查看上一步行動前棋盤，依 Huang 指示不新增房間狀態，改以本地快取保存。App 為「查看上一步版面／返回目前版面」按鈕（或 `p` 鍵，Esc 返回），連線模式快取存於 `localStorage` 的 `flipPrevCache`（以房間 key 索引，最多 20 間），單機模式僅記憶體；TUI 按 `p` 切換（Esc／`q` 返回），文字介面輸入 `p`，連線模式快取存於 `~/.cache/flipgame/prev-board.json`（或 `$XDG_CACHE_HOME` 下，以密語 SHA-256 雜湊索引，不存密語明文，最多 20 間），單人模式僅記憶體。兩邊共用同一轉換邏輯（JS `prevCacheUpdate`／Python `prevCacheUpdate`）：觀察到棋盤變化時上一步為變化前棋盤，王牌設置前為空盤；錯過兩步以上（`moves` 差大於 1）時上一步設為無；新局（`finished` 後 `setup` 且 `moves` 為 0）清空。查看期間停用落子，畫面凍結在按下當下的快照，對手／NPC 行動不影響查看畫面。隨 0.4.1 發布。
- App 鍵盤操作（2026-12-18）：方向鍵移動游標（`moveCursor`，停在邊界）、空白鍵切換黑／白面（游標在已選王牌上時改該張面）、Enter 放置（設置階段 Enter 選定王牌，選滿兩張後再按 Enter 確認設置；出牌階段 Enter 直接放置游標格）。游標預覽（`app.kb`）只在按過方向鍵或空白鍵後顯示，點按棋盤後隱藏；游標格被佔據時自動移到第一個空格。查看上一步、NPC 回合、對話框開啟或焦點在輸入欄位時不處理落子鍵；焦點在非棋盤按鈕時空白鍵與 Enter 維持按鈕原生行為。裝置上以 headless Chrome 實測鍵盤設置王牌與落子成功。隨 0.4.1 發布。
- 重複點擊預放牌切換（2026-12-18）：App 控制區新增「重複點擊預放牌：確認／取消」切換按鈕（`app.repeatConfirm`，預設確認，偏好存 `localStorage` 的 `flipRepeatConfirm`）。出牌階段滑鼠／觸控重複點擊預選格時，確認模式直接放置，取消模式清除預選（確認需按放置按鈕或 Enter）；設置王牌階段重複點擊已選格維持取消選取，不受此設定影響。裝置上以 headless Chrome 實測兩種模式與偏好保存。隨 0.4.1 發布。
- 0.4.1 發布（2026-12-18）：App 與終端機版版號統一升至 0.4.1（`package.json`、`package-lock.json`、`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml`、`src-tauri/Cargo.lock`、`flipgame/__init__.py` 與兩邊測試版號字串），標籤 `v0.4.1`，GitHub Release「flipgame 0.4.1」。內容為查看上一步版面（本地快取）、App 鍵盤操作、重複點擊預放牌確認／取消切換；房間格式未變，可與 0.4.0 連線對戰。驗證：Python 測試 90 項、JS 測試 14 項全過。`npm run tauri build -- --bundles deb --ci` 產出 `flipgame_0.4.1_amd64.deb`（3,060,314 bytes，SHA-256 `7b3d3c380bfd83e494cdd67545c2027601dad9a30fa3a992df8c9adbf9cecbe9`，`dpkg-deb` 確認 Version `0.4.1`、Architecture `amd64`）；`npm run tauri -- android build --apk --split-per-abi --target aarch64 --ci`（`JAVA_HOME` 為 Java 17、NDK `27.2.12479018`）產出未簽章 APK，以 `~/bin/uber-apk-signer-1.3.0.jar` 以公用除錯金鑰簽章為 `flipgame-0.4.1-arm64-v8a-debugSigned.apk`（11,270,734 bytes，SHA-256 `0c1fccbc022705d88623c321c7b1507025d31b18dd0cc487a9fc90ae3170724c`，zipalign 與 v2、v3 簽章驗證通過，`aapt` 確認 `versionName` 為 `0.4.1`、套件名 `com.havelight.flipgame`）；`python3 -m build --wheel --sdist --outdir release .` 產出 `flipgame-0.4.1-py3-none-any.whl`（41,788 bytes，SHA-256 `66704bf1eb9864aeee5b30cd2357505f27b8e6dc35cadb0ca4f58974105cf3a1`）與 `flipgame-0.4.1.tar.gz`（57,452 bytes，SHA-256 `478538eafcecd9bebc6e0f5e9cfd23425407fb89e07df8b51611c2be13f538a5`），wheel 以 venv `--no-deps` 安裝後 `flipgame --version` 輸出 `flipgame 0.4.1`。四個資產上傳至 `v0.4.1` Release，說明存於 `release/notes-0.4.1.md`（`release/` 被忽略，未納入版本控制）。
- NPC 強化（2026-12-18，隨 0.4.2 發布）：實測發現王牌同線同面擺法（如 A3、C3 皆白）可被一線奪雙王輕易勝過專家 NPC。App（`src/index.html`）與終端機版（`flipgame/npc.py`）同步修改：困難深度 3 改 4、專家深度 4 改 5（空格超過 10 格時深度減 1）；alpha-beta 以王牌翻面與相鄰佔據排序落子；評估函數新增王牌所在線連線潛勢（同線 3 同面 1 異面為 `6+4*kings`、3 同面 1 空為 `4+3*kings`、2 同面 1 異面 1 空為 `2+2*kings`、2 同面 2 空為 `1+kings`，依輪到的一方加減）；`chooseKings` 改啟發式評分（同線同面扣 36、同線異面扣 12、王牌所在線數與距離計分）加隨機噪聲 16，不再隨機擺位，測試斷言 100 個種子皆不同線同面。模擬驗證（JS，A3/C3 皆白、設置者先手對手）：舊專家玩家對新專家 NPC 20 局為玩家 5 勝、NPC 11 勝、4 和；舊對舊同種子為玩家 3 勝、NPC 9 勝、8 和。README 強度表為強化前量測，已註明尚未重測。
- 鍵盤預選修正（2026-12-18，隨 0.4.2 發布）：出牌階段先以滑鼠預選空格、再按方向鍵移動時，清除滑鼠預選（`app.sel`），只保留鍵盤游標預覽，避免原點擊位置圖示殘留；設置王牌階段已選王牌不受影響。裝置上以 headless Chrome 實測：預選 B1 後按右方向鍵，ghost 只剩游標格 C1。
- 0.4.2 發布（2026-12-18）：App 與終端機版版號統一升至 0.4.2，標籤 `v0.4.2`，GitHub Release「flipgame 0.4.2」。內容為 NPC 強化與鍵盤預選殘留修正；房間格式未變，可與 0.4.0、0.4.1 連線對戰。驗證：Python 測試 91 項、JS 測試 15 項全過，headless Chrome 實測預選修正。`flipgame_0.4.2_amd64.deb`（3,059,378 bytes，SHA-256 `4d59ab55b5d8353afe682913bdd8eb9a8d0b0a4f1e1dca708fc8da8c9f8aa6fa`）；`flipgame-0.4.2-arm64-v8a-debugSigned.apk`（11,266,638 bytes，SHA-256 `74efd5603b2b7a0f3ebc45056abc4c229a4274dfdf6713e79401ee6f11751cdb`，`uber-apk-signer-1.3.0.jar` 公用除錯金鑰簽章，zipalign 與 v2、v3 簽章驗證通過，`aapt` 確認 `versionName` 為 `0.4.2`）；`flipgame-0.4.2-py3-none-any.whl`（42,690 bytes，SHA-256 `080bbc8b4326ef013cdf22e29f1ad507f351aeb8a8e115e1c5066f9af8e1a7bf`，venv 安裝後 `flipgame --version` 輸出 `flipgame 0.4.2`）與 `flipgame-0.4.2.tar.gz`（58,825 bytes，SHA-256 `ef87aeb3dd677e2c31d90c7e23d791a29e31cabad933d2724c7321c1dfd4c404`）。四個資產上傳至 `v0.4.2` Release，說明存於 `release/notes-0.4.2.md`。
- 對局歷史與回顧（2026-12-18，隨 0.5.0 發布）：App 與終端機版共用 .txt 紀錄格式（`flipgame 對局紀錄 v1`，玩家名以 JSON 引號包覆，王牌設置與著法逐行記錄）。紀錄在本機觀察狀態變化推得（`historyObserve`／`inferMove` 以模擬比對推得著法），不寫入房間狀態；中途加入或錯過兩步以上標示不完整。App 結束畫面提供「匯出對局紀錄」（Blob 下載 .txt）與「對局回顧」（逐步棋盤、每步價值／評級／專家建議，評估深度 2 人空格逾 10 格為 3、否則 4，3 至 4 人為 2），主畫面可匯入 .txt 回顧。終端機版新增 `flipgame/history.py`，文字介面結束時 `e` 匯出、`v` 回顧，大廳可匯入回顧；TUI 結束時 `e`／`v`，主選單可匯入回顧並以左右鍵逐步檢視。驗證：Python 測試 92 項、JS 測試 16 項全過；headless Chrome 實測匯入紀錄回顧逐步顯示評估。
- 同線王牌評估（2026-12-18）：人類設置王牌同線同面、雙方皆以專家策略代理、專家 NPC 先手，每種擺法 12 局：A3/C3 白人類 3 勝、NPC 6 勝、3 和；A1/A3 白人類 6 勝、NPC 4 勝、2 和；A2/A4 白 5 勝、5 勝、2 和；B1/B3 白 5 勝、6 勝、1 和；B2/B4 黑 4 勝、6 勝、2 和；C1/C3 白 4 勝、7 勝、1 和。同列（橫列）擺法專家明顯占優，同行（直行）邊列擺法接近五五波，A1/A3 人類代理略占優；樣本小，未做顯著性檢定。
- 0.5.0 發布（2026-12-18）：App 與終端機版版號統一升至 0.5.0，標籤 `v0.5.0`，GitHub Release「flipgame 0.5.0」。內容為對局歷史匯出與對局回顧；房間格式未變，可與 0.4.0 至 0.4.2 連線對戰。驗證：Python 測試 92 項、JS 測試 16 項全過，headless Chrome 實測匯入回顧。`flipgame_0.5.0_amd64.deb`（3,062,774 bytes，SHA-256 `4817a9940da35ea0576e3a1d99c73adac0d50d94be794e8f1bdfefe01a57f357`）；`flipgame-0.5.0-arm64-v8a-debugSigned.apk`（11,274,830 bytes，SHA-256 `7b7daec9bbb06c98ba343eb8af3df25b2d95ceed429de671401481e32c27c1e7`，`uber-apk-signer-1.3.0.jar` 公用除錯金鑰簽章，zipalign 與 v2、v3 簽章驗證通過，`aapt` 確認 `versionName` 為 `0.5.0`）；`flipgame-0.5.0-py3-none-any.whl`（47,679 bytes，SHA-256 `4e254abb1d1bd36850ab11dfd93bb1c0073b3a55b8c89cff78afadf64e52c9e4`，venv 安裝後 `flipgame --version` 輸出 `flipgame 0.5.0`）與 `flipgame-0.5.0.tar.gz`（63,813 bytes，SHA-256 `595e9bb345ce617d8c53215e7de0f6868a4d9ae574089aef274f4cff37366beb`）。四個資產上傳至 `v0.5.0` Release，說明存於 `release/notes-0.5.0.md`。
- NPC 強度重測（2026-12-19，未發布）：以 0.5.0 NPC（困難深度 4、專家深度 5、王牌啟發式擺位）自我對戰重測，README 強度表已更新。專家對普通 100 局 94 勝／4 負／2 和（舊表 79／9／11）；困難對普通 200 局 145／21／32、未結束 2（舊表 172／19／6、未結束 3），勝場減少主要轉為和局，推測與啟發式擺位讓普通一方較少被一線奪王有關，未做消融確認；專家對困難 60 局 42／7／9、未結束 2。沙箱單程序每步耗時困難平均約 13 ms（最大約 57 ms）、專家平均約 64 ms（最大約 325 ms）；Termux 與手機實際速度仍未量測。
- App 匯出修正（2026-12-19，隨 0.5.1 發布）：0.5.0 App 版以 Blob 下載匯出對局紀錄，在 Tauri WebView（Android 與 Ubuntu）按下後顯示已匯出卻沒有產生檔案。改用 `tauri-plugin-dialog` 存檔對話框加 `tauri-plugin-fs` 寫入（`src-tauri/src/lib.rs` 註冊兩外掛，`tauri.conf.json` 啟用 `withGlobalTauri`，capabilities 新增 `dialog:allow-save`、`fs:allow-write-text-file`；存檔對話框選定的路徑由 dialog 外掛授予 fs scope）。前端 `exportHistory` 偵測 `window.__TAURI__.dialog.save` 與 `fs.writeTextFile` 時走系統存檔，取消時提示已取消，失敗時顯示錯誤，不再誤報已匯出；網頁版維持 Blob 下載。
- 回顧統計（2026-12-19，隨 0.5.1 發布）：對局回顧新增雙方各評等（最佳／良好／失誤／嚴重失誤）步數統計、勝率變動圖與總評。勝率以第一位玩家視角的評估價值經 sigmoid（除數 6，終局 ±1000 對應 100%／0%）換算，逐手繪製；App 為 SVG 折線圖，終端機版為文字圖。總評包含結果、雙方評等統計與平均價值損失、價值損失最大且大於 3 的轉捩點，以及依平均價值損失分級的結語。純函數 `reviewSummary`／`winrateFromValue` 兩邊共用同一邏輯。
- 0.5.1 發布（2026-12-19）：App 與終端機版版號統一升至 0.5.1，標籤 `v0.5.1`，GitHub Release「flipgame 0.5.1」。內容為 App 匯出對局紀錄修正與回顧統計／勝率圖／總評；房間格式未變。驗證：Python 測試 92 項、JS 測試 16 項全過，`cargo check` 通過。`flipgame_0.5.1_amd64.deb`（3,495,390 bytes，SHA-256 `e824aba588684e2e3d8ba00c54a9ee87ab14fa76bb97d75dabd1cb898760e7af`）；`flipgame-0.5.1-arm64-v8a-debugSigned.apk`（13,049,397 bytes，SHA-256 `e56714020f768ea0a46ad34030b4d8b072ae3d86550b9508ff025c4b1fdea648`，`uber-apk-signer-1.3.0.jar` 公用除錯金鑰簽章，zipalign 與 v2、v3 簽章驗證通過，`aapt` 確認 `versionName` 為 `0.5.1`）；`flipgame-0.5.1-py3-none-any.whl`（48,785 bytes，SHA-256 `2087b16d158f5625d51d2556d8273571f2a86f1099ba515d473b0c9bc42e4a08`，venv 安裝後 `flipgame --version` 輸出 `flipgame 0.5.1`）與 `flipgame-0.5.1.tar.gz`（65,059 bytes，SHA-256 `2773e97e056e42f49f479e74726f7dc63a168a93140ee541e3bd084fa41e87b0`）。四個資產上傳至 `v0.5.1` Release，說明存於 `release/notes-0.5.1.md`。App 匯出存檔對話框於 Android／Ubuntu 真機尚未實測。
- 專家不穩定修正（2026-12-19，目標 0.5.2）：`expertFailure/` 截圖為同一局 21 手回顧，專家第 6 手 D4黑被評嚴重失誤（價值損失 20，專家建議 B1黑），第 7 手人類 D3白一線奪王，最終專家 1 分負人類 2 分。重現確認：該局面（C1白、D1白、C2白、D2黑王、B3白、C3白、A4黑王，輪到專家）舊專家深度 5 在 100 次中全選 D3黑／D4黑。根因是評估函數王牌連線潛勢依輪到的一方加減，奇數深度葉節點輪到對手，潛勢符號翻轉且量級大於奪王價值，造成深度奇偶震盪：同局面深度 4／6 最佳為 B1（價值 14／8），深度 3／5 最佳卻為 D3／D4（價值 -6）。修正：專家改偶數深度（空格 9 格以內深度 6，否則深度 4），困難維持深度 4（空格超過 10 格深度 3），alpha-beta 加入 transposition table（exact／lower／upper bound）加速；App 與終端機版同步。修正後該局面專家選 B1黑，新增回歸測試。試過的替代方案：潛勢減半、每線只計最大、總量上限 8 仍會選 D3／D4；移除潛勢則多著同分隨機；潛勢不依輪次（固定正號）專家對舊專家 30 局僅 6 勝，皆未採用。
- 主題與回顧表格（2026-12-19，目標 0.5.2）：五個主題（經典墨綠、深色模式、圍棋木盤、夜光霓虹、紙雪淺色）提升對比度（次要文字、強調色、錯誤色、邊框與棋子邊緣，圍棋木盤背景加深）與美觀度（面板與棋盤陰影、焦點外框加粗）。對局回顧雙方評等統計改以表格呈現（玩家、最佳、良好、失誤、嚴重失誤、平均損失），總評不再重複逐方統計；終端機版以文字表格呈現。`expertFailure/` 已加入 `.gitignore`。
- 0.5.2 發布（2026-12-19）：標籤 `v0.5.2`，GitHub Release「flipgame 0.5.2」。內容為專家偶數深度修正、主題對比與美觀、回顧統計表格；房間格式未變。驗證：Python 測試 93 項、JS 測試 17 項全過。`flipgame_0.5.2_amd64.deb`（3,495,688 bytes，SHA-256 `bd78a8e3b7ba74570d6ef9651c750d5491f0320794b97566ce4902704c05c247`）；`flipgame-0.5.2-arm64-v8a-debugSigned.apk`（13,053,493 bytes，SHA-256 `9ece68364a53b5fd7be2dba9394af2450f7cfff87621563c5ddbab2fa0b3dd20`，zipalign 與 v2、v3 簽章驗證通過，`versionName` 為 `0.5.2`）；`flipgame-0.5.2-py3-none-any.whl`（49,092 bytes，SHA-256 `c5a87c243434c9db18de613c739cef7f512fa096fcb45ca6827ce907d5dcc8f3`，venv 安裝後 `flipgame --version` 輸出 `flipgame 0.5.2`）與 `flipgame-0.5.2.tar.gz`（65,794 bytes，SHA-256 `06aa4f8c47d7808230458849e3dfe57710ac629bd07bc75a52eeffd164d89f69`）。四個資產上傳至 `v0.5.2` Release，說明存於 `release/notes-0.5.2.md`。
- 網頁版同步部署（2026-12-19）：https://flipgame.shareuser-se7510.workers.dev/ 原為單檔上傳 `src/index.html`，內容落後（仍為 0.5.0 前版本）。改為 GitHub 同步：repo 新增 `wrangler.jsonc`（Worker 名稱 `flipgame`，靜態資產目錄 `./src`）與 `.github/workflows/deploy-worker.yml`（push 至 `main` 且 `src/index.html` 等路徑變更時，以 `cloudflare/wrangler-action@v3` 加 `wranglerVersion: "4"` 部署；也可手動觸發）。權杖存於裝置 `~/.config/cloudflare/api-token`（權限 600），已設入 flipgame 儲存庫 secret `CLOUDFLARE_API_TOKEN`；accountId 為 `77d508fabb688a7d8bfe139dc4b768af`（linuxpdf workflow 中的 `b8079ffa92c97010f2a8d759e24cc782` 不是此帳戶）。2026-12-19 首次部署成功，網站內容 SHA-256 與 repo `src/index.html` 一致，之後 push 自動同步。
- 0.6.0 規則與 NPC（2026-12-19）：一步同時完成兩條以上連線時不再全拿，改由出牌者選擇一條拿走並得分，其餘留在棋盤上。房間狀態新增 `pending: {player, lines}`，舊版無法處理待選擇狀態，連線對戰需雙方 0.6.0。App 以按鈕或點選連線格選擇，終端機文字版輸入編號，TUI 按數字鍵，NPC 以評估加王牌數選線；搜尋（alpha-beta）將選線視為同一玩家的選擇節點。對局紀錄著法行新增 `選線<線名>`（如 `選線A 欄`），匯入回顧依紀錄選線重播，舊紀錄無選線時預設第一條。3 至 4 人 NPC 亦可調策略：App 每座位可選難度，終端機版單人模式人數不限皆可選難度；困難搜尋深度 3、專家深度 4（空格超過 10 格深度 3），paranoid alpha-beta。App 新增音效：WebAudio 即時合成原創音色（落子、得分、奪王、待選擇、勝利、點擊），無外部音檔、無版權限制、可免費商用，右上角開關，偏好存 `localStorage` 的 `flipSound`。驗證：Python 測試 94 項、JS 測試 18 項全過，含雙線選一與多人難度測試。
- 多人搜尋修正（2026-12-19，0.6.0 發布前）：paranoid alpha-beta 多人實測明顯弱於普通（3 人專家 60 局勝 9、下一位普通勝 41；4 人專家 40 局勝 2、下一位勝 31）。改為 `greedyReplyMove`：模擬後續玩家以貪婪法回應，困難 2 手、專家 3 手，再以自己與最強對手的分數、王牌差評估；App 與終端機版同步。重測（同種子）：3 人專家勝 28（下一位 20）、困難勝 25；4 人專家勝 16（下一位 13）、困難勝 12。README 強度表更新至 0.6.0，Termux 測試總數修正為 94 項。
- 0.6.0 發布（2026-12-19）：標籤 `v0.6.0`，GitHub Release https://github.com/HaveLightII/flipgame/releases/tag/v0.6.0 ，四個資產。`flipgame_0.6.0_amd64.deb` 3,499,576 bytes，SHA-256 `95f33e43209dde49cbbf1239fe075c0585663352c2b920262068d951fa2ae270`（含 publisher、license、說明與 AppStream metainfo）；`flipgame-0.6.0-arm64-v8a-debugSigned.apk` 13,057,589 bytes，SHA-256 `5ec68f43f41627a89a15234954671250ec8bcd073b09c17856f2952777ecb6cb`（zipalign 與 v2、v3 簽章驗證通過，`versionName` 0.6.0）；`flipgame-0.6.0-py3-none-any.whl` 51,714 bytes，SHA-256 `db018c02cfb5826e1956fe8ec30e69cf435799ae04ddf7ff6804b47e4a255e9d`（venv 安裝後 `flipgame --version` 輸出 `flipgame 0.6.0`）；`flipgame-0.6.0.tar.gz` 69,443 bytes，SHA-256 `881bae580151008e70eb3b3049695bfc3f4102a9df445df69460dfc59af8141d`。Python 測試 94 項、JS 測試 18 項全過。
- 0.6.1 鍵盤修正（2026-12-19）：App 落子或外部狀態更新後 `app.kb=false`，下一步預選位不立即出現，首次按方向鍵只啟用預覽（游標在已佔格時移到第一空格），之後才移動。移除 render 時游標被佔據自動跳至第一空格的邏輯，游標可經過已有牌的格子到達所有合法空格；游標在已佔格時標題提示繼續移動，Enter 不落子。
- 0.6.1 發布（2026-12-19）：標籤 `v0.6.1`，GitHub Release https://github.com/HaveLightII/flipgame/releases/tag/v0.6.1 ，四個資產。`flipgame_0.6.1_amd64.deb` 3,498,440 bytes，SHA-256 `34fd5c9b313a04eb91b8caf1ac49bbfa85d8227ed05c9df6da0392cab15502b1`；`flipgame-0.6.1-arm64-v8a-debugSigned.apk` 13,057,589 bytes，SHA-256 `9d9b62c7c8ee9ef5a5db359d7e5c82cebe597a1bc17acae7d7db1524c475e54f`（簽章與 zipalign 驗證通過，`versionName` 0.6.1）；`flipgame-0.6.1-py3-none-any.whl` 51,796 bytes，SHA-256 `f500fa5a0ecda6e5a147ed350facf71d8b9bf405794ddf5d6bc2bd52e93707e7`；`flipgame-0.6.1.tar.gz` 69,620 bytes，SHA-256 `7b871ddddc503d183356dd532d67bcc1d4afb2cb16b1b943b787acab95e848f4`。Python 測試 94 項、JS 測試 18 項全過。
- App 顯示名稱（2026-12-21，隨 0.6.2 發布）：使用者指示 App 版顯示名稱改為 `Flip Game`、應用程式註冊名稱不變。Android `strings.xml` 的 `app_name` 與 `main_activity_title`、AppStream metainfo 的 `<name>`、新增 `src-tauri/flipgame.desktop.template` 的 `Name` 改為 `Flip Game`，`tauri.conf.json` 的 deb 設定以 `desktopTemplate` 引用該範本。`productName` 維持 `flipgame`，因 Tauri 將其 kebab-case 為 deb `Package` 名，並用作 desktop 檔名與 `/usr/lib` 資源目錄名，改為 `Flip Game` 會使套件名變成 `flip-game`；`identifier` 與 Android `applicationId` 維持 `com.havelight.flipgame`，`mainBinaryName` 維持 `flipgame-app`，桌面檔維持 `flipgame.desktop`，視窗標題與網頁品牌維持「翻牌」。驗證：deb 建置成功，`Package: flipgame`、`flipgame.desktop` 內 `Name=Flip Game`、`Exec=flipgame-app`；arm64 未簽章 APK 以 `aapt dump badging` 確認 `application-label` 為 `Flip Game`、package 為 `com.havelight.flipgame`、`versionName` 為 `0.6.1`；`appstreamcli validate --no-net` 通過（2 項既有 info）；JS 測試 18 項全過。本次 commit 前未升版、未 push、未發布，待下次發布生效；真機啟動器與 Ubuntu 應用程式清單的實際顯示未驗證。注意：重跑 `tauri android init` 會依 `productName` 重生 `strings.xml`，需再將標籤改回 `Flip Game`。
- 0.6.2 升版（2026-12-21）：版號統一升至 0.6.2（`package.json`、`package-lock.json`、`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml`、`src-tauri/Cargo.lock` 的 `app` 套件、`flipgame/__init__.py` 與兩邊測試版號字串），metainfo 新增 0.6.2 release 條目，README 下載表與版本說明更新並重產 `README.pdf`。內容僅 App 顯示名稱改為 `Flip Game`，註冊名稱與房間格式未變。
- 0.6.2 發布（2026-12-21）：標籤 `v0.6.2`（指向 `1c74df6`），GitHub Release https://github.com/HaveLightII/flipgame/releases/tag/v0.6.2 ，latest、非 draft、非 prerelease，四個資產，GitHub digest 與本機 SHA-256 一致。`flipgame_0.6.2_amd64.deb` 3,498,528 bytes，SHA-256 `3bb7f23de100746e8394c31dd984734002fe190bffbc614ad66eb9b01912d92c`（`Package: flipgame`，桌面檔 `Name=Flip Game`）；`flipgame-0.6.2-arm64-v8a-debugSigned.apk` 13,057,589 bytes，SHA-256 `5cecb2a8377e88c5ca34a1895d8aa5b8ba5022c2580277b28f46cd85914b8552`（zipalign 與 v2、v3 簽章驗證通過，`application-label` 為 `Flip Game`，package `com.havelight.flipgame`，`versionName` 0.6.2）；`flipgame-0.6.2-py3-none-any.whl` 51,877 bytes，SHA-256 `49d88d7cb1cdf57584d8220e10851e9ac9b5d49dac4402d4568cb255b87b8a45`（venv 安裝後 `flipgame --version` 輸出 `flipgame 0.6.2`）；`flipgame-0.6.2.tar.gz` 69,754 bytes，SHA-256 `c110d4b8c3ada59948d9849822ffe99c9497d89e32985d31f91b769c2f53f85d`。Python 測試 94 項、JS 測試 18 項全過。Release 說明存於 `release/notes-0.6.2.md`（`release/` 被忽略）。`gh` 預設登入權杖失效，本次以裝置流程重新登入，設定位於 `/tmp/gh-config-flipgame062`（`/tmp` 清空後失效，權杖值不記錄）。
- 未驗證：`.deb` 實際安裝啟動、`.apk` 真機安裝與 WebView、真實瀏覽器版面與觸控、App 0.4.0 與 0.3.0 實際連線、CSP 下連線讀寫、TUI 在 Termux 與 Windows（`windows-curses`）的實際操作、TUI 連線版對真實後端的完整對局。

## 先前完成：CLI 0.7.1 單人模式 NPC（現為終端機 TUI 版）
- `flipgame/npc.py`：`chooseMove(state, me, level="normal", rng=None)`、`chooseKings(state, me, rng=None)`、`Sim`；難度與演算法同上，三人以上一律貪婪。
- 終端機版：`--solo` 與連線版大廳的單人模式選項；輸入暱稱、人數（2 至 4，其餘座位為 NPC）；2 人選難度，3 至 4 人固定普通；狀態存於記憶體 `MemoryDB`；NPC 每步等待 `random.uniform(0.4, 0.8)` 秒；結束後 `r` 重新開始、`q` 離開。
- 先前驗證（沙箱 Python 3.13.18）：`test_game.py` 82 項全過；`Sim` 與 `GameManager` 差異測試 2、3、4 人各 60 局逐步比對通過；自我對戰與耗時數字見 `README.md` 的單人模式一節。

## 尚未完成
- 在真實瀏覽器與手機上檢查大廳座位列版面、NPC 預覽與觸控操作；實際安裝 0.4.0 的 `.deb` 與 `.apk` 並啟動確認。
- 搜尋法在三至四人局沒有勝過貪婪（先前模擬：paranoid alpha-beta 三人深度 3 為 7/60 勝，深度 4 為 4/30；四人深度 2 為 13/60；max^n 三人深度 2 為 8/30、深度 3 為 0/12；隨機期望三人約 33%、四人 25%）。原因未驗證。
- 蒙地卡羅（根節點平坦 UCB，隨機模擬）對貪婪 0 勝 10 負、0 勝 20 負，未調校，結論僅為「這版不可用」。
- 王牌擺位（雙人，貪婪對貪婪，各 300 局，9 種擺位）：設置者勝場 112 至 139，落在誤差內，沒有優於隨機的擺位。

## 其他未確認或待辦（非 NPC）
- 已安裝的 0.6.1 在 Termux 執行 `flipgame` 時，自動預載是否生效：未確認。
- Release 說明 `release/notes-app.md` 與 `release/notes-cli.md` 位於被 `.gitignore` 忽略的 `release/`，未納入版本控制，是否納入未確認。
- `pyproject.toml` 的 `project.license` 為 TOML 表格，2027-02-18 後 setuptools 將不再支援；尚未修改。
- Termux 上直接匯入 cryptography 或 `python -m unittest` 不會自動預載；Termux 測試需手動預載 libpython 才能全過（`SheetDbTest` 12 項依賴 cryptography，NPC 相關測試不依賴）。
- 沙箱前景執行 Python 測試未重新導向 stdin 時曾卡住；原因未查明。本次以 `< /dev/null` 執行。

## 重現實驗
- JS 測試：`node --test test_npc.mjs`。擷取方法：讀取 `src/index.html`，取 `const LINES=` 至 `const utf8=` 的文字，以 Node `vm` 在注入 `DECIDE`（由檔案正則讀取）、`performance`、`setTimeout` 的 context 中執行，再匯出 `cur`、`newState`、`joinState`、`placeKings`、`playTurn`、`Sim`、`chooseMove`、`chooseMoveAsync`、`chooseKings`。
- 本次自我對戰與耗時腳本在沙箱 `/tmp/probe.mjs`、介面 stub 腳本在 `/tmp/ui_harness.mjs`，皆不在版本庫內；種子與局面產生方式：mulberry32 類固定種子 rng、隨機設置者、`chooseKings` 隨機王牌、座位輪流。
- `npcExp/exp.py`、`exp2.py`、`exp3.py`（版本庫內）使用專案根目錄的 `sim.py`（Python 規則重寫，非 `cli.py`），須與 `sim.py` 放同一資料夾執行。`sim.py` 本身仍未與 `cli.py` 交叉驗證。
- 終端機版自我對戰量測腳本曾在先前沙箱 `/tmp/h/match.py`，不在版本庫內：以 `chooseMove` 與 `GameManager`（`MemoryDB`）對戰，用法 `python3 match.py <策略> <策略> <局數>`，策略為 `rand`、`easy`（或 `easy0.2` 指定隨機率）、`normal`、`hard`、`expert`。

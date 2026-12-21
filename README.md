# flipgame

4x4 翻牌桌遊，2 至 4 人。每放一張牌，四周的牌就翻面；湊出整條同面的線即可得分並搶走王牌。以 Google 表單與試算表作為雲端後端，不需自架伺服器。

## About

- 4x4 棋盤、2 至 4 人，支援單機 NPC、單機熱座與連線對戰；終端機 TUI 版另有離線的單人模式，可對戰 NPC。
- 三種使用方式：網頁版、Tauri 2 App（桌面與 Android）、Python 終端機 TUI。
- 連線以 Google 表單寫入、公開試算表讀取，無需自架伺服器。
- 網頁版與終端機 TUI 版的房間 key 格式不同，無法同房對戰。
- 房間資料以密語衍生的金鑰做 AES-256-GCM 加密。試算表仍公開，請使用長且隨機的密語；加密無法阻止他人灌入垃圾列，也無法防止持有密語的玩家作弊。
- 授權：GPL-3.0-or-later。

## 下載

預先建置的檔案放在 [Releases](https://github.com/HaveLightII/flipgame/releases)。

| 檔案 | 平台 | 備註 |
| --- | --- | --- |
| `flipgame_0.7.1_amd64.deb` | Ubuntu／Debian（amd64） | `sudo apt install ./flipgame_0.7.1_amd64.deb`，執行檔為 `flipgame-app` |
| `flipgame-0.7.1-arm64-v8a-debugSigned.apk` | Android | 以 Android 公用除錯金鑰簽署，可直接側載；非正式發行簽章；僅含 arm64-v8a |
| `flipgame-0.7.1-py3-none-any.whl` | 終端機 TUI（Python 3.8 以上） | `uv tool install --force ./flipgame-0.7.1-py3-none-any.whl`；Android 的 Termux 請見下方「終端機 TUI 版」一節 |

0.1.0 版使用舊的房間格式，無法與 App 0.3.0、CLI 0.6.0 以上連線對戰。App 0.2.0、CLI 0.5.0 可進入同一房間，但結算規則（決勝門檻、同分判定與和局）與新版不同，同房對戰請雙方升級至 App 0.3.0、CLI 0.6.0 以上。App 0.4.0 只在本機模式新增 NPC，連線房間格式未變，可與 App 0.3.0 連線對戰。0.4.0 起，App 與終端機 TUI 版（前身為 CLI 0.7.1）統一版號並合併發行，不再分開發行；TUI 版版號由 0.7.1 降至 0.4.0，已安裝舊版者需強制重新安裝。0.4.1 新增查看上一步版面（本地快取，不新增房間狀態）、App 鍵盤操作（方向鍵移動、空白鍵換面、Enter 放置）與重複點擊預放牌確認／取消切換，房間格式未變，可與 0.4.0 連線對戰。0.4.2 強化 NPC 搜尋與王牌擺位（避開同線同面王牌被一線奪走），並修正滑鼠預選後改用鍵盤移動時原預選圖示未消失的問題；房間格式未變，可與 0.4.0、0.4.1 連線對戰。0.5.0 新增對局歷史與對局回顧：整局結束時可匯出整場對局紀錄（.txt）並逐步回顧每一步的價值、評級與專家建議著法，也可從主畫面匯入紀錄回顧；紀錄在本機觀察狀態變化推得，不寫入房間狀態，房間格式未變，可與 0.4.0 至 0.4.2 連線對戰。0.5.1 修正 App 版（Android 與 Ubuntu）匯出對局紀錄按下後顯示已匯出卻沒有產生檔案的問題：App 改以系統存檔對話框選擇位置並寫入檔案，網頁版維持瀏覽器下載。對局回顧另新增雙方各評等步數統計、勝率變動圖與總評（轉捩點與平均價值損失）。0.5.2 修正專家搜尋奇數深度造成的評估不穩定（專家偶爾下出嚴重失誤，形同放水），改為偶數深度並加入 transposition table 加速；各主題提升美觀度與對比度；對局回顧的雙方評等統計改以表格呈現。房間格式未變。0.6.0 規則更動：一步同時完成兩條以上連線時由出牌者選擇一條拿走並得分，其餘留在棋盤上（房間狀態新增 `pending` 欄位，舊版無法處理待選擇狀態，連線對戰請雙方升級至 0.6.0）；3 至 4 人 NPC 亦可調策略；App 新增音效（WebAudio 即時合成的原創音色，無外部音檔、無版權限制，可免費商用，可開關）。0.6.2 App 版顯示名稱改為 Flip Game，應用程式註冊名稱（Android 套件名、deb 套件名與識別碼）不變，房間格式未變，可與 0.6.0、0.6.1 連線對戰。0.7.0 修正回顧統計被一步敗筆的終局價值損失淹沒（單步損失上限 20）、每局結束後自動把對戰紀錄保存在本機（App 私有目錄／網頁 localStorage，最多 50 局，含熱座對局）可隨時回顧、熱座模式每位玩家各自設定重複點擊預放牌的確認／取消、鍵盤預選位在換回合後不自動出現（按方向鍵或空白鍵才顯示）、方向鍵游標在邊界循環且可經過已有牌的格子；房間格式未變，可與 0.6.0 至 0.6.2 連線對戰。0.7.1 App 圖示改為 18% 圓角（四角透明；iOS 與 Android 由系統遮罩裁切，背景色與圖示底色相同），房間格式未變，可與 0.6.0 至 0.7.0 連線對戰。

## 遊戲規則

1. 棋盤 4x4，2 至 4 人。人滿後隨機一人先設置兩張王牌（各選位置與面），之後由下一位開始輪流出牌。
2. 出牌：選一個空格與面（黑或白）放下，上下左右相鄰的牌全部翻面，王牌也會翻。
3. 任一橫、直、斜線的四張牌同面，整組牌被移除，出牌者得 1 分，被移除的王牌歸出牌者。一步同時完成兩條以上連線時，由出牌者選擇一條拿走並得分，其餘連線留在棋盤上。
4. 兩張王牌都被取走後：持有王牌的人只剩 1 人（或 0 人）則結束；剩 2 人時，分差達 2 分（含）以上則結束，否則沒有王牌的人淘汰，繼續決戰。
5. 結束時，在持有王牌的玩家中分數最高者獲勝。棋盤全滿且未結束時，在剩餘玩家中結算。
6. 同分時依序比較：持有王牌數較多者勝；最後一次得分較晚者勝；仍相同（例如全場零分）則為和局。

## 專案結構

| 路徑 | 說明 |
| --- | --- |
| `src/index.html` | 網頁版與 Tauri 前端（單一檔案），含單機 NPC／熱座與連線對戰、五種主題 |
| `src-tauri/` | Tauri 2 專案設定（識別碼 `com.havelight.flipgame`） |
| `android/MainActivity.kt` | Android 用的 MainActivity，`tauri android init` 後需覆蓋 |
| `app-icon.svg` | App 圖示來源，由 `tauri icon` 產生各尺寸圖示 |
| `flipgame/` | 終端機 TUI 版（Python）；`cli.py` 為主程式（含 curses TUI 與文字備援介面），`npc.py` 為單人模式的 NPC，`history.py` 為對局紀錄與回顧 |
| `test_game.py` | 終端機 TUI 版與 NPC 的單元測試 |
| `test_npc.mjs` | 網頁版／App NPC 與 JS 規則一致性的 Node.js 測試 |
| `packages/` | 歷來建置的 wheel 與 sdist |

## 網頁版與 App

網頁版為單一檔案 `src/index.html`，可直接以瀏覽器開啟；單機模式不需網路，連線對戰需能連到 `https://docs.google.com`。

### 單機模式（NPC）

0.4.0 起，網頁版與 App 的單機模式每個座位都可選「玩家」或「NPC」，預設座位 1 為玩家、座位 2 為普通 NPC，其餘座位預設為 NPC；名稱可自訂，NPC 未填名稱時自動命名為 `NPC`、`NPC1` 等。全部座位設為玩家即為原來的熱座模式，全部設為 NPC 則可觀戰。NPC 只在本機模式運作，不會加入連線房間，狀態不連網、不寫檔；結束後按「再來一局」會保留各座位的玩家／NPC 與難度設定。

對局歷史與回顧：單機與連線對局皆在本機記錄王牌設置與每一步著法（不寫入房間狀態；中途加入或錯過著法時紀錄標示不完整）。整局結束時紀錄自動保存在本機（App 私有目錄／網頁 localStorage，最多最近 50 局，含熱座對局），主畫面「對局回顧」面板可隨時開啟回顧或清除；也可按「匯出對局紀錄」下載 .txt 紀錄，或按「對局回顧」逐步檢視棋盤、每一步的價值與評級（最佳／良好／失誤／嚴重失誤）及專家建議著法；主畫面「對局回顧」面板可匯入先前匯出的 .txt 紀錄回顧，App 與終端機版紀錄格式共用。

每個 NPC 可分別選難度（2 至 4 人皆可），策略與終端機 TUI 版相同：簡單為 35% 機率隨機落子、其餘用普通策略，普通為貪婪法，困難為 alpha-beta 搜尋深度 4（空格超過 10 格時深度 3），專家為偶數深度（空格 9 格以內深度 6，否則深度 4）；評估除分數與持有王牌外，也計入王牌所在線的連線潛勢。3 至 4 人時困難／專家改為模擬後續玩家以普通策略回應 2／3 手後再評估（paranoid alpha-beta 實測弱於普通，已棄用）。王牌擺位以啟發式評分挑選，避開兩張王牌同線同面等易被一線奪走的擺法，並帶少量隨機。NPC 每步先等待 0.4 至 0.8 秒，搜尋運算會分段讓出介面執行緒，選定落子後會先預覽約 0.32 秒再放下。App 音效（落子、得分、奪王、待選擇連線、勝利）以 WebAudio 即時合成，原創音色、無外部音檔，可免費商用；右上角可開關，偏好會保存。0.6.1 修正 App 鍵盤操作：落子後下一步預選位不再立即出現，按方向鍵後才顯示；游標可經過已有牌的格子，不再被棋形卡住而無法到達所有空格。

滑鼠或觸控預選空格後，重複點擊同一格的行為可用「重複點擊預放牌（玩家名）：確認／取消」按鈕切換，預設為確認放置；熱座模式每位玩家各自設定、不一體適用，設定依玩家名稱保存在瀏覽器 `localStorage`；設為取消時，確認放置需按下方放置按鈕或 Enter。有鍵盤時可用方向鍵移動游標、空白鍵切換黑／白面、Enter 放置（設置王牌時 Enter 選定，選滿兩張後再按 Enter 確認設置）；游標預覽只在按過方向鍵或空白鍵後顯示，換回合後不自動出現，點按棋盤後隱藏；方向鍵游標在邊界循環，可經過已有牌的格子到達所有位置。遊戲畫面有「查看上一步版面」按鈕（或按 `p`），點按切換顯示上一步行動前的棋盤（唯讀，分數與回合仍顯示目前狀態），再點「返回目前版面」切回；查看期間不能落子，對手或 NPC 在查看期間行動時畫面不會跳動。上一步版面只保存在本地快取，不寫入房間狀態：連線模式存於瀏覽器 `localStorage`（以房間 key 索引，最多保留 20 間），單機模式只存在記憶體。因此首次進入已進行中的房間、錯過兩步以上才重新連線、或新局剛開始時，可能沒有上一步可看，按鈕會停用。

### 建置 Tauri App

需求：Node.js、Rust 工具鏈，以及 [Tauri 2 的系統相依套件](https://v2.tauri.app/start/prerequisites/)。

```
npm ci
npm run tauri build
```

Android：

```
npm run tauri android init
cp android/MainActivity.kt src-tauri/gen/android/app/src/main/java/com/havelight/flipgame/
npm run tauri icon app-icon.svg
npm run tauri android build
```

## 終端機 TUI 版（原 CLI）

### 安裝

```
uv tool install --reinstall .
```

#### Android（Termux）

以下兩種方式皆已在 Termux 實測可用：

```
uv tool install --reinstall .
```

或使用 Termux 的套件與內建 Python：

```
pkg install python python-cryptography
python -m pip install .
```

Termux 上載入 cryptography 時，可能出現 `dlopen failed: cannot locate symbol "PyLong_Type"`（Python 3.14、cryptography 51.0.1 實測；PyPI 預編譯套件與 Termux 套件皆會發生）。0.6.1 起，程式偵測到載入失敗且位於 Termux 時，會自動預先載入 `$PREFIX/lib/libpython3.x.so` 並重新執行，不需手動設定。若仍失敗，可手動指定（檔名依 Python 版本調整）：

```
LD_PRELOAD="$LD_PRELOAD:$PREFIX/lib/libpython3.14.so" flipgame
```

### 執行

```
flipgame
flipgame --solo
flipgame --local
flipgame --text
flipgame --version
python -m flipgame
flipgame --csv-url <CSV 網址> --form-url <formResponse 網址> --form-entries entry.1,entry.2,entry.3
```

0.4.0 起，終端機版改為 curses TUI 互動程式：在終端機中執行時自動啟動 TUI，大廳選單以方向鍵或 `j`／`k` 選擇、Enter 確認；棋盤以方向鍵或 `hjkl` 移動游標，`b` 選黑、`w` 選白、空白鍵切換顏色，Enter 落子或選定王牌，`p` 查看上一步版面（唯讀，`p`／Esc／`q` 返回目前版面），`q` 返回。房間密語輸入時預設遮罩，Tab 可顯示或隱藏。上一步版面只保存在本地快取，不寫入房間狀態：連線模式存於 `~/.cache/flipgame/prev-board.json`（或 `$XDG_CACHE_HOME/flipgame/prev-board.json`，以房間密語的 SHA-256 雜湊索引，不保存密語明文，最多保留 20 間），單人模式只存在記憶體；文字介面輸入 `p` 亦可查看。首次進入已進行中的房間、錯過兩步以上才重新連線、或新局剛開始時，可能沒有上一步可看。非終端機環境自動使用文字介面，亦可加 `--text` 強制使用原文字介面（輸入 `A1 0` 之類的座標與顏色）。Windows 需另裝 `windows-curses` 才能使用 TUI。

預設使用內建的公開後端（專案 Google 表單與公開 CSV），所有安裝者直接執行 `flipgame` 即可；欄位編號已內建；自訂表單未指定 `--form-entries` 時，啟動會自動從表單頁面解析。以下參數僅在改用自己的後端時需要。

- `--csv-url`：公開為 CSV 的試算表網址，亦可用環境變數 `FLIP_SHEET_CSV`。
- `--form-url`：表單的 `formResponse` 網址，亦可用環境變數 `FLIP_FORM_URL`。
- `--form-entries`：key、value、token 三題的欄位編號，以逗號分隔，亦可用環境變數 `FLIP_FORM_ENTRIES`。
- `--sheet-id`、`--sheet-name`、`--no-live`：預設以試算表 ID 即時讀取（`gviz/tq` 的 CSV 輸出），失敗時自動退回公開 CSV；改用自己的後端時，需另給 `--sheet-id` 才會啟用即時讀取，`--no-live` 可強制只用公開 CSV。環境變數為 `FLIP_SHEET_ID`、`FLIP_SHEET_NAME`。即時讀取需試算表設為「知道連結的人可檢視」。
- `--local [PATH]`：改用本機 JSON 檔當資料庫，預設 `flipgame_local.json`，供離線測試。
- `--solo`：單人模式，離線對戰 NPC，不連線也不使用資料庫。連線版大廳亦可進入。
- `--text`：使用原文字介面，不啟動 TUI。
- `--version`：顯示版本後離開。

### 單人模式（NPC）

執行 `flipgame --solo`，輸入暱稱並選擇遊戲人數（2 至 4，其餘座位為 NPC）後開始。規則與連線版相同，狀態只存在記憶體，不連網、不寫檔；結束後按 `r` 重新開始，`q` 或 Ctrl+C 離開。NPC 每步約等待 0.4 至 0.8 秒，王牌擺位以啟發式評分挑選，避開兩張王牌同線同面等易被一線奪走的擺法，並帶少量隨機。

2 人時可選難度：

| 難度 | 策略 |
| --- | --- |
| 簡單 | 35% 機率隨機落子，其餘用普通策略 |
| 普通 | 貪婪法：看一步，並扣除對手下一步最大的得分威脅 |
| 困難 | alpha-beta 搜尋，深度 4（空格超過 10 格時深度 3） |
| 專家 | alpha-beta 搜尋，偶數深度（空格 9 格以內深度 6，否則深度 4） |

3 至 4 人時亦可選難度：困難／專家模擬後續玩家以貪婪法回應 2／3 手，再以自己與最強對手的分數、王牌差評估。原 paranoid alpha-beta（假設對手合謀壓低自己）實測明顯弱於普通且替下一位做球，已棄用。評估函數以 $h = 10\,(s_{me}-s_{opp}) + 6\,(k_{me}-k_{opp})$ 為基礎，其中 $s$ 為分數、$k$ 為持有王牌數，另計入王牌所在線的連線潛勢（同線同面接近連線時，依輪到的一方加減）；終局贏為 +1000、輸為 −1000、和局為 0。

強度為 0.6.0（雙線選一規則、專家偶數深度、王牌啟發式擺位）NPC 之間自我對戰的結果（座位逐局輪替、王牌由隨機選出的設置者以啟發式評分擺放，單 CPU 沙箱），不代表對真人的勝率：

2 人（前者勝／後者勝）：

| 對戰 | 局數 | 前者勝 | 後者勝 | 和局 | 未結束 |
| --- | --- | --- | --- | --- | --- |
| 專家 對 困難 | 40 | 23 | 7 | 6 | 4 |
| 專家 對 普通 | 60 | 53 | 4 | 3 | 0 |

3 至 4 人（其餘座位皆為普通；「下一位」指緊接在困難／專家之後行動的普通座位）：

| 對戰 | 局數 | 困難／專家勝 | 下一位普通勝 | 其他普通勝 | 和局 |
| --- | --- | --- | --- | --- | --- |
| 3 人：專家＋普通＋普通 | 60 | 28 | 20 | 5 | 7 |
| 3 人：困難＋普通＋普通 | 60 | 25 | 15 | 3 | 17 |
| 4 人：專家＋普通×3 | 40 | 16 | 13 | 3 | 8 |
| 4 人：困難＋普通×3 | 40 | 12 | 15 | 10 | 3 |

「未結束」指超過 160 手仍未分勝負。沙箱中每步耗時：2 人專家平均約 113 至 118 ms（最大約 714 ms），3 至 4 人專家平均約 10 ms；Termux 與手機的實際速度尚未量測。

## 網頁版部署

網頁版 https://flipgame.shareuser-se7510.workers.dev/ 由 Cloudflare Worker 提供 `src/index.html` 靜態資產。push 至 GitHub `main` 且 `src/index.html`、`wrangler.jsonc` 或部署 workflow 有變更時，GitHub Actions（`.github/workflows/deploy-worker.yml`）以 Wrangler 自動部署，同步 GitHub 最新版本；也可手動觸發 workflow。部署需在 GitHub 儲存庫設定 secret `CLOUDFLARE_API_TOKEN`（可沿用 linuxpdf 的 Cloudflare Pages 權杖，accountId 已寫入 workflow）。

## 建立 Google Sheets 後端

公開的 CSV 只能讀取，因此寫入改由 Google 表單完成：表單的回覆會新增到試算表，試算表再公開為 CSV。

1. 建立表單，新增三個必填的簡答題，標題依序為 `key`、`value`、`token`（不分大小寫）。
2. 表單的回覆連結到試算表。表單須公開，不限登入、不限填寫一次。
3. 將該試算表分頁發布到網路，格式選 CSV，取得 CSV 網址。
4. 表單的 `viewform` 網址改為 `formResponse` 即為 `--form-url`。
5. 以「取得預先填入的連結」填入三題並開啟，網址中的 `entry.數字` 依題目順序即為 `--form-entries`。

每次寫入都會新增一列，同一個 key 以最後一列為準，列數會隨對局增加。

## 已知限制

- 公開 CSV 可能有數分鐘延遲，輪詢間隔 2 秒不代表能即時看到對手的操作；即時讀取是否較快尚未量測。
- 同時寫入時，以試算表中較後面的一列為準。
- CSP 下的連線讀寫與房間建立尚未實測。
- Termux 上 cryptography 無法載入的根本原因尚未確認，目前以自動預載 libpython 繞過。
- 終端機 TUI 使用 Python 標準函式庫 curses；Windows 需另裝 `windows-curses`，或以 `--text` 使用文字介面。
- 3 至 4 人局的 NPC 自 0.6.0 起可選難度；困難／專家以模擬貪婪回應搜尋，強度見下表（樣本小，未做顯著性檢定）。
- 簡單難度的 35% 隨機率是自行設定，未以真人測試調整。

## 測試

```
python -m unittest -v test_game
node --test test_npc.mjs
```

Termux 上，測試直接呼叫加密與資料庫類別，不會經過 `main()` 的自動預載，`SheetDbTest` 會因 cryptography 載入失敗而出現 12 項錯誤（共 94 項）。請手動預載 libpython 後再執行，全數可通過（檔名依 Python 版本調整）：

```
LD_PRELOAD="$LD_PRELOAD:$PREFIX/lib/libpython3.14.so" python -m unittest -q test_game
```

## 致謝

感謝「麥克風學長」，本遊戲規則最早由他發想。

## 授權

Copyright (C) 2026 HaveLightII

本程式為自由軟體，可依自由軟體基金會發布的 GNU General Public License 第 3 版或（由你選擇）任何更新版本，重新散布或修改。

本程式依「現狀」散布，希望它有用，但不提供任何擔保，亦不包含適售性或特定用途適用性的默示擔保。詳見 [LICENSE](LICENSE)。

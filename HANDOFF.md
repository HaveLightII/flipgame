# HANDOFF：翻牌遊戲（flipgame）網頁版與 CLI 即時讀取

## 專案
- 4x4 翻牌桌遊，2 至 4 人。兩個形態：終端機 CLI（Python 套件 `flipgame`）與單一檔案網頁版 `flipgame.html`（專案 repo 內已存為 `index.html`，內容與 `flipgame.html` 相同）。
- 使用者環境：repo 路徑 `/home/havelight/gits/flipgame`（由瀏覽器網址得知），瀏覽器為 Chrome，以 `file://` 直接開啟 HTML。曾用環境為 Termux。偏好以 `.patch` 交付，用 `git am` 套用。
- 回覆語言為繁體中文（台灣用語），禁止表情符號。

## 遊戲規則（取自 `cli.py`，網頁版照此實作）
- 人滿後隨機一人設置兩張王牌（各選位置與面），之後由下一位開始輪流出牌。
- 出牌：選空格與面，上下左右相鄰牌全部翻面（含王牌）。
- 任一橫、直、斜線四張同面，整組移除，出牌者得 1 分（多條線仍 1 分）；被移除的王牌歸出牌者（`kings_held`、`kings_taken_count`）。
- 兩張王牌都被取走後：持有王牌者 0 或 1 人則結束；剛好 2 人時，分差大於 `max_players/2+1` 則結束，否則無王牌者淘汰（`players` 縮減，`all_players` 保留原名單）並繼續；3 人以上不結束。
- 面：`side` 0 為黑（CLI 符號 `#`），1 為白（CLI 符號 `o`）。

## 網頁版 `flipgame.html` 現況
- 首頁並列「單機熱座」（2 至 4 人，自訂名稱，名稱不可重複）與「連線對戰」（暱稱、房間密語、建立房間時選人數；建立房間、加入房間）。
- 操作：選黑或白，出牌階段點一格預放，再點同一格或按 Enter 放置（亦有「放置」按鈕）。設置王牌階段點空格選位置：點已選格取消，選滿兩格後點新格會取代最早選的，切換黑/白改最後選的那張，Enter 或「確認設置」確認。「取消選取」按鈕與 Esc 清除預放。
- 預放牌外觀與實際牌相同，僅以實線黃銅外框與閃爍光圈區分；上方橫幅文字說明預放位置與顏色。
- 主題下拉選單五種：經典墨綠（預設）、深色模式、圍棋木盤、夜光霓虹、紙雪淺色；選擇存入 `localStorage` 鍵 `flipTheme`，僅存本機。
- 與原規則的偏離：棋盤全滿且未結束時，在剩餘玩家中以最高分結算（原程式未處理，可能卡死）。
- 資料結構與 CLI 0.4.0 一致（無 `room_id` 欄位，房間 key 為密語的雜湊）。

## 連線後端（網頁版）
- 寫入：Google 表單 `https://docs.google.com/forms/d/e/1FAIpQLSez5cwDxqoi1PS76k7zqkqhwVbxOgOUPuBR38zjMwkI1jBpKQ/formResponse`，欄位 `entry.1477496824`（key）、`entry.1953206184`（value）、`entry.2135558636`（token），以 `fetch` 的 `mode: "no-cors"` 送出，因此網頁拿不到 HTTP 狀態碼，寫入失敗不會顯示明確錯誤。
- 讀取：試算表 ID `1wBZuvonm2WYIg2oDPPI-G-vstymGHuZKciJmxRVy0o8`，分頁「表單回覆 1」，以 `gviz/tq` 的 JSONP（`tqx=out:json;responseHandler:<函式>&sheet=<分頁>&headers=1`）載入 `<script>` 取得，輪詢間隔 2 秒，讀取逾時 12 秒。欄位依標頭 key、value、token 對應，找不到時退回 B、C、D 欄。
- 房間 key：`PBKDF2-SHA256(密語, 鹽 "flipgame-room-v1", 100000 次)` 的 32 位元組十六進位字串（Web Crypto 實作，需安全環境，`file://` 可用）。
- 讀取列數單調保護（`MAX_STALE=30`）與「寫入後尚未出現自己的 token 時回傳本機暫存值」的邏輯，皆從 CLI 移植。
- 原先讀取公開 CSV（`.../pub?output=csv`）失敗的原因：使用者的開發者工具截圖顯示請求取得 `307 Temporary Redirect`、`Content-Length: 0`，請求標為失敗，瀏覽器回報 `Failed to fetch`；推定為跨來源限制（轉址回應無允許跨來源標頭），未取得 Console 原文。
- 使用者回報：單機模式正常；改用 ID 讀取後表示「問題解決了」。
- 該試算表（含 CSV 發布）可被未登入者檢視，所有房間的對局內容與暱稱公開可見。

## CLI 現況（使用者提供的快照）
- repo 最新提交 `626c2c9 index-5`（`index.html` 的提交）；`flipgame/cli.py` 為較舊版本：房間 key 為明文密語、無 `flipgame/tui.py`、無 `roomKey`。0.3.0 與 0.4.0 的內容僅存在 `packages/flipgame-0.4.0-py3-none-any.whl` 與 `.zip` 及 `HANDOFF.md` 的描述，尚未納入 repo 原始碼。
- 因此 repo 目前的 CLI 與網頁版房間 key 不相容（明文對雜湊）；0.4.0 的 whl 與網頁版理論上相容，未驗證。
- 讀取方式差異：CLI 讀發布的 CSV（可能有延遲），網頁版讀 `gviz` 即時介面。網頁版是否比 CLI 更順暢尚未量測，「較少延遲」只是推測。

## 本次產出：`flipgame-live-read.patch`
- 內容：`SheetDB` 新增 `liveUrl`、`sheetName`，優先以 `https://docs.google.com/spreadsheets/d/<ID>/gviz/tq` 的 CSV 輸出讀取（參數 `tqx=out:csv`、`headers=1`、`sheet`、`_`），失敗（`DBError`）時退回公開 CSV；新增常數 `DEFAULT_SHEET_ID`、`DEFAULT_SHEET_NAME`；新增參數 `--sheet-id`、`--sheet-name`、`--no-live` 與環境變數 `FLIP_SHEET_ID`、`FLIP_SHEET_NAME`；使用自訂 `--csv-url` 或 `--form-url` 且未給 `--sheet-id` 時不啟用即時讀取；README 與測試同步更新。
- 驗證（沙箱）：`python -m unittest test_game` 共 36 項全過；補丁的 `cli.py` 部分對 0.4.0 whl 內的 `cli.py` 以 `patch --dry-run` 可套用（有行號位移，無衝突）。
- 未確認：沙箱無法連 Google，`gviz` 的 CSV 輸出格式（標頭列、欄位型別）與實際延遲未實測；失敗時每次輪詢會先試即時讀取再退回 CSV，請求次數加倍。
- 套用：`git am flipgame-live-read.patch`（針對目前 repo）。

## 未確認與待辦
- 網頁版與 CLI（0.4.0）同房對戰未實測。
- 兩種讀取方式的實際延遲未量測，可用 `--no-live` 對照。
- 各主題（尤其圍棋木盤、紙雪淺色）的視覺與對比未在瀏覽器確認。
- 預放牌外觀、Enter 與再次點擊確認、設置王牌調整，使用者回報單機可用，連線模式未逐項確認。
- 0.3.0 與 0.4.0 尚未納入 repo 原始碼（見上）。
- 未做自訂後端網址的網頁介面；網頁版只使用內建後端。

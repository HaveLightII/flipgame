# HANDOFF：翻牌遊戲（雲端翻牌桌遊 CLI）

## 專案
- 單檔 Python CLI：`翻牌遊戲/main.py`，4x4 棋盤，2-4 人，玩家輪流「座標 顏色」放牌（例 `C3 b`），放置後上下左右相鄰牌翻面，整列/行/對角同色即得 1 分並移除，兩張王牌被取走後判定淘汰與勝負。
- 後端：Google Apps Script Web App（以 key/value 存整個房間 state，密語即 key），輪詢同步。
- 原始 repo：`.git` 僅 1 個 commit `d8e418f init`。

## 本次完成（已 commit，產出 `flipgame-fix-flicker.patch`，對原始 repo `git apply --check` 通過）
- 棋盤跳動根因：主迴圈每 2 秒無條件 `os.system('clear')` 並整頁重畫。改為 `render_board()` 回傳字串，僅在畫面內容（frame）與上次不同時才以 `\033[H` 歸位重繪（`drawFrame`）。
- 資料庫錯誤處理：`CloudDB` 加 `REQUEST_TIMEOUT=15`；`get`/`set` 失敗改拋 `DBError`（原本 `get` 吞掉錯誤回傳 None，會被誤判成「房間已刪除」而結束遊戲；`set` 失敗被靜默忽略）；主迴圈連續 `MAX_FAILURES=5` 次失敗才結束。
- 啟動時 `db.ping()`；失敗顯示原因並提示 `--url` / `--local`。
- 新增參數：`--url`、環境變數 `FLIP_SCRIPT_URL`、`--local [PATH]`（`LocalDB`，JSON 檔，預設 `flipgame_local.json`）。
- 移除每次啟動自動 `pip install requests`；`requests` 改為 `CloudDB` 內延遲 import，缺少時提示手動安裝。
- 結束畫面改用 `AsyncInput`（背景執行緒讀取），等待期間仍輪詢，別人重置後自動更新；所有「輪到自己」的輸入也走 `AsyncInput.ask`，避免兩個 `input()` 搶 stdin。
- 邏輯修正：淘汰後輪替改由 `nextTurnIndex` 依淘汰前順序找下一位（原本 `turn_index` 被設 0 後再 +1 會跳人）；連線得分訊息不再被「輪到某人」覆蓋；淘汰時存 `all_players`，`reset_game` 以此還原完整名單；已淘汰玩家顯示「觀戰中」。
- 新增 `test_game.py`（12 項，`python3 -m unittest -v test_game` 全數通過）與 `.gitignore`。

## 遠端試算表（Apps Script）可用性：未確認
- 沙箱網路白名單擋住 `script.google.com`（proxy 回 403），無法驗證。
- 原網址：`https://script.google.com/macros/s/AKfycbx3CV2tVaT0En2uRf6himNY_75_fQuoyDRl7qkLqTw2AQXFUTWwITAvXEXohW38LSCz/exec`
- Apps Script 原始碼不在壓縮檔內，其協定僅能從 `CloudDB` 推得：`GET ?action=get&key=`、`GET ?action=getAll`、`POST {action:set|delete,key,value}`，回應 JSON，錯誤以 `{"status":"error","message":...}`；`get` 回 `{"value": <字串或 JSON 字串>}`。
- 使用者本機驗證：直接執行 `python main.py`，若部署失效會顯示「伺服器回傳非 JSON 內容」或連線失敗訊息。

## 待辦 / 未處理
- 兩端同時寫入無鎖定（讀-改-寫，非原子）；`reset_game` 任一玩家皆可觸發。
- 輪詢間隔固定 `POLL_SECONDS=2`。
- Apps Script 網址為公開硬編碼，無驗證。
- 未做真實雙機（雲端後端）整合測試；僅以 `--local` 雙行程冒煙測試（建房、加入、進入設置階段）。
- 新增識別字使用 camelCase；原有識別字維持 snake_case 以縮小 diff，風格尚未統一。

## 套用 patch
```
git apply flipgame-fix-flicker.patch
python3 -m unittest -v test_game
```

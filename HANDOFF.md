# HANDOFF：翻牌遊戲（flipgame）

## 專案
- 終端機翻牌桌遊，4x4 棋盤、2 至 4 人，輪流「座標 顏色」放牌（例 `C3 b`）。套件名 `flipgame`，入口 `flipgame` 或 `python -m flipgame`，原始碼 `flipgame/cli.py`，測試 `test_game.py`。
- 本機 repo：`~/gits/翻牌遊戲`，分支 `main`。使用者偏好以 `.patch` 交付，用 `git am` 套用。

## Git 狀態（使用者端）
- `d2cb579` 閃動修正與錯誤處理、`736796e` 補 `.gitignore`、`7dedc1e` 打包、`a63c3e3` 忽略建置產物、`e1524df` pip installation files（`packages/` 內含 0.1.0 的 whl 與 zip）。
- 待套用：`flipgame-sheets-backend.patch`（基底 `e1524df`，在乾淨 clone 上 `git am` 成功，21 項測試通過）。

## 本次變更：後端改為公開 CSV 的 Google Sheets
- 原因：舊 Apps Script 網址回 403（使用者實測），使用者決定改以公開為 CSV 的 Google Sheets 交換資訊。
- 設計：公開 CSV 只能讀，寫入改由綁定該試算表的 Google 表單 POST 到 `formResponse`。表單三個必填簡答題，標題依序 `key`、`value`、`token`；每次寫入新增一列，同一 key 取最後一列，刪除寫入 value `null`。
- `SheetDB(csvUrl, formUrl, entries)` 取代 `CloudDB`，介面不變：`ping`、`get`、`set`、`get_all`、`delete`。讀取以 `csv` 模組解析並依標題找欄位，加 `_` 時間參數與 `Cache-Control: no-cache`。寫入後在 CSV 尚未出現自己的 token 且他人未寫入新列時，`get` 回傳本機暫存值。
- 參數：`--csv-url`（`FLIP_SHEET_CSV`）、`--form-url`（`FLIP_FORM_URL`）、`--form-entries key,value,token` 的 entry 編號（`FLIP_FORM_ENTRIES`）、`--local [PATH]`。已移除 `--url`、`FLIP_SCRIPT_URL`、`DEFAULT_SCRIPT_URL`。未設定時印出提示並以 1 結束。
- 版本 `0.2.0`；README 已含建立表單與試算表的步驟。
- 測試：`CloudDB` 測試改為 `SheetDbTest`（本機 `http.server` 假伺服器，含 CSV 延遲、他人寫入、刪除、非 CSV 回應、HTTP 400、連線失敗）與 `BuildDbTest`。

## 套用與建置
```
git am flipgame-sheets-backend.patch
python -m unittest -v test_game
python -m build --wheel
python -c "from setuptools import setup; setup()" sdist --formats=zip
```
- `python -m build` 的 sdist 依 PEP 517 固定為 `.tar.gz`，`.zip` 需用上列 `setup()` 指令。
- 已另行建置 `flipgame-0.2.0-py3-none-any.whl` 與 `flipgame-0.2.0.zip`（未納入補丁）。

## 未確認
- 未連線 Google 實測：沙箱無法連 Google，上述行為僅以本機假伺服器驗證。
- 公開 CSV 的更新延遲：社群回報可能落後數分鐘（如 Stack Overflow 提問「republish now」、Observable 範例假設約 5 分鐘快取），非 Google 官方文件。若延遲達分鐘等級，2 秒輪詢無法即時同步對手操作。
- 表單 POST 條件：依社群文章，需公開、不限登入、不限填一次，且「回覆收據」設為「Always」時可能回 400；未實測。
- 表單題目與 `entry.數字` 的取得步驟（預先填入連結）、介面中文選項名稱，皆未在實際介面確認。
- 簡答或段落題的長度上限、Google 對高頻 GET/POST 的限流：未確認；`value` 為整個房間 state 的 JSON。
- 兩端同時寫入無鎖定，且列數隨對局增加，CSV 越來越大；未做清理機制。
- 使用者曾反映 `rclone` 指令（`shareuser.se7510:公開資料夾/flipgame`，遠端 `flipgamePub`，`rclone link`）尚未套用；遠端名稱與是否支援公開連結（`rclone backend features` 的 `PublicLink`）未確認。

## 待辦
- 若實測延遲過大，考慮提高輪詢間隔或改用其他後端。
- 輪詢間隔固定 `POLL_SECONDS=2`；`reset_game` 任一玩家皆可觸發。
- 新增識別字用 camelCase，原有為 snake_case，風格未統一。

## 使用本交接文件時應一併附上
- `flipgame-sheets-backend.patch`
- 專案快照（在 `~/gits` 執行）：
```
tar -czf 翻牌遊戲.tar.gz --exclude='翻牌遊戲/build' --exclude='翻牌遊戲/dist' --exclude='翻牌遊戲/__pycache__' 翻牌遊戲
```

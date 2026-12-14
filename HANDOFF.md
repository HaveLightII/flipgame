# HANDOFF：翻牌遊戲（flipgame）

## 專案
- 終端機翻牌桌遊，4x4 棋盤、2 至 4 人，輪流「座標 顏色」放牌（例 `C3 b`）。套件名 `flipgame`，入口 `flipgame` 或 `python -m flipgame`，原始碼 `flipgame/cli.py`，測試 `test_game.py`。
- 使用者環境：Termux（路徑 `/data/data/com.termux/files/home/gits/翻牌遊戲`），shell 為 zsh，repo 分支 `main`。偏好以 `.patch` 交付，用 `git am` 套用。

## 目前狀態（版本 0.2.3）
- 使用者已套用 `flipgame-sheets-backend.patch`、`flipgame-default-backend.patch`、`flipgame-default-entries.patch`，`python -m unittest -v test_game` 共 26 項全過（使用者端輸出，0.2.2）；0.2.3 補丁在沙箱為 30 項全過。
- 尚未完成：使用者端 `pip install flipgame-0.2.2-py3-none-any.whl` 失敗，原因是 whl 尚未放入專案根目錄（錯誤 `No such file or directory`）。已另行提供 `flipgame-0.2.3-py3-none-any.whl` 與 `flipgame-0.2.3.zip`（皆未納入補丁）；建議放入 `packages/` 後以 `pip installation files` 提交。

## 後端設計：公開 CSV 的 Google Sheets
- 讀取：公開 CSV 網址；寫入：綁定該試算表的 Google 表單 POST 到 `formResponse`。
- 表單三個必填簡答題，標題依序 `key`、`value`、`token`；每次寫入新增一列，同一 key 取最後一列，刪除寫入 value `null`。
- `SheetDB(csvUrl, formUrl, entries)` 介面：`ping`、`get`、`set`、`get_all`、`delete`。讀取以 `csv` 模組依標題找欄位，附 `_` 時間參數與 `Cache-Control: no-cache`。寫入後 CSV 尚未出現自己的 token 且他人未寫入新列時，`get` 回傳本機暫存值。

## 內建預設後端（所有安裝者共用）
- `DEFAULT_CSV_URL`：`https://docs.google.com/spreadsheets/d/e/2PACX-1vQdRg6lxzZQVZ965aMBYyD8wZ8wbI1ueO8q95kqtSg09yARqO84c5HyYl5Aj5t_AgxO1OAsEvDHPG0s/pub?output=csv`
- `DEFAULT_FORM_URL`：`https://docs.google.com/forms/d/e/1FAIpQLSez5cwDxqoi1PS76k7zqkqhwVbxOgOUPuBR38zjMwkI1jBpKQ/formResponse`
- `DEFAULT_FORM_ENTRIES`：`entry.1477496824`（Key）、`entry.1953206184`（Value）、`entry.2135558636`（Token）。來源為使用者提供的瀏覽器開發者工具 Form Data 截圖。
- `buildDb` 優先順序：命令列參數 `--csv-url`、`--form-url`、`--form-entries`，其次環境變數 `FLIP_SHEET_CSV`、`FLIP_FORM_URL`、`FLIP_FORM_ENTRIES`，最後內建預設。
- 未指定 entries：`formUrl` 等於 `DEFAULT_FORM_URL` 時用 `DEFAULT_FORM_ENTRIES`，否則呼叫 `discoverEntries(formUrl)`，將網址改為 `/viewform` 後抓頁面，先以 `name="entry.數字"` 取前三個不重複編號，失敗再解析 `FB_PUBLIC_LOAD_DATA_`，仍非三個則丟 `DBError`。
- `--local [PATH]` 改用本機 JSON（預設 `flipgame_local.json`）。

## 實測回報的問題與修正（0.2.3）
- 現象：使用者以兩個終端機（玩家 `test`、`tt`，房間密語 `test`）對戰，`tt` 加入後出現「人滿了！由 test 進行王牌設置」，`test` 輸入王牌 1 `A1 0`、王牌 2 `A2 1` 後印出「無法讀取房間資料，可能已被刪除。」並結束（返回 shell `~ $`）。
- 已確認：程式從不呼叫 `delete`，`get` 回傳 `None` 只可能是 CSV 中該 key 沒有任何列，或最後一列 value 為 `null` 或空字串。
- 推測原因（未用真實 Google 驗證）：公開 CSV 回傳了比先前更舊的快照（列數變少，缺少房間列），`get` 得到 `None`，`gameLoop` 一遇 `None` 立即結束。沙箱以假伺服器重現此行為。
- 修正：`SheetDB.acceptRows` 保證列數單調，新快照列數少於已見快照時回傳先前快照，連續 `MAX_STALE_READS=30` 次後才接受（容許試算表被手動清空）；`gameLoop` 讀到空狀態改為計入 `MAX_FAILURES=5` 次連續失敗才結束，期間印出「讀不到房間資料 (n/5)，重試中...」。
- 新增測試：`testOlderSnapshotIgnored`、`testShrunkenSheetAcceptedAfterManyReads`、`MissingStateTest` 兩項。
- 未確認：使用者貼上的畫面左右兩欄交錯，推測為兩個終端機輸出一併貼上，非程式版面錯誤；未驗證。若修正後仍出現相同訊息，需請使用者提供試算表中 key 為 `test` 的各列（key、value、token）。

## 測試
- `BuildDbTest`：`testDefaultBackend`、`testCustomFormDiscoversEntries`、`testExplicitEntriesSkipDiscovery`、`testDiscoverEntries`、`testDiscoverEntriesFromLoadData`、`testDiscoverEntriesFails`、`testBadEntries`、`testLocal`。
- `SheetDbTest` 以本機 `http.server` 假伺服器驗證 CSV 延遲、他人寫入、刪除、非 CSV 回應、HTTP 400、連線失敗。

## 建置
```
python -m build --wheel
python -c "from setuptools import setup; setup()" sdist --formats=zip
```
- `python -m build` 的 sdist 固定為 `.tar.gz`，`.zip` 需用上列 `setup()` 指令。

## 未確認
- 未連線 Google 實測：沙箱無法連 Google，所有行為僅以本機假伺服器與模擬頁面驗證，內建後端的實際讀寫與雙機同步未驗證。
- `discoverEntries` 對真實表單頁面的解析未驗證（內建表單已不走此路徑）。
- 公開 CSV 更新延遲無官方保證，社群回報可能落後數分鐘；若達分鐘等級，`POLL_SECONDS=2` 的輪詢無法即時同步對手操作。
- 表單 POST 條件（公開、不限登入、不限填一次；「回覆收據」設為「Always」時可能回 400）依社群文章，未實測。
- 簡答題長度上限、Google 對高頻 GET/POST 的限流未確認；`value` 為整個房間 state 的 JSON。
- 兩端同時寫入無鎖定；所有安裝者共用同一試算表，列數隨對局增加，無清理機制，不同房間密語共用同一張表。
- 使用者先前提過 `rclone` 指令（`shareuser.se7510:公開資料夾/flipgame`，遠端 `flipgamePub`，`rclone link`）尚未套用；是否支援公開連結（`rclone backend features` 的 `PublicLink`）未確認。

## 待辦
- 使用者實測內建後端後回報結果；若延遲過大，考慮提高輪詢間隔或改用其他後端。
- 輪詢間隔固定 `POLL_SECONDS=2`；`reset_game` 任一玩家皆可觸發。
- 新增識別字用 camelCase，原有為 snake_case，風格未統一。

## 使用本交接文件時應一併附上
- 專案快照（在 `~/gits` 執行）：
```
tar -czf 翻牌遊戲.tar.gz --exclude='翻牌遊戲/build' --exclude='翻牌遊戲/dist' --exclude='翻牌遊戲/__pycache__' 翻牌遊戲
```

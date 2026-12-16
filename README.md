# flipgame

## About

4x4 翻牌桌遊，2 至 4 人，以 Google 表單與試算表作為雲端後端。

- App（Tauri 2）與網頁版：`src/index.html`，支援單機熱座與連線對戰。
- 終端機 CLI：`flipgame/`。
- CLI 與網頁版的房間 key 格式不同，無法同房對戰。
- 後端試算表為公開資料，請勿使用真實姓名或重要密碼作為暱稱與密語。

## 安裝

```
pip install packages/flipgame-0.2.3-py3-none-any.whl
```

## 執行

```
flipgame
flipgame --local
python -m flipgame
flipgame --csv-url <CSV 網址> --form-url <formResponse 網址> --form-entries entry.1,entry.2,entry.3
```

預設使用內建的公開後端（專案 Google 表單與公開 CSV），所有安裝者直接執行 `flipgame` 即可；欄位編號已內建；自訂表單未指定 `--form-entries` 時，啟動會自動從表單頁面解析。以下參數僅在改用自己的後端時需要。

- `--csv-url`：公開為 CSV 的試算表網址，亦可用環境變數 `FLIP_SHEET_CSV`。
- `--form-url`：表單的 `formResponse` 網址，亦可用環境變數 `FLIP_FORM_URL`。
- `--form-entries`：key、value、token 三題的欄位編號，以逗號分隔，亦可用環境變數 `FLIP_FORM_ENTRIES`。
- `--sheet-id`、`--sheet-name`、`--no-live`：預設以試算表 ID 即時讀取（`gviz/tq` 的 CSV 輸出），失敗時自動退回公開 CSV；改用自己的後端時，需另給 `--sheet-id` 才會啟用即時讀取，`--no-live` 可強制只用公開 CSV。環境變數為 `FLIP_SHEET_ID`、`FLIP_SHEET_NAME`。即時讀取需試算表設為「知道連結的人可檢視」。
- `--local [PATH]`：改用本機 JSON 檔當資料庫，預設 `flipgame_local.json`，供離線測試。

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

## 測試

```
python -m unittest -v test_game
```

## 授權

Copyright (C) 2026 HaveLightII

本程式為自由軟體，可依自由軟體基金會發布的 GNU General Public License 第 3 版或（由你選擇）任何更新版本，重新散布或修改。

本程式依「現狀」散布，希望它有用，但不提供任何擔保，亦不包含適售性或特定用途適用性的默示擔保。詳見 [LICENSE](LICENSE)。

# HANDOFF：flipgame 規則平衡調整（方案 A 加決勝門檻分差 2 分）已實作

## 專案
- 4x4 翻牌桌遊，2 至 4 人。網頁版與 Tauri 2 App 共用單檔 `src/index.html`；CLI 版為 `flipgame/cli.py`；測試為 `test_game.py`。
- 本機路徑 `~/gits/flipgame`，GitHub 儲存庫 `HaveLightII/flipgame`，授權 `GPL-3.0-or-later`。
- 後端：Google 表單寫入（欄位 `key`、`value`、`token`），公開試算表讀取；房間資料以 AES-256-GCM 加密，網頁版與 CLI 版格式相同。
- 回覆語言：繁體中文（台灣用語），禁止表情符號；Git 變更優先交付 `.patch`。

## 目前狀態
- `0007-mobile-portrait-ui.patch`（手機直向版面）已在使用者本機以 `git am` 套用。
- `0008-balance-rules.patch` 已產出（提交訊息「規則平衡：同分依王牌數與最後得分者判定、全場平手為和局、決勝門檻固定分差 2 分」），接在 0007 之後；使用者尚未套用，套用指令為 `git am 0008-balance-rules.patch`。
- 在乾淨工作樹（0007 之上）以 `git am` 套用成功，`python3 -m unittest -q test_game` 49 項全數通過。

## 最終規則（已實作於 `src/index.html` 與 `flipgame/cli.py`）
- 不變：4x4；人滿後隨機一人設置兩張王牌，其下一位先出牌；出牌後上下左右相鄰牌翻面（含王牌）；任一橫、直、斜線四張同面即整組移除，出牌者得 1 分（一手多條仍 1 分），被移除的王牌歸出牌者；`kings_taken_count >= 2` 且持王牌者 0 或 1 人則立即結束。
- 決勝門檻：`kings_taken_count >= 2`、持王牌者恰 2 人，且分差 `>= 2`（常數 `DECIDE=2`，CLI 為 `DECIDE_DIFF = 2`）即結束，與房間人數無關；分差不足則淘汰沒有王牌者並繼續。
- 同分判定（所有結算共用）：分數高者勝；同分比 `kings_held` 多者勝；再比 `last_score`（最後一次得分的全域手數，較晚者勝，從未得分為 -1）；仍相同則和局。
- 和局表示：`winner` 為 `null`、`draw` 為 `true`，訊息「遊戲結束！和局。」；網頁橫幅與結算區顯示「和局」，CLI 提示「遊戲結束！和局」。
- 棋盤全滿且未結束：在剩餘玩家中以同一判定結算，訊息前綴「棋盤已滿，」。

## 狀態欄位變更
- 新增 `moves`（全域手數，每次有效出牌加 1）、`last_score`（各玩家最後得分手數，初值 -1）、`draw`（布林）。
- `newState`、`joinState`、`resetState`（網頁）與 `init_game`、`join_game`、`reset_game`（CLI）皆已初始化；缺欄位的舊房間在 `joinState`、`scoreLines` 以 `s.last_score||{}` 補齊。

## 本次對話發現與處理
- `flipgame/cli.py` 原本沒有「棋盤全滿即結算」，與網頁版不一致（棋盤全滿時會無人可出牌而卡住）；已在 `play_turn` 補上，與網頁版相同。
- 先前評估中「方案 C 門檻固定 3 分」於模擬器實為 `分差 > 3`（即 `>= 4`），已更正。

## 版本與文件
- 版本號：CLI `0.6.0`（`pyproject.toml`）；App `0.3.0`（`package.json`、`package-lock.json` 兩處、`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml`、`src-tauri/Cargo.lock` 的 `name = "app"` 條目）。
- `README.md`：第 4 條決勝門檻改為分差達 2 分；新增第 6 條同分判定；0.1.0 版相容性說明改為「無法與 App 0.3.0、CLI 0.6.0 連線對戰」，並註明 App 0.2.0、CLI 0.5.0 可進同房但結算規則不同。
- 規則對話框 `#rules` 第 4、5 條同步改寫。
- 新舊版同房：舊版（App 0.2.0、CLI 0.5.0）仍以舊規則判定，結果與新版不一致，需雙方升級。

## 驗證
- `python3 -m unittest -q test_game`：49 項通過（原 38 項加新增 `RuleBalanceTest` 11 項：同分順位、和局、分差 2 分結束與分差 1 分繼續、門檻與房間人數無關、`moves` 與 `last_score` 記錄、棋盤全滿結算、重設清除新欄位）。
- Node 22 抽出網頁腳本（`const LINES=` 至 `const utf8=` 之間）的檢查腳本全數通過：同分順位、和局、分差 2 分結束、4 人局門檻、棋盤全滿結算、重設、舊房間缺欄位補齊。
- Playwright Chromium（390x844）強制設為和局狀態：橫幅顯示「和局」，結算區顯示「和局」與「再來一局」，無 JS 錯誤。
- 規則評估依據 `sim.py`（隨機與兩步貪婪機器人）：方案 A 加分差 `>= 2` 在貪婪機器人下，2 人座位勝率 39.6 / 40.8、和局 16.4%、平均 30.2 手；3 人 26.8 / 28.4 / 26.8、和局 15.3%；4 人 18.8 / 20.2 / 21.9 / 19.2、和局 16.6%（每種人數約 500 局，95% 信賴水準約 ±4 個百分點）。

## 未確認
- 尚未重新建置 `.dmg`、`.apk`、CLI 套件（`uv build`、`npm run tauri ... build`）；`README.md` 下載表與「已知限制」仍寫 0.1.0。
- 未連線實際 Google 表單與試算表實測新欄位（`last_score`、`moves`、`draw`）的單一儲存格長度與跨裝置同步。
- 未在 Android 實機、iOS Safari 實測手機版面與和局畫面；其餘四個主題（`dark`、`go`、`neon`、`paper`）的手機版面未檢視。
- 真人對局下的和局比例與規則手感未知；模擬只用機器人。
- 未發布 GitHub Release。

## 檔案
- `0008-balance-rules.patch`：本次規則變更（10 個檔案，187 行新增、28 行刪除）。
- `sim.py`：規則模擬器，`python3 sim.py greedy 500 2,3,4 "A2 順位鏈+分差>=2"`。

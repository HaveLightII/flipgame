# HANDOFF：flipgame 製作為 Tauri 2 App

## 專案
- 來源為 `flipgame_tar.gz`（解開後為 `flipgame/`，含 git 歷史），基準提交 `dbd5561 CLI 改用試算表 ID 即時讀取，失敗時退回公開 CSV`。
- 4x4 翻牌桌遊，2 至 4 人；網頁版是單一檔案 `index.html`（單機熱座與連線對戰），連線以 Google 表單寫入、試算表 `gviz/tq` JSONP 讀取。
- 使用者目標：以 `index.html` 為主製作 Tauri 2 App。
- 回覆語言：繁體中文（台灣用語），禁止表情符號；Git 變更優先交付 `.patch`。

## 已完成
- `0001-Tauri-index.html-src-dialog.patch`：`index.html` 移至 `src/index.html`；`viewport-fit=cover`；`confirm()` 改為 `<dialog id="askLeave">`；`.gitignore` 加入 `node_modules/`、`src-tauri/target/`。
- 沙箱驗證：`git am` 可套用；頁面腳本 `node --check` 通過；`@tauri-apps/cli` 2.13.1 的 `tauri init --ci` 與 `tauri icon app-icon.svg` 可執行。

## 建置設定
- `0002-Tauri-2-MainActivity.patch` 已含 `package.json`、`package-lock.json`、`src-tauri/`（識別碼 `com.havelight.flipgame`，使用者未確認；`frontendDist` `../src`；CSP 限 `https://docs.google.com`）、`app-icon.svg`、`android/MainActivity.kt`。
- 沙箱驗證：兩個補丁可依序 `git am`，`npm ci` 與 `tauri --version`（2.13.1）成功。
- `tauri android init` 後需將 `android/MainActivity.kt` 複製到 `src-tauri/gen/android/app/src/main/java/com/havelight/flipgame/`，並重跑 `npm run tauri icon app-icon.svg`。

## 環境
- 使用者在 Ubuntu 26.04 建置，先前已編譯過其他 Tauri 2 App（含 APK）。CPU 架構未確認。

## 目前狀態
- 使用者已在 Ubuntu 26.04（主機 `havelight-ubuntu-main`，amd64）建置並安裝 `flipgame_0.1.0_amd64.deb`；App 執行情形未確認。
- 0001、0002 版本的執行檔名為 `app`；`0003-*.patch` 改為 `flipgame-app`。

## 未確認
- 未在沙箱編譯桌面版或 APK；APK 是否建置成功未確認。
- CSP 下的 JSONP 讀取、表單寫入、Web Crypto 房間建立未實測。
- repo 內 CLI 原始碼的房間 key 為明文密語，網頁版為雜湊，兩者無法同房。

## 下一步
- 使用者依步驟建置後回報錯誤訊息。

## 授權
- `0004-*.patch`：加入 `LICENSE`（GPL-3.0 全文）、GPL-3.0-or-later 宣告（持有人 HaveLightII，2026）與 README 的 About、授權段落。
- `packages/` 內既有 wheel 未重新建置，不含授權檔。

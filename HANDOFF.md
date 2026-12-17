# HANDOFF：flipgame 房間資料加密（方案 A）與發布

## 專案
- 4x4 翻牌桌遊，2 至 4 人。網頁版 `src/index.html`（亦為 Tauri 2 App 前端），CLI 版 `flipgame/cli.py`，測試 `test_game.py`。
- GitHub 儲存庫：`HaveLightII/flipgame`；Tauri 識別碼 `com.havelight.flipgame`，執行檔名 `flipgame-app`；授權 `GPL-3.0-or-later`。
- 後端：Google 表單寫入（欄位 `key`、`value`、`token`），公開試算表讀取。
- 回覆語言：繁體中文（台灣用語），禁止表情符號；Git 變更優先交付 `.patch`。

## 目前狀態
- `0005-AES-GCM.patch`（基準提交 `aa7cc35`）實作端到端加密，網頁版與 CLI 版格式相同、可同房。
- `0006-version-bump.patch`（接在 0005 之後）：CLI 版本 `0.5.0`、App 版本 `0.2.0`，`README.md` 安裝指令改為 `uv tool install --reinstall .`。
- `main` 分支已推送至 `origin/main`（working tree clean）。
- 已建立兩個 GitHub Release：
  - `app-v0.2.0`：`https://github.com/HaveLightII/flipgame/releases/tag/app-v0.2.0`（含 `flipgame_0.2.0_aarch64.dmg` 與 APK）。
  - `cli-v0.5.0`：`https://github.com/HaveLightII/flipgame/releases/tag/cli-v0.5.0`（含 `flipgame-0.5.0-py3-none-any.whl` 與 `flipgame-0.5.0.tar.gz`，設定 `--latest=false`）。
- Android Release APK（`--target aarch64`）已重建並以 `uber-apk-signer`（v1.3.0）完成 zipalign 與除錯金鑰簽章，大小 10.75 MiB，SHA-256 `933b3c7502063a8668578fd51273cdc5a3c86bfedf3c35a935bb4187670a5c4a`，僅含 `lib/arm64-v8a/libapp_lib.so`（9,605,736 bytes）；已提供將 `app-v0.2.0` 附件由 `flipgame-0.2.0-universal-debugSigned.apk` 替換為 `flipgame-0.2.0-arm64-v8a-debugSigned.apk` 及清理本機暫存檔之指令，是否已執行未確認。

## 加密格式
- 主金鑰：PBKDF2-HMAC-SHA-256，密語經 NFC 正規化，salt `flipgame-room-v2`，600000 次，32 位元組。
- HKDF-SHA-256（空 salt）：info `roomId` 得 `key` 欄（hex）；info `encKey` 得 AES-256-GCM 金鑰。
- `value`：`v1.` + base64(12 位元組 IV + 密文與 tag)；`additionalData` 為 `roomId` 的 UTF-8。
- 明文：`{"seq": 整數, "state": {...}}`。讀取時忽略解不開的列，取 `seq` 最大者，同號取最早的列。

## 變更
- CLI 新增相依套件 `cryptography`；移除 `SheetDB.get_all`、`SheetDB.delete`（`LocalDB` 不變，本機檔案不加密）。
- 舊房間與舊版用戶端（App `0.1.0`、舊版 CLI）不相容。

## 驗證
- `uv run --no-project --with requests --with cryptography python -m unittest -v test_game`：38 項通過（8.357 秒，macOS `~/gits/flipgame`）。
- Node 22 抽出網頁腳本：`roomId` 一致、JS 與 Python 密文雙向可解、`SheetDB` 讀寫與忽略重送及垃圾列通過。
- `uv tool install --reinstall .` 安裝 `flipgame v0.5.0` 成功；`uv build` 建置 `dist/flipgame-0.5.0-py3-none-any.whl`（27,487 bytes）與 `dist/flipgame-0.5.0.tar.gz`（33,835 bytes）成功。
- macOS `src-tauri/target/release/bundle/dmg/flipgame_0.2.0_aarch64.dmg`（2,666,723 bytes）建置成功。
- Android Release APK（`npm run tauri android build -- --apk --target aarch64`）建置並簽章驗證通過（v2、v3 簽章）。

## 未確認
- `app-v0.2.0` 的 APK 附件是否已完成替換為 `flipgame-0.2.0-arm64-v8a-debugSigned.apk`，以及本機根目錄暫存 APK 是否已刪除。
- 是否已連線實際 Google 表單與試算表實測（含單一儲存格長度是否足夠）。
- 是否已在瀏覽器、Tauri 桌面版（`.dmg`）或 Android 實機（`.apk`）實測（含 CSP、Web Crypto 與 PBKDF2 耗時）。
- Termux 安裝 `cryptography` 未測。

## 尚未處理
- 更新 `README.md`：「About」仍殘留「網頁版與 CLI 的房間 key 格式不同，無法同房對戰」之過時敘述；「下載」表格與「已知限制」仍停留在 `0.1.0`，且 Android 檔名與版本連結需更新至 `app-v0.2.0`（`arm64-v8a`）。
- `pyproject.toml` 的 `project.license` 表格語法將於 2027-02-18 停用（`SetuptoolsDeprecationWarning`），後續維護可改為 SPDX 字串格式。
- 刪除試算表內舊 CLI 房間的明文密語列（需由擁有者手動清除）。
- 灌入垃圾列、持密語玩家作弊、弱密語離線猜測（需伺服器端驗證，例如 Apps Script）。
- 未自動產生隨機密語。


# HANDOFF：flipgame 房間資料加密（方案 A）

## 專案
- 4x4 翻牌桌遊，2 至 4 人。網頁版 `src/index.html`（亦為 Tauri 2 App 前端），CLI 版 `flipgame/cli.py`，測試 `test_game.py`。
- 後端：Google 表單寫入（欄位 `key`、`value`、`token`），公開試算表讀取。
- 回覆語言：繁體中文（台灣用語），禁止表情符號；Git 變更優先交付 `.patch`。

## 目前狀態
- `0005-AES-GCM.patch`（基準提交 `aa7cc35`）實作端到端加密，網頁版與 CLI 版格式相同、可同房。

## 格式
- 主金鑰：PBKDF2-HMAC-SHA-256，密語經 NFC 正規化，salt `flipgame-room-v2`，600000 次，32 位元組。
- HKDF-SHA-256（空 salt）：info `roomId` 得 `key` 欄（hex）；info `encKey` 得 AES-256-GCM 金鑰。
- `value`：`v1.` + base64(12 位元組 IV + 密文與 tag)；`additionalData` 為 roomId 的 UTF-8。
- 明文：`{"seq": 整數, "state": {...}}`。讀取時忽略解不開的列，取 `seq` 最大者，同號取最早的列。

## 變更
- CLI 新增相依套件 `cryptography`；移除 `SheetDB.get_all`、`SheetDB.delete`（`LocalDB` 不變，本機檔案不加密）。
- 舊房間與舊版用戶端不相容。
- `0006-version-bump.patch`（接在 0005 之後）：CLI 版本 0.5.0、App 版本 0.2.0，README 安裝指令改為 `uv tool install --reinstall .`。兩個補丁在沙箱可依序 `git am`。
- 使用者以 uv tool 安裝 CLI；macOS 上 `0005` 已套用成功。

## 驗證
- `python3 -m unittest test_game`：38 項通過。
- Node 22 抽出網頁腳本：roomId 一致、JS 與 Python 密文雙向可解、`SheetDB` 讀寫與忽略重送及垃圾列通過。

- 使用者於 macOS（`~/gits/flipgame`）套用 0005、0006；`uv run --no-project --with requests --with cryptography python -m unittest -v test_game` 38 項通過（8.357 秒）；`uv tool install --reinstall .` 安裝 `flipgame v0.5.0` 成功。
- 下一步：清除試算表舊房間列，實測 CLI 與網頁版連線，通過後建置 App 並推送。

## 未確認
- 未連線實際的 Google 表單與試算表；單一儲存格長度是否足夠未實測。
- 未在瀏覽器、Tauri 桌面版或 APK 實測（含 Web Crypto 與 PBKDF2 耗時）。
- Termux 安裝 `cryptography` 未測。

## 尚未處理
- 灌入垃圾列、持密語玩家作弊、弱密語離線猜測（需伺服器端驗證，例如 Apps Script）。
- 未自動產生隨機密語。
- `packages/` 內的 wheel 與 zip 未重新建置。
- 試算表內舊 CLI 房間的明文密語仍在，需由擁有者刪除。

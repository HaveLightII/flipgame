# HANDOFF：flipgame CLI 0.6.1（已發布）

## 專案
- flipgame：4x4 翻牌桌遊，網頁版與 Tauri 2 App 共用 `src/index.html`，CLI 為 `flipgame/cli.py`，測試為 `test_game.py`（共 56 項）。遊戲規則見 `README.md`。
- 版本線分開：CLI `0.6.1`（`pyproject.toml`），App `0.3.0`（`package.json`、`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml` 等，未變動）。
- 使用者本機路徑 `~/gits/flipgame`，分支 `main`，GitHub 儲存庫 `HaveLightII/flipgame`，環境為 Termux（Android，Python 3.14）。
- 回覆語言：繁體中文（台灣用語），禁止表情符號；Git 變更優先交付 `.patch`。

## 問題與根因（Termux）
- 症狀：CLI 0.6.0 一律顯示「缺少 cryptography」。
- 原因一：`RoomCipher.__init__` 以 `except ImportError` 吞掉所有匯入錯誤，把「載入失敗」誤報為「未安裝」。已修正。
- 原因二：`cryptography/hazmat/bindings/_rust.abi3.so` 載入時報 `dlopen failed: cannot locate symbol "PyLong_Type"`。PyPI 套件（cryptography 51.0.1）與 Termux 官方 `python-cryptography 51.0.1-1` 皆發生。根本原因未確認；推測為 `_rust.abi3.so` 未連結 libpython。
- 有效繞過：`LD_PRELOAD="$LD_PRELOAD:$PREFIX/lib/libpython3.14.so"`。

## 程式現況（皆已提交並推送）
- `dependencyExit(package, error)`：僅當 `ModuleNotFoundError` 且 `error.name == package` 才顯示「缺少」；其餘顯示例外型別與訊息、目前的 Python 與處置建議。
- `reexecWithLibpython(error)`：`sys.executable` 含 `com.termux`、`$PREFIX/lib/libpythonX.Y.so` 存在、環境變數 `FLIPGAME_PRELOADED` 未設定時，附加 `LD_PRELOAD` 並以 `os.execve` 重新執行 `-m flipgame`。`main()` 於 `parseArgs` 後先嘗試匯入 `cryptography.hazmat.primitives.ciphers.aead`，失敗則呼叫之。
- 自動預載只在 `main()` 內生效。直接以 Python 匯入 cryptography，或執行 `python -m unittest`，不會自動預載。

## 發布狀態
- 提交：`f647a45`「CLI 0.6.1：版本號、README 新增 Termux 說明與 CLI 下載列、HANDOFF」（`0004-CLI-0.6.1-docs.patch` 以 `git am` 套用），已 `git push origin main`（`c78f2bd..f647a45`）。
- 標籤：`cli-v0.6.1`（附註標籤，訊息 `CLI 0.6.1`），已推送。
- Release：`gh release create cli-v0.6.1 dist/flipgame-0.6.1-py3-none-any.whl dist/flipgame-0.6.1.tar.gz --title "CLI 0.6.1" --notes-file notes.md --latest=false --verify-tag`，已建立：https://github.com/HaveLightII/flipgame/releases/tag/cli-v0.6.1
- `notes.md` 為使用者以 vim 建立的 Release 說明，目前未納入版本控制（`git status` 顯示 `??`）；是否納入未確認。
- wheel 的 METADATA：`Version: 0.6.1`、`Requires-Dist: requests`、`Requires-Dist: cryptography`。

## 本機驗證結果（使用者在 Termux 實測）
- `python -m unittest -q test_game`（未預載）：56 項中 12 項錯誤，皆為 `SheetDbTest`，皆為上述 `dlopen failed`。
- 預載 libpython 後同一指令：56 項全數 `OK`。
- `uv tool install --reinstall ./dist/flipgame-0.6.1-py3-none-any.whl`：成功，取代 0.6.0（原從專案目錄安裝），工具環境含 cryptography 51.0.1。注意路徑須為 `./dist/`。
- 工具環境的 Python 直接匯入 `cryptography.hazmat.primitives.hashes`：失敗（`dlopen failed`）；預載 libpython 後印出 `ok`。
- `flipgame --version`：`unrecognized arguments`，CLI 沒有此參數。
- 以已安裝的 0.6.1 執行 `flipgame` 並確認自動預載生效：未確認（0.6.0 時期的實測見下）。
- 先前使用者回報：`pkg install python python-cryptography` 後 `python -m pip install .` 可進入房間；`uv tool` 安裝亦實測成功（指令未逐字確認）。

## 待辦與未確認
- 實際執行已安裝的 `flipgame`，確認自動預載生效（未確認）。
- 是否新增 `--version`：使用者尚未決定。
- `README.pdf` 尚未依最新 `README.md` 重新產生。既有檔由 pandoc 經 xdvipdfmx（XeTeX）產生，內嵌標楷體（DFKai-SB）；原指令未確認。
- `pyproject.toml` 的 `project.license` 為 TOML 表格，setuptools 警告 2027-02-18 後將不再支援建置；尚未修改。
- Termux 套件更新後根因是否消失：未確認。

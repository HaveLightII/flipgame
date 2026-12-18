# HANDOFF：flipgame CLI 0.6.1（Termux 載入 cryptography 失敗的修正）

## 專案
- flipgame：4x4 翻牌桌遊，網頁版與 Tauri 2 App 共用 `src/index.html`，CLI 為 `flipgame/cli.py`，測試為 `test_game.py`（`python -m unittest -q test_game`，56 項）。遊戲規則見 `README.md`。
- 版本線分開：CLI `0.6.1`（`pyproject.toml`），App `0.3.0`（`package.json`、`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml` 等，本次未變動）。
- 使用者本機路徑 `~/gits/flipgame`，分支 `main`，GitHub 儲存庫 `HaveLightII/flipgame`，環境為 Termux（Android，Python 3.14.10-3）。
- 回覆語言：繁體中文（台灣用語），禁止表情符號；Git 變更優先交付 `.patch`。

## 問題與根因
- 症狀：CLI 0.6.0 無論如何安裝，一律顯示「缺少 cryptography，請先執行: python -m pip install cryptography」。
- 原因一：`RoomCipher.__init__` 以 `except ImportError` 吞掉所有匯入錯誤，把「載入失敗」誤報為「未安裝」。
- 原因二（Termux）：`cryptography/hazmat/bindings/_rust.abi3.so` 載入時報 `dlopen failed: cannot locate symbol "PyLong_Type"`。PyPI 套件（uv tool 隔離環境，cryptography 51.0.1）與 Termux 官方 `python-cryptography 51.0.1-1` 皆發生。
- 有效繞過：預先載入 libpython，例如 `LD_PRELOAD="$LD_PRELOAD:$PREFIX/lib/libpython3.14.so" python -c "from cryptography.hazmat.primitives.ciphers.aead import AESGCM; print('ok')"` 印出 `ok`。
- 推測：`_rust.abi3.so` 未連結 libpython（第三方資料 GitHub ccc-node PR #990 描述相同現象）；根本原因未確認。

## 已完成（皆已提交，使用者已套用前三份）
- `dependencyExit(package, error)`：僅當 `ModuleNotFoundError` 且 `error.name == package` 才顯示「缺少」，並附 `sys.executable -m pip install`；其餘顯示例外型別與訊息、目前的 Python 與處置建議（Termux 為手動 `LD_PRELOAD` 指令）。`RoomCipher`、`SheetDB.__init__`、`discoverEntries` 皆改用。
- `reexecWithLibpython(error)`：`sys.executable` 含 `com.termux`、`$PREFIX/lib/libpythonX.Y.so` 存在、環境變數 `FLIPGAME_PRELOADED` 未設定、且錯誤不是 cryptography 未安裝時，附加 `LD_PRELOAD` 並 `os.execve(sys.executable, [sys.executable, "-m", "flipgame", *sys.argv[1:]], env)`。`main()` 於 `parseArgs` 後先嘗試匯入 `cryptography.hazmat.primitives.ciphers.aead`，失敗則呼叫之。
- 使用者實測：`pkg install python python-cryptography` 後以 `python -m pip install .` 安裝，執行 `flipgame` 可進入房間並看到對手；另回報 `uv tool` 安裝在 Termux 亦實測成功（所用指令未逐字確認，推定為 `uv tool install --reinstall .`）。
- 本次補丁：`pyproject.toml` 版本 `0.6.1`；`README.md` 新增 CLI 下載列、Termux 安裝與疑難說明、已知限制，相容性敘述改為「CLI 0.6.0 以上」；本檔改寫。

## 待辦與未確認
- 發布 CLI 0.6.1 的 GitHub Release（不設為 latest）：使用者尚未執行任何發布指令，亦尚未套用 `0004-CLI-0.6.1-docs.patch`。遠端既有標籤與 Release 命名慣例未確認（沙箱複本無任何標籤）。
- `README.pdf` 尚未重新產生。既有檔由 pandoc 經 xdvipdfmx（XeTeX）產生，內嵌標楷體（DFKai-SB）；原指令未確認。
- `pyproject.toml` 的 `project.license` 為 TOML 表格，setuptools 警告 2027-02-18 後將不再支援建置；尚未修改。
- Termux 套件更新後根因是否消失：未確認。

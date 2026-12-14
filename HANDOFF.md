# HANDOFF：翻牌遊戲（flipgame）

## 專案
- 終端機雲端翻牌桌遊，4x4 棋盤、2 至 4 人。後端為 Google Apps Script Web App（`CloudDB`），亦可用 `--local [PATH]`（`LocalDB`，JSON 檔，預設 `flipgame_local.json`）離線測試。
- 本機 repo：`~/gits/翻牌遊戲`，分支 `main`。使用者偏好以 `.patch` 交付變更，套用用 `git am`。

## Git 目前狀態（使用者端）
- `d8e418f` 原始 init。
- `d2cb579` 修正棋盤閃動並強化連線錯誤處理（`main.py`、`test_game.py`）。套用 `flipgame-fix-flicker.patch` 時 `.gitignore` 發生 add/add 衝突，以 `git checkout --ours .gitignore` 解決後 `git am --continue`。
- `736796e` 補上 `.gitignore` 規則：`__pycache__/`、`flipgame_local.json`、`*.tmp`（原有 `*.patch`）。
- 尚未套用：`flipgame-packaging.patch`（見下）。

## 本次產出：pip 安裝包
- 補丁：`flipgame-packaging.patch`，基底為 `736796e` 的內容，內容如下：
  - `main.py` 重新命名為 `flipgame/cli.py`（相似度 100%），新增 `flipgame/__init__.py`、`flipgame/__main__.py`。
  - 新增 `pyproject.toml`（setuptools>=61，名稱 `flipgame`，版本 `0.1.0`，`requires-python = ">=3.8"`，相依 `requests`，console script `flipgame = flipgame.cli:main`）、`MANIFEST.in`（含 `test_game.py`）、`README.md`。
  - `test_game.py` 第 6 行由 `import main` 改為 `from flipgame import cli as main`。
  - 未修改 `.gitignore`。
- 套用：
```
git am flipgame-packaging.patch
python -m unittest -v test_game
```
- 建置產物（與補丁分開，未納入 git）：`flipgame-0.1.0-py3-none-any.whl`、`flipgame-0.1.0.zip`（sdist，zip 格式）。
- 重新建置：
```
python -m pip install build
python -m build --wheel
python -c "from setuptools import setup; setup()" sdist --formats=zip
```
  `python -m build` 的 sdist 依 PEP 517 固定為 `.tar.gz`，要 `.zip` 需用上列 `setup()` 指令。
- 安裝：`pip install flipgame-0.1.0-py3-none-any.whl`；執行：`flipgame`、`flipgame --url <網址>`、`flipgame --local`、`python -m flipgame`。
- 建置後會產生 `build/`、`dist/`、`flipgame.egg-info/`，`.gitignore` 尚未涵蓋，建議追加：
```
printf 'build/\ndist/\n*.egg-info/\n' >> .gitignore
```

## 已驗證（沙箱，Python 3.12.3，setuptools 68.1.2）
- 於基底（`main.py`、`test_game.py`、`.gitignore` 內容與 `736796e` 一致的重建 repo）`git am flipgame-packaging.patch` 成功。
- `python -m unittest test_game`：12 項通過。
- 乾淨 venv 以 `--no-deps --no-index` 安裝 wheel 與 zip，`flipgame --help`、`python -m flipgame --help` 正常；`flipgame --local` 可進入大廳（stdin 關閉時以 `EOFError` 結束，屬預期）。

## 未確認
- 使用者實際 repo 的 `.gitignore` 與重建基底是否位元組相同：補丁未碰 `.gitignore`，故不影響套用。
- 僅以 `ast` 的 `feature_version=(3, 8)` 檢查語法，未在 Python 3.8 至 3.11 實際執行，`requires-python` 下限為推定。
- 未驗證 Apps Script 後端現況（沙箱無法連 `script.google.com`）。
- 授權（license）與作者資訊未設定，`pyproject.toml` 未填。
- 未實際以 `python -m build` 建置（沙箱無 `build` 套件且無網路），改以 `setuptools.build_meta` 與 `setup()` 等效建置。
- 上輪 `git diff --stat --ignore-cr-at-eol HEAD~1 HEAD -- main.py` 比較的是 `.gitignore` 的提交，輸出為空沒有意義。正確比較為 `git diff --stat --ignore-cr-at-eol d8e418f d2cb579 -- main.py`；沙箱對暫存區版本的測量為含行尾 675 增 535 刪，忽略行尾後 407 增 267 刪。原 `main.py` 為 CRLF 與 LF 混用，現已為純 LF。

## 待辦（沿用）
- 兩端同時寫入無鎖定（讀改寫非原子）；`reset_game` 任一玩家皆可觸發。
- 輪詢間隔固定 `POLL_SECONDS=2`。
- Apps Script 網址硬編碼於 `DEFAULT_SCRIPT_URL`，無驗證。
- 未做真實雙機雲端整合測試。
- 新增識別字用 camelCase，原有為 snake_case，風格未統一。

## 使用本交接文件時應一併附上
- `flipgame-packaging.patch`
- 專案快照（在 `~/gits` 執行）：
```
tar -czf 翻牌遊戲.tar.gz --exclude='翻牌遊戲/build' --exclude='翻牌遊戲/dist' --exclude='翻牌遊戲/__pycache__' 翻牌遊戲
```

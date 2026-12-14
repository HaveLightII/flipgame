# flipgame

雲端翻牌桌遊（終端機 CLI），4x4 棋盤、2 至 4 人，以 Google Apps Script 作為共用後端。

## 安裝

```
pip install flipgame-0.1.0-py3-none-any.whl
```

## 執行

```
flipgame
flipgame --url <Apps Script 網址>
flipgame --local
python -m flipgame
```

- `--url`：指定 Apps Script 網址，亦可用環境變數 `FLIP_SCRIPT_URL`。
- `--local [PATH]`：改用本機 JSON 檔當資料庫，預設 `flipgame_local.json`，供離線測試。

## 測試

```
python -m unittest -v test_game
```

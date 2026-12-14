# Pine 策略大規模回測（開發中）

計畫見 PLAN.md，進度見 PROGRESS.md。

## 架構（v0）

```
transpiler/compile.py   Pine v5/v6（pynescript AST）→ Python 原始碼：build(env) → step(M)
engine/runtime.py       基本運算（na/布林/遮罩賦值）、歷史環狀緩衝 Ring、非 na 視窗 Win
engine/ta.py            ta.*（每個呼叫點一個狀態物件，帶遮罩更新；語意對齊 PineTS 0.13.1）
engine/broker.py        撮合：entry/close/close_all/exit(stop/limit/profit/loss/trail)/cancel、pyramiding、
                        數量（fixed/cash/percent_of_equity）、部分出場、最小跳動 0.01
engine/lib.py           產生的程式碼用到的工具（for 迴圈、時間函式、math.round…）
engine/run.py           逐日迴圈：撮合 → 執行腳本 → (收盤成交)；回傳交易紀錄
verify/verify.py        與 PineTS 逐筆比對（每策略 5 檔股票）
verify/pinets_runner.mjs, pinets_plot.mjs  PineTS 執行 / 除錯用
```

執行模型：每根 K 線（日）呼叫一次 `step(M)`，所有 series 都是長度 N（股票數）的向量；
`if` 用遮罩 `M & cond` 實作（區塊內的 ta.* 只更新遮罩內的股票，與 Pine 語意一致）；
每檔股票有自己的 bar 計數，`x[n]` 依各股自己的 bar 對齊（上市前、停牌日不算 bar）。

## 驗證 vs 回測模式
- `run(..., conservative=False)`（驗證）：同根停損停利依 K 線內路徑判斷；成交價與撮合用的 OHLC 放到 0.01 跳動格（PineTS/TV 行為）。
- `run(..., conservative=True)`（回測預設）：同根先算停損；成交用原始（還原權值）價格，不放到跳動格（低價股的舊資料放格會失真）。
- 全量驗證：修改 `pine/triggers/verify.txt` 並 push → `pine_verify.yml`（12 片 × 4 行程，約 20–30 分鐘），
  合併結果 `verify_all.csv`、`verify_all_diffs.json` 上傳到 Release `pine-data`。

## 快速使用

```python
from pine.transpiler.compile import transpile
from pine.engine.run import run, load_panel
P = load_panel('/tmp/panel/panel.npz')
src, meta = transpile(pine_code)
trades, info = run(src, meta, P)               # 全部 ~4,900 檔 × 5,500 日，約 8–30 秒
# trades: s(股票欄位), t_in/t_out(日期列), dir, px_in, px_out, id, w(部分出場權重)
```

資料：`panel.npz` 在 Release `pine-data`。注意 `gh release download` 走 GraphQL 會被擋，改用 REST：
```
AID=$(gh api repos/tu1258/backtest/releases/tags/pine-data --jq '.assets[]|select(.name=="panel.npz")|.id')
gh api -H "Accept: application/octet-stream" repos/tu1258/backtest/releases/assets/$AID > /tmp/panel/panel.npz
```

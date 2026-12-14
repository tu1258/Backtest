# 進度（最新的寫在最上面）

## 給使用者的摘要
**2026-12-14：轉換器 v0 完成（PLAN 階段 2）。**
已經能把 TradingView 的 Pine v5/v6 策略自動轉成 Python，一次跑「全部約 4,900 檔美股 × 2005–2026 每天」，
單一策略全市場約 8–30 秒。用 PineTS（獨立的 Pine 執行器）逐筆比對交易來驗證轉換是否正確：
隨機抽 100 個策略、每個策略 5 檔股票，**78 個策略逐筆交易一致率 ≥ 95%（通過）**，
9 個不一致、10 個用到尚未支援的功能、2 個兩邊都沒有交易、1 個 PineTS 自己出錯。
這一步只是確認「轉換正確」，還沒有開始判斷哪個策略有 edge；接下來會擴充支援範圍，然後全市場回測＋統計控制。

## 需要使用者處理
- （無）

## 下一步（依序）
1. [ ] 轉換器 v1（進行中）：目標 v5/v6 非多週期 2,463 個中 ≥ 1,000 個通過驗證。目前累計通過 **188**（`pine/results/verified_pass.csv`）。
   - 繼續分批驗證新的策略：`python -W ignore -m pine.verify.verify --n 150 --offset 250 --out pine/results/verify_v1_c.csv --details /tmp/x.json`
     （2 核心機器上約 20–25 分鐘；跑完把通過的 id 併入 verified_pass.csv，見本次紀錄的合併方式）。之後 offset 400、550…
   - 待做功能（依策略數）：`array.*`（75 個策略；建議做成每檔一列的 (N, cap) 矩陣 + size 向量，支援 new_float/push/get/set/size/pop/shift/unshift/clear/remove/sum/avg/max/min/from）、
     `strategy.risk.*` 其餘函式（allow_entry_in 已做）、`while`、`for ... in`、`str.split`/`str.tonumber`、`ta.percentile_linear_interpolation`/`nearest_rank`、動態 order id。
   - 已知不一致待查（`verify_v1_b_rerun.csv`、`verify_v1_a.csv` 的 fail）：5cf412bfc0、356ff5e45f（大量交易、0.56）、32d64843e3（FVG，0.55）、
     1fc2020048、37ecb1b7d1（交易數不同）、f864148580（opentrades.entry_time，0.26）、0e0e7b66ce（closedtrades.profit，0.82）、
     59b5ef56c2（0.75）、b6aef070a9/6ea23d8599（多個部分出場數量保留）、0dfc42341c（pyramiding=5）、9865e287ab（次跳動停損）、
     f194c121ba（ta.pvt 公式與 PineTS 相同，差異在別處，可能是函式內 var）。
   - PineTS 0 筆而我們有交易（可能是 PineTS 限制，不算轉換錯誤，但目前算不通過）：3ca413441a（ta.wma 長度為小數 4.5）、9541928ed3、e09d903846。
2. [ ] 全市場回測腳本（PLAN 階段 4）：`pine/scripts/run_all.py` 對所有通過驗證的策略跑全 panel，
   交易紀錄存 parquet 上傳 Release（不要 commit 大檔），每策略摘要寫 `pine/results/summary.csv`。
   回測用 `conservative=True`（同根停損停利先算停損）；驗證用 TV 規則。可以在驗證累積到幾百個後就先開始（與驗證交錯進行）。
3. [ ] 統計控制（PLAN 第 3 節）：A/B 股票分組、2006–2015 / 2016–2026、隨機對照組、成本 0.1%/0.2%。

## 紀錄

### 2026-12-14（第 2 次自動執行，13:38–14:25 UTC）
- **PineTS 驗證設定修正**：`new PineTS(bars, tick, "D")` 指定日線。之前 PineTS 以為不是日線，`timeframe.isdaily`、`timeframe.period == 'D'`
  等判斷與 TV 不同，造成假的不一致（例：f0ee1995a7 由 0% → 100%、8a3fcf52cc 由 15% → 100%）。
- **新功能**：
  - `strategy.order`：以淨部位計算（反向先 FIFO 減倉、多的才開新倉），不受 pyramiding 限制（lot 陣列寬度 40）；
    待成交的 order 不會讓 `strategy.exit` 存活（與 PineTS/TV 一致）。
  - `strategy.closedtrades.*(i)`（profit/entry_price/exit_price/entry_time/exit_time/entry_bar_index/exit_bar_index/size；每檔保留最近 32 筆）、
    `strategy.opentrades.entry_time/profit`、`strategy.grossprofit/grossloss/eventrades`、`strategy.risk.allow_entry_in`。
  - 顏色改成數值（RGB<<8|透明度）：`tcolor == color.red`、`color.new`、`color.rgb`、`#RRGGBB` 都能比較（之前一律 None → 比較全錯）。
  - `ta.pvt`、`ta.accdist`；`strategy.commission.*`、`strategy.oca.*`、`syminfo.basecurrency/minmove/pricescale` 等常數；`timestamp()` 參數為 series 時向量化。
  - `time(tf, session)` 仍標記不支援：PineTS 在日線上回傳 na（2 個策略 0 筆交易），無法驗證 TV 行為。
- **撮合修正**：
  - `process_orders_on_close=true` 時，本根新下且以收盤價已可成交的 exit 在收盤成交（8b8811b00f 由 51% → 100%）。
  - 移動停損改成 K 線內路徑逐段模擬（開盤離高點近 → O→H→L→C，否則 O→L→H→C），固定停損/限價/移動停損在同一路徑上依先後判斷
    （b491bb4f4f 由 54% → 97%）。
- `verify.py` 新增 `--ids`、`--grep`、`--timeout`。
- **驗證結果**：
  - v0 的同 100 個（`verify_v1_a.csv`）：通過 80（v0 為 78）、不一致 10、未支援 5、無交易 3、PineTS 錯誤 2；**沒有任何原本通過的策略退步**。
  - 新的 150 個（offset 100；`verify_v1_b_pre.csv` 用修正前的程式跑，不通過的 45 個用新程式重跑 → `verify_v1_b_rerun.csv`）：通過 108/150（72%）。
    不能比對的：PineTS 錯誤 6、兩邊無交易 7、未支援 10（array 5 個）。可比對的策略中通過率約 86%。
  - 含新功能的策略抽 40 個（`verify_v1_feat.csv`）：通過 29。
  - 累計通過（去重）188 個 → `pine/results/verified_pass.csv`（其中 b_pre 的 105 個是修正前的程式通過的；本次修正在 v0 的 100 個上沒有造成退步）。
- 速度：2 核心機器、兩個驗證同時跑時每個策略約 10–20 秒；單獨跑 100 個約 17 分鐘。
- 觀察：pynescript 解析很慢（約 1 秒/策略），全部 2,463 個只做轉換就要約 40 分鐘，不適合在一次執行裡掃全部。

### 2026-12-14（第 1 次自動執行）
- 確認 Release `pine-data` 已由 `pine_data.yml` 產生：`panel.npz`（5,525 日 × 4,871 檔，2005-01-03 ～ 2026-12-14；最後一列全為 NaN，當天還沒收盤，程式會自動跳過）。
  - 注意：`gh release download` 走 GraphQL 會被擋，改用 REST（寫在 pine/README.md）。
- 安裝 pynescript、PineTS 0.13.1（`pine/verify/package.json` 鎖版本；`npm i` 在 pine/verify/）。
- **轉換器 v0**（`pine/transpiler/compile.py`）：解析 → 產生逐日 step(M) 函式。支援：算術/比較/邏輯/三元、`[n]`（常數或動態）、
  `var`/`varip`、`:=`/`+=`、if/else if/else（遮罩）、switch（有/無 subject）、`for i = a to b [by s]`（含 break/continue、向量邊界）、
  使用者函式（每個呼叫點內聯，各自的狀態/歷史）、tuple 解構、input.*（取預設值）、math.*、nz/na/fixnan、timestamp/year/month/dayofweek…、
  barstate.*、syminfo.mintick（0.01）、timeframe.*（日線）、畫圖類語句忽略。
- **ta.***（`pine/engine/ta.py`，語意對照 PineTS 原始碼）：sma ema rma wma vwma hma swma alma rsi atr tr stdev variance dev
  highest lowest highestbars lowestbars range change mom roc crossover crossunder cross rising falling macd stoch bb bbw kc kcw cci
  supertrend barssince valuewhen pivothigh pivotlow dmi linreg cum obv mfi wpr percentrank median max min cmo tsi correlation sar vwap(日線=src)。
  ta.sar 與 PineTS 全序列差 < 1e-10。
- **撮合引擎**（`pine/engine/broker.py`）：市價單下一根開盤；限價/停損進場；strategy.exit 的 stop/limit/profit/loss/trail（含本根內移動停損）；
  多個 exit 掛同一 entry；部分出場（qty/qty_percent，交易紀錄帶權重 w）；同 id 的 exit 成交後同一部位內不再成交；
  pyramiding；反手；process_orders_on_close（含可成交的限價單在收盤成交）；close(immediately)；cancel；
  數量照 TV（fixed/cash/percent_of_equity）讓 position_size/openprofit/equity 一致；委託價放到 0.01 跳動格。
  不模擬保證金/拒單/手續費/滑價（驗證時也把 PineTS 的 margin 設 0、拿掉 slippage）。
- **v0 驗證**（`pine/results/verify_v0.csv`，差異細節 `verify_v0_diffs.json`）：v5/v6 非多週期策略固定洗牌後的前 100 個 × 每個 5 檔股票：
  - 通過 78、不一致 9、未支援 10、兩邊皆無交易 2、PineTS 錯誤 1。
  - 修過的問題：函式最後一行是賦值時的回傳值、多個 exit 同 entry、percent_of_equity 時 PineTS 會因資金不足拒單（改成驗證時 margin=0）、
    stoch 無法計算時沿用前值、移動停損本根內觸發、收盤成交模式的限價單、slippage。
  - 仍不一致：9865e287ab（次跳動停損＋同根反手）、b562f3205a（次跳動移動停損）、b6aef070a9/6ea23d8599（多個部分出場的數量保留）、
    0409ae302e（ta.vwap：PineTS 在日線上的 vwap 不是每根重設，跟 TV 不同；我們採 TV 語意）、0dfc42341c（pyramiding=5）、
    2c965258a7、76b573a624、a35c45d800（未細查）。
- 全市場速度：簡單策略（SMA+MACD）4,871 檔 × 5,525 日約 8 秒、記憶體 < 2GB。

### 2026-12-14（對話中）
- 建立分支 pine-panel、PLAN.md、資料腳本、`pine_data.yml`。初步發現：5,153 個策略可抽出（v5 2,504、v6 336、v4 1,422、更早的 842）；
  pynescript 隨機 60 個全可解析；PineTS 在 AAPL 5,500 根日線約 0.28 秒/策略。v5/v6 中 66% 用到 var/陣列/迴圈，程式行數中位 33。

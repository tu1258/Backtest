# 進度（最新的寫在最上面）

## 給使用者的摘要
**2026-12-14：轉換器 v0 完成（PLAN 階段 2）。**
已經能把 TradingView 的 Pine v5/v6 策略自動轉成 Python，一次跑「全部約 4,900 檔美股 × 2005–2026 每天」，
單一策略全市場約 8–30 秒。用 PineTS（獨立的 Pine 執行器）逐筆比對交易來驗證轉換是否正確：
隨機抽 100 個策略、每個策略 5 檔股票，**78 個策略逐筆交易一致率 ≥ 95%（通過）**，
9 個不一致、10 個用到尚未支援的功能、2 個兩邊都沒有交易、1 個 PineTS 自己出錯。
這一步只是確認「轉換正確」，還沒有開始判斷哪個策略有 edge；接下來會擴充支援範圍，然後全市場回測＋統計控制。

## 需要使用者處理
- **兩個工作階段同時在改 pine-panel**：第 2 次排程執行（13:38 UTC 起，已寫入 pine/LOCK）進行中時，另一個工作階段
  （session_018iyyvy5RsSi7jot7hNmtK7）在 13:41、13:54 推了兩個 commit（strategy.order、closedtrades、移動停損路徑、sharded 驗證 workflow…），
  內容和排程這一輪大量重疊，造成衝突。排程這一輪的成果沒有硬合併，另外推到分支 **`pine-panel-run2`** 保存。
  若你正在對話中手動推進這個專案，請考慮暫停排程任務，或讓對話中的工作也遵守 pine/LOCK 並更新 PROGRESS.md，避免重工。

## 下一步（依序）
0. [ ] 先看 Actions「Pine verify (sharded)」run 49302415186（commit a761c4a，全部 v5/v6 策略）的結果：Release `pine-data` 的
   `verify_all.csv` / `verify_all_diffs.json`。注意該次執行**還沒有**下面的 PineTS 日線修正，timeframe 相關的策略會出現假的不一致；
   確認後改 `pine/triggers/verify.txt` 重跑一次。
0b. [ ] 從分支 `pine-panel-run2`（commit cfbc7d8）把 pine-panel 還沒有的部分移植過來（兩邊重疊的功能以 pine-panel 現有實作為準，逐項用 --ids 比對）：
   顏色改成數值（`tcolor == color.red` 類比較；之前一律 None 會全錯）、`strategy.risk.allow_entry_in`、`strategy.grossprofit/grossloss`、
   `strategy.opentrades.entry_time/profit`、`ta.pvt`/`ta.accdist`、`strategy.commission.*`/`strategy.oca.*`/`syminfo.basecurrency/minmove/pricescale` 常數、
   verify.py 的 `--ids`/`--grep`/`--timeout`。該分支的驗證結果（`pine/results/verify_v1_*.csv`、`verified_pass.csv` 188 個）是用該分支的引擎跑的，僅供參考。
1. [ ] 轉換器 v1：擴充支援並修不一致，目標 v5/v6 非多週期 2,463 個中 ≥ 1,000 個通過驗證。
   - 先跑 `python -m pine.verify.verify --n 300 --offset 100 --out pine/results/verify_v1_b.csv` 看更大樣本的失敗原因分佈，依頻率修。
   - 已知待做：`strategy.order`（46 個策略用到）、`array.*`（75）、`strategy.opentrades.entry_time`/`closedtrades.*`、
     `time(timeframe, session)`（日線上可當作 always true）、`str.split`、`syminfo.basecurrency`、`strategy.commission.*` 常數、`ta.pvt` 等量能指標、`while`、`ForIn`。
   - 已知不一致（見下方「v0 驗證」）：多個 exit 同時掛在同一 entry 時的數量分配（TV 的 exit 數量保留/OCA reduce）、
     「次跳動」超小停損與反手同根的處理、pyramiding 多 lot 時 strategy.close 的配對。
   - 驗證速度：單一策略中位 6.6 秒；有一個策略 216 秒（for 迴圈很多），之後可對 verify 加逾時。
2. [ ] 驗證可以分批：每次執行跑 200–300 個（約 30–40 分鐘），結果累積在 `pine/results/verify_*.csv`。
3. [ ] 全市場回測腳本（PLAN 階段 4）：`pine/scripts/run_all.py` 對所有通過驗證的策略跑全 panel，
   交易紀錄存 parquet 上傳 Release（不要 commit 大檔），每策略摘要寫 `pine/results/summary.csv`。
   回測用 `conservative=True`（同根停損停利先算停損）；驗證用 TV 規則。
4. [ ] 統計控制（PLAN 第 3 節）：A/B 股票分組、2006–2015 / 2016–2026、隨機對照組、成本 0.1%/0.2%。

## 紀錄

### 2026-12-14（第 2 次自動執行，13:38–14:30 UTC；成果在分支 pine-panel-run2）
- **重要修正（已放進 pine-panel）**：PineTS 要用 `new PineTS(bars, tick, "D")` 指定日線。原本 PineTS 認為不是日線，
  `timeframe.isdaily`、`timeframe.period == 'D'` 等判斷與 TV 不同，造成假的不一致（例：f0ee1995a7 0% → 100%、8a3fcf52cc 15% → 100%）。
- 在分支 pine-panel-run2 上獨立實作了 strategy.order、closedtrades.*、opentrades.entry_time/profit、allow_entry_in、顏色數值、ta.pvt/accdist、
  pooc 收盤成交 exit、移動停損 K 線內路徑（與固定停損/限價同一路徑判斷）。用該分支引擎驗證：v0 的 100 個 80 通過（無退步）、
  offset 100 起 150 個 108 通過（可比對者約 86%）、累計 188 個通過。
- 推送時發現另一工作階段已在 pine-panel 推了重疊的實作（見「需要使用者處理」），因此未合併，只把 PineTS 日線修正放進來。
- 觀察：pynescript 解析約 1 秒/策略；`time(tf, session)` 在 PineTS 日線上回傳 na，無法驗證 TV 行為，維持不支援。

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

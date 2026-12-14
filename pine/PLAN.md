# Pine 策略大規模回測計畫（pine-panel 分支）

這份文件是給「之後每一次自動接續工作的 Claude」看的完整說明。每次開工先讀這份，再讀 `PROGRESS.md`。

## 0. 背景與使用者要求（2026-12-14 確立）

- 使用者（tu1258）在找個股的系統化 edge，要求：把 TradingView 上數千個公開策略**全部實際測過**再下結論，不要先入為主。
- 範圍：約 5,000 檔美股 × 每個可轉換的策略；再疊加各種濾網、市況（regime）、時間濾網，總組合可超過百萬。
- 使用者要 Claude「自己把 Pine 轉成 Python 再回測」，並自動作業。
- 交易執行偏好：日線即可，但可用停損單／買進停損單／限價單（盤中觸發），不只開盤或收盤成交；每天清單最好 ≤ 10 檔、規則寫死、可盤前掛單。
- 回覆使用者一律用**繁體中文**。

### 之前（同一天在對話中）已得到的結論，避免重複
- 日線價量的順勢類（純強勢、突破、拉回、EP 價量版、Minervini/O'Neil/Qullamaggie 近似、市況濾網）都沒有可靠優勢；前後兩段常翻正負號。
- 機器學習事件挖掘：樣本內預測勝率 82–91%，換時段實際 50–57% → 過度擬合的典型。
- 唯一穩定的候選：**短期均值回歸**（盤前限價單接 N 日急跌、站回 5MA 賣；組合 Sharpe 0.87–1.09、前後兩段都穩），但有倖存者偏差疑慮。
- 這些結果在 Claude.ai 專案文件裡（個股EP策略.md、個股_賞金獵人與均值回歸.md），本 repo 不重做。

## 1. 架構

```
pine/
  PLAN.md            本文件
  PROGRESS.md        進度、下一步、問題紀錄（每次工作結束必更新）
  scripts/
    fetch_history.py      yfinance 下載 history parquet（約 20 分鐘）
    build_panel.py        轉成寬表 panel.npz
    extract_strategies.py 下載公開策略庫並抽出 Pine 原始碼
  transpiler/        Pine → 「panel」Python 轉換器
  engine/            panel 版撮合引擎（strategy.entry/close/exit 模擬）
  verify/            與 PineTS 逐筆比對
  results/           小型結果檔（CSV/JSON，< 5MB）；大檔放 Release
  triggers/          修改裡面的檔案會觸發對應的 GitHub Actions
.github/workflows/pine_*.yml
```

- **資料**：GitHub Actions `pine_data.yml` 下載並建 panel，上傳到 Release `pine-data`（資產 `panel.npz`）。本地或之後的 session 用 `gh release download pine-data -R tu1258/backtest` 取得，不要把大檔 commit 進 repo。
- 公開策略原始碼不放進 repo（來源未標授權），執行時用 `extract_strategies.py` 下載。

## 2. 轉換器（核心工作）

解析：`pynescript`（`pip install pynescript`；`from pynescript.ast import parse`），v5/v6 約 2,840 個策略可解析。v4 以前先跳過（之後可考慮做 v4→v5 的簡單改寫）。

產生的 Python 函式：`run(P, params) -> signals/orders`，其中每個 series 都是 **(T 日 × N 股) 的 numpy 陣列**。
- 無狀態運算（ta.sma/ema/rsi/atr/highest/lowest/stdev/crossover/...、算術、比較、三元運算、`[n]` 歷史參照）→ 整張表一次算。
- 有狀態邏輯（`var`、在 if 裡賦值、`ta.valuewhen`、`ta.barssince`、迴圈、陣列）→ 轉成**沿時間逐日迴圈，每一步對 N 檔股票向量運算**；if 用遮罩（mask）實作：`x = np.where(cond, new, x)`。
- `strategy.position_size`、`strategy.position_avg_price` 等狀態會被策略邏輯讀取 → 引擎和策略邏輯必須在**同一個逐日迴圈**裡交替執行（先算當日指標 → 執行策略 if 區塊產生訂單 → 下一根 K 線撮合）。
- 指標函數要跟 TradingView 一致（ta.rsi 用 RMA、ta.atr 用 RMA、ta.stdev 母體標準差等）。寫單元測試對照 PineTS 輸出。
- 不支援的功能（request.security 多週期、畫圖物件 line/label/box/table、strategy.risk.*、複雜陣列/矩陣、varip、時間/時段函式除了簡單的日期篩選）→ 該策略標記 unsupported，記錄原因，跳過。plot/畫圖類語句直接忽略。
- `input.*()` 一律用預設值。

### 撮合規則（盡量對齊 TradingView 預設）
- 市價單：下一根 K 線開盤成交（除非 `process_orders_on_close=true`，則當根收盤成交）。
- `strategy.exit` 的 stop/limit/trail：之後每根 K 線用 OHLC 判斷；同一根同時碰到停損與停利 → **一律先算停損**（保守）。跳空穿越 → 以開盤價成交。
- 限價／停損進場單（entry 帶 limit/stop）：同上用 OHLC 判斷。
- pyramiding 依策略設定（預設 1）；反向 entry 會先平倉再反手。
- 成本：單邊 0.1%（另做 0.2% 敏感度）。做空不計借券費（結果註記）。
- 每筆交易記錄：股票、進場日、出場日、方向、進場價、出場價、報酬。

### 驗證
- 每個轉換成功的策略，隨機抽 5 檔股票，用 PineTS（`npm i pinets@0.13.1`，`new PineTS(ohlcvArray).run(code)`，結果在 `res.strategy.closedtrades`）跑同樣資料，逐筆比對進出場 bar 與價格。**一致率 ≥ 95% 的交易才算通過**；不通過的策略記錄差異、先排除。
- PineTS 單檔約 0.3 秒，只用來驗證，不用來跑全市場。
- 注意：曾有一次用 node 小腳本檢查 PineTS 做空交易格式時，被自動安全檢查擋下（原因不明）。若再被擋，不要換方法硬做，記錄在 PROGRESS.md 的「需要使用者處理」，跳過做空比對、先只比對做多。

## 3. 回測與統計控制（最重要，避免挖到運氣）

- 宇宙：股價 ≥ 5、20 日平均成交額 ≥ 2,500 萬美元（另做 ≥ 1,000 萬）、上市滿一年。
- **股票分兩組**：用股票代號雜湊固定分成 A（探索）與 B（保留驗證）各半。所有篩選只看 A；B 只在最後用一次。
- **時間分兩段**：2006–2015、2016–2026。報告兩段各自的結果；要求兩段都成立。
- **對照組**：產生與策略同樣交易頻率／持有天數分布的隨機進出場策略（至少 500 個），用同樣流程挑最好的，作為「運氣能達到的上限」。真實策略的最佳結果要明顯超過隨機最佳結果才算。
- 每個策略的指標：交易數、每筆平均、勝率、平均持有、投入比例、等權組合（每檔 1/N 資金、同時最多 K 檔或全部）日報酬的 Sharpe、年化、MDD，分前後段；與同股票池等權持有、QQQ 比較。
- 濾網／市況疊加：在交易紀錄上事後篩選（不用重跑），濾網列表見第 4 節。每多一層篩選，門檻提高（報告「試過的組合數」）。
- 最終通過標準（初版）：A 組前後兩段 Sharpe 都 > 0.5 且都 > 同期等權持有；B 組兩段也成立；超過隨機對照組最佳值；扣 0.2% 成本仍為正；參數鄰近（若有 input 參數）不翻盤。

## 4. 濾網 / 市況（事後疊加在交易紀錄）
- 個股：RS（IBD 40/20/20/20）分位、> 200MA、離 52 週高點距離、ADR、成交額分組、股價分組。
- 市況：QQQ > 50/200MA、站上 50MA 的股票比例、Stockbee 動能比、QQQ 20 日波動、新高新低差。
- 時間：月份、星期幾、月初/月底、財報季（之後有財報日期再加）。

## 5. 階段與完成定義
1. 資料：`pine_data.yml` 產生 Release `pine-data`。
2. 轉換器 v0：支援最常見函式，轉 100 個策略，PineTS 驗證通過率回報。
3. 轉換器 v1：擴充到盡量多的 v5/v6 策略（目標 ≥ 1,000 個通過驗證）。
4. 全市場回測（本地或 Actions `pine_backtest.yml` 分批平行），輸出交易紀錄（Release 資產）與每策略摘要（results/summary.csv）。
5. 濾網／市況疊加與統計控制，產出報告 results/REPORT.md（繁體中文）。
6. 通過的策略：寫成可每天執行的掃描（未來可接到使用者的 stock-screener）。

## 6. 自動作業規則（給排程任務的每一次執行）
1. `git clone`（或 fetch）本 repo，切到 `pine-panel` 分支；讀 PLAN.md、PROGRESS.md。
2. 從 PROGRESS.md 的「下一步」挑最前面的項目做；一次做一個能完成、能驗證的段落。
3. 寫測試、實際跑、確認結果合理再 commit。commit 訊息寫清楚做了什麼。
4. 結束前更新 PROGRESS.md：完成了什麼、數字、遇到的問題、下一步。push 到 `pine-panel`。
5. **不要動 main 分支、不要改使用者原本的 RS90 程式**（src/、scripts/、configs/、.github/workflows/backtest.yml）。
6. 不 commit 大於 20MB 的檔案；大檔用 `gh release upload pine-data ... --clobber`（或 workflow 內上傳）。
7. 遇到需要使用者決定或權限問題 → 寫進 PROGRESS.md「需要使用者處理」，不要硬繞過。
8. 重要階段完成（階段 2、3、4、5 完成）時，在 PROGRESS.md 頂端寫一段給使用者的中文摘要。

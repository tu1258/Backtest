# 進度（最新的寫在最上面）

## 給使用者的摘要
（尚無階段完成）

## 需要使用者處理
- （無）

## 下一步（依序）
1. [ ] 確認 Release `pine-data` 已由 `pine_data.yml` 產生（`gh release view pine-data -R tu1258/backtest`）。若失敗，看 Actions 紀錄修正。
2. [ ] 本地環境：`pip install --break-system-packages pynescript numpy pandas pyarrow`；`npm i pinets@0.13.1`（在 pine/verify/ 下）。
3. [ ] 轉換器 v0：`pine/transpiler/` —— 解析 → 產生 panel Python；先支援：算術/比較/邏輯/三元、`[n]`、ta.sma/ema/wma/rma/rsi/atr/tr/highest/lowest/stdev/change/crossover/crossunder/cross/macd/stoch/bb/supertrend/barssince/valuewhen、`var`、if/else、strategy.entry/close/close_all/exit(stop,limit,profit,loss,trail 先做 stop/limit)、position_size。
4. [ ] 撮合引擎 v0：`pine/engine/`，逐日迴圈 × 向量化股票。
5. [ ] 驗證：`pine/verify/` 用 PineTS 比對，先 100 個策略 × 5 檔股票，回報通過率與失敗原因分類。
6. [ ] 擴充函式支援，提高通過數。
7. [ ] 全市場回測 + 統計控制（PLAN 第 3 節）。

## 紀錄
- 2026-12-14：建立分支 pine-panel、PLAN.md、資料腳本、`pine_data.yml`。對話中的初步發現：5,153 個策略可抽出（v5 2,504、v6 336、v4 1,422、更早的 842）；pynescript 隨機 60 個全可解析，約 1.7 秒/個；PineTS 在 AAPL 5,500 根日線約 0.28 秒/策略，前 40 個策略中 22 個可執行（失敗主因：v4 不支援、security 缺 timeframe）。v5/v6 中最常用：crossover/sma/crossunder/ema/rsi/atr/highest/lowest/stdev/macd/change/rma/wma/stoch/valuewhen/supertrend/vwma/barssince/pivothigh/pivotlow/dmi/vwap/linreg。66% 用到 var/陣列/迴圈。程式行數中位 33。

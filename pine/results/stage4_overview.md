# 階段 4 全市場回測總覽（自動產生）

- 策略數：1817，成功 1816，狀態分佈 {'ok': 1816, 'error': 1}
- 基準（等權持有＝股票池內每天等權；QQQ）Sharpe：EW_A1 0.46、EW_A2 0.62、EW_B1 0.45、EW_B2 0.58、QQQ1 0.62、QQQ2 0.84
- 隨機對照的 min(前段, 後段) Sharpe：最大 1.16、99 分位 0.54
- 真實策略 A 組 min(前段, 後段) Sharpe：最大 1.28、99 分位 0.59、中位 -0.50；隨機版中位 -0.33
- 真實減自己的隨機版（A 組 min Sharpe）：中位 -0.128，> 0 的比例 24%
- 通過：A 組兩段 > 0.5 且勝等權 37 → 扣 0.2% 成本仍正 37 → 超過運氣上限 1 → B 組也成立 1
- 替代運氣關卡（只用 RT 對照最大值 0.74，且比自己的 R/RT 對照高 0.2）：6 → B 組也成立 6：0a3ba81c81、65a01ec272、84df397625、ab0b6c5667、f24932b482、f2e49633df

## A 組 min Sharpe 前 25 名

| id | 名稱 | A前 | A後 | 隨機前 | 隨機後 | B前 | B後 | 做空比例 | 平均持有 |
|---|---|---|---|---|---|---|---|---|---|
| f2e49633df | fmz/基于内部强度指标的高位做空均值回归策略-High-Position-Internal-Bar | 2.25 | 1.28 | -0.36 | -0.80 | 2.26 | 1.02 | 1.00 | 3.3 |
| 0a3ba81c81 | fmz/拉里威廉姆斯三周期动态均线交易策略-Larry-Williams-Three-Period- | 0.96 | 1.12 | 0.46 | 0.65 | 0.86 | 1.10 | 0.00 | 18.3 |
| 84df397625 | fmz/N-Bars-Breakout-Strategy-N-Bars-突破策略 | 0.93 | 0.97 | 0.51 | 0.59 | 0.86 | 0.94 | 0.00 | 6.1 |
| 65a01ec272 | fmz/均值回归型连续K线反转交易策略-Mean-Reversion-Consecutive-Can | 0.84 | 1.05 | 0.38 | 0.61 | 0.81 | 0.95 | 0.00 | 13.4 |
| f24932b482 | fmz/基于三分钟K线高低点的日内突破策略-Intraday-Breakout-Strategy-B | 0.79 | 1.65 | 0.39 | 0.77 | 0.86 | 1.67 | 0.36 | 368.2 |
| ab0b6c5667 | fmz/多层级RSI回归交易策略与动态波动率调整-Multi-Level-RSI-Mean-Reve | 0.75 | 1.87 | 0.38 | 0.66 | 0.70 | 1.88 | 0.64 | 95.0 |
| fc6c21088c | fmz/基于下跌幅度与目标利润的多头网格策略-Long-Grid-Strategy-Based-on | 0.66 | 1.64 | 0.53 | 0.67 | 0.68 | 1.62 | 0.00 | 108.2 |
| c51f9c2da3 | fmz/小时周期价格开口策略追踪开盘与收盘价差的智能对比量化交易系统-Hourly-Open-Clo | 0.66 | 1.66 | 0.45 | 0.63 | 0.68 | 1.60 | 0.00 | 74.1 |
| a6cff08388 | fmz/自适应趋势跟踪多周期ATR动态阈值做空策略-Adaptive-Trend-Following | 1.30 | 0.66 | -0.15 | -0.62 | 1.26 | 1.04 | 1.00 | 4.7 |
| c8a4472f78 | fmz/均线交叉长线并量化策略EMA-Crossover-for-Long-Line-Quant-S | 0.66 | 1.51 | 0.51 | 0.68 | 0.67 | 1.50 | 0.00 | 182.4 |
| 7bce8ea0dd | fmz/基于布林带B指标的长线交易策略Long-Term-Trading-Strategy-Base | 0.65 | 1.47 | 0.49 | 0.63 | 0.62 | 1.40 | 0.00 | 113.5 |
| be03b0e80f | fmz/基于均线的趋势追踪策略-Trend-Following-Strategy-Based-on- | 0.63 | 1.49 | 0.47 | 0.64 | 0.66 | 1.46 | 0.00 | 111.2 |
| a4368a4669 | fmz/均线回转反转策略Mean-Reversion-Reverse-Strategy-Based- | 0.63 | 1.49 | 0.46 | 0.67 | 0.66 | 1.46 | 0.00 | 111.2 |
| 045eb5b8b6 | fmz/基于真实波幅的加权移动平均跨期策略True-Range-Based-Weighted-Mov | 0.63 | 1.48 | 0.48 | 0.62 | 0.64 | 1.45 | 0.00 | 81.6 |
| 9d10f27d54 | fmz/量化交易精准多空策略Fibonacci-Zone-DCA-Strategy | 0.62 | 1.69 | 0.51 | 0.63 | 0.68 | 1.78 | 0.00 | 338.8 |
| f1595a79f0 | fmz/多层级跌幅ATH动态追踪三段买入策略-Multi-level-ATH-Dynamic-Tra | 0.61 | 1.65 | 0.51 | 0.63 | 0.73 | 1.66 | 0.00 | 145.5 |
| ee9ddb5e32 | fmz/TGT基于价格下跌买入策略-TGT-Falling-Buy-Strategy-Based-o | 0.60 | 1.57 | 0.38 | 0.59 | 0.55 | 1.65 | 0.00 | 24.6 |
| e74a24167f | fmz/动态止盈智能追踪策略-Dynamic-Take-Profit-Smart-Trailing- | 0.60 | 1.55 | 0.43 | 0.55 | 0.62 | 1.50 | 0.00 | 27.4 |
| b1d0434a8a | fmz/动态波浪趋势与斐波那契综合量化交易策略-Dynamic-WaveTrend-and-Fibo | 0.59 | 2.76 | 0.43 | 0.55 | 0.56 | 2.43 | 0.40 | 871.0 |
| b36b5d141a | fmz/双均线交叉开仓策略-Dual-Moving-Average-Crossover-Entry- | 0.59 | 1.48 | 0.40 | 0.51 | 0.61 | 1.42 | 0.00 | 19.4 |
| 304d7ff671 | fmz/四阶段BIST股票量化收购策略This-BIST-stocks-4-stage-quanti | 0.58 | 1.75 | 0.38 | 0.74 | 0.58 | 1.84 | 0.00 | 1924.3 |
| 0c1c0be013 | fmz/基于RSI动态加仓策略RSI-Dynamic-Position-Averaging-Stra | 0.58 | 1.50 | 0.44 | 0.56 | 0.67 | 1.43 | 0.00 | 24.1 |
| 0756a6bacc | fmz/EMA背离均值回归策略-EMA-Divergence-Mean-Reversion-Stra | 0.58 | 1.52 | 0.40 | 0.64 | 0.54 | 1.45 | 0.00 | 78.1 |
| aab563f449 | fmz/低价买入-高价止盈策略Low-High-Trend-Strategy | 0.57 | 1.54 | 0.51 | 0.63 | 0.61 | 1.64 | 0.00 | 154.1 |
| e48cdc24a4 | fmz/多重均线趋势追踪与风控优化量化交易策略-Multi-Moving-Average-Trend | 0.56 | 1.51 | 0.38 | 0.50 | 0.58 | 1.46 | 0.00 | 19.6 |

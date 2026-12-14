# 階段 4 全市場回測總覽（自動產生）

> **注意（2026-12-14 第 4 次執行）：這一版結果無效的部分**——前 9 名（Sharpe 2.5–12、平均持有 < 1 天）是保守模式移動停損的假象：
> 舊引擎在同一根 K 線用 O→L→H→C 路徑先把最佳價推到高點、再以極小的 trail_offset（tick 數）在高點附近出場。已修正後重跑。

- 策略數：1817，成功 1816，狀態分佈 {'ok': 1816, 'error': 1}
- 基準（等權持有＝股票池內每天等權；QQQ）Sharpe：EW_A1 0.46、EW_A2 0.62、EW_B1 0.45、EW_B2 0.58、QQQ1 0.62、QQQ2 0.84
- 隨機對照的 min(前段, 後段) Sharpe：最大 1.16、99 分位 0.55
- 真實策略 A 組 min(前段, 後段) Sharpe：最大 12.74、99 分位 0.74、中位 -0.49；隨機版中位 -0.33
- 真實減自己的隨機版（A 組 min Sharpe）：中位 -0.127，> 0 的比例 25%
- 通過：A 組兩段 > 0.5 且勝等權 48 → 扣 0.2% 成本仍正 47 → 超過運氣上限 9 → B 組也成立 9

## A 組 min Sharpe 前 25 名

| id | 名稱 | A前 | A後 | 隨機前 | 隨機後 | B前 | B後 | 做空比例 | 平均持有 |
|---|---|---|---|---|---|---|---|---|---|
| c2b991c8fc | fmz/多时间框架趋势突破策略与RSI过滤及ATR风险管理-Multi-Timeframe-Tren | 12.74 | 16.97 | -3.18 | -4.40 | 12.32 | 17.19 | 0.48 | 0.2 |
| 1f1a683141 | fmz/基于动态波动率的高频指数均线交叉量化策略-Dynamic-Volatility-Driven | 10.49 | 19.21 | -3.35 | -4.53 | 9.74 | 19.12 | 0.50 | 0.1 |
| 66e3c7c914 | fmz/多指标联动趋势突破量化交易策略-Multi-Indicator-Momentum-Break | 6.75 | 10.45 | -1.46 | -1.74 | 6.79 | 9.63 | 0.00 | 0.2 |
| fca831dd3e | fmz/动态趋势动量突破策略-Dynamic-Trend-Momentum-Breakout-Str | 6.75 | 10.45 | -1.33 | -1.87 | 6.79 | 9.63 | 0.00 | 0.2 |
| ddad3cc1ce | fmz/动量震荡追踪止损策略DYNAMIC-MOMENTUM-OSCILLATOR-TRAILING | 6.46 | 11.18 | -1.81 | -2.33 | 6.63 | 11.13 | 0.80 | 0.7 |
| e5d6f55fec | fmz/多重背离综合指标交易策略-Multi-Indicator-Divergence-Tradin | 4.07 | 5.93 | -0.66 | -1.38 | 4.81 | 4.09 | 0.00 | 0.3 |
| fb884ecb02 | fmz/望远适应-CCI-底部捕捉商品交易策略Extended-Adaptive-CCI-Botto | 3.11 | 5.24 | -1.50 | -2.25 | 3.30 | 5.05 | 0.00 | 0.2 |
| 43517cdb85 | fmz/基于RSI指标的趋势回调交易策略Trend-Retracement-Trading-Stra | 2.48 | 3.26 | -0.56 | -0.77 | 2.74 | 3.27 | 0.51 | 2.7 |
| a45b1ac4ef | fmz/多重指标趋势跟踪策略基于SMA双线交叉结合RSI和ADX的动态波动率优化系统-Multi-I | 1.60 | 4.11 | -0.23 | -0.92 | 1.18 | 4.08 | 0.51 | 6.8 |
| f2e49633df | fmz/基于内部强度指标的高位做空均值回归策略-High-Position-Internal-Bar | 2.25 | 1.28 | -0.36 | -0.80 | 2.26 | 1.02 | 1.00 | 3.3 |
| 957eb2bcc7 | fmz/MACD-KDJ联动的马丁格尔金字塔式量化交易策略-MACD-KDJ-Combined-Ma | 0.98 | 2.04 | -0.58 | -0.30 | 0.67 | 1.79 | 0.49 | 5.0 |
| 0a3ba81c81 | fmz/拉里威廉姆斯三周期动态均线交易策略-Larry-Williams-Three-Period- | 0.96 | 1.12 | 0.46 | 0.65 | 0.86 | 1.10 | 0.00 | 18.3 |
| 84df397625 | fmz/N-Bars-Breakout-Strategy-N-Bars-突破策略 | 0.93 | 0.97 | 0.51 | 0.59 | 0.86 | 0.94 | 0.00 | 6.1 |
| 32492bbb38 | fmz/晨星K线突破策略Morning-Star-Breakout-Strategy | 0.85 | 1.43 | -0.01 | 0.28 | 1.10 | 1.25 | 0.00 | 7.4 |
| 65a01ec272 | fmz/均值回归型连续K线反转交易策略-Mean-Reversion-Consecutive-Can | 0.84 | 1.05 | 0.38 | 0.61 | 0.81 | 0.95 | 0.00 | 13.4 |
| f24932b482 | fmz/基于三分钟K线高低点的日内突破策略-Intraday-Breakout-Strategy-B | 0.79 | 1.65 | 0.39 | 0.77 | 0.86 | 1.67 | 0.36 | 368.2 |
| 2e3f6d2d23 | fmz/MACD和RSI指标融合的震荡市场交易策略Trading-Strategy-for-Osci | nan | 0.78 | nan | 0.51 | nan | 0.87 | 0.47 | 66.2 |
| ab0b6c5667 | fmz/多层级RSI回归交易策略与动态波动率调整-Multi-Level-RSI-Mean-Reve | 0.75 | 1.87 | 0.38 | 0.66 | 0.70 | 1.88 | 0.64 | 95.0 |
| 822cab7ba3 | fmz/布林带下叉RSI回调交易策略Trading-Strategy-of-Short-Sellin | nan | 0.75 | nan | -0.16 | nan | 0.62 | 1.00 | 329.6 |
| e48cdc24a4 | fmz/多重均线趋势追踪与风控优化量化交易策略-Multi-Moving-Average-Trend | 0.70 | 1.85 | 0.31 | 0.37 | 0.75 | 1.80 | 0.00 | 11.0 |
| fc6c21088c | fmz/基于下跌幅度与目标利润的多头网格策略-Long-Grid-Strategy-Based-on | 0.66 | 1.64 | 0.53 | 0.67 | 0.68 | 1.62 | 0.00 | 108.2 |
| c51f9c2da3 | fmz/小时周期价格开口策略追踪开盘与收盘价差的智能对比量化交易系统-Hourly-Open-Clo | 0.66 | 1.66 | 0.45 | 0.63 | 0.68 | 1.60 | 0.00 | 74.1 |
| a6cff08388 | fmz/自适应趋势跟踪多周期ATR动态阈值做空策略-Adaptive-Trend-Following | 1.30 | 0.66 | -0.15 | -0.62 | 1.26 | 1.04 | 1.00 | 4.7 |
| c8a4472f78 | fmz/均线交叉长线并量化策略EMA-Crossover-for-Long-Line-Quant-S | 0.66 | 1.51 | 0.51 | 0.68 | 0.67 | 1.50 | 0.00 | 182.4 |
| 7bce8ea0dd | fmz/基于布林带B指标的长线交易策略Long-Term-Trading-Strategy-Base | 0.65 | 1.47 | 0.49 | 0.63 | 0.62 | 1.40 | 0.00 | 113.5 |

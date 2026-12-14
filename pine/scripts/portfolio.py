"""由交易紀錄算「等權組合」日報酬（PLAN 第 3 節）。

每天的組合報酬 = 當天所有持有中部位（以 w 加權）的當日報酬平均；沒有部位的日子報酬 0（現金）。
部位當日報酬（含股息，用 A/C 調整）：
  進場日：C[t]/px_in - 1（若當日進場當日出場：px_out/px_in - 1）
  中間日：A[t]/A[t-1] - 1
  出場日：(px_out * f[t]) / (C[t-1] * f[t-1]) - 1，f = A/C
做空取負號（近似每日再平衡）。成本：進場日與出場日各扣 cost。
"""
import numpy as np


def position_days(tr, P):
    """回傳 (t, s, r, w)：每個「部位×持有日」一列。tr 欄位同 run_all 的交易紀錄（numpy 陣列）。"""
    C = P["C"]
    A = P["A"]
    ti = tr["t_in"].astype(np.int64)
    to = tr["t_out"].astype(np.int64)
    s = tr["s"].astype(np.int64)
    L = to - ti + 1
    k = np.repeat(np.arange(len(ti)), L)
    off = np.arange(L.sum()) - np.repeat(np.cumsum(L) - L, L)
    t = ti[k] + off
    ss = s[k]
    c_t = C[t, ss].astype(np.float64)
    c_p = C[np.maximum(t - 1, 0), ss].astype(np.float64)
    a_t = A[t, ss].astype(np.float64)
    a_p = A[np.maximum(t - 1, 0), ss].astype(np.float64)
    f_t = a_t / c_t
    f_p = a_p / c_p
    pin = tr["px_in"].astype(np.float64)[k]
    pout = tr["px_out"].astype(np.float64)[k]
    first = off == 0
    last = t == to[k]
    r = a_t / a_p - 1
    r = np.where(last, (pout * f_t) / (c_p * f_p) - 1, r)
    r = np.where(first, c_t / pin - 1, r)
    r = np.where(first & last, pout / pin - 1, r)
    r = np.where(np.isfinite(r), r, 0.0)
    r = np.clip(r, -0.95, 5.0)  # 防止資料錯誤的極端值
    r = np.where(tr["dir"][k] > 0, r, -r)
    nb = first.astype(np.int8) + last.astype(np.int8)  # 成本次數
    return t, ss, r, tr["w"].astype(np.float64)[k], nb


def daily_portfolio(tr, P, cost=0.001, mask=None):
    """回傳 (ret[T], exposure[T])；mask：對交易的布林遮罩（例如只取某股票組）。"""
    if mask is not None:
        tr = {k: v[mask] for k, v in tr.items()}
    T = P["C"].shape[0]
    if len(tr["s"]) == 0:
        return np.zeros(T), np.zeros(T)
    t, _, r, w, nb = position_days(tr, P)
    r = r - cost * nb
    num = np.bincount(t, weights=w * r, minlength=T)
    den = np.bincount(t, weights=w, minlength=T)
    ret = np.where(den > 0, num / np.maximum(den, 1e-12), 0.0)
    return ret, den


def perf(ret, t0=0, t1=None):
    x = ret[t0:t1]
    if len(x) < 20 or x.std() == 0:
        return dict(sharpe=np.nan, cagr=np.nan, mdd=np.nan)
    eq = np.cumprod(1 + x)
    yrs = len(x) / 252
    return dict(sharpe=float(x.mean() / x.std() * np.sqrt(252)), cagr=float(eq[-1] ** (1 / yrs) - 1),
                mdd=float((eq / np.maximum.accumulate(eq) - 1).min()))

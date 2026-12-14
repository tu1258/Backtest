"""濾網／市況疊加（PLAN 第 4 節）：在全市場回測的交易紀錄上事後篩選，不重跑策略。

對每個策略 × 每個濾網（單層），只保留「訊號日（進場前一天）收盤時濾網成立」的交易，重算等權日組合：
  A 組（探索）前後段 Sharpe（成本 0.1% / 0.2%）、固定格數 Sharpe、交易數；
  B 組（保留）前後段 Sharpe、固定格數 Sharpe（只供最後驗證，挑選時不看）；
  RT 隨機對照（同年內日期隨機、股票隨機，套用同一個濾網）A 組前後段 Sharpe → 「濾網搜尋下的運氣上限」。
濾網 "none" 為不篩選（應與 bt_summary.csv 的 A_sh1/A_sh2 相同，用來自我檢查）。

用法：
  python pine/scripts/filter_overlay.py --trades /tmp/fo/bt_trades_6.parquet --out /tmp/fo/fo_6.csv [--ids a,b] [--limit 3]
輸出：每列一個 (id, filter)。
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from pine.engine.run import load_panel  # noqa: E402
from pine.scripts.portfolio import perf  # noqa: E402
from pine.scripts.random_control import random_trades  # noqa: E402
from pine.scripts.run_all import universe, groups  # noqa: E402


def _sma(x, w):
    """沿時間的簡單平均（NaN 視為無資料，視窗內有效值 < w 時 NaN）。"""
    v = ~np.isnan(x)
    cs = np.cumsum(np.where(v, x, 0.0), 0)
    cn = np.cumsum(v, 0)
    s = cs.copy()
    n = cn.copy()
    s[w:] -= cs[:-w]
    n[w:] -= cn[:-w]
    out = s / np.maximum(n, 1)
    out[n < w] = np.nan
    return out


def _rollmax(x, w):
    """沿時間滾動最大值（NaN 忽略），用倍增法。"""
    out = np.where(np.isnan(x), -np.inf, x)
    span = 1
    while span < w:
        step = min(span, w - span)
        sh = np.full_like(out, -np.inf)
        sh[step:] = out[:-step]
        out = np.maximum(out, sh)
        span += step
    return out


def _ret(A, n):
    r = np.full_like(A, np.nan)
    r[n:] = A[n:] / A[:-n] - 1
    return r


def build_filters(P, U25):
    """回傳 (stock_filters: name->T×N bool, market_filters: name->T bool)。全部以 t 日收盤已知的資料計算。"""
    C = P["C"].astype(np.float64)
    A = P["A"].astype(np.float64)
    H = P["H"].astype(np.float64)
    L = P["L"].astype(np.float64)
    V = np.nan_to_num(P["V"].astype(np.float64))
    T, N = C.shape
    sf, mf = {}, {}
    ma200 = _sma(A, 200)
    ma50 = _sma(A, 50)
    sf["stk_above200"] = A > ma200
    sf["stk_below200"] = A < ma200
    # RS（IBD 40/20/20/20）在 ≥2,500 萬股票池內的百分位
    rs = 0.4 * _ret(A, 63) + 0.2 * _ret(A, 126) + 0.2 * _ret(A, 189) + 0.2 * _ret(A, 252)
    rs = np.where(U25 & np.isfinite(rs), rs, np.nan)
    pct = np.full((T, N), np.nan)
    for t in range(T):
        row = rs[t]
        ok = np.flatnonzero(np.isfinite(row))
        if len(ok) < 20:
            continue
        rk = np.argsort(np.argsort(row[ok]))
        pct[t, ok] = rk / (len(ok) - 1)
    sf["rs_top30"] = pct >= 0.7
    sf["rs_bot30"] = pct <= 0.3
    del rs, pct
    hh = _rollmax(H, 252)
    sf["near_52wh"] = C >= 0.85 * hh
    sf["far_52wh"] = C < 0.70 * hh
    adr = _sma(H / L - 1, 20)
    sf["adr_hi4"] = adr > 0.04
    sf["adr_lo25"] = adr < 0.025
    adv = _sma(np.where(np.isnan(C), np.nan, C * V), 20)
    sf["dv_ge100m"] = adv >= 100e6
    sf["dv_lt100m"] = adv < 100e6
    sf["px_ge30"] = C >= 30
    sf["px_lt30"] = C < 30
    del hh, adr, adv
    # 市況
    q = P["qqq"].astype(np.float64)[:, None]
    q200 = _sma(q, 200)[:, 0]
    q50 = _sma(q, 50)[:, 0]
    qq = q[:, 0]
    mf["qqq_above200"] = qq > q200
    mf["qqq_below200"] = qq < q200
    mf["qqq_above50"] = qq > q50
    mf["qqq_below50"] = qq < q50
    above50 = (A > ma50) & U25
    br = above50.sum(1) / np.maximum(U25.sum(1), 1)
    mf["breadth50_hi"] = br > 0.5
    mf["breadth50_lo"] = br <= 0.5
    qr = np.r_[np.nan, qq[1:] / qq[:-1] - 1]
    vol = pd.Series(qr).rolling(20).std().values * np.sqrt(252)
    mf["qqq_vol_hi25"] = vol > 0.25
    mf["qqq_vol_lo15"] = vol < 0.15
    hi = (C >= _rollmax(H, 252) * 0.999) & U25
    lo = (-C >= _rollmax(-L, 252) * 1.001) & U25  # C <= 252 日最低（-L 的最大值 = -最低）
    nhnl = hi.sum(1) - lo.sum(1)
    mf["nhnl_pos"] = nhnl > 0
    mf["nhnl_neg"] = nhnl < 0
    r1 = _ret(C, 1)
    up4 = ((r1 >= 0.04) & U25).sum(1).astype(float)
    dn4 = ((r1 <= -0.04) & U25).sum(1).astype(float)
    ratio = pd.Series(up4).rolling(10).sum().values / np.maximum(pd.Series(dn4).rolling(10).sum().values, 1)
    mf["mom10_gt1"] = ratio > 1
    mf["mom10_lt1"] = ratio < 1
    # 時間（以「進場日」判斷；這裡存在訊號日 t 的列，代表 t+1 進場）
    d = P["dates"]
    dn = np.r_[d[1:], d[-1] + np.timedelta64(1, "D")]  # 進場日
    mon = dn.astype("datetime64[M]")
    # 每月第幾個交易日 / 倒數第幾個
    idx = np.arange(T)
    first = np.r_[True, mon[1:] != mon[:-1]]
    last = np.r_[mon[1:] != mon[:-1], True]
    start = np.maximum.accumulate(np.where(first, idx, 0))
    end = np.minimum.accumulate(np.where(last, idx, T)[::-1])[::-1]
    pos, rpos = idx - start, end - idx
    mf["tom"] = (pos <= 2) | (rpos <= 1)
    mf["not_tom"] = ~mf["tom"]
    m = mon.astype(int) % 12 + 1
    mf["nov_apr"] = (m >= 11) | (m <= 4)
    mf["may_oct"] = (m >= 5) & (m <= 10)
    return sf, mf


def expand(tr, P, cost):
    """position_days 的精簡版：回傳 (t, k, r_net, w)；k 是交易索引。"""
    C, A = P["C"], P["A"]
    ti = tr["t_in"].astype(np.int64)
    to = tr["t_out"].astype(np.int64)
    s = tr["s"].astype(np.int64)
    Ln = to - ti + 1
    k = np.repeat(np.arange(len(ti)), Ln)
    off = np.arange(Ln.sum()) - np.repeat(np.cumsum(Ln) - Ln, Ln)
    t = ti[k] + off
    ss = s[k]
    c_t = C[t, ss].astype(np.float64)
    c_p = C[np.maximum(t - 1, 0), ss].astype(np.float64)
    a_t = A[t, ss].astype(np.float64)
    a_p = A[np.maximum(t - 1, 0), ss].astype(np.float64)
    f_t, f_p = a_t / c_t, a_p / c_p
    pin = tr["px_in"].astype(np.float64)[k]
    pout = tr["px_out"].astype(np.float64)[k]
    first = off == 0
    last = t == to[k]
    r = a_t / a_p - 1
    r = np.where(last, (pout * f_t) / (c_p * f_p) - 1, r)
    r = np.where(first, c_t / pin - 1, r)
    r = np.where(first & last, pout / pin - 1, r)
    r = np.clip(np.where(np.isfinite(r), r, 0.0), -0.95, 5.0)
    r = np.where(tr["dir"][k] > 0, r, -r)
    nb = first.astype(np.float64) + last
    return t, k, r, nb, tr["w"].astype(np.float64)[k]


def port_stats(t, r, nb, w, rowmask, T, segs, costs=(0.001, 0.002), slots=True):
    out = {}
    tt, ww = t[rowmask], w[rowmask]
    den = np.bincount(tt, weights=ww, minlength=T)
    for c in costs:
        num = np.bincount(tt, weights=ww * (r[rowmask] - c * nb[rowmask]), minlength=T)
        ret = np.where(den > 0, num / np.maximum(den, 1e-12), 0.0)
        for sn, a, b in segs:
            tag = "" if c == costs[0] else "_c20"
            out[f"sh{sn}{tag}"] = perf(ret, a, b)["sharpe"]
            if slots and c == costs[0]:
                dd = den[a:b]
                K = max(1.0, float(np.median(dd[dd > 0]))) if (dd > 0).any() else 1.0
                out[f"shK{sn}"] = perf(ret * den / np.maximum(den, K), a, b)["sharpe"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trades", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--panel", default="/tmp/panel/panel.npz")
    ap.add_argument("--ids", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pairs", action="store_true", help="另加兩層濾網：個股濾網 × 市況/時間濾網（名稱 'a&b'）")
    ap.add_argument("--univ", type=int, default=25, choices=(25, 10), help="股票池：20 日平均成交額 ≥ 2,500 萬（25）或 ≥ 1,000 萬（10）")
    a = ap.parse_args()
    import pyarrow.parquet as pq
    t0 = time.time()
    P = load_panel(a.panel)
    T = P["C"].shape[0]
    U25, U10 = universe(P)
    if a.univ == 10:
        U25 = U10  # 以下所有「股票池」都改用 ≥1,000 萬（變數名沿用）
    grp = groups(P["tick"])
    sf, mf = build_filters(P, U25)
    print("filters built", round(time.time() - t0, 1), "s", flush=True)
    d = P["dates"]
    p1 = (int(np.searchsorted(d, np.datetime64("2006-01-01"))), int(np.searchsorted(d, np.datetime64("2016-01-01"))))
    segs = (("1", p1[0], p1[1]), ("2", p1[1], T - 1))
    df = pq.read_table(a.trades).to_pandas()
    df["sid"] = df["sid"].astype(str)
    ids = list(dict.fromkeys(df["sid"]))
    if a.ids:
        want = set(a.ids.split(","))
        ids = [i for i in ids if i in want]
    if a.limit:
        ids = ids[: a.limit]
    fnames = ["none"] + list(sf) + list(mf)
    if a.pairs:
        fnames += [f"{x}&{y}" for x in sf for y in mf]
    rows = []
    for j, sid in enumerate(ids):
        ts = time.time()
        g0 = df[df["sid"] == sid]
        tr = {c: g0[c].values for c in ("s", "t_in", "t_out", "dir", "px_in", "px_out", "w")}
        tr = {k: v.astype(np.int64) if k in ("s", "t_in", "t_out") else v for k, v in tr.items()}
        ok = np.isfinite(tr["px_in"]) & np.isfinite(tr["px_out"]) & (tr["px_in"] > 0) & (tr["px_out"] > 0)
        sig = np.maximum(tr["t_in"] - 1, 0)
        base = ok & U25[sig, tr["s"]]
        g = grp[tr["s"]]
        rng = np.random.default_rng(int(sid.split("~")[0], 16) % (2 ** 31) + 7)
        res = {f: {"id": sid, "filter": f} for f in fnames}
        for gname, gv in (("A", 0), ("B", 1)):
            m = base & (g == gv)
            sub = {k: v[m] for k, v in tr.items()}
            sets = [("", sub)]
            if gname == "A":
                Ug = U25 & (grp == gv)[None, :]
                sets.append(("RT", random_trades(sub, P, Ug, rng, shuffle_time=True)))
            for tag, x in sets:
                if len(x["s"]) == 0:
                    continue
                xs = x["s"].astype(np.int64)
                xsig = np.maximum(x["t_in"].astype(np.int64) - 1, 0)
                t, k, r, nb, w = expand(x, P, 0.001)
                ti_in = x["t_in"].astype(np.int64)
                tm = {f: v[xsig, xs] for f, v in sf.items()}
                tm.update({f: v[xsig] for f, v in mf.items()})
                for f in fnames:
                    if f == "none":
                        fm = np.ones(len(xs), bool)
                    elif "&" in f:
                        f1, f2 = f.split("&")
                        fm = tm[f1] & tm[f2]
                    else:
                        fm = tm[f]
                    st = port_stats(t, r, nb, w, fm[k], T, segs, costs=(0.001,) if tag else (0.001, 0.002),
                                    slots=not tag)
                    pre = tag + gname + "_"
                    for kk, v in st.items():
                        res[f][pre + kk] = v
                    if not tag:
                        for sn, a0, b0 in segs:
                            res[f][f"{gname}_n{sn}"] = int((fm & (ti_in >= a0) & (ti_in < b0)).sum())
        rows.extend(res.values())
        print(j, sid, len(g0), round(time.time() - ts, 1), "s", flush=True)
        if j % 5 == 4 or j == len(ids) - 1:
            pd.DataFrame(rows).to_csv(a.out, index=False)
    pd.DataFrame(rows).to_csv(a.out, index=False)
    print("done", len(ids), round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()

"""把轉換好的策略跑在 panel 上（全部股票 × 全部日期）。"""
import time as _time

import numpy as np

from .runtime import nan, Ring, Unsupported
from . import ta as TAm
from .broker import Broker
from .lib import tpart, DAY_MS


class Env:
    pass


class RT:
    pass


def load_panel(path="/tmp/panel/panel.npz", cols=None):
    z = np.load(path)
    d = {k: z[k] for k in z.files}
    return d


def run(src, meta, P, cols=None, t0=0, t1=None, conservative=True, verbose=False, trace=None, snap=None):
    """P: panel dict（O,H,L,C,V,dates）。cols：只跑部分股票（index 陣列）。回傳 (trades dict, info)。"""
    O, Hh, Lw, Cl, Vo = P["O"], P["H"], P["L"], P["C"], P["V"]
    if cols is not None:
        O, Hh, Lw, Cl, Vo = O[:, cols], Hh[:, cols], Lw[:, cols], Cl[:, cols], Vo[:, cols]
    T_, N = Cl.shape
    t1 = T_ if t1 is None else t1
    dates = P["dates"]
    tms = dates.astype("datetime64[ms]").astype(np.int64).astype(float)
    valid_all = ~(np.isnan(O) | np.isnan(Hh) | np.isnan(Lw) | np.isnan(Cl))
    lastbi = valid_all[t0:t1].sum(0) - 1

    rt = RT()
    rt.N = N
    rt.bi = np.zeros(N, np.int64)
    rt.pc = np.full(N, nan)
    rt.cur = {}
    rt.t = 0
    rt.tms = tms
    sa = meta["strategy"]
    S = Broker(rt, pyramiding=sa.get("pyramiding", 1) or 1, pooc=bool(sa.get("process_orders_on_close", False)),
               conservative=conservative, initial_capital=float(sa.get("initial_capital", 1e6) or 1e6),
               qty_type=sa.get("default_qty_type", "fixed"), qty_value=sa.get("default_qty_value", 1),
               has_order=bool(meta.get("has_order", False)), version=meta.get("ver", 5),
               snap=(not conservative) if snap is None else snap)
    env = Env()
    env.S = S
    env.V = {k: np.full(N, nan) for k in meta["vkeys"]}
    env.VI = {k: np.zeros(N, bool) for k in meta["varinit"]}
    env.Hs = {k: Ring(N, cap) for k, cap in meta["hist"].items()}
    T = []
    for f in meta["ta_sites"]:
        cls = TAm.TA_FUNCS.get(f) or TAm.STATEFUL_GLOBAL.get(f) or {"obv": TAm.obv}.get(f)
        if cls is None:
            raise Unsupported("ta." + f)
        T.append(cls(rt))
    env.T = T
    B = env.B = {}
    ns = {}
    exec(compile(src, "<pine>", "exec"), ns)
    step = ns["build"](env)
    tt = _time.time()
    yr = tpart("year", tms)
    mo = tpart("month", tms)
    dm = tpart("dayofmonth", tms)
    dw = tpart("dayofweek", tms)
    # 內建量能累計序列（ta.accdist/pvt/wad/nvi/pvi；語意對照 PineTS）
    acc_ = np.zeros(N); pvt_ = np.zeros(N); wad_ = np.zeros(N); nvi_ = np.ones(N); pvi_ = np.ones(N)
    pv_ = np.full(N, nan)
    for t in range(t0, t1):
        valid = valid_all[t]
        if not valid.any():
            continue
        rt.t = t
        o, h, l, c = O[t].astype(float), Hh[t].astype(float), Lw[t].astype(float), Cl[t].astype(float)
        v = np.nan_to_num(Vo[t].astype(float))
        rt.cur = dict(open=o, high=h, low=l, close=c, volume=v)
        B.update(rt.cur)
        B["hl2"] = (h + l) / 2
        B["hlc3"] = (h + l + c) / 3
        B["ohlc4"] = (o + h + l + c) / 4
        B["hlcc4"] = (h + l + 2 * c) / 4
        B["bar_index"] = rt.bi.astype(float)
        B["time"] = tms[t]
        B["time_close"] = tms[t] + DAY_MS
        B["time_tradingday"] = tms[t]
        B["timenow"] = tms[t1 - 1]
        B["year"], B["month"], B["dayofmonth"], B["dayofweek"] = yr[t], mo[t], dm[t], dw[t]
        B["weekofyear"] = float(tpart("weekofyear", tms[t]))
        B["hour"] = B["minute"] = B["second"] = 0.0
        B["last_bar_index"] = lastbi.astype(float)
        B["islast"] = rt.bi == lastbi
        B["isfirst"] = rt.bi == 0
        if True:  # 量能內建序列（便宜，每根都算）
            rng = h - l
            pc_ = rt.pc
            okb = valid & ~np.isnan(Vo[t])
            acc_ = np.where(okb, acc_ + np.where(rng != 0, ((c - l) - (h - c)) / np.where(rng != 0, rng, 1) * v, 0), acc_)
            okp = okb & ~np.isnan(pc_) & (pc_ != 0)
            pvt_ = np.where(okp, pvt_ + (c - pc_) / np.where(okp, pc_, 1) * v, pvt_)
            th, tl = np.fmax(h, pc_), np.fmin(l, pc_)
            mom = c - pc_
            gain = np.where(np.isnan(pc_), 0, np.where(mom > 0, c - tl, np.where(mom < 0, c - th, 0)))
            wad_ = np.where(valid, wad_ + gain, wad_)
            c1 = np.nan_to_num(pc_)
            v1 = np.nan_to_num(pv_)
            chg = (c - c1) / np.where(c1 != 0, c1, 1)
            okn = valid & (c != 0) & (c1 != 0)
            nvi_ = np.where(okn & (v < v1), nvi_ + chg * nvi_, nvi_)
            pvi_ = np.where(okn & (v > v1), pvi_ + chg * pvi_, pvi_)
            B["ta_accdist"], B["ta_pvt"], B["ta_wad"], B["ta_nvi"], B["ta_pvi"] = acc_, pvt_, wad_, nvi_, pvi_
            B["ta_iii"] = np.where(rng != 0, (2 * c - h - l) / np.where(rng != 0, rng, 1) * v, 0)
            B["ta_wvad"] = np.where(rng != 0, (c - o) / np.where(rng != 0, rng, 1) * v, 0)
            pv_ = np.where(valid, v, pv_)
        if S.snap:  # PineTS：撮合用的 K 線價格在最小跳動格上
            so, sh, sl, sc = (np.round(x / S.tick) * S.tick for x in (o, h, l, c))
            S.process_bar(t, so, sh, sl, sc, valid)
        else:
            S.process_bar(t, o, h, l, c, valid)
        step(valid)
        if trace is not None:
            for k in trace:
                x = env.V.get(k)
                trace[k].append(np.array(x, dtype=float).copy() if x is not None else None)
        S.after_script(t, np.round(c / S.tick) * S.tick if S.snap else c, valid)
        rt.pc = np.where(valid, c, rt.pc)
        rt.bi = rt.bi + valid
    tr = S.result()
    info = dict(seconds=_time.time() - tt, notes=sorted(S.notes), open_lots=int(S.n.sum()))
    va = valid_all[t0:t1]
    last_t = t0 + (va.shape[0] - 1 - np.argmax(va[::-1], 0))  # 各股最後一根有效 K 線
    last_px = Cl[last_t, np.arange(N)]
    info["open"] = S.open_result(last_t, last_px)
    return tr, info

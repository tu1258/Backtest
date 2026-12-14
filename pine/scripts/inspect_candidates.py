"""檢查候選策略有沒有假象（PROGRESS 2c）。

對每個策略（可帶原始碼改寫的變體）在整張 panel 上重跑，輸出：
  - A 組股票池（≥2,500 萬）等權組合：每年報酬 vs 同組等權持有、每天平均持股數
  - 對等權持有的 beta、年化 alpha、alpha t 值（前後段）
  - 只做多 / 只做空 兩條腿分開的 Sharpe
  - 「固定格數」組合：每個部位權重 = 1/max(當日持股數, K)，K = 全期每日持股數中位（避免「訊號少的日子權重過大」）
  - 每筆報酬分佈：持有天數分位、前 10 大交易、前 1% 交易佔總報酬比例
  - 進場成交型態：成交價 == 開盤價（跳空穿越或市價）vs 盤中觸價

用法：python pine/scripts/inspect_candidates.py --ids 84df397625,ab0b6c5667 --out pine/results/inspect_2c.md
     變體：--variant 84df397625:mkt   （把 entry 的 limit=open 拿掉 → 隔日開盤市價進場）
"""
import argparse
import json
import os
import re
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from pine.transpiler.compile import transpile  # noqa: E402
from pine.engine.run import run, load_panel  # noqa: E402
from pine.scripts.portfolio import daily_portfolio, perf, position_days  # noqa: E402
from pine.scripts.run_all import universe, groups, trade_returns  # noqa: E402

VARIANTS = {
    "mkt": lambda c: re.sub(r",\s*limit\s*=\s*open", "", c),           # 限價改市價（隔日開盤）
    "open": None,                                                      # 原碼，但期末未平倉部位以最後收盤價計入
}


def ew_bench(P, U25, grp, gv):
    A = P["A"].astype(np.float64)
    r = A[1:] / A[:-1] - 1
    m = U25[:-1] & np.isfinite(r) & (grp == gv)[None, :]
    return np.r_[0, np.where(m, np.clip(np.nan_to_num(r), -0.95, 5), 0).sum(1) / np.maximum(m.sum(1), 1)]


def capped_portfolio(tr, P, K, cost=0.001):
    T = P["C"].shape[0]
    t, _, r, w, nb = position_days(tr, P)
    r = r - cost * nb
    num = np.bincount(t, weights=w * r, minlength=T)
    den = np.bincount(t, weights=w, minlength=T)
    return num / np.maximum(den, K)


def ols(y, x):
    X = np.c_[np.ones_like(x), x]
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    s2 = (e @ e) / (len(y) - 2)
    se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
    return b[0] * 252, b[1], b[0] / se[0]


def inspect(sid, code, P, U25, grp, segs, years, L, mark_open=False):
    src, meta = transpile(code)
    tr, info = run(src, meta, P, conservative=True)
    if mark_open:  # 期末未平倉部位以最後收盤價計入（避免只看已平倉交易的偏差）
        op = info["open"]
        tr = {k: np.concatenate([tr[k], op[k].astype(tr[k].dtype)]) for k in tr}
    ok = np.isfinite(tr["px_in"]) & np.isfinite(tr["px_out"]) & (tr["px_in"] > 0) & (tr["px_out"] > 0)
    sig = np.maximum(tr["t_in"] - 1, 0)
    m = ok & U25[sig, tr["s"]] & (grp[tr["s"]] == 0)
    sub = {k: v[m] for k, v in tr.items()}
    ret, den = daily_portfolio(sub, P, cost=0.001)
    ew = ew_bench(P, U25, grp, 0)
    O = P["O"]
    L.append(f"- 交易（A 組、≥2,500 萬）：{m.sum():,} 筆；做空比例 {(sub['dir'] < 0).mean():.1%}；期末未平倉 {info['open_lots']}")
    # 組合
    row = []
    for sn, a, b in segs:
        pf, pe = perf(ret, a, b), perf(ew, a, b)
        al, be, tv = ols(ret[a:b], ew[a:b])
        row.append(f"{sn}: Sharpe {pf['sharpe']:.2f}（等權 {pe['sharpe']:.2f}）、CAGR {pf['cagr']:.1%}（等權 {pe['cagr']:.1%}）、"
                   f"MDD {pf['mdd']:.0%}、beta {be:.2f}、alpha {al:.1%}/年（t={tv:.1f}）")
    L.append("- 組合：" + "；".join(row))
    for nm, dm in (("只做多", sub["dir"] > 0), ("只做空", sub["dir"] < 0)):
        if dm.sum() == 0:
            continue
        rr, _ = daily_portfolio({k: v[dm] for k, v in sub.items()}, P, cost=0.001)
        L.append(f"- {nm}腿：" + "、".join(f"{sn} Sharpe {perf(rr, a, b)['sharpe']:.2f}" for sn, a, b in segs)
                 + f"（{dm.sum():,} 筆）")
    pos_days = den[segs[0][1]:segs[1][2]]
    cl = []
    for sn, a, b in segs:
        dd = den[a:b]
        K = max(1.0, float(np.median(dd[dd > 0])))  # 各段自己的中位持股數
        cp = capped_portfolio(sub, P, K)
        pf = perf(cp, a, b)
        cl.append(f"{sn} K={K:.0f} Sharpe {pf['sharpe']:.2f} CAGR {pf['cagr']:.1%} 平均投入 {np.mean(np.minimum(dd, K) / K):.0%}")
    L.append(f"- 每日持股數：中位 {np.median(pos_days):.0f}、5% 分位 {np.percentile(pos_days, 5):.0f}、95% 分位 "
             f"{np.percentile(pos_days, 95):.0f}；固定格數組合（每格 1/K，K=該段每日持股數中位，持股少時其餘放現金）：" + "；".join(cl))
    # 每年
    yl = []
    for y, a, b in years:
        rs, es = np.prod(1 + ret[a:b]) - 1, np.prod(1 + ew[a:b]) - 1
        yl.append(f"| {y} | {rs:+.1%} | {es:+.1%} | {rs - es:+.1%} | {np.mean(den[a:b]):.0f} |")
    L.append("\n| 年 | 策略 | 等權持有 | 差 | 平均持股數 |\n|---|---|---|---|---|")
    L.extend(yl)
    wins = sum(1 for y, a, b in years if np.prod(1 + ret[a:b]) > np.prod(1 + ew[a:b]))
    L.append(f"\n勝過等權持有的年數：{wins}/{len(years)}")
    # 每筆
    r = trade_returns(sub, P) - 0.002
    hold = sub["t_out"] - sub["t_in"]
    q = np.percentile(hold, [10, 25, 50, 75, 90, 99])
    L.append(f"- 持有天數分位 10/25/50/75/90/99%：{' / '.join(f'{x:.0f}' for x in q)}")
    rw = r * sub["w"]
    pos = rw[rw > 0].sum()
    top = np.sort(rw)[::-1]
    n1 = max(1, len(top) // 100)
    L.append(f"- 每筆平均（扣 0.2% 來回）{np.average(r, weights=sub['w']):+.3%}、中位 {np.median(r):+.2%}、勝率 {(r > 0).mean():.1%}；"
             f"前 1% 交易佔正報酬總和 {top[:n1].sum() / pos:.0%}，總和扣掉前 1% 後 {(rw.sum() - top[:n1].sum()) / sub['w'].sum():+.3%}/筆")
    ii = np.argsort(rw)[::-1][:10]
    d, tk = P["dates"], P["tick"]
    L.append("- 前 10 大交易：" + "；".join(
        f"{tk[sub['s'][i]]} {str(d[sub['t_in'][i]])[:10]}→{str(d[sub['t_out'][i]])[:10]} "
        f"{'多' if sub['dir'][i] > 0 else '空'} {r[i]:+.0%}" for i in ii))
    # 成交型態
    oi = O[sub["t_in"], sub["s"]]
    at_open = np.isclose(sub["px_in"], oi, rtol=1e-6)
    L.append(f"- 進場成交價 = 當日開盤：{at_open.mean():.1%}；其餘（盤中觸價）每筆平均 "
             f"{np.mean(r[~at_open]) if (~at_open).any() else np.nan:+.3%}、開盤成交每筆平均 "
             f"{np.mean(r[at_open]) if at_open.any() else np.nan:+.3%}")
    # 第一天報酬（當天進場 → 收盤）
    C = P["C"]
    d1 = C[sub["t_in"], sub["s"]] / sub["px_in"] - 1
    d1 = np.where(sub["dir"] > 0, d1, -d1)
    L.append(f"- 進場當天（進場價→收盤）平均 {np.nanmean(d1):+.3%}；之後到出場平均 {np.nanmean(r + 0.002 - d1):+.3%}")
    return ret


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--variant", default="", help="sid:variant,…")
    ap.add_argument("--strats", default="/tmp/pine/strats.json")
    ap.add_argument("--panel", default="/tmp/panel/panel.npz")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    S = {s["id"]: s for s in json.load(open(a.strats))}
    P = load_panel(a.panel)
    U25, _ = universe(P)
    grp = groups(P["tick"])
    d = P["dates"]
    T = len(d)
    i06, i16 = int(np.searchsorted(d, np.datetime64("2006-01-01"))), int(np.searchsorted(d, np.datetime64("2016-01-01")))
    segs = (("前段 2006–15", i06, i16), ("後段 2016–", i16, T - 1))
    yrs = d.astype("datetime64[Y]").astype(int) + 1970
    years = [(y, int(np.searchsorted(yrs, y)), int(np.searchsorted(yrs, y + 1))) for y in range(2006, 2027)]
    years[-1] = (2026, years[-1][1], T - 1)
    jobs = [(i, "") for i in a.ids.split(",") if i] + [tuple(x.split(":")) for x in a.variant.split(",") if x]
    L = ["# 候選策略假象檢查（A 組股票、≥2,500 萬股票池、單邊成本 0.1%）", ""]
    for sid, var in jobs:
        code = S[sid]["code"]
        if var and VARIANTS[var] is not None:
            new = VARIANTS[var](code)
            assert new != code, f"variant {var} did not change {sid}"
            code = new
        L.append(f"## {sid}{'（變體：' + var + '）' if var else ''} — {S[sid]['name'][:90]}")
        inspect(sid, code, P, U25, grp, segs, years, L, mark_open=(var == "open"))
        L.append("")
        print("done", sid, var, flush=True)
        open(a.out, "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

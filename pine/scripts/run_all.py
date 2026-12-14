"""全市場回測（PLAN 階段 4）。

對 verify_all.csv 中 status=pass 的策略，在整張 panel（全部股票 × 全部日期）上執行（conservative=True），
期末未平倉部位預設以該股最後一根收盤價計入（--closed-only 恢復舊行為）；另報固定格數組合 Sharpe（*_shK*），
輸出：
  - 交易紀錄 parquet（每筆：sid, s, t_in, t_out, dir, px_in, px_out, w；只存進場前一天在 ≥1,000 萬股票池內的交易）
    ——大檔，上傳 Release，不 commit。s/t_in/t_out 是 panel 的欄/列索引。
  - 每策略摘要 CSV（見 summarize()）

用法：
  python pine/scripts/run_all.py --verify pine/results/verify_all.csv --shard 0 --nshard 48 \
      --trades /tmp/out/trades_0.parquet --summary /tmp/out/summary_0.csv
  python pine/scripts/run_all.py --ids d0f954b888,ae5cfc695f ...   # 指定策略

報酬定義（每筆等權 1 單位，忽略策略自己的 qty 設定）：
  含股息：f = A/C（股息調整係數），long r = (px_out*f_out)/(px_in*f_in) - 1；short r = 1 - (px_out*f_out)/(px_in*f_in)
  （做空不計借券費；放空要付股息，所以也用含息報酬）。成本：單邊 c → 淨報酬 r - 2c。部分出場以 w 加權。
股票池（以進場前一天的資料判斷，避免偷看）：C ≥ 5、20 日平均成交額 ≥ 2,500 萬（另記 ≥ 1,000 萬）、已上市 ≥ 252 根。
  注意：C 是分割調整後價格，早年「之後大量分割的股票」調整價會偏低而被排除（輕微的未來資訊；對做多策略偏保守）。
組合：每組（A/B）把股票池內交易做成等權日報酬組合（portfolio.py），報 Sharpe/CAGR/MDD（成本 0.1%，另 0.2% 的 Sharpe）。
隨機對照：每個策略各產生一個同進場日/持有天數/方向、但股票隨機（R）或日期在同年內隨機（RT）的對照組合（random_control.py）。
股票分組：md5(代號) 的第一個位元組為偶數 → A（探索），奇數 → B（保留）。
時間分段：以進場日 2006-01-01～2015-12-31 為 P1、2016-01-01 以後為 P2（2005 年當暖機，不計入分段）。
"""
import argparse
import csv
import hashlib
import json
import os
import signal
import sys
import time
import traceback

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from pine.transpiler.compile import transpile  # noqa: E402
from pine.engine.run import run, load_panel  # noqa: E402
from pine.scripts.portfolio import daily_portfolio, perf  # noqa: E402
from pine.scripts.random_control import random_trades  # noqa: E402


class Timeout(Exception):
    pass


def _alarm(*_):
    raise Timeout()


def universe(P):
    """回傳 (U25, U10)：t 日收盤後已知的股票池遮罩（T×N bool）。"""
    C = P["C"].astype(np.float64)
    V = np.nan_to_num(P["V"].astype(np.float64))
    valid = ~np.isnan(C)
    dv = np.where(valid, C * V, 0.0)
    cs = np.cumsum(dv, 0)
    cn = np.cumsum(valid, 0)
    w = 20
    s20 = cs - np.vstack([np.zeros((w, cs.shape[1])), cs[:-w]])
    n20 = cn - np.vstack([np.zeros((w, cn.shape[1]), np.int64), cn[:-w]])
    adv = np.where(n20 >= 15, s20 / np.maximum(n20, 1), 0.0)
    base = valid & (np.nan_to_num(C) >= 5) & (cn >= 252)
    return base & (adv >= 25e6), base & (adv >= 10e6)


def groups(ticks):
    return np.array([hashlib.md5(t.encode()).digest()[0] % 2 for t in ticks], np.int8)  # 0=A, 1=B


def trade_returns(tr, P):
    """含股息報酬（未扣成本）。"""
    C, A = P["C"], P["A"]
    s, ti, to = tr["s"], tr["t_in"], tr["t_out"]
    fi = A[ti, s] / C[ti, s]
    fo = A[to, s] / C[to, s]
    fi = np.where(np.isfinite(fi), fi, 1.0)
    fo = np.where(np.isfinite(fo), fo, 1.0)
    g = (tr["px_out"] * fo) / (tr["px_in"] * fi)
    return np.where(tr["dir"] > 0, g - 1, 1 - g)


def seg_stats(r, w, hold, m):
    ww = w[m]
    n = float(ww.sum())
    if n <= 0:
        return dict(n=0, avg10=np.nan, avg20=np.nan, win=np.nan, hold=np.nan)
    rr = r[m]
    return dict(n=round(n, 2), avg10=float((ww * (rr - 0.002)).sum() / n), avg20=float((ww * (rr - 0.004)).sum() / n),
                win=float((ww * (rr - 0.002 > 0)).sum() / n), hold=float((ww * hold[m]).sum() / n))


def summarize(tr, P, U25, U10, grp, p1, p2):
    r = trade_returns(tr, P)
    ok = np.isfinite(r) & (tr["px_in"] > 0)
    w = np.where(ok, tr["w"], 0.0)
    r = np.where(ok, r, 0.0)
    hold = (tr["t_out"] - tr["t_in"]).astype(float)
    sig = np.maximum(tr["t_in"] - 1, 0)
    u25 = U25[sig, tr["s"]]
    u10 = U10[sig, tr["s"]]
    g = grp[tr["s"]]
    ti = tr["t_in"]
    P1 = (ti >= p1[0]) & (ti < p1[1])
    P2 = ti >= p2
    out = dict(n_all=round(float(w.sum()), 2), n_u10=round(float(w[u10].sum()), 2),
               short_frac=float((w * (tr["dir"] < 0)).sum() / max(w.sum(), 1e-9)),
               bad_px=int((~ok).sum()))
    for k, v in seg_stats(r, w, hold, u10).items():
        out["u10_" + k] = v
    for k, v in seg_stats(r, w, hold, u25).items():
        out["u25_" + k] = v
    for gname, gv in (("A", 0), ("B", 1)):
        for pname, pm in (("1", P1), ("2", P2)):
            st = seg_stats(r, w, hold, u25 & (g == gv) & pm)
            out[f"{gname}{pname}_n"] = st["n"]
            out[f"{gname}{pname}_avg10"] = st["avg10"]
            out[f"{gname}{pname}_win"] = st["win"]
    return out


def portfolio_stats(tr, P, U25, grp, p1, p2, seed):
    """等權組合日報酬的 Sharpe/CAGR/MDD（A、B 股票組 × 前後段），以及同分布的隨機對照（換股票 / 換日期）。"""
    T = P["C"].shape[0]
    ok = np.isfinite(tr["px_in"]) & np.isfinite(tr["px_out"]) & (tr["px_in"] > 0) & (tr["px_out"] > 0)
    sig = np.maximum(tr["t_in"] - 1, 0)
    base = ok & U25[sig, tr["s"]]
    g = grp[tr["s"]]
    rng = np.random.default_rng(seed)
    out = {}
    segs = (("1", p1[0], p1[1]), ("2", p2, T - 1))
    for gname, gv in (("A", 0), ("B", 1)):
        m = base & (g == gv)
        sub = {k: v[m] for k, v in tr.items()}
        ret, den = daily_portfolio(sub, P, cost=0.001)
        ret2, _ = daily_portfolio(sub, P, cost=0.002)
        for sn, a, b in segs:
            pf = perf(ret, a, b)
            out[f"{gname}_sh{sn}"] = pf["sharpe"]
            out[f"{gname}_cagr{sn}"] = pf["cagr"]
            out[f"{gname}_mdd{sn}"] = pf["mdd"]
            out[f"{gname}_sh{sn}_c20"] = perf(ret2, a, b)["sharpe"]
            out[f"{gname}_expo{sn}"] = float((den[a:b] > 0).mean())
            # 固定格數組合：每個部位 1/K（K = 該段每日持股數中位），持股少於 K 時其餘放現金
            # （避免「訊號少的日子少數部位權重過大」撐起 Sharpe）
            dd = den[a:b]
            K = max(1.0, float(np.median(dd[dd > 0]))) if (dd > 0).any() else 1.0
            out[f"{gname}_shK{sn}"] = perf(ret * den / np.maximum(den, K), a, b)["sharpe"]
        Ug = U25 & (grp == gv)[None, :]
        for tag, st in (("R", False), ("RT", True)):
            if gname == "B" and st:
                continue
            rt = random_trades(sub, P, Ug, rng, shuffle_time=st)
            rr, _ = daily_portfolio(rt, P, cost=0.001)
            for sn, a, b in segs:
                out[f"{tag}{gname}_sh{sn}"] = perf(rr, a, b)["sharpe"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", default=os.path.join(ROOT, "pine/results/verify_all.csv"))
    ap.add_argument("--strats", default="/tmp/pine/strats.json")
    ap.add_argument("--panel", default="/tmp/panel/panel.npz")
    ap.add_argument("--ids", default="")
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshard", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--trades", default="")
    ap.add_argument("--summary", required=True)
    ap.add_argument("--closed-only", action="store_true",
                    help="舊行為：只計已平倉交易（預設會把期末未平倉部位以該股最後收盤價計入）")
    ap.add_argument("--no-pooc", action="store_true",
                    help="把 process_orders_on_close=true 改成 false（收盤成交 → 下一根開盤成交），做敏感度測試")
    a = ap.parse_args()

    ver = {r["id"]: r for r in csv.DictReader(open(a.verify))}
    if a.ids:
        ids = a.ids.split(",")
    else:
        ids = sorted(i for i, r in ver.items() if r["status"] == "pass")
        ids = ids[a.shard::a.nshard]
    if a.limit:
        ids = ids[:a.limit]
    S = {s["id"]: s for s in json.load(open(a.strats))}
    P = load_panel(a.panel)
    U25, U10 = universe(P)
    grp = groups(P["tick"])
    d = P["dates"]
    p1 = (int(np.searchsorted(d, np.datetime64("2006-01-01"))), int(np.searchsorted(d, np.datetime64("2016-01-01"))))
    p2 = p1[1]
    print(f"{len(ids)} strategies; panel {P['C'].shape}", flush=True)

    rows, parts = [], []
    fields = None
    for k, sid in enumerate(ids):
        s = S.get(sid)
        row = dict(id=sid, name=(s or {}).get("name", "")[:120], status="ok", reason="", sec=0.0, open_lots=0)
        t0 = time.time()
        try:
            if s is None:
                raise KeyError("strategy not found")
            signal.signal(signal.SIGALRM, _alarm)
            signal.alarm(a.timeout)
            src, meta = transpile(s["code"])
            if a.no_pooc:
                row["pooc_orig"] = bool(meta["strategy"].get("process_orders_on_close", False))
                meta["strategy"]["process_orders_on_close"] = False
            tr, info = run(src, meta, P, conservative=True)
            signal.alarm(0)
            row["open_lots"] = info["open_lots"]
            if not a.closed_only and len(info["open"]["s"]):
                op = info["open"]
                tr = {k: np.concatenate([tr[k], op[k].astype(tr[k].dtype)]) for k in tr}
            row.update(summarize(tr, P, U25, U10, grp, p1, p2))
            row.update(portfolio_stats(tr, P, U25, grp, p1, p2, int(sid.split("~")[0], 16) % (2 ** 31)))
            if a.trades and len(tr["s"]):
                keep = U10[np.maximum(tr["t_in"] - 1, 0), tr["s"]]  # 只存股票池（≥1,000 萬）內的交易，縮小檔案
                tk = {k: v[keep] for k, v in tr.items()}
                parts.append(dict(sid=np.full(len(tk["s"]), sid), s=tk["s"].astype(np.int16),
                                  t_in=tk["t_in"].astype(np.int16), t_out=tk["t_out"].astype(np.int16),
                                  dir=tk["dir"].astype(np.int8), px_in=tk["px_in"].astype(np.float32),
                                  px_out=tk["px_out"].astype(np.float32), w=tk["w"].astype(np.float32)))
        except Timeout:
            row.update(status="timeout")
        except Exception as e:  # noqa: BLE001
            signal.alarm(0)
            row.update(status="error", reason=(type(e).__name__ + ": " + str(e))[:150])
            traceback.print_exc()
        row["sec"] = round(time.time() - t0, 1)
        rows.append(row)
        print(k, sid, row["status"], row["sec"], row.get("n_all"), row.get("u25_avg10"), flush=True)
        if True:  # 每個策略都寫一次（小檔，避免中斷時遺失）
            allk = []
            for r_ in rows:
                for kk in r_:
                    if kk not in allk:
                        allk.append(kk)
            with open(a.summary, "w", newline="") as f:
                wr = csv.DictWriter(f, fieldnames=allk)
                wr.writeheader()
                wr.writerows(rows)
    if a.trades and parts:
        import pyarrow as pa
        import pyarrow.parquet as pq
        cols = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        t = pa.table(cols)
        t = t.set_column(0, "sid", pa.array(cols["sid"]).dictionary_encode())
        pq.write_table(t, a.trades, compression="zstd")


if __name__ == "__main__":
    main()

"""轉換器驗證：同一段 Pine 程式，panel 引擎 vs PineTS，逐筆比對交易。

用法：python -m pine.verify.verify --n 100 [--offset 0] [--out pine/results/verify_v0.csv]
策略順序：v5/v6、非多週期，依 id 排序後用固定種子洗牌（每次一樣）。
每個策略用 5 檔股票（依策略 id 固定抽樣，從 2005 起資料完整的股票）。
比對：每筆交易的 (進場 bar, 出場 bar, 方向) 相同且進出場價誤差 ≤ max(0.011, 0.01%) 才算一致。
"""
import argparse
import collections
import signal
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from pine.transpiler.compile import transpile  # noqa: E402
from pine.engine.run import run, load_panel  # noqa: E402
from pine.engine.runtime import Unsupported  # noqa: E402

VDIR = os.path.join(ROOT, "pine", "verify")


def strategy_list(path="/tmp/pine/strats.json"):
    s = [x for x in json.load(open(path)) if x["ver"] in ("5", "6") and not x["mtf"]]
    s.sort(key=lambda x: x["id"])
    rng = np.random.default_rng(12345)
    rng.shuffle(s)
    return s


def stock_pool(P):
    C = P["C"]
    v = ~np.isnan(C)
    full = v[0] & (v.sum(0) >= 0.99 * (len(C) - 1))
    med = np.nanmedian(C, 0)
    dv = np.nanmedian(C * P["V"], 0)
    return np.where(full & (med > 5) & (dv > 2e7))[0]


def pick(pool, sid, k=5):
    h = int(hashlib.md5(sid.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(h)
    return np.sort(rng.choice(pool, k, replace=False))


def no_margin(code):
    """驗證時關掉 PineTS 的保證金模型（margin=0）與 slippage：本專案以每筆 1 單位資金計報酬，不模擬資金不足拒單/追繳。"""
    code = re.sub(r"\bmargin_(long|short)\s*=\s*[\w.]+\s*,?", "", code)
    code = re.sub(r"\bslippage\s*=\s*[\w.]+\s*,?", "", code)  # 成本由本專案統一計算
    return re.sub(r"^(\s*strategy\s*\(\s*(?:title\s*=\s*)?(\"[^\"]*\"|'[^']*'))",
                  r"\1, margin_long=0, margin_short=0", code, count=1, flags=re.M)


def run_pinets(code, P, cols, timeout=120):
    code = no_margin(code)
    dates = P["dates"].astype("datetime64[ms]").astype(np.int64)
    series = []
    for c in cols:
        v = ~np.isnan(P["C"][:, c])
        idx = np.where(v)[0]
        bars = [dict(open=float(P["O"][i, c]), high=float(P["H"][i, c]), low=float(P["L"][i, c]),
                     close=float(P["C"][i, c]), volume=float(np.nan_to_num(P["V"][i, c])), openTime=int(dates[i]))
                for i in idx]
        series.append(dict(tick=str(P["tick"][c]), bars=bars))
    with tempfile.TemporaryDirectory() as d:
        jp, op = os.path.join(d, "job.json"), os.path.join(d, "out.json")
        json.dump(dict(code=code, series=series), open(jp, "w"))
        try:
            r = subprocess.run(["node", "pinets_runner.mjs", jp, op], cwd=VDIR, capture_output=True, text=True,
                               timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "pinets timeout"
        if not os.path.exists(op):
            return None, "pinets crash: " + (r.stderr or "")[-200:]
        return json.load(open(op)), None


def compare(trp, out, P, cols, ptol=1e-4):
    tot_match = tot_max = n_py = n_ts = 0
    diffs = []
    for j, c in enumerate(cols):
        tk = str(P["tick"][c])
        o = out.get(tk)
        if not o or not o.get("ok"):
            return None, "pinets error: " + (o or {}).get("err", "missing")[:150]
        v = ~np.isnan(P["C"][:, c])
        bmap = np.cumsum(v) - 1
        sel = trp["s"] == j
        mine = sorted(zip(bmap[trp["t_in"][sel]].tolist(), bmap[trp["t_out"][sel]].tolist(),
                          trp["dir"][sel].tolist(), trp["px_in"][sel].tolist(), trp["px_out"][sel].tolist()))
        theirs = sorted((int(a), int(b), int(d), float(e), float(f)) for a, b, d, e, f, _ in o["trades"])
        pool = collections.defaultdict(list)
        for t in theirs:
            pool[t[:3]].append(t)
        m = 0
        for t in mine:
            cand = pool.get(t[:3])
            if cand:
                for k, u in enumerate(cand):
                    if abs(u[3] - t[3]) <= max(0.011, ptol * abs(t[3])) and abs(u[4] - t[4]) <= max(0.011, ptol * abs(t[4])):
                        m += 1
                        cand.pop(k)
                        break
        tot_match += m
        tot_max += max(len(mine), len(theirs))
        n_py += len(mine)
        n_ts += len(theirs)
        if m < max(len(mine), len(theirs)) and len(diffs) < 3:
            sm = set((a, b, d) for a, b, d, _, _ in mine)
            st = set((a, b, d) for a, b, d, _, _ in theirs)
            diffs.append(dict(tick=tk, py_only=sorted(sm - st)[:3], ts_only=sorted(st - sm)[:3]))
    rate = tot_match / tot_max if tot_max else None
    return dict(n_py=n_py, n_ts=n_ts, matched=tot_match, rate=rate, diffs=diffs), None


def _dump(out, rows, dpath, details):
    import csv
    if not rows:
        return
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    if dpath:
        json.dump(details, open(dpath, "w"), indent=1, default=str)


class _Timeout(Exception):
    pass


def _alarm(*_):
    raise _Timeout()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--out", default=os.path.join(ROOT, "pine", "results", "verify_v0.csv"))
    ap.add_argument("--details", default=None)
    ap.add_argument("--py-timeout", type=int, default=240, help="Python 端單一策略秒數上限")
    ap.add_argument("--ids", default="", help="逗號分隔的策略 id（或 @檔案，每行一個）；指定時忽略 --offset")
    ap.add_argument("--grep", default="", help="只取原始碼符合此正規表示式的策略")
    a = ap.parse_args()
    P = load_panel()
    pool = stock_pool(P)
    S = strategy_list()
    if a.ids:
        ids = open(a.ids[1:]).read().split() if a.ids.startswith("@") else a.ids.split(",")
        ids = set(x.strip() for x in ids if x.strip())
        S = [x for x in S if x["id"] in ids]
    if a.grep:
        S = [x for x in S if re.search(a.grep, x["code"])]
    S = S[:a.n] if a.ids or a.grep else S[a.offset:a.offset + a.n]
    rows = []
    details = {}
    t00 = time.time()
    for i, s in enumerate(S):
        r = dict(id=s["id"], name=s["name"][:80], status="", reason="", n_py=0, n_ts=0, rate="", sec=0)
        t0 = time.time()
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(60)
        try:
            src, meta = transpile(s["code"])
            signal.alarm(0)
        except Unsupported as e:
            signal.alarm(0)
            r.update(status="unsupported", reason=str(e)[:100])
            rows.append(r)
            continue
        except Exception as e:  # 轉換器 bug（含逾時）
            signal.alarm(0)
            r.update(status="transpile_error", reason=(type(e).__name__ + ": " + str(e))[:100])
            rows.append(r)
            continue
        cols = pick(pool, s["id"])
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(a.py_timeout)
        try:
            trp, info = run(src, meta, P, cols=cols, conservative=False)
            signal.alarm(0)
        except _Timeout:
            r.update(status="py_error", reason="python timeout")
            rows.append(r)
            continue
        except Unsupported as e:
            signal.alarm(0)
            r.update(status="unsupported", reason=str(e)[:100])
            rows.append(r)
            continue
        except Exception as e:
            signal.alarm(0)
            tb = traceback.format_exc().strip().split("\n")
            r.update(status="py_error", reason=(type(e).__name__ + ": " + str(e))[:80] + " @" + tb[-3].strip()[:60])
            rows.append(r)
            continue
        out, err = run_pinets(s["code"], P, cols)
        if err:
            r.update(status="pinets_error", reason=err[:100])
            rows.append(r)
            continue
        cmp_, err = compare(trp, out, P, cols)
        if err:
            r.update(status="pinets_error", reason=err[:100])
            rows.append(r)
            continue
        r.update(n_py=cmp_["n_py"], n_ts=cmp_["n_ts"], sec=round(time.time() - t0, 1))
        if cmp_["n_py"] == 0 and cmp_["n_ts"] == 0:
            r.update(status="no_trades")
        else:
            r.update(rate=round(cmp_["rate"], 4), status="pass" if cmp_["rate"] >= 0.95 else "fail")
            if info["notes"]:
                r["reason"] = ";".join(info["notes"])
        details[s["id"]] = cmp_["diffs"]
        rows.append(r)
        if (i + 1) % 10 == 0:
            _dump(a.out, rows, a.details, details)
        print(f"[{i + 1}/{len(S)}] {r['status']:12s} {r['rate']!s:6s} py={r['n_py']} ts={r['n_ts']} {r['sec']}s "
              f"{s['name'][:50]}", flush=True)
    _dump(a.out, rows, a.details, details)
    c = collections.Counter(r["status"] for r in rows)
    print("總計", dict(c), f"{time.time() - t00:.0f}s")
    rc = collections.Counter(r["reason"].split(" @")[0][:40] for r in rows if r["status"] in ("unsupported", "py_error", "transpile_error", "pinets_error"))
    for k, v in rc.most_common(25):
        print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()

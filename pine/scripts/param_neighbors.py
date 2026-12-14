"""參數鄰近測試（PLAN 第 3 節「參數鄰近不翻盤」）。

對指定策略，找出 input.int / input.float（或 input(數字)）的預設值，一次只改一個參數到 ±20%
（整數至少 ±1；名稱含 year/month/day/time/date 的跳過），產生變體策略後用 run_all.py 在全市場重跑，
輸出每個變體的 A/B 兩段 Sharpe（等權日組合與固定格數）。

用法：
  python pine/scripts/param_neighbors.py --ids 0a3ba81c81,65a01ec272 --out /tmp/out/neighbors.csv [--no-pooc]
變體 id 形式：<原 id>~<參數名>=<值>（原 id 本身也會重跑一次作為基準）。
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PAT = re.compile(
    r"^(\s*(?:var\s+)?(?:int\s+|float\s+)?(\w+)\s*=\s*input(?:\.(int|float))?\(\s*)"
    r"((?:title\s*=\s*\"[^\"]*\"\s*,\s*)?(?:defval\s*=\s*)?)(-?[0-9]+(?:\.[0-9]+)?)\b", re.M)
SKIP = re.compile(r"year|month|day|time|date|start|end", re.I)


def variants(code):
    out = []
    for m in PAT.finditer(code):
        name, kind, val = m.group(2), m.group(3), m.group(5)
        if SKIP.search(name):
            continue
        isint = kind == "int" or (kind is None and "." not in val)
        v = float(val)
        if isint:
            d = max(1, round(abs(v) * 0.2))
            news = [int(v) - d, int(v) + d]
            news = [n for n in news if n >= 1 or v < 1]
            news = [str(n) for n in news]
        else:
            news = [f"{v * 0.8:.6g}", f"{v * 1.2:.6g}"]
        a, b = m.start(5), m.end(5)
        for nv in news:
            out.append((f"{name}={nv}", code[:a] + nv + code[b:]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True)
    ap.add_argument("--strats", default="/tmp/pine/strats.json")
    ap.add_argument("--panel", default="/tmp/panel/panel.npz")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-pooc", action="store_true")
    a = ap.parse_args()
    S = {s["id"]: s for s in json.load(open(a.strats))}
    V, ids = [], []
    for sid in a.ids.split(","):
        s = S[sid]
        V.append(s)
        ids.append(sid)
        for tag, code in variants(s["code"]):
            vid = f"{sid}~{tag}"
            V.append(dict(s, id=vid, code=code))
            ids.append(vid)
    tmp = os.path.splitext(a.out)[0] + "_strats.json"
    json.dump(V, open(tmp, "w"))
    print(f"{len(ids)} runs: " + ", ".join(ids), flush=True)
    cmd = [sys.executable, os.path.join(ROOT, "pine/scripts/run_all.py"), "--strats", tmp, "--panel", a.panel,
           "--ids", ",".join(ids), "--summary", a.out]
    if a.no_pooc:
        cmd.append("--no-pooc")
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()

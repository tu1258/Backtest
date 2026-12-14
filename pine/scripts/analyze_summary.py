"""讀全市場回測摘要（bt_summary.csv），做 PLAN 第 3 節的統計控制，輸出 pine/results/stage4_overview.md 與 selection.csv。

用法：python pine/scripts/analyze_summary.py /tmp/out/bt_summary.csv [--panel /tmp/panel/panel.npz]

篩選（只看 A 股票組）：
  - A 前段、後段 Sharpe 都 > 0.5，且都 > 同期 A 組等權持有（股票池內每天等權）的 Sharpe
  - 扣 0.2% 成本後 A 兩段 Sharpe 仍 > 0
  - 隨機對照：每個策略都有一個同分布的隨機版（R=換股票、RT=換日期）。真實策略的 min(A 前段, A 後段) 要超過
    所有隨機版的 min(R 前段, R 後段) 的最大值（運氣上限）。
  - 最後才看 B 組（保留驗證）：B 兩段 Sharpe 都 > 0.5 且 > B 組等權持有。
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from pine.engine.run import load_panel  # noqa: E402
from pine.scripts.portfolio import perf  # noqa: E402
from pine.scripts.run_all import universe, groups  # noqa: E402


def benchmarks(P, univ=25):
    U25, U10 = universe(P)
    if univ == 10:
        U25 = U10
    grp = groups(P["tick"])
    A = P["A"].astype(np.float64)
    r = A[1:] / A[:-1] - 1
    d = P["dates"]
    T = len(d)
    p1 = (int(np.searchsorted(d, np.datetime64("2006-01-01"))), int(np.searchsorted(d, np.datetime64("2016-01-01"))))
    segs = {"1": (p1[0], p1[1]), "2": (p1[1], T - 1)}
    out = {}
    for gname, gv in (("A", 0), ("B", 1)):
        m = U25[:-1] & np.isfinite(r) & (grp == gv)[None, :]
        ew = np.r_[0, np.where(m, np.clip(np.nan_to_num(r), -0.95, 5), 0).sum(1) / np.maximum(m.sum(1), 1)]
        for sn, (a, b) in segs.items():
            out[f"EW_{gname}{sn}"] = perf(ew, a, b)
    q = P["qqq"].astype(np.float64)
    qr = np.nan_to_num(np.r_[0, q[1:] / q[:-1] - 1])
    for sn, (a, b) in segs.items():
        out[f"QQQ{sn}"] = perf(qr, a, b)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("summary")
    ap.add_argument("--panel", default="/tmp/panel/panel.npz")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "pine", "results"))
    a = ap.parse_args()
    d = pd.read_csv(a.summary)
    ok = d[d["status"] == "ok"].copy()
    bm = benchmarks(load_panel(a.panel))
    ew = {k: v["sharpe"] for k, v in bm.items()}
    ok["A_min"] = ok[["A_sh1", "A_sh2"]].min(axis=1, skipna=False)
    ok["RA_min"] = ok[["RA_sh1", "RA_sh2"]].min(axis=1, skipna=False)
    ok["RTA_min"] = ok[["RTA_sh1", "RTA_sh2"]].min(axis=1, skipna=False)
    ok["B_min"] = ok[["B_sh1", "B_sh2"]].min(axis=1, skipna=False)
    luck = float(np.nanmax(np.r_[ok["RA_min"].values, ok["RTA_min"].values]))
    luck_q99 = float(np.nanquantile(np.r_[ok["RA_min"].values, ok["RTA_min"].values], 0.99))
    c1 = (ok["A_sh1"] > 0.5) & (ok["A_sh2"] > 0.5) & (ok["A_sh1"] > ew["EW_A1"]) & (ok["A_sh2"] > ew["EW_A2"])
    c2 = c1 & (ok["A_sh1_c20"] > 0) & (ok["A_sh2_c20"] > 0)
    c3 = c2 & (ok["A_min"] > luck)
    c4 = c3 & (ok["B_sh1"] > 0.5) & (ok["B_sh2"] > 0.5) & (ok["B_sh1"] > ew["EW_B1"]) & (ok["B_sh2"] > ew["EW_B2"])
    ok["pass_A"] = c1
    ok["pass_cost"] = c2
    ok["pass_luck"] = c3
    ok["pass_B"] = c4
    # 替代運氣關卡（第 5 次執行加入）：R 對照保留了真實策略的進場日與方向（＝擇時資訊，不是純運氣），
    # 例如 0784669cd3 的 R 版 min Sharpe 1.16、真實版 -1.45。所以另報：運氣上限只用 RT（日期也打亂）的最大值，
    # 並要求真實策略比自己的 R、RT 對照都高 0.2 以上（選股與擇時都有貢獻）。
    luck_rt = float(np.nanmax(ok["RTA_min"].values))
    c3b = c2 & (ok["A_min"] > luck_rt) & (ok["A_min"] > ok["RA_min"] + 0.2) & (ok["A_min"] > ok["RTA_min"] + 0.2)
    c4b = c3b & (ok["B_sh1"] > 0.5) & (ok["B_sh2"] > 0.5) & (ok["B_sh1"] > ew["EW_B1"]) & (ok["B_sh2"] > ew["EW_B2"])
    ok["pass_luck_rt"] = c3b
    ok["pass_B_rt"] = c4b
    # 固定格數關卡（第 6 次執行加入）：組合改成每格 1/K（K=該段每日持股數中位、不足放現金）後 A 兩段仍 > 0.5。
    # 84df397625 等「訊號少的日子少數部位權重過大」撐起的 Sharpe 會在這裡掉下來。
    if "A_shK1" in ok.columns:
        c5 = (ok["A_shK1"] > 0.5) & (ok["A_shK2"] > 0.5)
        ok["pass_slots"] = c5
        ok["pass_all"] = c4b & c5 & (ok["B_shK1"] > 0.5) & (ok["B_shK2"] > 0.5)
    # 真實 vs 隨機：真實策略比自己的隨機對照好多少
    ok["edge_vs_R"] = ok["A_min"] - ok["RA_min"]
    cols = ["id", "name", "n_all", "short_frac", "u25_hold", "A_sh1", "A_sh2", "A_sh1_c20", "A_sh2_c20", "RA_sh1", "RA_sh2",
            "RTA_sh1", "RTA_sh2", "B_sh1", "B_sh2", "A_cagr1", "A_cagr2", "A_mdd1", "A_mdd2", "pass_A", "pass_cost",
            "pass_luck", "pass_B", "pass_luck_rt", "pass_B_rt"] + \
        [c for c in ("A_shK1", "A_shK2", "B_shK1", "B_shK2", "open_lots", "pass_slots", "pass_all") if c in ok.columns]
    sel = ok.sort_values("A_min", ascending=False)[cols]
    sel.head(200).to_csv(os.path.join(a.outdir, "selection_top200.csv"), index=False)
    L = ["# 階段 4 全市場回測總覽（自動產生）", ""]
    L.append(f"- 策略數：{len(d)}，成功 {len(ok)}，狀態分佈 {d['status'].value_counts().to_dict()}")
    L.append("- 基準（等權持有＝股票池內每天等權；QQQ）Sharpe：" +
             "、".join(f"{k} {v:.2f}" for k, v in ew.items()))
    L.append(f"- 隨機對照的 min(前段, 後段) Sharpe：最大 {luck:.2f}、99 分位 {luck_q99:.2f}")
    L.append(f"- 真實策略 A 組 min(前段, 後段) Sharpe：最大 {ok['A_min'].max():.2f}、99 分位 {ok['A_min'].quantile(0.99):.2f}、"
             f"中位 {ok['A_min'].median():.2f}；隨機版中位 {ok['RA_min'].median():.2f}")
    L.append(f"- 真實減自己的隨機版（A 組 min Sharpe）：中位 {ok['edge_vs_R'].median():+.3f}，> 0 的比例 {(ok['edge_vs_R'] > 0).mean():.0%}")
    L.append(f"- 通過：A 組兩段 > 0.5 且勝等權 {int(c1.sum())} → 扣 0.2% 成本仍正 {int(c2.sum())} → 超過運氣上限 {int(c3.sum())}"
             f" → B 組也成立 {int(c4.sum())}")
    L.append(f"- 替代運氣關卡（只用 RT 對照最大值 {luck_rt:.2f}，且比自己的 R/RT 對照高 0.2）：{int(c3b.sum())} → B 組也成立 {int(c4b.sum())}："
             + "、".join(ok.loc[c4b, "id"]))
    if "pass_slots" in ok.columns:
        L.append(f"- 固定格數組合（每格 1/K）A 兩段 > 0.5：{int(ok['pass_slots'].sum())}；與替代運氣關卡、B 組（含固定格數）全部通過："
                 f"{int(ok['pass_all'].sum())}：" + "、".join(ok.loc[ok["pass_all"], "id"]))
    L.append("")
    L.append("## A 組 min Sharpe 前 25 名")
    L.append("")
    L.append("| id | 名稱 | A前 | A後 | 隨機前 | 隨機後 | B前 | B後 | 做空比例 | 平均持有 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for _, r in sel.head(25).iterrows():
        L.append(f"| {r['id']} | {str(r['name'])[:50]} | {r['A_sh1']:.2f} | {r['A_sh2']:.2f} | {r['RA_sh1']:.2f} | "
                 f"{r['RA_sh2']:.2f} | {r['B_sh1']:.2f} | {r['B_sh2']:.2f} | {r['short_frac']:.2f} | {r['u25_hold']:.1f} |")
    open(os.path.join(a.outdir, "stage4_overview.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

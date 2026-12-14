"""讀 filter_overlay.csv（filter_overlay.py 的合併輸出），做濾網疊加後的統計控制，輸出 pine/results/filters_overview.md、
filters_pass.csv、filters_effect.csv。

關卡（只用 A 組挑選，B 組最後才看）：
  1. A 組前後段交易數都 ≥ 100；A 兩段 Sharpe > 0.5 且 > 同期等權持有；扣 0.2% 成本仍 > 0；固定格數 Sharpe 兩段 > 0.5
  2. 運氣上限：所有 (策略, 濾網) 的 RT 隨機對照（同樣濾網、日期與股票隨機）min(前,後) Sharpe 的最大值；
     真實的 A min 要超過它，且比自己的 RT 對照高 0.2
  3. B 組：兩段 Sharpe > 0.5 且 > B 組等權持有，固定格數兩段 > 0.5
另報：每個濾網對「所有策略」的平均效果（真實 vs 同濾網的隨機對照），用來分辨濾網是改善策略還是只是改善市況曝險。

用法：python pine/scripts/analyze_filters.py /tmp/fo/filter_overlay.csv [--panel /tmp/panel/panel.npz]
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from pine.engine.run import load_panel  # noqa: E402
from pine.scripts.analyze_summary import benchmarks  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("overlay")
    ap.add_argument("--panel", default="/tmp/panel/panel.npz")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "pine", "results"))
    ap.add_argument("--min_n", type=int, default=100)
    ap.add_argument("--univ", type=int, default=25, choices=(25, 10))
    ap.add_argument("--tag", default="", help="輸出檔名後綴，例如 _u10")
    a = ap.parse_args()
    d = pd.read_csv(a.overlay)
    bm = benchmarks(load_panel(a.panel), a.univ)
    ew = {k: v["sharpe"] for k, v in bm.items()}
    summ = pd.read_csv(os.path.join(ROOT, "pine/results/bt_summary.csv")).set_index("id")
    pooc = set()
    pp = os.path.join(ROOT, "pine/results/pooc_sensitivity.csv")
    if os.path.exists(pp):
        pooc = set(pd.read_csv(pp)["id"].astype(str))
    d["A_min"] = d[["A_sh1", "A_sh2"]].min(axis=1, skipna=False)
    d["RT_min"] = d[["RTA_sh1", "RTA_sh2"]].min(axis=1, skipna=False)
    d["B_min"] = d[["B_sh1", "B_sh2"]].min(axis=1, skipna=False)
    d["n_ok"] = (d["A_n1"] >= a.min_n) & (d["A_n2"] >= a.min_n)
    none = d[d["filter"] == "none"].set_index("id")
    f = d[d["filter"] != "none"].copy()
    f["A_min_none"] = f["id"].map(none["A_min"])
    f["RT_min_none"] = f["id"].map(none["RT_min"])
    f["dA"] = f["A_min"] - f["A_min_none"]
    f["dRT"] = f["RT_min"] - f["RT_min_none"]
    f["pooc"] = f["id"].isin(pooc)
    f["name"] = f["id"].map(summ["name"]).astype(str).str[:60]
    n_combo = int(len(f))
    n_strat = int(d["id"].nunique())
    c1 = f["n_ok"] & (f["A_sh1"] > 0.5) & (f["A_sh2"] > 0.5) & (f["A_sh1"] > ew["EW_A1"]) & (f["A_sh2"] > ew["EW_A2"])
    c1 &= (f["A_sh1_c20"] > 0) & (f["A_sh2_c20"] > 0) & (f["A_shK1"] > 0.5) & (f["A_shK2"] > 0.5)
    rt_pool = d.loc[d["n_ok"], "RT_min"]
    luck = float(np.nanmax(rt_pool.values))
    luck_q999 = float(np.nanquantile(rt_pool.values, 0.999))
    c2 = c1 & (f["A_min"] > luck) & (f["A_min"] > f["RT_min"] + 0.2)
    c3 = c2 & (f["B_sh1"] > 0.5) & (f["B_sh2"] > 0.5) & (f["B_sh1"] > ew["EW_B1"]) & (f["B_sh2"] > ew["EW_B2"]) & \
        (f["B_shK1"] > 0.5) & (f["B_shK2"] > 0.5)
    f["pass_A"], f["pass_luck"], f["pass_B"] = c1, c2, c3
    cols = ["id", "filter", "name", "pooc", "A_n1", "A_n2", "A_sh1", "A_sh2", "A_shK1", "A_shK2", "A_sh1_c20", "A_sh2_c20",
            "RTA_sh1", "RTA_sh2", "A_min_none", "B_sh1", "B_sh2", "B_shK1", "B_shK2", "pass_A", "pass_luck", "pass_B"]
    f.loc[c1, cols].sort_values("A_min" if False else "A_sh1", ascending=False).to_csv(
        os.path.join(a.outdir, "filters_pass" + a.tag + ".csv"), index=False)
    # 濾網的一般效果
    eff = f[f["n_ok"]].groupby("filter").agg(
        n=("id", "size"), dA_med=("dA", "median"), dRT_med=("dRT", "median"),
        better=("dA", lambda x: float((x > 0).mean())), pass_A=("pass_A", "sum"), pass_luck=("pass_luck", "sum"),
        pass_B=("pass_B", "sum")).reset_index()
    eff["edge_med"] = (f[f["n_ok"]].assign(e=lambda x: x["dA"] - x["dRT"]).groupby("filter")["e"].median().values)
    eff = eff.sort_values("dA_med", ascending=False)
    eff.to_csv(os.path.join(a.outdir, "filters_effect" + a.tag + ".csv"), index=False)
    L = [f"# 濾網／市況疊加總覽（自動產生，analyze_filters.py；股票池 ≥{a.univ}00 萬）", ""]
    L.append(f"- 策略 {n_strat} 個 × 濾網 {f['filter'].nunique()} 種（單層 {(~f['filter'].str.contains('&')).sum() // max(n_strat, 1)} 種） = 試過 {n_combo} 個組合"
             f"（交易數兩段都 ≥ {a.min_n} 的 {int(f['n_ok'].sum())} 個）。")
    L.append("- 基準 Sharpe：" + "、".join(f"{k} {v:.2f}" for k, v in ew.items()))
    L.append(f"- 運氣上限（同濾網的 RT 隨機對照 min(前,後) Sharpe，在所有組合中的最大值）：{luck:.2f}（99.9 分位 {luck_q999:.2f}）")
    L.append(f"- 關卡：A 組（兩段 > 0.5、勝等權、0.2% 成本、固定格數）{int(c1.sum())} 個組合"
             f"（{f.loc[c1, 'id'].nunique()} 個策略）→ 超過運氣上限且比自己的隨機對照高 0.2：{int(c2.sum())}"
             f"（{f.loc[c2, 'id'].nunique()} 個策略）→ B 組也成立：{int(c3.sum())}（{f.loc[c3, 'id'].nunique()} 個策略）")
    if c1.any():
        L.append(f"  - 通過 A 組關卡的組合中，收盤成交（pooc）策略占 {f.loc[c1, 'pooc'].mean():.0%}")
    L.append("")
    L.append("## 每個濾網的一般效果（所有策略的中位數）")
    L.append("")
    L.append("dA＝加濾網後 A 組 min(前,後) Sharpe 的變化；dRT＝同樣濾網套在隨機對照上的變化；"
             "edge＝dA − dRT（> 0 才代表濾網對策略本身有幫助，而不只是挑了好市況）。")
    L.append("")
    L.append("| 濾網 | 組合數 | dA 中位 | dRT 中位 | edge 中位 | 變好比例 | 過 A | 過運氣 | 過 B |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for _, r in eff[~eff["filter"].str.contains("&")].iterrows():
        L.append(f"| {r['filter']} | {r['n']} | {r['dA_med']:+.2f} | {r['dRT_med']:+.2f} | {r['edge_med']:+.2f} | "
                 f"{r['better']:.0%} | {int(r['pass_A'])} | {int(r['pass_luck'])} | {int(r['pass_B'])} |")
    pe = eff[eff["filter"].str.contains("&")]
    if len(pe):
        L.append("")
        L.append(f"兩層濾網（個股 × 市況/時間）{len(pe)} 種：edge 中位數最高的 5 種 " + "、".join(
            f"{r['filter']} {r['edge_med']:+.2f}" for _, r in pe.sort_values("edge_med", ascending=False).head(5).iterrows())
            + f"；edge 中位數 > 0 的比例 {(pe['edge_med'] > 0).mean():.0%}")
    L.append("")
    L.append("## 過運氣上限的組合（依 A min 排序，前 40）")
    L.append("")
    L.append("| id | 濾網 | 名稱 | pooc | A前 | A後 | 固定格數 A | RT前/後 | 無濾網 A min | B前 | B後 | 固定格數 B |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for _, r in f[c2].sort_values("A_min", ascending=False).head(40).iterrows():
        L.append(f"| {r['id']} | {r['filter']} | {r['name'][:40]} | {'是' if r['pooc'] else ''} | {r['A_sh1']:.2f} | "
                 f"{r['A_sh2']:.2f} | {r['A_shK1']:.2f}/{r['A_shK2']:.2f} | {r['RTA_sh1']:.2f}/{r['RTA_sh2']:.2f} | "
                 f"{r['A_min_none']:.2f} | {r['B_sh1']:.2f} | {r['B_sh2']:.2f} | {r['B_shK1']:.2f}/{r['B_shK2']:.2f} |")
    open(os.path.join(a.outdir, "filters_overview" + a.tag + ".md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

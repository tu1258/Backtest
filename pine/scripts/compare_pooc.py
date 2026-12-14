"""收盤成交（process_orders_on_close=true）敏感度：比較原版（當根收盤成交）與改成下一根開盤成交（run_all.py --no-pooc）。

用法：python pine/scripts/compare_pooc.py pine/results/bt_summary.csv /tmp/np/sum_a.csv /tmp/np/sum_b.csv
輸出：pine/results/pooc_sensitivity.csv、pooc_sensitivity.md
"""
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    base = pd.read_csv(sys.argv[1]).set_index("id")
    nxt = pd.concat([pd.read_csv(f) for f in sys.argv[2:]]).drop_duplicates("id").set_index("id")
    nxt = nxt[nxt["status"] == "ok"]
    cols = ["A_sh1", "A_sh2", "B_sh1", "B_sh2", "RA_sh1", "RA_sh2", "u25_avg10", "u25_hold", "short_frac"]
    rows = []
    for i in nxt.index:
        r = dict(id=i, name=str(base.loc[i, "name"])[:80])
        for c in cols:
            r[c + "_pooc"] = base.loc[i, c]
            r[c + "_next"] = nxt.loc[i, c]
        r["A_min_pooc"] = min(base.loc[i, "A_sh1"], base.loc[i, "A_sh2"])
        r["A_min_next"] = min(nxt.loc[i, "A_sh1"], nxt.loc[i, "A_sh2"])
        rows.append(r)
    d = pd.DataFrame(rows).sort_values("A_min_pooc", ascending=False)
    out = os.path.join(ROOT, "pine", "results")
    d.to_csv(os.path.join(out, "pooc_sensitivity.csv"), index=False)
    dd = d.dropna(subset=["A_min_pooc", "A_min_next"])
    diff = dd["A_min_next"] - dd["A_min_pooc"]
    L = ["# 收盤成交敏感度（自動產生）", "",
         f"- 收盤成交策略中已重跑 {len(d)} 個（兩段都有值 {len(dd)} 個）。",
         f"- 改成下一根開盤成交後，A 組 min(前段, 後段) Sharpe 變化：中位 {diff.median():+.2f}、平均 {diff.mean():+.2f}、"
         f"變差的比例 {(diff < 0).mean():.0%}。",
         "", "| id | 名稱 | A前 收盤 | A後 收盤 | A前 隔日開 | A後 隔日開 | B前 收盤→隔日開 | B後 收盤→隔日開 | 做空比例 | 持有 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in d.head(20).iterrows():
        L.append(f"| {r['id']} | {r['name'][4:44]} | {r['A_sh1_pooc']:.2f} | {r['A_sh2_pooc']:.2f} | {r['A_sh1_next']:.2f} | "
                 f"{r['A_sh2_next']:.2f} | {r['B_sh1_pooc']:.2f}→{r['B_sh1_next']:.2f} | {r['B_sh2_pooc']:.2f}→{r['B_sh2_next']:.2f} | "
                 f"{r['short_frac_pooc']:.2f} | {r['u25_hold_pooc']:.1f} |")
    open(os.path.join(out, "pooc_sensitivity.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

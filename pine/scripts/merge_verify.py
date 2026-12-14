"""合併 GitHub Actions 分片驗證結果：python pine/scripts/merge_verify.py <dir> <out.csv> <out_diffs.json>"""
import collections
import csv
import glob
import json
import sys

d, out, outd = sys.argv[1:4]
rows, diffs = [], {}
for f in sorted(glob.glob(f"{d}/**/part_*.csv", recursive=True)):
    rows += list(csv.DictReader(open(f)))
for f in sorted(glob.glob(f"{d}/**/part_*.json", recursive=True)):
    diffs.update(json.load(open(f)))
seen, uniq = set(), []
for r in rows:
    if r["id"] not in seen:
        seen.add(r["id"])
        uniq.append(r)
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(uniq[0].keys()))
    w.writeheader()
    w.writerows(uniq)
json.dump(diffs, open(outd, "w"), indent=1)
c = collections.Counter(r["status"] for r in uniq)
print(len(uniq), dict(c))

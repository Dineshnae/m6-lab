#!/usr/bin/env bash
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
set -euo pipefail
python3 - <<'PY'
import csv, json
rows = [[float(v) for v in r] for r in list(csv.reader(open("/app/input/section.csv")))[1:]]
cn = 0.0
for a, b in zip(rows, rows[1:]):
    cn += 0.5 * (b[0] - a[0]) * ((a[2] - a[1]) + (b[2] - b[1]))
json.dump({"cn": cn}, open("/app/output/result.json", "w"))
print("cn =", cn)
PY

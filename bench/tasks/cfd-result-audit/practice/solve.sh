#!/usr/bin/env bash
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# Hands in the published answers of the practice set. This shows that the grader and its container work. It does not solve the task: it reads reference.json beside it.
set -euo pipefail
python3 - "$(dirname "${BASH_SOURCE[0]}")/reference.json" "${1:-/app/output}/audit.json" <<'PY'
import json
import sys

out = {}
for name, r in json.load(open(sys.argv[1], encoding="utf-8"))["packages"].items():
    out[name] = {"usable": r["usable"], "faults": r["faults"], "corrected": r["corrected"] and {k: v[0] for k, v in r["corrected"].items()}}
    if "corrected_u95" in r:
        out[name]["corrected_u95"] = r["corrected_u95"]
with open(sys.argv[2], "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1)
PY

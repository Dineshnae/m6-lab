#!/usr/bin/env python3
"""Apply the rule of campaign/PLAN.md section 5 for faster pseudo-time stepping. Standard library only; runs on a machine.

  cfl_decide.py decide        compare the two test runs with the finished run; prints one line: use <init> <max> | keep
  cfl_decide.py apply <init> <max>   put the options into the make_args column of the lane table (cases not yet started)
"""
import csv
import json
import os
import shutil
import sys

RUNS = os.path.expanduser("~/m6/runs")
REF = f"{RUNS}/campaign/hisa_g2_m08395_a0306_tun"
TESTS = {"1.0": f"{RUNS}/dev_cfl/hisa_g2_m08395_a0306_cflA", "0.3": f"{RUNS}/dev_cfl/hisa_g2_m08395_a0306_cflB"}
TABLE = f"{RUNS}/campaign/prelane_cases.csv"


def load(d):
    try:
        with open(f"{d}/run_summary.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def decide():
    r = load(REF)
    a = r["coefficients_last"]
    out, best = dict(reference=dict(iterations=r["iterations"], **{k: a[k] for k in ("CL", "CD", "CMy")}), variants={}), None
    for init, d in TESTS.items():
        s = load(d)
        c = s.get("coefficients_last") or {}
        v = dict(status=s.get("status", "missing"), iterations=s.get("iterations"), **{k: c.get(k) for k in ("CL", "CD", "CMy")})
        if v["status"] == "converged":
            v["dCL_pct"] = 100 * (c["CL"] / a["CL"] - 1)
            v["dCD_counts"] = 1e4 * (c["CD"] - a["CD"])
            v["dCMy_pct"] = 100 * (c["CMy"] / a["CMy"] - 1)
            v["passes"] = abs(v["dCL_pct"]) <= 0.1 and abs(v["dCD_counts"]) <= 0.5 and abs(v["dCMy_pct"]) <= 0.2
            if v["passes"] and v["iterations"] <= 900 and (best is None or v["iterations"] < out["variants"][best]["iterations"]):
                best = init
        out["variants"][init] = v
    out["decision"] = f"use {best} 50" if best else "keep"
    with open(f"{RUNS}/campaign/cfl_decision.json", "w") as f:
        json.dump(out, f, indent=1)
    print(out["decision"])


def apply(init, top):
    with open(TABLE, newline="") as f:
        rows = list(csv.DictReader(f))
    n = 0
    for r in rows:
        if r["solver"] == "hisa" and r["block"] in ("C", "D", "E", "F", "G", "I", "J1", "J2") and "--cfl" not in r["make_args"]:
            r["make_args"] = f"{r['make_args']} --cfl-init {init} --cfl-max {top}".strip()
            n += 1
    shutil.copy(TABLE, TABLE + ".before_cfl")
    with open(TABLE + ".tmp", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(TABLE + ".tmp", TABLE)
    with open(f"{RUNS}/campaign/cfl_applied.json", "w") as f:              # prelane.py adds it to the private table
        json.dump(dict(make_args=f"--cfl-init {init} --cfl-max {top}"), f)
    print(f"{n} of {len(rows)} rows now use --cfl-init {init} --cfl-max {top}")


if __name__ == "__main__":
    decide() if sys.argv[1] == "decide" else apply(sys.argv[2], sys.argv[3])

#!/usr/bin/env python3
"""One row per finished HiSA run of this machine, read from the run folders: how it started, what it cost, how it ended.

    python3 campaign/runs_table.py > part.csv          on a machine; hidden runs are not listed, only counted on stderr
    python3 campaign/runs_table.py --scenario          only the labelled scenario runs (block S of campaign/PLAN.md), which are in no other list

campaign/collect_runs.sh joins the parts of both machines to campaign/runs.csv and campaign/runs_scenario.csv. Columns: job_hours is the sum of the wall times of all
solver jobs of the run, core_hours the sum of wall time times cores (one run went from 3 to 4 cores), both from the solver's own logs; where a run folder has no log, from the
queue's records or, last, from the summary of the last job. cores: the last job. counts is the acceptance rule of
surrogate/m6/RULES.md for g2 runs, and the monitor's word "converged" for the other grids. A scenario run never counts; there the column says "scenario".
"""
import csv
import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from m6lab.io import parse_case_id  # noqa: E402
from m6sur.own_dataset import judge  # noqa: E402

M6 = Path(os.path.expanduser("~/m6"))
COLS = ["run", "block", "grid", "cells", "mach", "alpha_deg", "reynolds", "re_length", "start", "start_from", "case_options", "cores", "solver_jobs",
        "iterations", "job_hours", "core_hours", "status", "counts", "CL", "CD", "CMy", "U_it_CL", "U_it_CD", "U_it_CMy", "y_plus_max"]


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}


def solver_jobs(d):
    """(wall time in seconds, cores) of every solver job of a run, from its logs log.hisa.0, log.hisa.1 and so on."""
    out = []
    for f in sorted(d.glob("log.hisa.*")):
        with open(f, "rb") as h:
            head = h.read(20000).decode(errors="replace")
            h.seek(max(0, os.path.getsize(f) - 200000))
            tail = h.read().decode(errors="replace")
        t, n = re.findall(r"ClockTime = ([\d.]+) s", tail), re.search(r"^nProcs\s*:\s*(\d+)", head, re.M)
        if t and n:
            out.append((float(t[-1]), int(n[1])))
    return out


def su2_scenario(d):
    """The row of a scenario run made with SU2, from its own summary."""
    s, q = load(d / "run_summary.json"), load(d / "case_meta.json")
    if not s:
        return None
    i, hours, last = parse_case_id(d.name), (s.get("wall_time_s") or 0) / 3600, {k: (v or {}).get("last") for k, v in (s.get("force_window") or {}).items() if isinstance(v, dict)}
    num = lambda v, f: "" if v is None else format(v, f)
    return {"run": d.name, "block": "S", "grid": i["grid_id"], "cells": (q.get("mesh_info") or {}).get("n_cells", ""), "mach": f"{i['mach']:.4f}", "alpha_deg": f"{i['alpha_deg']:.2f}", "reynolds": num((q.get("condition") or {}).get("re"), ".4g"), "re_length": "mean chord", "start": "cold", "case_options": "SST model, otherwise the frozen settings of SU2" if d.name.endswith("_sst") else "frozen settings of SU2",
            "cores": s.get("cores"), "solver_jobs": len(s.get("segments") or []), "iterations": s.get("iterations"), "job_hours": num(hours, ".2f"), "core_hours": num(hours * (s.get("cores") or 0), ".1f"),
            "status": s.get("status"), "counts": "scenario", "CL": num(last.get("CL"), ".5f"), "CD": num(last.get("CD"), ".6f"), "CMy": num(last.get("CMy"), ".6f")}


def main():
    scenario, table = "--scenario" in sys.argv[1:], {}
    for f in (M6 / "repo/campaign/cases.csv", M6 / "runs/campaign/prelane_cases.csv"):
        if f.is_file():
            table.update({r["case_id"]: r for r in csv.DictReader(open(f, newline=""))})
    w = csv.DictWriter(sys.stdout, COLS, lineterminator="\n")
    w.writeheader()
    for d in sorted((M6 / "runs/campaign").glob("hisa_g*")):
        s, c, start = load(d / "run_summary.json"), load(d / "conditions.json"), load(d / "prelane.json")
        if not s or not c or not re.fullmatch(r"hisa_g\d_m\d{5}_a\d{4}_scn(?:_[a-z]+)?" if scenario else r"hisa_g\d_m\d{5}_a\d{4}_(?!scn)[a-z]+", d.name):
            continue
        q, last, u = c["condition"], s.get("coefficients_last") or {}, (s.get("convergence") or {}).get("iterative_uncertainty") or {}
        logs = solver_jobs(d)
        jobs, hours = len(logs), sum(t for t, _ in logs) / 3600
        for f in [] if logs else glob.glob(f"{M6}/logs/pre_{d.name}_*.done"):
            pid = f[:-5] + ".pid"
            if os.path.exists(pid):
                jobs, hours = jobs + 1, hours + max(0.0, os.path.getmtime(f) - os.path.getmtime(pid)) / 3600
        if not jobs and s.get("run"):                                       # the first runs had other job names: their last job only
            jobs, hours = 1, (s["run"].get("wall_time_s") or 0) / 3600
        ok = judge(s, q["alpha_deg"])[0] if s.get("grid_id") == "g2" else s.get("status") == "converged"
        cores = (s.get("run") or {}).get("cores") or start.get("cores")
        num = lambda v, f: "" if v is None else format(v, f)
        w.writerow({"run": d.name, "block": table.get(d.name, {}).get("block", ""), "grid": s.get("grid_id"), "cells": s.get("n_cells"),
                    "mach": num(q["mach"], ".4f"), "alpha_deg": num(q["alpha_deg"], ".2f"), "reynolds": num(q.get("re"), ".4g"),
                    "re_length": {"root": "root chord", "mac": "mean chord"}.get(table.get(d.name, {}).get("re_length"), ""), "start": (s.get("start") or {}).get("type"), "start_from": (s.get("start") or {}).get("from") or "",
                    "case_options": start.get("make_args", ""), "cores": cores, "solver_jobs": jobs, "iterations": s.get("iterations"), "job_hours": num(hours, ".2f"),
                    "core_hours": num(sum(t * n for t, n in logs) / 3600 if logs else hours * (cores or 0), ".1f"), "status": s.get("status"), "counts": "scenario" if scenario else "yes" if ok else "no",
                    "CL": num(last.get("CL"), ".5f"), "CD": num(last.get("CD"), ".6f"), "CMy": num(last.get("CMy"), ".6f"),
                    **{f"U_it_{k}": num((u.get(k) or {}).get("U_it"), ".1e") for k in ("CL", "CD", "CMy")}, "y_plus_max": num((s.get("y_plus") or {}).get("max"), ".2f")})
    if scenario:
        w.writerows(r for r in map(su2_scenario, sorted((M6 / "runs/campaign").glob("su2_g*_scn*"))) if r)
        return
    n = len(glob.glob(f"{M6}/bench/hidden/runs/h??/run_summary.json"))
    print(f"hidden runs finished on this machine: {n}", file=sys.stderr)


if __name__ == "__main__":
    main()

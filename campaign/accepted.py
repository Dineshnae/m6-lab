#!/usr/bin/env python3
"""Which finished campaign runs count? Uses the project's one rule (src/m6sur/own_dataset.py, judge). Runs on a machine.

    python3 campaign/accepted.py [--all]        prints runs that do not count; --all prints every finished run

    python3 campaign/accepted.py --one <run folder>      exit code 0 if this run counts, 3 if not; prints nothing (used by the lanes)

Hidden runs (~/m6/bench/hidden/runs) are named by their label only, without condition and without results. The labelled scenario runs (block S of
campaign/PLAN.md) are listed for themselves: they are in neither number.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from m6sur.own_dataset import judge  # noqa: E402

M6 = Path(os.path.expanduser("~/m6"))
if "--one" in sys.argv:
    folder = Path(sys.argv[sys.argv.index("--one") + 1])
    ok = judge(json.loads((folder / "run_summary.json").read_text()), json.loads((folder / "conditions.json").read_text())["condition"]["alpha_deg"])[0]
    sys.exit(0 if ok else 3)
full = "--all" in sys.argv
good, bad, scenario = [], [], []
for hidden, folder in ((False, M6 / "runs/campaign"), (True, M6 / "bench/hidden/runs")):
    for d in sorted(folder.glob("*/run_summary.json") if folder.is_dir() else []):
        try:
            s, q = json.loads(d.read_text()), json.loads((d.parent / "conditions.json").read_text())["condition"]
        except (OSError, ValueError, KeyError):
            continue
        ok, how, why = judge(s, q["alpha_deg"], values=not hidden)
        if hidden:                                       # how a run was accepted would tell that its angle is below 0.5 deg
            how, why = ("counts", "") if ok else ("", "does not count")
        c = s.get("convergence") or {}
        name = "hidden " + d.parent.name[:3] if hidden else d.parent.name
        extra = "" if hidden else " it %s, last 500: CL %.1e CMy %.1e CD %.2f counts, residual_ok %s" % (
            s.get("iterations"), c.get("CL_window_range", float("nan")), c.get("CM_window_range", float("nan")), c.get("CD_window_range_counts", float("nan")), c.get("residual_ok"))
        (scenario if "_scn" in name else good if ok else bad).append(f"{name}: {how or why}{extra}")
print(len(good), "runs count,", len(bad), "do not;", len(scenario), "scenario runs besides")
print("\n".join(["NOT  " + x for x in bad] + (["ok   " + x for x in good] if full else []) + ["scn  " + x for x in scenario]))

#!/usr/bin/env python3
"""Makes the public record (data/cases/<case>/) of every finished public HiSA run of this machine; a record that is up to date is kept.

    python3 campaign/records.py [--out data/cases]        on a machine, from the project folder, in the Python environment

A run without run_summary.json is still being computed and is left alone. Hidden runs live in another folder and are never read.
Labelled scenario runs (block S of campaign/PLAN.md: ..._scn_<variant>, and those of SU2, which have no row in cases.csv) get a record too. The report,
the data set and the run totals keep them apart by their name.
Prints one line per new record and the list of names that failed. campaign/records.sh runs this on both machines and fetches the records.
"""
import argparse
import csv
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
M6 = Path(os.path.expanduser("~/m6"))
SU2_SCENARIO = ("su2_g2_m08372_a0606_scn", "su2_g2_m08372_a0606_scn_sst", "su2_g2_m08395_a0306_scn_sst")


def no_home(folder):
    """The record names folders as ~/m6/..., not with the home folder of this machine."""
    j = folder / "case.json"
    t = j.read_text(encoding="utf-8")
    if str(Path.home()) + "/" in t:
        times = j.stat().st_atime_ns, j.stat().st_mtime_ns
        j.write_text(t.replace(str(Path.home()) + "/", "~/"), encoding="utf-8")
        os.utime(j, ns=times)                                          # the time decides whether a record is up to date


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "data/cases")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    public = {r["case_id"] for r in csv.DictReader(open(ROOT / "campaign/cases.csv", newline="")) if r["visibility"] == "public"}
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    new = kept = 0
    failed = []
    for d in [*sorted((M6 / "runs/campaign").glob("hisa_g*")), *(M6 / "runs/campaign" / n for n in SU2_SCENARIO)]:
        s, su2 = d / "run_summary.json", d.name in SU2_SCENARIO
        if not s.is_file() or not su2 and (not re.fullmatch(r"hisa_g\d_m\d{5}_a\d{4}_(?:scn_)?[a-z]+", d.name) or d.name not in public):
            continue
        out, tmp = a.out / d.name, a.out / f".new_{d.name}"
        if (out / "case.json").is_file() and (out / "case.json").stat().st_mtime >= s.stat().st_mtime:
            no_home(out)
            kept += 1
            continue
        if tmp.exists():
            shutil.rmtree(tmp)
        grid, source = d.name.split("_")[1], d
        if su2:                                                        # SU2's own files first become a folder that m6lab can read (cfd/su2/NOTES.md)
            p = subprocess.run([sys.executable, str(M6 / "frozen/su2_v1/su2_to_case.py"), str(d), str(d / "record")], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
            source = d / "record" / d.name
            if p.returncode or not source.is_dir():
                failed.append(f"{d.name}: {(p.stderr or p.stdout).strip().splitlines()[-1:]}")
                continue
        p = subprocess.run([sys.executable, "-m", "m6lab", "case", "--case-dir", str(source), "--case-id", d.name, "--exp", str(ROOT / "data/exp/agard_ar138_m6.csv"),
                            "--grid", str(M6 / f"data/grids/{grid}/surface.npz"), "--out", str(tmp)],
                           env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        if p.returncode or not (tmp / "case.json").is_file():
            failed.append(f"{d.name}: {(p.stderr or p.stdout).strip().splitlines()[-1:] }")
            continue
        no_home(tmp)
        if out.exists():
            shutil.rmtree(out)
        tmp.rename(out)
        new += 1
        print("record", d.name, flush=True)
    print(f"{new} new, {kept} up to date, {len(failed)} failed")
    for f in failed:
        print("failed", f)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

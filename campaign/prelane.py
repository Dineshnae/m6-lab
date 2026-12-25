#!/usr/bin/env python3
"""Start campaign cases before the unattended runner is ready. Python standard library only; runs on a machine.

    prelane.py --cores 4 <case_id> [<case_id> ...]      cases of campaign/cases.csv, one after the other
    prelane.py --hidden --cores 4 <case_id> ...         hidden cases: run below ~/m6/bench/hidden, results not printed
    prelane.py --hidden --cores 4 h01 h02 ...           rows of the private table ~/m6/bench/hidden/cases_hidden.csv by number;
                                                        folder, job and log names carry the number only

Same case maker, same run script, same choice of the start (functions imported from runner.py), same run folder
(~/m6/runs/campaign/<case_id>). The runner adopts the finished folders later. One queue job per case, so other jobs get
their turn. A case that already has a run_summary.json with a usable status is skipped, unless it is "not_converged":
then it is continued. A mapped start is filled by campaign/index_map.py. A case that breaks down is repeated
once with a cold start and the frozen pseudo-time step (make_args dropped). Create ~/m6/runs/campaign/STOP_PRELANE to end every lane after its current case.
"""
import csv
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runner  # noqa: E402
from runner import LOGS, M6, M6Q, REPO, USABLE, choose_start, hisa_commands, now, read_json, time_dirs  # noqa: E402

runner.HISA = f"{M6}/frozen/hisa_v1"               # frozen copy of cfd/hisa, see campaign/PLAN.md section 5

HIDDEN = "--hidden" in sys.argv
PUBLIC_RUNS = f"{M6}/runs/campaign"
RUNS = f"{M6}/bench/hidden/runs" if HIDDEN else PUBLIC_RUNS
PRIVATE = f"{M6}/bench/hidden/cases_hidden.csv"
# Near zero lift the monitor's limits for CL and CMy, percentages of the mean, cannot be met. For alpha below 0.5 deg they are
# read as absolute ranges (surrogate/m6/RULES.md, section 1): such a run stops on CD and residual, then the lane checks the ranges.
LOW_ALPHA, LOW_CL, LOW_CMY, LOW_CD = 0.5, 2.7e-4, 9.5e-4, 0.5
LOW_ARGS = "--cl-tol 1e12 --cm-tol 1e12 --min-iter 1200"


def low(r):
    return abs(float(r["alpha_deg"])) < LOW_ALPHA


def settled(r, s, d):
    """True if the run needs no continuation. The g2 runs are the dataset and the tunnel tests: for them the one acceptance rule of
    surrogate/m6/RULES.md decides (status and iterative uncertainty), so a run that would be left out is continued once more."""
    if r["grid"] == "g2" and r["solver"] == "hisa" and s.get("status") in USABLE:
        p = subprocess.run([f"{M6}/venv/bin/python", f"{REPO}/campaign/accepted.py", "--one", d], capture_output=True, text=True, timeout=300)
        if p.returncode in (0, 3):
            return p.returncode == 0
        say(r["case_id"] if not HIDDEN else "hidden case", "acceptance check failed to run, own rule used")
    if s.get("status") == "limit_cycle" or (s.get("status") == "converged" and not low(r)):
        return True
    c = s.get("convergence") or {}
    small = lambda k, lim: c.get(k) is not None and c[k] <= lim
    return bool(low(r) and s.get("status") in USABLE and c.get("residual_ok") and small("CL_window_range", LOW_CL)
                and small("CM_window_range", LOW_CMY) and small("CD_window_range_counts", LOW_CD))


def longer(r, s):
    """The run options for a continuation. A run that the monitor calls converged but whose iterative uncertainty is above the limit needs a
    longer quiet stretch, because that estimate looks at the last fifth of the run: at least 1,000 more iterations."""
    args = r.get("run_args") or ""
    return dict(r, run_args=f"{args} --min-iter 1000".strip()) if s and s.get("status") == "converged" and "--min-iter" not in args else r


def say(*a):
    print(now(), *a, flush=True)


def rows():
    own = f"{PUBLIC_RUNS}/prelane_cases.csv"             # the table of the runner stays as it is
    with open(own if os.path.exists(own) else f"{REPO}/campaign/cases.csv", newline="") as f:
        out = {r["case_id"]: r for r in csv.DictReader(f)}
    if HIDDEN and os.path.exists(PRIVATE):
        with open(PRIVATE, newline="") as f:
            for k, r in enumerate(csv.DictReader(f), 1):
                if os.path.exists(f"{PUBLIC_RUNS}/cfl_applied.json") and "--cfl" not in r["make_args"]:
                    r["make_args"] = (r["make_args"] + " " + read_json(f"{PUBLIC_RUNS}/cfl_applied.json")["make_args"]).strip()
                out[f"h{k:02d}"] = r
    return out


def pool(table):
    out = []
    for cid, r in table.items():                         # a hidden case may start from a public one, never the reverse
        for d in {f"{RUNS}/{cid}", f"{PUBLIC_RUNS}/{cid}"}:
            s = read_json(f"{d}/run_summary.json")
            if s and s.get("status") in USABLE and any(os.path.exists(f"{d}/{t}/U") for t in time_dirs(d)[-1:]):
                out.append(dict(r, path=d))
    return out


def job(cid, cores, n, body):
    while any(os.path.exists(f"{LOGS}/pre_{cid}_{n}.{e}") for e in ("done", "tsp", "pid", "log")):
        n += 1                                           # a new name for every job, so that no log is lost
    name = f"pre_{cid}_{n}"
    if HIDDEN:                                           # the solver's last lines hold results: keep them in the private folder
        os.makedirs(f"{M6}/bench/hidden/jobs", exist_ok=True)
        body = f"exec > {M6}/bench/hidden/jobs/{name}.log 2>&1\n{body}"
    p = subprocess.run([M6Q, "submit", name, str(cores)], input=body, text=True, capture_output=True, timeout=600)
    if p.returncode:
        raise RuntimeError("queue: " + (p.stderr or p.stdout).strip()[:300])
    say(cid, "queued as", name)
    while not os.path.exists(f"{LOGS}/{name}.done"):
        time.sleep(5)
    return open(f"{LOGS}/{name}.done").read().strip()


def make(cid, r, typ, src, why, d, cores, safe=False):
    """Case folder with its start fields. False if the case cannot be made. safe: without the options of the table."""
    if safe:
        r = dict(r, make_args="")
    argv, _ = hisa_commands(r, typ, src["path"] if src else None, RUNS, cores)
    p = subprocess.run(argv, capture_output=True, text=True, timeout=1800)
    if p.returncode:
        say(cid, "case maker failed", "" if HIDDEN else p.stderr.strip()[-400:])
        return False
    made = p.stdout.strip().splitlines()[-1]
    if os.path.realpath(made) != os.path.realpath(d):
        os.rename(made, d)
    if typ == "mapped":
        p = subprocess.run([f"{M6}/venv/bin/python", f"{REPO}/campaign/index_map.py", d], capture_output=True, text=True, timeout=1800)
        with open(f"{d}/log.index_map", "w") as f:
            f.write(p.stdout + p.stderr)
        if p.returncode:
            say(cid, "index mapping failed", "" if HIDDEN else p.stderr.strip()[-300:])
            shutil.rmtree(d)
            return make(cid, r, "cold", None, "index mapping failed", d, cores, safe)
    say(cid, "start", typ, "" if HIDDEN else f"{src['case_id'] if src else '-'} {why}")
    with open(f"{d}/prelane.json", "w") as f:
        json.dump(dict(planned=r["start"], used=typ, make_args=r.get("make_args", ""), source=src["case_id"] if src else "", reason=why, cores=cores,
                       started_utc=now()), f, indent=1)
    return True


def main():
    a = sys.argv[1:]
    cores = int(a[a.index("--cores") + 1])
    ids = [x for k, x in enumerate(a) if not x.startswith("--") and (k == 0 or a[k - 1] != "--cores")]
    os.makedirs(RUNS, exist_ok=True)
    for cid in ids:
        if os.path.exists(f"{PUBLIC_RUNS}/STOP_PRELANE"):
            return say("STOP_PRELANE found, lane ends")
        table = rows()
        r = table.get(cid)
        if not r or (r["visibility"] == "hidden") != HIDDEN:
            say(cid, "is not in the table or has the other visibility, skipped")
            continue
        if low(r) and "--cl-tol" not in (r.get("run_args") or ""):
            r = dict(r, run_args=f"{r.get('run_args') or ''} {LOW_ARGS}".strip())
        d = f"{RUNS}/{cid}"
        s = read_json(f"{d}/run_summary.json")
        if s and settled(r, s, d):
            say(cid, "is finished already, skipped")
            continue
        failed = bool(s) and s.get("status") not in USABLE
        if failed:
            os.rename(d, f"{d}.failed{int(time.time())}")
            if not make(cid, r, "cold", None, "an earlier run broke down", d, cores, safe=True):
                continue
            s = None
        elif not s:
            if os.path.isdir(d):
                os.rename(d, f"{d}.partial{int(time.time())}")
            typ, src, why = choose_start(r, pool(table))
            if not make(cid, r, typ, src, why, d, cores):
                continue
        _, run = hisa_commands(r, "cold", None, "", cores)
        redone = failed
        for n in (1, 2, 3):                           # a case that hits its limit is continued once
            rc = job(cid, cores, n, f"cd {d} || exit 97\n[ -f run_summary.json ] && mv -f run_summary.json run_summary.prev.json\n{run(longer(r, s))}\n")
            q = read_json(f"{d}/run_summary.json") or {}
            c = q.get("coefficients_last") or {}
            say(cid, "exit", rc, q.get("status"), "it", q.get("iterations"), "s", (q.get("run") or {}).get("wall_time_s"),
                *([] if HIDDEN else ["CL", c.get("CL"), "CD", c.get("CD"), "CMy", c.get("CMy")]))
            if q.get("status") not in USABLE and n == 1 and not redone:
                if os.path.isdir(d):
                    os.rename(d, f"{d}.failed{int(time.time())}")
                if not make(cid, r, "cold", None, "the first run broke down", d, cores, safe=True):
                    break
                redone, s = True, None
            elif q.get("status") not in USABLE or settled(r, q, d) or n == (3 if redone else 2):
                break
            else:
                s = q
    say("lane finished")


if __name__ == "__main__":
    main()

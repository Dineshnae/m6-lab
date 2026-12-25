"""Planted cases and kill-and-restart for surrogate/m6 (independent check). Runs on machine 1 in ~/m6/runs/verify_sur_m6.

    python verify_m6_chain.py plant            planted datasets next to ds/: marked rows FIRST in the file, with fold numbers, and a typo split
    python verify_m6_chain.py run NAME [args]  run the pipeline (copy in code/) on dataset NAME, small networks
    python verify_m6_chain.py compare A B      everything fixed before an opening: same bytes?
    python verify_m6_chain.py kill NAME        same dataset as NAME's control, killed with SIGKILL at several places, then restarted to the end
    python verify_m6_chain.py swap             runs under a wrong name, wrong rows in the campaign table: does the build stop?
"""
import csv
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

V = Path("~/m6/runs/verify_sur_m6").expanduser()
CODE = V / "code"
IN = CODE / "campaign"
ENV = {**os.environ, "PYTHONPATH": str(CODE / "src"), "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
       "PYTHONDONTWRITEBYTECODE": "1", "MPLBACKEND": "Agg"}
NET = {"width": 32, "depth": 2, "n_freq": 16, "sigma": 0.5, "beta": 0.0, "points_per_case": 512, "batch": 1024, "epochs": 4, "lr": 0.003, "mirror": True, "threads": 1}


def rows(p):
    with open(p, newline="") as f:
        r = csv.DictReader(f)
        return list(r), r.fieldnames


def write(p, cols, rs):
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rs)


def plant():
    src, out = V / "ds", V / "ds_marked"
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(src, out)
    c, cols = rows(src / "cases.csv")
    l, lcols = rows(src / "loads.csv")
    tun = [r for r in c if r["split"] == "tunnel"]
    real = [i for i, r in enumerate(c) if r["split"] == "train"]
    mark = []
    # the real tunnel rows with marked values, a hidden-like row (split test), a row whose split is a typo: all with a fold number
    for k, (split, name) in enumerate([("tunnel", tun[0]["case_id"]), ("tunnel", tun[1]["case_id"]), ("test", "h_planted"), ("Train", "typo_planted")]):
        base = dict(tun[k % 2])
        base.update(case_id=name, split=split, mach="0.9999", alpha_deg=f"{40 + k}.00", fold=str(k), hull_vertex="1", design_order=str(1 + k))
        mark.append(base)
    cp, cf = np.load(src / "cp.npy"), np.load(src / "cf.npy")
    m = len(mark)
    write(out / "cases.csv", cols, mark + [c[i] for i in real])
    write(out / "loads.csv", lcols, [{**l[0], "case_id": r["case_id"], **{x: "777" for x in lcols[1:]}} for r in mark] + [l[i] for i in real])
    np.save(out / "cp.npy", np.concatenate([np.full((m, cp.shape[1]), 777, np.float32), cp[real]]))
    np.save(out / "cf.npy", np.concatenate([np.full((m, *cf.shape[1:]), 777, np.float32), cf[real]]))
    print("ds:", len(c), "rows; ds_marked:", m, "marked rows first, then", len(real), "training rows")


def config(name, ds, **kw):          # ds_open: the stand-in dataset of the builder (training runs play the tunnel tests), never the real tunnel runs
    home = V / "chain" / name
    home.mkdir(parents=True, exist_ok=True)
    (home / "nf.json").write_text(json.dumps({"seeds": [0, 1], "net": NET}))
    s = Path("~/m6/runs/sur_m6").expanduser()
    c = {"mode": "CHECK", "label": "independent check, not a result", "work": str(home / "work"), "out": str(home / "out"), "dataset": str(V / ds), "app": str(home / "app"),
         "tunnel_table": str(CODE / "data/exp/agard_ar138_m6.csv"), "design_hull": str(IN / "design_train.csv"), "grid_study": str(s / "from_m2/_grid"),
         "grid_record": str(Path("~/m6/data/grids/g2/grid.json").expanduser()), "models": ["nearest", "linear", "podgp", "nfield"], "curve": [10], "nf": str(home / "nf.json"), **({"hidden": str(V / "standin_hidden")} if ds == "ds_open" else {}), **kw}
    (home / "config.json").write_text(json.dumps(c))
    return home / "config.json"


def command(cfg, *args):
    return [sys.executable, str(CODE / "surrogate/m6/pipeline.py"), str(cfg), *args]


def fixed_state(name):
    """Hash of everything decided before a test set is opened."""
    w = V / "chain" / name / "work"
    files = [w / "calibration.json", *(w / "models").rglob("*.*"), *(w / "nf").rglob("weights.npz"), *(w / "units").rglob("*.npz"), *(w / "units_nf").rglob("*.npz")]
    h = {}
    for f in files:
        k = str(f.relative_to(w))
        h[k] = hashlib.sha256(f.read_bytes()).hexdigest()
    lock = json.loads((w / "LOCK.json").read_text())
    return h, lock


def scrub(o):
    """results.json without clock times and paths."""
    drop = {"created_utc", "utc", "timing", "seconds_per_epoch_median", "training_seconds_per_member", "folder", "config", "code_sha256", "fingerprint", "opened_utc", "settings_from"}
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items() if k not in drop}
    return [scrub(v) for v in o] if isinstance(o, list) else o


def compare(a, b):
    (x, k), (y, l) = fixed_state(a), fixed_state(b)
    print(f"{a} / {b}: {len(x)} and {len(y)} files; same names {set(x) == set(y)}; files that differ: {[n for n in x if y.get(n) != x[n]][:8]}")
    print("model hash equal:", k["models"][-1]["model_sha256"] == l["models"][-1]["model_sha256"], "| training data hash equal:",
          k["models"][-1]["training_data_sha256"] == l["models"][-1]["training_data_sha256"], "| selected:", k["models"][-1]["selected"], l["models"][-1]["selected"])
    r, s = (V / "chain" / n / "out/results.json" for n in (a, b))
    if r.exists() and s.exists():
        p, q = (scrub(json.loads(f.read_text())) for f in (r, s))
        for key in p:
            if json.dumps(p[key], sort_keys=True) != json.dumps(q.get(key), sort_keys=True):
                print("  results.json differs in:", key)
        print("  results.json keys compared:", len(p))


# places to kill: (text that must have appeared in the log, seconds to wait afterwards)
PLACES = [("podgp cv fold 4", 0.0), ("f3_s0:", 0.05), ("f1_s1:", 0.0), ("== fit", 0.4), ("== tunnel", 0.35), ("== results", 1.0), ("== export", 1.0)]


def kill(name, first="0", last="99"):
    ds = json.loads((V / "chain" / name / "config.json").read_text())["dataset"].rsplit("/", 1)[1]
    new = name + "_killed"
    if first == "0":
        shutil.rmtree(V / "chain" / new, ignore_errors=True)
    cfg, w = config(new, ds), V / "chain" / new / "work"
    redone = []

    def done_files():
        f = [*w.glob("units/view/*/*.json"), *w.glob("units_nf/*/view/*/*.json"), *w.glob("nf/*/f*_s*/metrics.json"), *w.glob("opened_*.json")]
        return {str(p.relative_to(w)): p.stat().st_mtime_ns for p in f if p.exists()}
    before = done_files()
    for text, wait in [*PLACES, (None, 0)][int(first):int(last)]:
        t0 = time.time()
        p = subprocess.Popen(command(cfg, "--procs", os.environ.get("PROCS", "1")), env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
        hit = False
        for line in p.stdout:
            if text and text in line:
                hit = True
                time.sleep(wait)
                os.killpg(p.pid, signal.SIGKILL)
                break
        p.stdout.close()
        code = p.wait()
        now = done_files()
        again = [k for k in before if now.get(k) != before[k]]
        redone += again
        print(f"kill at '{text}': reached {hit}, exit {code}, {time.time() - t0:.1f} s, finished pieces {len(before)} -> {len(now)}, pieces done again {again[:4]}", flush=True)
        before = now
    if not (w / "LOCK.json").exists():
        return
    lock = json.loads((w / "LOCK.json").read_text())
    print("openings:", [(o["set"], o["reason"]) for o in lock["openings"]], "| models:", len(lock["models"]), "| pieces done twice:", len(redone))


def swap():
    sys.path.insert(0, str(CODE / "src"))
    from m6sur import own_dataset as own
    grid, camp, m2 = Path("~/m6/data/grids/g2/surface.npz").expanduser(), Path("~/m6/runs/campaign").expanduser(), V / "m2"
    victim, thief, t = "hisa_g2_m08402_a0322_swp", m2 / "hisa_g2_m08386_a0206_tun", V / "swap"

    def go(label, edit_run=None, table=None, extra=()):
        shutil.rmtree(t, ignore_errors=True)
        (t / "runs").mkdir(parents=True)
        for d in [*camp.glob("hisa_g2_*"), *m2.glob("hisa_g2_*")]:
            if (d / "run_summary.json").exists() and not (t / "runs" / d.name).exists():
                os.symlink(d, t / "runs" / d.name)
        if edit_run:
            os.unlink(t / "runs" / victim)
            shutil.copytree(thief, t / "runs" / victim)
            edit_run(t / "runs" / victim)
        rs, cols = rows(IN / "cases.csv")
        if table:
            rs = table(rs)
        write(t / "cases.csv", cols, rs)
        try:
            i = own.build_public(t / "out", [t / "runs", *extra], IN / "design_train.csv", t / "cases.csv", CODE / "data/exp/agard_ar138_m6.csv", grid, allow_pending=True)
            print(f"{label}: BUILT {i['accepted']}")
            return i
        except BaseException as e:
            print(f"{label}: stopped, {type(e).__name__}: {str(e)[:150]}")

    def patch(**q):
        def f(d):
            c = json.loads((d / "conditions.json").read_text())
            c["condition"].update(q)
            (d / "conditions.json").write_text(json.dumps(c))
        return f
    own_c = json.loads((camp / victim / "conditions.json").read_text())["condition"]
    go("control")
    go("tunnel run under a training name", lambda d: None)
    go("same, Mach and alpha in conditions.json changed to the design", patch(mach=own_c["mach"], alpha_deg=own_c["alpha_deg"]))
    go("same, whole condition block replaced", patch(**own_c))
    one = lambda note, **q: lambda rs: rs + [{**next(r for r in rs if r["case_id"] == victim), "case_id": "hisa_g2_m07777_a0333_swp", "mach": "0.7777", "alpha_deg": "3.33", "note": note, **q}]
    go("extra table row 'training point 41'", table=one("training point 41"))
    go("extra table row 'training point 27'", table=one("training point 27"))
    go("extra table row 'hidden point 3'", table=one("hidden point 3"))
    go("tunnel test relabelled as a training point", table=lambda rs: [{**r, "note": "training point 27"} if r["note"] == "test 2565" else r for r in rs])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "run":
        name, ds = a[1], a[2]
        t = time.time()
        q = subprocess.run(command(config(name, ds), "--procs", "1", *a[3:]), env=ENV, capture_output=True, text=True)
        text = q.stdout + q.stderr
        print(name, "exit", q.returncode, f"{time.time() - t:.1f} s")
        print("\n".join(x for x in text.splitlines() if x.startswith(("==", "WAITING", "STOPPED", "LEFT", "Traceback", "croissant", "CHECK"))) if q.returncode == 0 else text[-2500:])
    else:
        {"plant": plant, "compare": compare, "kill": kill, "swap": swap}[a[0]](*a[1:])

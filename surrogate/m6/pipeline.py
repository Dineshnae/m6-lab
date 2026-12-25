"""One resumable command: dataset, folds, training, selection, calibration, one opening of each test set, export, cards.

    bash surrogate/m6/run_all.sh surrogate/m6/config.json [--time-limit 540] [--procs 2] [--until STEP] [--reopen SET "reason"]

exit code 0: done, or waiting for runs that are not finished (the last lines say so).  3: repeat the same command.  1: error.
Steps, in order: build view cv nf fit select lock tunnel hidden results export cards. Finished work is kept in `work` and reused.
The rules are in RULES.md. Everything up to `lock` reads the training view, a folder with training rows only; `tunnel` and
`hidden` are the only steps that read other runs, and only after LOCK.json holds the hash of the models.
"""
from __future__ import annotations

import argparse
import ast
import csv
import fcntl
import hashlib
import json
import math
import os
import resource
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO / "src")]

import scoring as S  # noqa: E402
from m6sur import conformal  # noqa: E402
from m6sur import evaluate as E  # noqa: E402
from m6sur import metrics as M  # noqa: E402
from m6sur import own_dataset as own  # noqa: E402
from m6sur.data import Dataset, hull_vertices, inside_hull  # noqa: E402
from m6sur.podgp import LoadsGP  # noqa: E402

STEPS = ("build", "view", "cv", "nf", "fit", "select", "lock", "tunnel", "hidden", "results", "export", "cards")
RULE = ("The neural field is the headline model only if it beats POD + GP on both field RMSE and shock-position error in "
        "cross-validation. Otherwise POD + GP is shipped and the negative result is reported.")
CONTROLS = ("nearest", "linear", "idw", "tps")            # nearest and linear are the controls of the plan, the others are extra
SECRET = Path("~/m6/bench/hidden").expanduser()
FINAL = (HERE, REPO / "app/data_m6", REPO / "app/data", REPO / "data/dataset", Path("~/m6/data/dataset").expanduser())
SRC = REPO / "src/m6sur"
NETWORK_CODE = [SRC / f"{n}.py" for n in ("nfield", "train_nf", "data")]          # makes the weights, beside settings, runs and fields
SCORING_CODE = [*(SRC / f"{n}.py" for n in ("metrics", "conformal", "evaluate", "data")), REPO / "src/m6lab/ref.py", HERE / "scoring.py"]


class Left(Exception):
    """Work is left: exit code 3."""


class Stop(Exception):
    """The run cannot go on; the message says why. Exit code 1."""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha_files(files):
    h = hashlib.sha256()
    for f in files:
        h.update(f"|{Path(f).name}|".encode() + Path(f).read_bytes())
    return h.hexdigest()


def logic_hash(files):
    """Hash of what Python files do. Comments, docstrings and layout do not count, so correcting one of them costs no training and no opening."""
    h = hashlib.sha256()
    for f in files:
        tree = ast.parse(Path(f).read_text(encoding="utf-8"))
        for q in ast.walk(tree):
            if isinstance(q, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(q, clean=False) is not None:
                del q.body[0]
        h.update(f"|{Path(f).name}|{ast.dump(tree)}".encode())
    return h.hexdigest()


def write_json(path, obj):
    tmp = Path(f"{path}.tmp")
    tmp.write_text(json.dumps(S.clean(obj), indent=1) + "\n", newline="\n")
    os.replace(tmp, path)


def subset_hash(ds, idx):
    """Hash of some rows of a dataset: conditions, fields, loads."""
    loads = {r["case_id"]: r for r in own._rows(ds.folder / "loads.csv")}
    h = hashlib.sha256()
    for i in idx:
        h.update(json.dumps([ds.case_ids[i], ds.X[i].tolist(), loads[ds.case_ids[i]]]).encode() + np.asarray(ds.Y[i]).tobytes())
    return h.hexdigest()


class DesignBench(E.Bench):
    """m6sur.evaluate on the training view. Learning-curve subsets are the first runs in design order (RULES.md section 8)."""

    def __init__(self, folder, runs, sizes=()):
        super().__init__(folder, runs)
        own.training_only(self.ds.folder)
        self.sizes, self.rank = sizes, np.array([int(r["design_order"]) for r in self.ds.rows])

    def subset(self, fit, size, seed):
        return fit if size is None or size >= len(fit) else np.sort(fit[np.argsort(self.rank[fit], kind="stable")[:size]])

    def units(self, final):
        folds = list(self.ds.cv())
        for n in (None, *self.sizes):
            for k, fit, val in folds:
                if n is None or n < len(fit):
                    yield "cv" if n is None else "curve", k, fit, val, n, 0


def _cv_worker(view, runs, sizes, model, limit):
    return E.compute(DesignBench(view, runs, sizes), {model: E.REGISTRY[model]}, time_limit=limit, stages=("cv", "curve"))[1]


class Pipeline:
    def __init__(self, config, procs=2, time_limit=math.inf, reopen=()):
        self.path = Path(config).resolve()
        self.c = c = json.loads(self.path.read_text())
        self.procs, self.limit, self.reopen, self.t0 = procs, time_limit, dict(reopen), time.time()
        self.real = c["mode"] == "real"
        self.work, self.out, self.dataset, self.app = (self.p(c[k]) for k in ("work", "out", "dataset", "app"))
        self.hidden = self.p(c["hidden"]) if c.get("hidden") else None
        self.guard()
        self.models = [m for m in c["models"] if m != "nfield"]
        self.sizes, self.view = tuple(c["curve"]), self.work / "view"
        for d in (self.work, self.out / "tables", self.out / "figures"):
            d.mkdir(parents=True, exist_ok=True)
        self.r, self.waiting, self.locked = {}, [], self.read_lock()
        self.fixed = {o["set"] for o in self.locked["openings"]} - set(self.reopen)       # sets that have been opened and stay as they are

    @staticmethod
    def p(x):
        q = Path(x).expanduser()
        return q if q.is_absolute() else REPO / q

    def guard(self):
        """A dry run never touches the hidden set or a final path; a real run never uses a stand-in."""
        paths = [p.resolve() for p in (self.work, self.out, self.dataset, self.app, *([self.hidden] if self.hidden else []))]
        if not self.real:
            for p in paths:
                if p.is_relative_to(SECRET.resolve()) or any(p == f.resolve() for f in FINAL):
                    raise Stop(f"a dry run must not use {p}")
        elif any("dry" in str(p) for p in paths):
            raise Stop("a real run must not use the folders of a dry run")

    def remaining(self):
        return self.limit - (time.time() - self.t0)

    @contextmanager
    def step(self, name):
        use = lambda: sum(getattr(resource.getrusage(w), k) for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
                          for k in ("ru_utime", "ru_stime"))
        print(f"== {name}  {now()}", flush=True)
        t, u, end = time.time(), use(), "done"
        try:
            yield
        except BaseException as e:
            end = "left" if isinstance(e, Left) else type(e).__name__
            raise
        finally:
            f = self.work / "timing.csv"
            head = not f.exists()
            with open(f, "a", newline="") as g:
                w = csv.writer(g, lineterminator="\n")
                if head:
                    w.writerow(["utc", "step", "wall_s", "cpu_s", "procs", "end"])
                w.writerow([now(), name, f"{time.time() - t:.2f}", f"{use() - u:.2f}", self.procs, end])

    def table(self, name, df):
        """tables/<name>.csv. The first column says whether the numbers are results."""
        d = df.copy()
        d.insert(0, "mode", self.c["mode"])
        d.to_csv(self.out / "tables" / f"{name}.csv", index=False, float_format="%.6g", lineterminator="\n")

    # ------------------------------------------------------------ before the opening
    def build(self):
        """After an opening nothing behind it is rebuilt (RULES.md section 3): the training runs once any set has been opened, the tunnel
        runs once their set has been opened. Run folders may change later; these results do not."""
        b = self.c.get("build")
        there = (self.dataset / "build.json").exists()
        if b and "tunnel" in self.fixed and there:
            print("the tunnel set has been opened: the dataset stays as it is")
        elif b:
            if own.sha(self.p(b["design"])) != b["design_sha256"]:
                raise Stop("the design file is not the recorded one (docs/plan/plans_recorded.txt)")
            try:
                own.build_public(self.dataset, [self.p(r) for r in b["runs"]], self.p(b["design"]), self.p(b["cases"]), self.p(b["tunnel"]),
                                 self.p(b["grid"]), self.c.get("folds"), True, b.get("given_up"), keep_training=bool(self.fixed) and there)
            except own.CheckError as e:
                raise Stop(f"dataset build stopped: {e}") from None
        info = json.loads((self.dataset / "build.json").read_text())
        self.r["dataset"] = info
        print({k: info[k] for k in ("accepted", "left_out", "pending", "folds")}, flush=True)
        if self.real and info["pending"]["train"]:
            raise Stop(f"{info['pending']['train']} training runs are not finished: wait, or name them with a reason under build.given_up")

    def views(self):
        self.ds = own.training_view(self.dataset, self.view)
        self.sizes = tuple(n for n in self.sizes if n < len(self.ds.rows))
        for n in self.sizes:
            own.training_view(self.dataset, self.work / f"view_n{n}", n)
        self.wing, self.X, self.Y = S.Wing(self.ds), self.ds.X, np.asarray(self.ds.Y)
        self.L = own_loads(self.ds)
        self.mesh = dict(self.ds.mesh, weights=self.ds.weights)

    def cv(self):
        """Nearest, linear, extra controls and POD + GP: all folds and the cross-validated learning curve."""
        args = [(self.view, self.work / "units", self.sizes, m, self.remaining() - 5) for m in self.models]
        if self.procs == 1:
            left = sum(_cv_worker(*a) for a in args)
        else:
            with ProcessPoolExecutor(self.procs, mp_context=get_context("spawn")) as pool:
                left = sum(f.result() for f in [pool.submit(_cv_worker, *a) for a in args])
        if left:
            raise Left(f"{left} cross-validation units are left")
        b = DesignBench(self.view, self.work / "units", self.sizes)
        self.units, _ = E.compute(b, {m: E.REGISTRY[m] for m in self.models}, stages=("cv", "curve"))
        self.oof = {m: self.read_oof(self.work / "units" / "view" / m) for m in self.models}

    def read_oof(self, folder):
        """(mean, sd) of every training run from the model that had not seen it."""
        m, s, seen = np.empty(self.Y.shape), np.empty(self.Y.shape), []
        for k in self.ds.folds:
            with np.load(folder / f"oof_f{k}_seed0.npz") as z:
                m[z["case"]], s[z["case"]] = z["mean"], z["sd"]
                seen += z["case"].tolist()
        if sorted(seen) != list(range(len(self.X))):
            raise Stop("the out-of-fold predictions do not cover every training run once")
        return m, s

    def nf_config(self, view, folds, name):
        """Config file for m6sur.train_nf. The output folder carries a hash of settings, runs and network code: if one of them changes, the
        networks are trained again, and old weights never run through new code."""
        base, ds, code = json.loads(self.p(self.c["nf"]).read_text()), own.training_only(view), logic_hash(NETWORK_CODE)
        net, seeds = {**base["net"], **self.c.get("nf_net", {})}, self.c.get("nf_seeds") or base["seeds"]
        h = hashlib.sha256(json.dumps([net, seeds, folds, code]).encode() + ds.X.tobytes() + np.asarray(ds.Y).tobytes()).hexdigest()[:12]
        d = self.work / "nf" / f"{name}_{h}"
        d.mkdir(parents=True, exist_ok=True)
        write_json(d / "config.json", {"dataset": str(view), "out": str(d), "folds": folds, "seeds": seeds, "net": net, "network_code_sha256": code})
        return d

    def nf(self):
        """Neural-field ensemble: members for every fold, for all training runs, and for the learning-curve subsets."""
        self.nf_dirs = {}
        if not self.c.get("nf"):
            print("no neural field in this configuration: the selection stays open")
            return
        jobs = {None: self.nf_config(self.view, [*self.ds.folds, -1], "cv")}
        jobs |= {n: self.nf_config(self.work / f"view_n{n}", [-1], f"n{n}") for n in self.sizes}
        for n, d in jobs.items():
            if not (d / "ensemble" / "weights.npz").exists():
                if self.remaining() < 40:
                    raise Left("neural-field members are left")
                cmd = [str(d / "config.json"), "--procs", str(self.procs)]
                if math.isfinite(self.limit):
                    cmd += ["--max-seconds", f"{self.remaining() - 15:.0f}"]
                if self.procs == 1:
                    from m6sur import train_nf
                    code = train_nf.main(cmd)
                else:
                    code = subprocess.run([sys.executable, "-m", "m6sur.train_nf", *cmd]).returncode
                if code == 3:
                    raise Left("neural-field members are left")
                if code:
                    raise Stop(f"neural-field training failed with exit code {code}")
        self.nf_dirs = jobs
        os.environ["M6_NF_CONFIG"] = str(jobs[None] / "config.json")
        runs = self.work / "units_nf" / jobs[None].name
        E.compute(DesignBench(self.view, runs), {"nfield": "m6sur.train_nf:Trained"}, stages=("cv",))
        self.oof["nfield"] = self.read_oof(runs / "view" / "nfield")

    def fit(self):
        """Final models on all training runs and on the learning-curve subsets, stored before any test run is read."""
        for n in (None, *self.sizes):
            ds = own.training_only(self.view if n is None else self.work / f"view_n{n}")
            L = own_loads(ds)
            sc = L.std(0)
            for m in self.models:
                d = self.model_dir(m, n)
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir(parents=True)
                E.model_class(E.REGISTRY[m])(seed=0).fit(ds.X, np.asarray(ds.Y), self.mesh).save(d / "field")
                self.loads_model(m).fit(ds.X, L / sc).save(d / "loads")
                write_json(d / "loads_scale.json", sc)

    def model_dir(self, m, n):
        return self.work / "models" / m / ("all" if n is None else f"n{n}")

    def loads_model(self, m):
        """Loads: Gaussian process for POD + GP and the neural field, the control's own interpolation for a control."""
        return LoadsGP(0) if m in ("podgp", "nfield") else E.model_class(E.REGISTRY[m])(seed=0)

    def predict(self, m, n, X):
        """(field mean, field sd, load mean, load sd) of a stored model."""
        if m == "nfield":
            from m6sur.nfield import NeuralFieldEnsemble
            field, d = NeuralFieldEnsemble().load(self.nf_dirs[n] / "ensemble"), self.model_dir("podgp", n)
        else:
            d = self.model_dir(m, n)
            field = E.model_class(E.REGISTRY[m])(seed=0).load(d / "field")
        sc = np.array(json.loads((d / "loads_scale.json").read_text()))
        a, b = self.loads_model(m).load(d / "loads").predict(X)
        return (*field.predict(X), a * sc, b * sc)

    def select(self):
        """Cross-validation tables, the fixed rule, and the calibration of every model from its out-of-fold residuals."""
        ds, X, Y = self.ds, self.X, self.Y
        edge, ref_mean, at = np.zeros(len(X), bool), np.zeros(Y.shape), {"places": self.wing.places, "X": X}
        for _, fit, val in ds.cv():
            edge[val], ref_mean[val] = ~inside_hull(X[val], X[fit]), Y[fit].mean(0)
        self.edge = edge
        runs, secs, loads, cv = [], [], [], {}
        self.cal, self.load_factors, worst = {}, {}, {}
        direct = {m: self.direct_loads(m) for m in self.models}
        if "nfield" in self.oof:
            direct["nfield"] = direct["podgp"]
        for m, (mean, sd) in self.oof.items():
            r, s = self.wing.score(ds.case_ids, X, Y, mean, sd, edge, ref_mean, model=m)
            self.cal[m] = {**conformal.calibrate(Y, mean, sd, ds.weights, **at), "runs": ds.case_ids,
                           "leave_one_out": conformal.leave_one_out_coverage(Y, mean, sd, ds.weights, **at)}
            self.load_factors[m] = S.load_factors(self.L, *direct[m])
            a = S.load_table(ds.case_ids, edge, self.L, *direct[m], self.load_factors[m], model=m, kind="direct")
            b = S.load_table(ds.case_ids, edge, self.wing.pressure_loads(X, Y), self.wing.pressure_loads(X, mean), model=m, kind="pressure part from field")
            cv[m] = {"field": S.summary(r, s), "stations": S.by_station(s), "loads": S.load_summary(a), "loads_from_field": S.load_summary(b)}
            runs, secs, loads = runs + [r], secs + [s], loads + [a, b]
        runs, secs = pd.concat(runs, ignore_index=True), pd.concat(secs, ignore_index=True)
        self.r["cv"] = {"n_runs": len(X), "n_edge": int(edge.sum()), "folds": len(ds.folds), "models": cv,
                        "region_area_share": self.wing.share}
        self.r["selection"] = sel = select({m: v["field"]["all"] for m, v in cv.items()})
        pairs = S.compare(runs, secs)
        self.r["cv"]["paired"] = pairs.to_dict("records")
        self.table("cv_runs", runs)
        self.table("cv_sections", secs)
        self.table("cv_loads", pd.concat(loads, ignore_index=True))
        self.table("cv_paired", pairs)
        self.selected = sel["selected"]
        self.r["calibration"] = {m: {**{k: v for k, v in c.items() if k not in ("scores_whole_field", "runs")}, "loads": self.load_factors[m]}
                                 for m, c in self.cal.items()}
        write_json(self.work / "calibration.json", {"selected": self.selected, "field": self.cal, "loads": self.load_factors})
        self.r["curve"] = {"cv": self.cv_curve()}
        print(json.dumps(S.clean({k: sel[k] for k in ("selected", "final", "values", "reason")}), indent=1), flush=True)

    def direct_loads(self, m):
        a, b = np.empty((len(self.X), 3)), np.empty((len(self.X), 3))
        where = {c: i for i, c in enumerate(self.ds.case_ids)}
        for u in self.units[m]:
            for r in u["loads"] if u["stage"] == "cv" else []:
                if r["kind"] == "direct":
                    a[where[r["case_id"]], E.LOADS.index(r["load"])], b[where[r["case_id"]], E.LOADS.index(r["load"])] = r["pred"], r["sd"]
        return a, b

    def cv_curve(self):
        """Errors against the number of fitting runs, inside cross-validation. A fit has at most n (1 - 1/folds) runs."""
        out = {}
        for m, units in self.units.items():
            by = {}
            for u in units:
                by.setdefault(u["info"]["n_fit"] if u["stage"] == "curve" else "all", []).append(u)
            out[m] = []
            for n, us in sorted(by.items(), key=lambda t: (t[0] == "all", t[0] if t[0] != "all" else 0)):
                q = E.summarise(pd.DataFrame([r for u in us for r in u["runs"]]), pd.DataFrame([r for u in us for r in u["sections"]]))
                d = [r for u in us for r in u["loads"] if r["kind"] == "direct"]
                out[m].append({"n_fit": n, "n_fit_largest": max(u["info"]["n_fit"] for u in us), "n_runs": q["n_runs"], **{k: q[k] for k in (
                    "rmse", "worst_rmse", "shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false")},
                    **{f"mae_{x}": float(np.mean([abs(r["pred"] - r["ref"]) for r in d if r["load"] == x])) for x in E.LOADS}})
        return out

    # ------------------------------------------------------------ lock and opening
    def code_hash(self):
        src = REPO / "src/m6sur"
        return sha_files([*(src / f"{n}.py" for n in ("data", "metrics", "conformal", "evaluate", "controls", "gp", "podgp", "nfield",
                                                      "train_nf", "own_dataset")), HERE / "pipeline.py", HERE / "scoring.py", self.path])

    def read_lock(self):
        """LOCK.json is kept in `out`, for readers, and in `work`. The one with more entries counts, so an old copy put in the place of
        the first, or an emptied work folder, does not hide an opening."""
        k = [json.loads(f.read_text()) for f in (self.out / "LOCK.json", self.work / "LOCK.json") if f.exists()]
        return max(k, key=lambda x: (len(x["openings"]), len(x["models"]))) if k else {
            "about": "Written before a test set is read. Every opening of a test set is listed; see RULES.md section 7.",
            "mode": self.c["mode"], "models": [], "openings": []}

    def same_code(self):
        """After an opening the scores of the set and the models stay as they are. If the code that scores or the code of the networks has changed
        since, new numbers beside them would follow another definition: then nothing is computed until the code is back or the set is scored
        again on purpose."""
        last = {o["set"]: o for o in self.locked["openings"] if o["set"] in self.fixed}
        for what, files in (("scoring", SCORING_CODE), ("network", NETWORK_CODE)):
            old = [k for k, o in last.items() if o.get(f"{what}_code_sha256") != logic_hash(files)]
            if old:
                which = old[0] if len(old) == 1 and not self.reopen else "both"
                raise Stop(f"the {what} code has changed since the {' and '.join(old)} {'set was' if len(old) == 1 else 'sets were'} opened (one of "
                           f"{', '.join(f.name for f in files)}). The stored scores do not compare with new numbers. Put the old code back, or score "
                           f"again: --reopen {which} \"reason\"; the reason is recorded")

    def write_lock(self):
        for d in (self.work, self.out):
            write_json(d / "LOCK.json", self.locked)

    def lock(self):
        """Fix the models, the selection and the calibration. LOCK.json is written before a test run is read."""
        files = sorted((self.work / "models").rglob("*.*")) + [f for d in self.nf_dirs.values() for f in (d / "ensemble" / "weights.npz",)]
        self.model_hash = hashlib.sha256((sha_files(files) + sha_files([self.work / "calibration.json"])).encode()).hexdigest()
        k = self.locked
        if not k["models"] or k["models"][-1]["model_sha256"] != self.model_hash:
            if k["openings"] and not self.reopen:
                raise Stop(f"the models differ from those scored on {k['openings'][-1]['utc']}. A test set may be opened once. To go on: "
                           "--reopen both \"reason\"; the reason is recorded")
            k["models"].append({"utc": now(), "selected": self.selected, "selection_final": self.r["selection"]["final"],
                                "model_sha256": self.model_hash, "code_sha256": self.code_hash(),
                                "training_data_sha256": subset_hash(self.ds, range(len(self.X))), "n_training_runs": len(self.X)})
        self.write_lock()

    def reuse(self, name, data_hash=None):
        """What was stored when the set was opened, if it was opened with these models (and this data) and is not to be scored again."""
        store, mine = self.work / f"opened_{name}.json", [o for o in self.locked["openings"] if o["set"] == name]
        if name not in self.fixed or mine[-1]["model_sha256"] != self.model_hash or not store.exists():
            return None
        if data_hash and mine[-1]["test_data_sha256"] != data_hash:
            return None
        old = json.loads(store.read_text())
        if old["opened_utc"] != mine[-1]["utc"]:
            return None
        print(f"{name}: opened on {mine[-1]['utc']}, stored scores are used", flush=True)
        return old

    def open_set(self, name, data_hash, n, score, **more):
        """Score a test set once. Another scoring needs --reopen with a reason, which is recorded."""
        k, reason = self.locked, self.reopen.get(name)
        mine = [o for o in k["openings"] if o["set"] == name]
        same = bool(mine) and mine[-1]["model_sha256"] == self.model_hash and mine[-1]["test_data_sha256"] == data_hash
        if mine and not same and not reason:
            raise Stop(f"the {name} set was opened on {mine[-1]['utc']} with other models or data. To score it again: --reopen {name} "
                       "\"reason\"; the reason is recorded")
        if reason or not same:
            k["openings"].append({"set": name, "utc": now(), "reason": reason if mine else "first opening", "n_runs": n,
                                  "model_sha256": self.model_hash, "test_data_sha256": data_hash, "code_sha256": self.code_hash(),
                                  "scoring_code_sha256": logic_hash(SCORING_CODE), "network_code_sha256": logic_hash(NETWORK_CODE)})
            self.write_lock()                          # before the first look at a field
            mine = [k["openings"][-1]]
        result = S.clean(score())
        write_json(self.work / f"opened_{name}.json", {"opened_utc": mine[-1]["utc"], "result": result, **more})
        return result

    def score_set(self, ids, X, Y, L, wing):
        """All stored models on one test set: full tables for the final models, a few numbers for the smaller ones."""
        out, runs, secs, loads, curve = {}, [], [], [], {}
        edge, ref_mean = ~inside_hull(X, self.X), self.Y.mean(0)
        fields = {}
        for m in self.oof:
            curve[m] = []
            for n in (*self.sizes, None):
                mean, sd, a, b = self.predict(m, n, X)
                r, s = wing.score(ids, X, Y, mean, sd, edge, ref_mean, model=m)
                f, d = S.summary(r, s), S.load_table(ids, edge, L, a, b, self.load_factors[m] if n is None else None, model=m, kind="direct")
                curve[m].append({"n_fit": n or len(self.X), **{k: f["all"][k] for k in (
                    "rmse", "worst_rmse", "shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false", "runs_with_shocks", "runs_with_matched_shocks")},
                    **{f"mae_{x}": float(d[d.load == x].error.abs().mean()) for x in E.LOADS}})
                if n is None:
                    p = S.load_table(ids, edge, wing.pressure_loads(X, Y), wing.pressure_loads(X, mean), model=m, kind="pressure part from field")
                    out[m] = {"field": f, "stations": S.by_station(s), "loads": S.load_summary(d), "loads_from_field": S.load_summary(p),
                              "coverage": S.coverage(Y, mean, sd, wing.w, self.cal[m], edge, wing.places, X)}
                    runs, secs, loads, fields[m] = runs + [r], secs + [s], loads + [d, p], (mean, sd)
        return ({"n_runs": len(ids), "n_edge": int(edge.sum()), "models": out, "curve": curve},
                pd.concat(runs, ignore_index=True), pd.concat(secs, ignore_index=True), pd.concat(loads, ignore_index=True), fields)

    def open_selection(self, name):
        """A test set is opened only after the rule has been applied to both candidates (RULES.md sections 5 and 7)."""
        if not self.r["selection"]["final"]:
            self.waiting.append(f"{name} set not opened: the neural field has not been scored, so the model is not selected")
        return not self.r["selection"]["final"]

    def tunnel(self):
        info = self.r["dataset"]
        if self.open_selection("tunnel"):
            return
        ds = Dataset(self.dataset)
        i = ds.tunnel_index
        old = self.reuse("tunnel", subset_hash(ds, i))
        if old and all((self.out / f"tables/tunnel_{n}.csv").exists() for n in ("runs", "sections", "loads", "taps")):
            self.r.setdefault("test", {})["tunnel"] = old["result"]
            return
        if info["pending"]["tunnel"]:
            self.waiting.append(f"tunnel set not opened: {info['pending']['tunnel']} runs are not finished")
            return
        if not len(i):
            self.waiting.append("tunnel set not opened: no run")
            return
        ids, X = [ds.case_ids[k] for k in i], ds.X[i]

        def score():
            Y, L = np.asarray(ds.Y[i]), own_loads(ds)[i]
            res, runs, secs, loads, fields = self.score_set(ids, X, Y, L, S.Wing(ds))
            res["paired"] = S.compare(runs, secs).to_dict("records")
            res["runs"] = runs[runs.model == self.selected][["case_id", "mach", "alpha_deg", "region", "rmse", "max_abs", "cov90"]].to_dict("records")
            mean, sd = fields[self.selected]
            tests = [ds.rows[k]["test"] for k in i]
            res["experiment"], taps = S.against_taps(ds, tests, {"CFD": Y, "surrogate": mean}, self.p(self.c["tunnel_table"]))
            self.table("tunnel_runs", runs)
            self.table("tunnel_sections", secs)
            self.table("tunnel_loads", loads)
            self.table("tunnel_taps", taps[["test", "section", "eta", "tap", "surface", "x_c_sharp", "cp", "CFD", "surrogate", "flag"]])
            np.savez(self.work / "tunnel_fields.npz", mean=mean.astype(np.float32), sd=sd.astype(np.float32), index=i)
            return res
        self.r.setdefault("test", {})["tunnel"] = self.open_set("tunnel", subset_hash(ds, i), len(i), score)

    def open_hidden(self):
        """Aggregate scores only. Scores per run stay below the hidden folder; an error prints its type and nothing else."""
        if not self.hidden or self.open_selection("hidden"):
            return
        old = self.reuse("hidden")                     # the hidden folder is not read again
        if old:
            self.r["hidden_counts"], self.r.setdefault("test", {})["hidden"] = old["counts"], old["result"]
            return
        try:
            b = self.c.get("build") or {}
            if b.get("hidden_runs"):
                n = own.build_hidden(self.hidden, [self.p(r) for r in b["hidden_runs"]], self.p(b["hidden_table"]), self.p(b["grid"]), self.dataset, True,
                                     b.get("given_up_hidden"), self.p(b["design"]))
            else:
                n = json.loads((self.hidden / "build.json").read_text())
                n = {"accepted": n["accepted"]["test"], "left_out": n["left_out"]["test"], "pending": n["pending"]["test"], "planned": n["planned"]["test"]}
            self.r["hidden_counts"] = n
            if n["pending"] or not n["accepted"]:
                self.waiting.append(f"hidden set not opened: {n['pending']} of {n['planned']} runs are not finished")
                return
            ds = Dataset(self.hidden)
            i = ds.test_index

            def score():
                res, runs, secs, loads, _ = self.score_set([ds.case_ids[k] for k in i], ds.X[i], np.asarray(ds.Y[i]), own_loads(ds)[i], S.Wing(ds))
                d = self.hidden / "scores"
                d.mkdir(mode=0o700, exist_ok=True)
                for name, t in (("runs", runs), ("sections", secs), ("loads", loads)):
                    t.to_csv(d / f"{name}.csv", index=False)
                return aggregate_only(S.clean(res))
            self.r.setdefault("test", {})["hidden"] = self.open_set("hidden", subset_hash(ds, i), len(i), score, counts=n)
        except Stop:
            raise
        except own.CheckError as e:                    # holds the neutral id and the name of the check
            raise Stop(f"hidden set: {e}") from None
        except Exception as e:
            raise Stop(f"hidden set: {type(e).__name__} (details are withheld)") from None

    # ------------------------------------------------------------ results
    def results(self):
        r, c = self.r, self.c
        for k, name in (("tunnel", "tunnel"), ("hidden", "hidden")):
            if k in r.get("test", {}):
                r["curve"][name] = r["test"][k].pop("curve")
        X = self.X
        r = {"mode": c["mode"], "banner": None if self.real else "DRY RUN. Stand-in data or incomplete runs. Not a result.", "label": c["label"],
             "created_utc": now(), "config": self.path.name, "code_sha256": self.code_hash(), "rule": RULE, "n_faces": self.Y.shape[1],
             "metrics": {"missed_shock_pct": 100 * M.MATCH_TOL, "near_shock_chord": S.NEAR, "slope_per_chord": M.SLOPE_MIN, "rise": M.RISE_MIN},
             "facts": facts(self.p(c["grid_study"]) / "hisa_g2_m08395_a0306_tun", self.p(c["grid_record"])),
             "envelope": envelope(X, self.p(c["design_hull"]) if c.get("design_hull") else None),
             "inputs": {"mach": [X[:, 0].min(), X[:, 0].max()], "alpha_deg": [X[:, 1].min(), X[:, 1].max()]},
             "neural_field": self.nf_facts(), "podgp": self.podgp_facts(), "grid_error": grid_error(self.p(c["grid_study"])),
             **r, "lock": self.locked, "waiting": self.waiting, "timing": timing(self.work / "timing.csv")}
        self.result = S.clean(r)
        write_json(self.out / "results.json", self.result)
        for name, t in summary_tables(self.result).items():
            self.table(name, t)
        self.table("timing", pd.DataFrame(self.result["timing"]))
        import figures
        for f in (self.out / "figures").glob("*.png"):
            f.unlink()
        figures.draw(self)

    def nf_facts(self):
        d = self.nf_dirs.get(None)
        if d is None:
            return None
        c = json.loads((d / "config.json").read_text())
        t = [json.loads(f.read_text()) for f in sorted(d.glob("f*_s*/run.json"))]
        return {"net": c["net"], "seeds": c["seeds"], "members_cv": len(self.ds.folds) * len(c["seeds"]), "members_final": len(c["seeds"]),
                "n_params": t[0]["n_params"], "seconds_per_epoch_median": float(np.median([x["seconds_per_epoch_median"] for x in t])),
                "training_seconds_per_member": float(np.median([x["training_seconds"] for x in t])),
                "points_per_epoch": int(np.median([x["points_per_epoch"] for x in t])), "settings_from": self.c["nf"]}

    def podgp_facts(self):
        return {"n_modes": int(E.model_class(E.REGISTRY["podgp"])(seed=0).load(self.model_dir("podgp", None) / "field").n_modes)}

    def export(self):
        """Files for the browser app, with the selected model: POD + GP as fitted (m6sur.export), or a compressed copy of the neural-field ensemble
        (m6sur.export_field), whose networks are too slow for a slider. The ensemble itself is written as ONNX beside its copy.

        Until the tunnel set has been opened the export reads the training view, so the app shows no tunnel-condition run either.
        """
        from m6sur import export as X

        note = "" if self.real else "DRY RUN on stand-in data or incomplete runs, not a result."
        if not self.r["selection"]["final"]:
            note = (note + " PROVISIONAL: the neural field has not been scored yet.").strip()
        source, shown = self.dataset if "tunnel" in self.r.get("test", {}) else self.view, "nfield" if self.selected == "nfield" else "podgp"
        to, more = (source, self.app, self.work / "export", self.c["label"]), {"tunnel": [self.p(self.c["tunnel_table"])], "note": note, "extra_reference": 60}
        if shown == "nfield":
            from m6sur import export_field
            from m6sur.nfield import NeuralFieldEnsemble, check_onnx, export_onnx
            e, d = NeuralFieldEnsemble().load(self.nf_dirs[None] / "ensemble"), self.model_dir("podgp", None)      # with the loads of predict()
            oof = {"case_ids": self.ds.case_ids, **dict(zip(("mean", "sd", "load_mean", "load_sd"), (*self.oof["nfield"], *self.direct_loads("podgp"))))}
            rep = export_field.export(*to, e, oof, self.loads_model("nfield").load(d / "loads"), np.array(json.loads((d / "loads_scale.json").read_text())), **more)
        else:
            rep = X.export(*to, **more)
        a, b = rep["cv"]["cp_rmse"], self.r["cv"]["models"][shown]["field"]["all"]["rmse"]
        if abs(a / b - 1) > 1e-4 or abs(rep["sd_factor"] / self.cal[shown]["sd_factor"] - 1) > 1e-4:
            raise Stop(f"the exported model ({shown}) does not have the cross-validation error or the calibration of this run")
        self.write_cfd(X, Dataset(source))
        par = {}
        for name, args in (("reference.json", [self.app]), ("60 random conditions", [self.app, self.work / "export/reference_extra.json"])):
            if shutil.which("node"):
                p = subprocess.run(["node", str(REPO / "tools/node_parity.mjs"), *map(str, args)], capture_output=True, text=True)
                par[name] = "passed" if p.returncode == 0 else "FAILED"
                print((p.stdout + p.stderr).strip()[-600:], flush=True)
            else:
                par[name] = "not run: node is not installed"
        self.result["export"] = {"folder": self.c["app"], "model": shown, "is_selected_model": self.selected == shown,
                                 "form": "compressed copy" if shown == "nfield" else "as fitted", "compression": rep.get("compression"), "parity": par,
                                 "bytes": rep["bytes"], "n_modes": rep["n_modes"], "quantisation": rep["quantisation"]["used"]}
        if shown == "nfield":
            export_onnx(e, self.app / "nfield.onnx")
            self.result["export"]["neural_field_onnx"] = check_onnx(e, self.app / "nfield.onnx", self.X[:5])
            write_json(self.app / "nfield_calibration.json", {k: v for k, v in self.cal["nfield"].items() if k not in ("scores_whole_field", "runs")})
        self.result["timing"] = S.clean(timing(self.work / "timing.csv"))
        write_json(self.out / "results.json", self.result)
        if "FAILED" in par.values():
            raise Stop("the browser model does not reproduce the Python model")
        self.page_results()

    def page_results(self):
        """surrogate_report.json: the comparison of the models, the test sets, the learning curve, the calibration and the worst case for the web page."""
        import page_data
        page_data.make(self)

    def write_cfd(self, X, ds):
        """cfd.json (app/README.md): Cp of the public runs in `ds` at the vertices of the app mesh."""
        F = X.RenderMesh(ds).fields(np.asarray(ds.Y))
        q = np.round(F / 1e-4)
        X.write_json(self.app / "cfd.json", {"note": None if self.real else "DRY RUN", "cases": [
            {"case_id": n, "mach": float(x[0]), "alpha_deg": float(x[1]), "cp": X.encode(v.astype(np.int16), "int16", scale=1e-4, offset=0)}
            for n, x, v in zip(ds.case_ids, ds.X, q)]})

    def cards(self):
        import make_cards
        make_cards.make(self.out, self.dataset, self.p(self.c["cards"]) if self.c.get("cards") else self.out)

    def run(self, until="cards"):
        last = STEPS.index(until)
        todo = dict(build=self.build, view=self.views, cv=self.cv, nf=self.nf, fit=self.fit, select=self.select, lock=self.lock,
                    tunnel=self.tunnel, hidden=self.open_hidden, results=self.results, export=self.export, cards=self.cards)
        with open(self.work / ".running", "w") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)          # ends with the process
            except OSError:
                raise Stop(f"another run is using {self.work}") from None
            self.same_code()
            for name in STEPS[:last + 1]:
                with self.step(name):
                    todo[name]()
        for w in self.waiting:
            print("WAITING:", w)
        print(f"{self.c['mode']}: finished up to step '{until}'", flush=True)


def own_loads(ds):
    t = {r["case_id"]: r for r in own._rows(ds.folder / "loads.csv")}
    return np.array([[float(t[c][k]) for k in E.LOADS] for c in ds.case_ids])


def select(v):
    """The rule of validation_plan section 6, applied to {model: numbers of all out-of-fold runs}."""
    keys = {"field RMSE": "rmse", "shock-position error": "shock_score_pct"}
    p, n = v["podgp"], v.get("nfield")
    better = {k: n is not None and n[c] is not None and p[c] is not None and n[c] < p[c] for k, c in keys.items()}
    win = n is not None and all(better.values())
    chosen = "nfield" if win else "podgp"
    if n is None:
        why = "The neural field has not been scored: POD + GP is provisional, the rule has not been applied."
    elif win:
        why = "The neural field has the lower field RMSE and the lower shock-position error, so it is selected."
    else:
        lost = [k for k in keys if not better[k]]
        why = f"The neural field does not beat POD + GP on {' and '.join(lost)}, so POD + GP is selected."
    ahead = {k: [m for m in CONTROLS if m in v and v[m][c] is not None and v[chosen][c] is not None and v[m][c] < v[chosen][c]] for k, c in keys.items()}
    return {"selected": chosen, "final": n is not None, "reason": why, "neural_field_better": better if n is not None else None,
            "values": {m: {k: v[m][c] for k, c in keys.items()} for m in v}, "controls_ahead_of_selected": ahead}


def aggregate_only(res):
    """What may leave the hidden folder: a list of allowed keys. No value of a single run (so no largest error), no name of a run.

    If only one run lies inside or outside the hull, its values would follow from the totals: then only the totals are given. Shock values rest on
    the runs with a shock, the error of matched shocks on the runs with a matched one. If that is a single run inside or outside the hull, both parts
    have None instead, because one part follows from the other and the total. The coverage near shocks is given for all runs only, and only if at
    least two of them have a shock.
    """
    split = min(res["n_edge"], res["n_runs"] - res["n_edge"]) != 1
    field = ("n_runs", "rmse", "mae", "shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false", "regions",
             "rmse_near_shocks", "rmse_away_from_shocks")
    shock = ("shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false", "rmse_near_shocks")
    load = ("n_runs", "mae", "hits_68.27", "hits_90", "hits_95")
    parts = lambda d: {g: v for g, v in d.items() if g == "all" or split}
    one = lambda *v: any(q["runs_with_shocks"] < 2 or q["runs_with_matched_shocks"] == 1 for q in v)
    take = lambda v, names, hide: {k: None if hide and k in shock else v[k] for k in names if k in v}

    def fields(d):
        inside_or_outside = one(*(v for g, v in d.items() if g != "all"))
        return {g: take(v, field, one(v) if g == "all" else inside_or_outside) for g, v in parts(d).items()}

    out = {"n_runs": res["n_runs"], "n_edge": res["n_edge"], "models": {}, "curve": {}}
    for m, v in res["models"].items():
        q = {"field": fields(v["field"]),
             "loads": {g: {n: {k: d[k] for k in load if k in d} for n, d in e.items()} for g, e in parts(v["loads"]).items()},
             "coverage": {}}
        for g, d in parts(v["coverage"]).items():
            q["coverage"][g] = {"n_runs": d["n_runs"], "whole_field": d["whole_field"], "pointwise": {
                k: {a: e[a] for a in ("coverage", "mean_width", *(["steep_coverage"] if "steep_coverage" in e else []),
                                      *(["shock_coverage", "shock_runs"] if g == "all" and e.get("shock_runs", 0) > 1 else []))}
                for k, e in d["pointwise"].items()}}
        out["models"][m] = q
    for m, rows in res["curve"].items():
        out["curve"][m] = [take(r, ("n_fit", "rmse", "shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false", *(f"mae_{x}" for x in E.LOADS)), one(r))
                           for r in rows]
    return out


def polygon_area(P):
    x, y = np.asarray(P, float).T
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def envelope(X, design=None):
    """Convex hull of the accepted training conditions, and its share of the area of the designed hull."""
    from scipy.spatial import ConvexHull
    hull = lambda P: P[ConvexHull((P - P.min(0)) / np.ptp(P, axis=0)).vertices]
    out = {"polygon": hull(X), "n_hull_points": int(hull_vertices(X).sum())}
    if design:
        D = np.array([[float(r["mach"]), float(r["alpha_deg"])] for r in own._rows(design)])
        out["share_of_designed_area"] = polygon_area(hull(X)) / polygon_area(hull(D))
        out["designed_polygon"] = hull(D)
    return out


def facts(run, grid_record):
    """Solver and grid facts for the cards: from the g2 run the sweep started from, and from the record of the grid."""
    c, s, g = (json.loads(p.read_text()) for p in (run / "conditions.json", run / "run_summary.json", grid_record))
    lines, q = g["lines_root_chord_units"], g["checkmesh"]
    return {**{k: c[k] for k in ("condition", "gas", "reference", "model", "numerics")}, "monitor": s["convergence"]["criteria"],
            "grid": {"family": g["family"], "cells": g["cells"], "wing_faces": g["wing_faces"], "wing_points": lines["wing_points"],
                     "around": lines["faces_around_section"], "along": lines["faces_along_span_incl_tip"], "layers": lines["nre"],
                     "first_node_um": 1e6 * g["first_cell_height_m"], "growth_median": g["wall_normal_growth"]["median"],
                     "far_field_root_chords": lines["farfield_distance"]["max"], "non_orthogonality_max_deg": q["max_non_orthogonality_deg"],
                     "severe_share_pct": 100 * q["faces_over_70_deg"] / g["internal_faces"], "skewness_max": q["max_skewness"]}}


def grid_error(folder):
    """Loads of the grid study and the change from g2 to the finer grids, read from the run summaries."""
    out = {}
    for cond in ("m08400_a0306_nasa", "m08395_a0306_tun"):
        g = {}
        for f in sorted(folder.glob(f"hisa_g?_{cond}/run_summary.json")):
            s = json.loads(f.read_text())
            q = json.loads(f.with_name("conditions.json").read_text())["condition"]
            g[f.parent.name.split("_")[1]] = {"mach": q["mach"], "alpha_deg": q["alpha_deg"], "re_million": q["re_mac_064607"] / 1e6,
                                              "status": s["status"], "iterations": s["iterations"], "n_cells": s.get("n_cells"),
                                              **{k: s["coefficients_last"][k] for k in E.LOADS}}
        d = {f"g2 - {k}": {**{x: g["g2"][x] - g[k][x] for x in E.LOADS}, "CD_counts": 1e4 * (g["g2"]["CD"] - g[k]["CD"]),
                           "CL_pct": 100 * (g["g2"]["CL"] / g[k]["CL"] - 1), "CMy_pct": 100 * (g["g2"]["CMy"] / g[k]["CMy"] - 1)}
             for k in g if k > "g2"} if "g2" in g else {}
        out[cond.split("_")[-1]] = {"runs": g, "difference": d}
    return out


def timing(path):
    t = pd.read_csv(path)
    t = t[t.step.isin(STEPS)]
    return [{"step": k, "calls": len(d), "wall_s": d.wall_s.sum(), "cpu_s": d.cpu_s.sum(), "longest_call_wall_s": d.wall_s.max(),
             "procs": int(d.procs.max())} for k, d in t.groupby("step", sort=False)]


def summary_tables(r):
    """Flat tables for people: one row per model (and region, station, load, size)."""
    t = {k: [] for k in ("summary", "regions", "stations", "loads", "coverage", "learning_curve")}
    sets = {"cross-validation": r["cv"], **{k: v for k, v in (r.get("test") or {}).items()}}
    for name, q in sets.items():
        for m, v in q["models"].items():
            for g, d in v["field"].items():
                t["summary"].append({"set": name, "model": m, "runs": g, **{k: x for k, x in d.items() if not isinstance(x, dict)}})
                t["regions"] += [{"set": name, "model": m, "runs": g, "region": k, "rmse": x} for k, x in [
                    ("whole wing", d["rmse"]), *d["regions"].items(), ("near shocks", d["rmse_near_shocks"]), ("away from shocks", d["rmse_away_from_shocks"])]]
            t["stations"] += [{"set": name, "model": m, **d} for d in v.get("stations", [])]
            for kind in ("loads", "loads_from_field"):
                for g, e in v.get(kind, {}).items():
                    t["loads"] += [{"set": name, "model": m, "kind": "direct" if kind == "loads" else "pressure part from field", "runs": g, "load": n, **d} for n, d in e.items()]
            for g, d in v.get("coverage", {}).items():
                t["coverage"] += [{"set": name, "model": m, "runs": g, "band": "pointwise", "level": k, "n_runs": d["n_runs"], **e} for k, e in d["pointwise"].items()]
                t["coverage"] += [{"set": name, "model": m, "runs": g, "band": "whole field", "level": k, "n_runs": d["n_runs"], **e} for k, e in d["whole_field"].items()]
    for name, q in r["curve"].items():
        t["learning_curve"] += [{"set": {"cv": "cross-validation"}.get(name, name), "model": m, **d} for m, rows in q.items() for d in rows]
    return {k: pd.DataFrame(v) for k, v in t.items() if v}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--time-limit", type=float, default=math.inf, help="seconds; stop in time and exit with 3")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--until", choices=STEPS, default="cards")
    ap.add_argument("--reopen", nargs=2, metavar=("SET", "REASON"), help="score tunnel, hidden or both again; the reason is recorded")
    a = ap.parse_args(argv)
    name, reason = a.reopen or ("both", "")
    if name not in ("tunnel", "hidden", "both") or a.reopen and not reason.strip():
        ap.error("--reopen needs tunnel, hidden or both, and a reason")
    reopen = {k: reason for k in ("tunnel", "hidden") if a.reopen and name in (k, "both")}
    try:
        Pipeline(a.config, a.procs, a.time_limit, reopen).run(a.until)
    except Left as e:
        print(f"LEFT: {e}. Repeat the same command.", flush=True)
        return 3
    except Stop as e:
        print(f"STOPPED: {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

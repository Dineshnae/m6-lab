"""Train neural-field members on a dataset folder. Resumable and deterministic.

    python -m m6sur.train_nf config.json [--procs 4] [--max-seconds 540] [--folds 0 1 ..] [--seeds 0 1 ..] [--threads 1]
                                         [--out DIR] [--set width=256 epochs=200 ..]
    exit code 0: ALL DONE.  3: members are left, repeat the same command.  Anything else: an error.

config.json: {"dataset": folder, "out": folder, "folds": [..], "seeds": [..], "inner_fold": null, "eval_every": 0,
"net": {fields of nfield.Config}}. A fold of -1 trains on all training runs. `inner_fold` removes a second fold from the
training runs and scores on that one: use it for tuning, so that the outer fold stays unseen.

Members are trained one after the other in <out>/f<fold>_s<seed>/. Finished members are skipped, an unfinished one
continues from its checkpoint. Without --max-seconds it runs to the end. --procs N starts N processes that share the list;
one process per core with threads 1 is faster than one process with N threads. Several jobs may share <out> as well: a member
in use is locked. A finished member whose settings, runs or fields differ from the present ones is an error, never reused.
Results repeat exactly for the same thread count, machine type and library versions. Test and tunnel runs are never read.

When every member of the config is finished, <out>/ensemble/ holds the model to ship: the members of fold -1 (trained on all
training runs) if the config lists that fold, otherwise all members.

Per member: run.json (settings, versions, times), log.csv (epoch, loss, seconds), model/ (NeuralFieldEnsemble folder with
one member), heldout.npz (runs, prediction), metrics.json. The epoch count is fixed in advance: no early stopping and no
choice of the best epoch on the held-out fold. `eval_every` only logs.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import platform
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import torch

from . import data as D
from . import metrics as MT
from . import nfield as NF
from .conformal import steep_mask

EXIT_LEFT = 3                   # as in evaluate.py: repeat the same command


def member_dir(out, seed, fold):
    return Path(out) / f"f{fold}_s{seed}"


def finished(out, seed, fold):
    return (member_dir(out, seed, fold) / "metrics.json").exists()


def score(geo, stations, X, Y, M):
    """Errors of held-out runs with the shared metrics, plus the error on and off the steepest 5 % of the area."""
    A = geo.weights / geo.weights.sum()
    f = MT.field_metrics(Y, M, A)
    steep, E2 = steep_mask(geo, Y), np.square(np.asarray(Y, float) - M)
    rows = [MT.compare_shocks(a, b) for x, y, m in zip(X, Y, M)
            for a, b in zip(stations.shocks(y, x[0]), stations.shocks(m, x[0]))]
    return {**{k: float(v) for k, v in MT.pooled(f).items()}, "rmse_runs": f["rmse"].tolist(), "max_abs": float(f["max_abs"].max()),
            "rmse_steep": float(np.sqrt((E2 * steep @ A).sum() / (steep @ A).sum())),
            "rmse_rest": float(np.sqrt((E2 * ~steep @ A).sum() / (~steep @ A).sum())),
            "shock": {k: float(v) for k, v in MT.shock_summary(rows).items()}}


def train_member(ds, geo, cfg, fold, out, inner_fold=None, max_seconds=None, eval_every=0):
    """Returns True when the member is finished."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"{out.name}: in use by another job, skipped", flush=True)
            return False
        tr, f = ds.train_index, ds.fold[ds.train_index]
        if (f < 0).any() or not len(tr):
            raise ValueError("training runs without a fold: run Dataset.assign_splits first")
        if fold >= 0 and fold not in f or inner_fold is not None and (inner_fold == fold or inner_fold not in f):
            raise ValueError("no such fold")
        fit = tr[(f != fold) & (f != (-9 if inner_fold is None else inner_fold))]       # fold -1 removes nothing
        key = NF.fingerprint(cfg, ds.X[fit], ds.Y[fit], geo.features)
        if (out / "metrics.json").exists():
            if json.loads((out / "run.json").read_text())["key"] != key:
                raise RuntimeError(f"{out} holds a member trained with other settings, runs or fields: use a new output folder")
            return True
        score_fold = fold if inner_fold is None else inner_fold
        val = tr[f == score_fold] if score_fold >= 0 else tr[:0]
        Yv = np.asarray(ds.Y[val]) if len(val) else None
        done_before = json.loads((out / "run.json").read_text())["calls"] if (out / "run.json").exists() else []

        def on_epoch(e, net):
            if eval_every and len(val) and e % eval_every == 0:
                r = MT.field_metrics(Yv, NF.predict_net(net, geo.features, ds.X[val]), geo.weights)["mse"].mean() ** 0.5
                print(f"{out.name} epoch {e} held-out rmse {r:.5f}", flush=True)
                return {"heldout_rmse": r}

        t0 = time.time()
        net, hist, done = NF.train_net(geo, ds.X[fit], ds.Y[fit], cfg, out / "checkpoint.pt", max_seconds, on_epoch=on_epoch)
        sec = np.array([h["seconds"] for h in hist])
        NF.write_history(out / "log.csv", hist)
        run = {"dataset": str(ds.folder), "fold": fold, "inner_fold": inner_fold, "fit_runs": [ds.case_ids[i] for i in fit],
               "key": key, "net": asdict(cfg), "n_params": net.n_params, "epochs_done": len(hist), "finished": done,
               "seconds_per_epoch_median": float(np.median(sec)) if len(sec) else None, "training_seconds": float(sec.sum()),
               "points_per_epoch": len(fit) * cfg.points_per_case, "surface_points": len(geo.features),
               "calls": done_before + [{"seconds": time.time() - t0, "epochs_done": len(hist)}],
               "versions": {"python": platform.python_version(), "torch": torch.__version__, "numpy": np.__version__}}
        (out / "run.json").write_text(json.dumps(run, indent=1) + "\n")
        print(f"{out.name}: {len(hist)}/{cfg.epochs} epochs, {run['seconds_per_epoch_median'] or 0:.3f} s per epoch (median), "
              f"{net.n_params} parameters", flush=True)
        if not done:
            return False
        ens = NF.NeuralFieldEnsemble(cfg, 1, (cfg.seed,))
        ens.members = [{"net": net, "cfg": cfg, "fold": fold if fold >= 0 else None}]
        ens.features, ens.planform = geo.features, geo.planform
        ens.save(out / "model")
        met = {"scored_fold": score_fold, "runs": [ds.case_ids[i] for i in val], "train_loss": hist[-1]["loss"]}
        if len(val):
            M = NF.predict_net(net, geo.features, ds.X[val])
            np.savez(out / "heldout.npz", index=val, cp=M)
            met["inside_hull"] = D.inside_hull(ds.X[val], ds.X[fit]).tolist()
            met.update(score(geo, MT.Stations(ds), ds.X[val], Yv, M))
            print(f"{out.name}: rmse {met['rmse']:.5f} steep {met['rmse_steep']:.5f} rest {met['rmse_rest']:.5f} "
                  f"r2 {met['r2']:.5f} worst {met['worst_rmse']:.5f} "
                  f"shock score {met['shock']['shock_score_pct']:.2f} % chord, missed {met['shock']['n_missed']:.0f} of "
                  f"{met['shock']['n_ref']:.0f}, false {met['shock']['n_false']:.0f}", flush=True)
        (out / "metrics.json").write_text(json.dumps(met, indent=1) + "\n")
        (out / "checkpoint.pt").unlink(missing_ok=True)
        return True


class Trained:
    """Neural field for m6sur.evaluate: --models nfield=m6sur.train_nf:Trained with M6_NF_CONFIG=config.json.

    fit() does not train by default. It looks in the config's `out` folder for one finished member per seed whose
    settings, conditions, fields and points are identical to those given, and fails if one is missing. The members
    see all fitting runs of the outer fold, so scores are out of fold. With M6_NF_TRAIN=1 missing members are trained
    (resumable, in <out>/extra/), which the learning curve needs.
    evaluate.py hashes this file but not the config: use a new --runs folder for every config.
    """
    name = "nfield"

    def __init__(self, seed=0):
        self.c = json.loads(Path(os.environ["M6_NF_CONFIG"]).read_text())
        self.out = Path(self.c["out"]).expanduser()

    def fit(self, X, Y, mesh=None, **kw):
        geo = NF.Geometry(mesh)
        known = {json.loads(p.read_text())["key"]: p.parent / "model" for p in self.out.glob("*/run.json")}
        nets = []
        for s in self.c["seeds"]:
            cfg = NF.Config.from_dict({**self.c["net"], "seed": s})
            key = NF.fingerprint(cfg, X, Y, geo.features)
            if (known.get(key, Path("-")) / "weights.npz").exists():
                nets += NF.NeuralFieldEnsemble().load(known[key]).members
            elif os.environ.get("M6_NF_TRAIN") == "1":
                (self.out / "extra").mkdir(parents=True, exist_ok=True)
                net = NF.train_net(geo, X, Y, cfg, self.out / "extra" / f"{key}.pt")[0]
                nets.append({"net": net, "cfg": cfg, "fold": None})
            else:
                raise RuntimeError(f"no trained member for seed {s} and these {len(X)} runs in {self.out}")
        self.model = NF.NeuralFieldEnsemble(nets[0]["cfg"], 1, self.c["seeds"])
        self.model.members, self.model.features, self.model.planform = nets, geo.features, geo.planform
        return self

    def predict(self, Xnew):
        return self.model.predict(Xnew)

    def save(self, path):
        self.model.save(path)

    def load(self, path):
        self.model = NF.NeuralFieldEnsemble().load(path)
        return self


def write_ensemble(out, seeds, folds):
    """<out>/ensemble. Its spread is that of the seeds, like the out-of-fold spread, only if the config has fold -1."""
    use = [-1] if -1 in folds else folds
    NF.NeuralFieldEnsemble.from_members([member_dir(out, s, k) / "model" for s in seeds for k in use]).save(Path(out) / "ensemble")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--procs", type=int, default=1)
    ap.add_argument("--folds", type=int, nargs="+")
    ap.add_argument("--seeds", type=int, nargs="+")
    ap.add_argument("--max-seconds", type=float)
    ap.add_argument("--threads", type=int)
    ap.add_argument("--out")
    ap.add_argument("--set", nargs="+", default=[], metavar="KEY=VALUE")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    t0 = time.perf_counter()
    c = json.loads(Path(a.config).read_text())
    net = dict(c.get("net", {}))
    for kv in a.set:
        k, v = kv.split("=", 1)
        net[k] = json.loads(v)
    if a.threads:
        net["threads"] = a.threads
    cfg = NF.Config.from_dict(net)
    out = Path(a.out or c["out"]).expanduser()
    seeds, folds = c.get("seeds", [0]), c.get("folds", [0])
    todo = [(s, k) for s in a.seeds or seeds for k in a.folds or folds]
    if a.procs > 1:
        env = dict(os.environ, OMP_NUM_THREADS=str(cfg.threads), OPENBLAS_NUM_THREADS="1")
        kids = [subprocess.Popen([sys.executable, "-m", "m6sur.train_nf", *argv, "--procs", "1"], env=env) for _ in range(a.procs)]
        codes = [k.wait() for k in kids]
        if set(codes) - {0, EXIT_LEFT}:
            print(f"a worker failed: exit codes {codes}", flush=True)
            return 1
    else:
        torch.set_num_threads(cfg.threads)
        ds = D.Dataset(c["dataset"])
        geo = NF.Geometry(ds)
        for seed, fold in todo:
            rest = None if a.max_seconds is None else a.max_seconds - (time.perf_counter() - t0)
            if rest is None or rest > 5:
                train_member(ds, geo, replace(cfg, seed=seed), fold, member_dir(out, seed, fold), c.get("inner_fold"), rest,
                             c.get("eval_every", 0))
    left = sum(not finished(out, s, k) for s, k in todo)        # counted from the files: another process may have finished some
    if left:
        print(f"{left} members unfinished: submit the same command again", flush=True)
        return EXIT_LEFT
    if c.get("inner_fold") is None and all(finished(out, s, k) for s in seeds for k in folds):
        write_ensemble(out, seeds, folds)
    print("ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

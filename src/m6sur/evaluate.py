"""Evaluation protocol for surface-pressure surrogates (docs/research/ml-surrogate.md section 6).

    python -m m6sur.evaluate DATASET --out OUTDIR [--models nearest,idw,linear,tps,podgp] [--final]

Stages
  cv      the stored folds, all fitting runs of each fold                           (every model, same folds)
  curve   the same folds, with nested random subsets of 15, 30, 45 fitting runs, three subset seeds
  loo     POD-GP only: leave-one-out with everything recomputed, against the number of modes
  test    the held-out runs, fitted on all training runs. Only with --final. Each model is scored once: a later
          run with changed code, data or seed is refused unless --reopen "reason" is given, and the record is kept.
Then tables (tidy CSV) and figures are written to OUTDIR.

Every unit of work (model, stage, fold, size, subset seed, --seed) is stored in RUNS/<dataset>/<model>/ and reused if the
code, --seed and the data files (cases, cp, surface_mesh, loads) are unchanged, so the command can be stopped (--time-limit) and repeated; exit code 3 means units are left.
Out-of-fold fields (mean, sd) of the cv stage are kept there as oof_f<k>_seed<S>.npz for later calibration work.

Another model joins with --models name=package.module:Class. The class takes `seed` and follows SPEC 8.4.
Runs outside the convex hull of the fitting runs of their full fold are "edge" (extrapolation), the rest "interior".
That label is fixed per run, also for the smaller subsets of the learning curve.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as M
from .data import C_REF, S_REF, Dataset, inside_hull

REGISTRY = {"nearest": "m6sur.controls:Nearest", "idw": "m6sur.controls:IDW", "linear": "m6sur.controls:Linear",
            "tps": "m6sur.controls:TPS", "podgp": "m6sur.podgp:PODGP"}
LOADS = ("CL", "CD", "CMy")
SIZES = (15, 30, 45)
UNIT_VERSION = 2            # raise when run_unit changes what it stores


def model_class(spec):
    mod, cls = spec.split(":")
    return getattr(importlib.import_module(mod), cls)


def fingerprint(ds, spec, seed):
    """Hash of everything a unit depends on: code, --seed and data files. A missing loads.csv counts as a state."""
    h = hashlib.sha256(f"{UNIT_VERSION} {spec} seed {seed}".encode())
    here = Path(__file__).parent
    own = spec.split(":")[0]
    names = ["data", "metrics"] + (["controls", "gp", "podgp"] if own in ("m6sur.controls", "m6sur.podgp") else [])
    files = {here / f"{n}.py" for n in names}
    files.add(Path(importlib.import_module(own).__file__))
    for f in sorted(files) + [ds.folder / n for n in ("cases.csv", "cp.npy", "surface_mesh.npz", "loads.csv")]:
        h.update(f"|{f.name} {f.exists()}|".encode())
        if f.exists():
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def pressure_loads(ds, fields, alpha_deg):
    """CL, CD, CMy from surface pressure only (no friction), SPEC reference values. (m, 3)."""
    a = np.deg2rad(alpha_deg)
    A, x = ds.area_vectors, ds.coords
    f = -np.asarray(fields, float) @ A                                # force / q_inf, (m, 3)
    my = -np.asarray(fields, float) @ (x[:, 2] * A[:, 0] - x[:, 0] * A[:, 2])
    return np.stack([(-f[:, 0] * np.sin(a) + f[:, 2] * np.cos(a)) / S_REF,
                     (f[:, 0] * np.cos(a) + f[:, 2] * np.sin(a)) / S_REF, my / (S_REF * C_REF)], 1)


class Bench:
    """Dataset plus everything shared between units."""

    def __init__(self, folder, runs, seed=0):
        self.ds = ds = Dataset(folder)
        self.seed = seed
        self.runs = Path(runs).expanduser() / ds.folder.name
        self.mesh = dict(ds.mesh, weights=ds.weights)
        self.st = M.Stations(ds)
        p = ds.folder / "loads.csv"
        self.loads = None
        if p.exists():
            t = pd.read_csv(p).set_index("case_id")
            if set(LOADS) <= set(t.columns) and set(ds.case_ids) <= set(t.index):
                self.loads = t.loc[ds.case_ids, list(LOADS)].to_numpy(float)

    def oof_path(self, model, fold):
        return self.runs / model / f"oof_f{fold}_seed{self.seed}.npz"

    def subset(self, fit, size, seed):
        """First `size` of a random order of all training runs, restricted to `fit`: nested in size, same across folds."""
        if size is None or size >= len(fit):
            return fit
        order = np.random.default_rng([self.seed, 1000 + seed]).permutation(self.ds.train_index)
        return np.sort(order[np.isin(order, fit)][:size])

    def run_unit(self, spec, stage, fold, fit, val, size=None, sub_seed=0, oof=None):
        """Fit on (a subset of) fit, score on val. Returns a dict of plain lists."""
        ds = self.ds
        tr = self.subset(fit, size, sub_seed)
        Y, yv, w = np.asarray(ds.Y[tr]), np.asarray(ds.Y[val]), ds.weights
        model = model_class(spec)(seed=self.seed)
        t0 = time.perf_counter()
        model.fit(ds.X[tr], Y, self.mesh)
        t1 = time.perf_counter()
        m, s = model.predict(ds.X[val])
        t2 = time.perf_counter()
        inside, inside_now = inside_hull(ds.X[val], ds.X[fit]), inside_hull(ds.X[val], ds.X[tr])
        fm = M.field_metrics(yv, m, w, Y.mean(0, dtype=float))
        cm = M.calibration_metrics(yv, m, s, w)
        runs, sections, loads = [], [], []
        for i, c in enumerate(val):
            base = {"case": int(c), "case_id": ds.case_ids[c], "mach": ds.X[c, 0], "alpha_deg": ds.X[c, 1],
                    "region": "interior" if inside[i] else "edge", "in_fit_hull": bool(inside_now[i])}
            runs.append({**base, **{k: float(v[i]) for k, v in {**fm, **cm}.items()}})
            pred_sec, ref_sec = self.st.sections(m[i]), self.st.sections(yv[i])
            for eta, x, p, r in zip(self.st.etas, self.st.x_c, pred_sec, ref_sec):
                q = M.compare_shocks(M.detect_shocks(x, r, ds.X[c, 0]), M.detect_shocks(x, p, ds.X[c, 0]))
                sections.append({**base, "eta": eta, "section_rmse": float(np.sqrt(
                    np.trapezoid((p - r) ** 2, x) / np.ptp(x))), **q})
        kinds = [("pressure_from_field", pressure_loads(ds, yv, ds.X[val, 1]),
                  pressure_loads(ds, m, ds.X[val, 1]), None)]
        if self.loads is not None:
            from .podgp import LoadsGP
            L = self.loads
            lm = LoadsGP(self.seed) if spec == REGISTRY["podgp"] else (
                model_class(spec)(seed=self.seed) if spec in REGISTRY.values() else None)
            if lm is not None:                       # controls interpolate the loads as they do the fields
                sc = L[tr].std(0)
                lm.fit(ds.X[tr], L[tr] / sc)
                a, b = lm.predict(ds.X[val])
                kinds.append(("direct", L[val], a * sc, b * sc))
        for kind, ref, p, sd in kinds:
            for i, c in enumerate(val):
                for j, n in enumerate(LOADS):
                    loads.append({"case_id": ds.case_ids[c], "region": runs[i]["region"], "kind": kind, "load": n,
                                  "ref": float(ref[i, j]), "pred": float(p[i, j]),
                                  "sd": float(sd[i, j]) if sd is not None else None})
        if oof is not None:
            np.savez(oof, case=np.asarray(val), mean=m.astype(np.float32), sd=s.astype(np.float32))
        info = {"n_fit": len(tr), "fit_s": t1 - t0, "predict_s": t2 - t1}
        if hasattr(model, "cv_rmse"):
            info.update(n_modes=model.n_modes, cv_rmse_by_modes=model.cv_rmse.tolist())
        if getattr(model, "par", None):
            info["par"] = model.par
        return {"stage": stage, "fold": fold, "size": size or "all", "sub_seed": sub_seed, "info": info,
                "runs": runs, "sections": sections, "loads": loads}

    def units(self, final):
        cv = list(self.ds.cv())
        for k, fit, val in cv:
            yield "cv", k, fit, val, None, 0
        for n in SIZES:
            for sd in range(3):
                for k, fit, val in cv:
                    if n < len(fit):
                        yield "curve", k, fit, val, n, sd
        if final and len(self.ds.test_index):
            yield "test", 0, self.ds.train_index, self.ds.test_index, None, 0


def _dump(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj))
    tmp.replace(path)


def _guard_test(folder, key, reopen):
    """Register the opening of the test set. Refuses a second scoring with different code, data or seed."""
    p = folder / "TEST_OPENED.json"
    log = json.loads(p.read_text()) if p.exists() else []
    if any(r["key"] == key for r in log):
        return
    if log and not reopen:
        raise SystemExit(f"{folder.name}: the test set was already scored on {log[-1]['utc']} with other code, data or seed. "
                         "Pass --reopen \"reason\" to score again; the reason is recorded.")
    log.append({"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "key": key, "reason": reopen or "first"})
    _dump(p, log)


def compute(b, models, final=False, reopen=None, time_limit=np.inf, stages=None):
    """Run or load all units. Returns {model: [unit, ...]} and the number of units left."""
    t0, res, left = time.time(), {}, 0
    longest = 0.0
    for name, spec in models.items():
        folder = b.runs / name
        folder.mkdir(parents=True, exist_ok=True)
        key = fingerprint(b.ds, spec, b.seed)
        res[name] = []
        for stage, fold, fit, val, size, sd in b.units(final):
            if stages and stage not in stages:
                continue
            p = folder / f"{stage}_f{fold}_n{size or 'all'}_s{sd}_seed{b.seed}.json"
            u = json.loads(p.read_text()) if p.exists() else None
            if u is None or u["key"] != key:
                if time.time() - t0 + 1.2 * longest > time_limit:
                    left += 1
                    continue
                if stage == "test":
                    _guard_test(folder, key, reopen)
                t = time.time()
                u = b.run_unit(spec, stage, fold, fit, val, size, sd,
                               b.oof_path(name, fold) if stage == "cv" else None)
                u["key"] = key
                _dump(p, u)
                longest = max(longest, time.time() - t)
                print(f"{name} {stage} fold {fold} n {size or 'all'} seed {sd}: {time.time() - t:.1f} s, "
                      f"rmse {np.sqrt(np.mean([r['mse'] for r in u['runs']])):.4f}", flush=True)
            res[name].append(u)
        if spec == REGISTRY["podgp"] and (not stages or "loo" in stages):
            p = folder / f"loo_seed{b.seed}.json"
            u = json.loads(p.read_text()) if p.exists() else None
            if u is None or u["key"] != key:
                if time.time() - t0 + 1.2 * longest > time_limit:
                    left += 1
                    continue
                tr = b.ds.train_index
                m = model_class(spec)(seed=b.seed).fit(b.ds.X[tr], b.ds.Y[tr], b.mesh)
                m.save(folder / f"model_all_train_seed{b.seed}")
                loo = m.leave_one_out()
                u = {"stage": "loo", "key": key, "case_id": [b.ds.case_ids[i] for i in tr], "n_modes": m.n_modes,
                     "loo_rmse_by_modes": np.sqrt((loo**2).mean(0)).tolist(), "loo_rmse": loo[:, m.n_modes].tolist(),
                     "leaky_loo_rmse": m.leaky_leave_one_out().tolist(), "cv_rmse_by_modes": m.cv_rmse.tolist(),
                     "projection_rmse_by_modes": np.sqrt(np.maximum(
                         np.trace(m.gram) * (1 - np.r_[0, m.energy]) / len(tr), 0)).tolist(),
                     "energy": m.energy.tolist(), "gps": [g.params() for g in m.gps]}
                _dump(p, u)
                print(f"{name} loo: rmse {np.sqrt(np.mean(np.square(u['loo_rmse']))):.4f}", flush=True)
            res[name].append(u)
    return res, left


# ---------------------------------------------------------------- tables
def _groups(df):
    yield "all", df
    for g in ("interior", "edge"):
        d = df[df.region == g]
        if len(d):
            yield g, d


def summarise(runs, sections):
    """One row of overall numbers for a set of runs and their sections."""
    q = M.pooled({k: runs[k] for k in ("mse", "rmse", "mae", "y_ms", "y_mean", "ms_mean_field")})
    q["worst_case"] = runs.case_id.iloc[int(np.argmax(runs.rmse))]
    q.update(M.shock_summary(sections.to_dict("records")))
    for l in M.LEVELS:
        q[f"cov{100 * l:g}"] = runs[f"cov{100 * l:g}"].mean()
        q[f"whole{100 * l:g}_count"] = int(runs[f"whole{100 * l:g}"].sum())
    q.update(crps=runs.crps.mean(), width90=runs.width90.mean(), sd_mean=runs.sd_mean.mean(),
             z_rms=float(np.sqrt((runs.z_rms**2).mean())))
    return {"n_runs": len(runs), **q}


def paired(runs, secs, seed=0, n_boot=4000):
    """Every pair of models on the same runs: differences a - b with a 95 % bootstrap interval over runs."""
    rows, rng = [], np.random.default_rng(seed)
    cols = ["score_sum", "n_ref", "n_false", "score_sum_aft", "n_ref_aft"]
    for st in dict.fromkeys(runs.stage):
        r, s = runs[runs.stage == st], secs[secs.stage == st]
        t = {m: (d.set_index("case_id").mse, s[s.model == m].groupby("case_id")[cols].sum())
             for m, d in r.groupby("model", sort=False)}
        names = list(t)
        for i, a in enumerate(names):
            for b in names[:i]:
                ids = t[b][0].index
                A, B = t[a][0].loc[ids].to_numpy(), t[b][0].to_numpy()
                sa, sb = (t[m][1].loc[ids].to_numpy(float) for m in (a, b))
                k = np.r_[[np.arange(len(ids))], rng.integers(0, len(ids), (n_boot, len(ids)))]
                n, n_aft = np.maximum(sa[k, 1].sum(1), 1), np.maximum(sa[k, 4].sum(1), 1)
                d = {"rmse": np.sqrt(A[k].mean(1)) - np.sqrt(B[k].mean(1)),
                     "shock_score_pct": 100 * (sa[k, 0].sum(1) - sb[k, 0].sum(1)) / n,
                     "shock_score_aft_pct": 100 * (sa[k, 3].sum(1) - sb[k, 3].sum(1)) / n_aft,
                     "n_false": sa[k, 2].sum(1) - sb[k, 2].sum(1)}
                for q, v in d.items():
                    rows.append({"stage": st, "model_a": a, "model_b": b, "metric": q, "a_minus_b": v[0],
                                 "lo95": np.quantile(v[1:], 0.025), "hi95": np.quantile(v[1:], 0.975),
                                 "n_runs": len(ids), "runs_a_better": int((A < B).sum()) if q == "rmse" else None})
    return pd.DataFrame(rows)


def tables(res):
    runs, secs, loads, info = [], [], [], []
    for name, units in res.items():
        for u in units:
            if u["stage"] == "loo":
                continue
            tag = {"model": name, "stage": u["stage"], "n_fit": u["size"], "sub_seed": u["sub_seed"], "fold": u["fold"]}
            runs += [{**tag, **r} for r in u["runs"]]
            secs += [{**tag, **r} for r in u["sections"]]
            loads += [{**tag, **r} for r in u["loads"]]
            i = dict(u["info"])
            info.append({**tag, "n_fit_actual": i["n_fit"], "fit_s": i["fit_s"], "predict_s": i["predict_s"],
                         "n_modes": i.get("n_modes"), "par": json.dumps(i["par"]) if "par" in i else ""})
    runs, secs, loads, info = map(pd.DataFrame, (runs, secs, loads, info))
    summ, curve, by_eta, rel, ld = [], [], [], [], []
    order = {m: i for i, m in enumerate(res)}
    for (m, st, n, sd), r in runs.groupby(["model", "stage", "n_fit", "sub_seed"], sort=False):
        s = secs[(secs.model == m) & (secs.stage == st) & (secs.n_fit == n) & (secs.sub_seed == sd)]
        for g, d in _groups(r):
            row = {"model": m, "stage": st, "region": g, **summarise(d, s[s.case_id.isin(d.case_id)])}
            if st in ("cv", "test"):
                summ.append(row)
                rel += [{"model": m, "stage": st, "region": g, "nominal": q, "empirical": d[f"cov{100 * q:g}"].mean()}
                        for q in M.RELIABILITY]
            if st in ("cv", "curve"):
                curve.append({"model": m, "n_fit": n, "sub_seed": sd, **row})
        if st in ("cv", "test"):
            by_eta += [{"model": m, "stage": st, "eta": e, "section_rmse": float(np.sqrt((d.section_rmse**2).mean())),
                        "ref_spacing_pct": 100 * d.spacing.median(), **M.shock_summary(d.to_dict("records"))}
                       for e, d in s.groupby("eta")]
    for (m, st, k, j), d in loads[loads.stage.isin(["cv", "test"])].groupby(["model", "stage", "kind", "load"], sort=False):
        for g, e in _groups(d):
            err = e.pred - e.ref
            row = {"model": m, "stage": st, "kind": k, "load": j, "region": g, "n_runs": len(e), "mae": err.abs().mean(),
                   "rmse": np.sqrt((err**2).mean()), "max_abs": err.abs().max(), "bias": err.mean()}
            if k == "direct":
                sdv = e.sd.astype(float)
                row.update(cov90=int((err.abs() <= M.z_value(0.9) * sdv).sum()), sd_mean=sdv.mean(),
                           crps=M.crps_gauss(e.ref, e.pred, sdv).mean())
            ld.append(row)
    out = {"summary": pd.DataFrame(summ), "learning_curve": pd.DataFrame(curve), "shock_by_station": pd.DataFrame(by_eta),
           "reliability": pd.DataFrame(rel), "loads": pd.DataFrame(ld), "fits": info,
           "runs": runs[runs.stage.isin(["cv", "test"])],
           "sections": secs[secs.stage.isin(["cv", "test"])].drop(columns=["errors"])}
    if len(res) > 1:
        out["paired"] = paired(out["runs"], out["sections"])
    for k, d in out.items():
        if "model" in d.columns:
            out[k] = d.sort_values("model", key=lambda s: s.map(order), kind="stable")
    modes = [{"model": m, "n_modes": k, "loo_rmse": a, "cv_rmse": c, "projection_rmse_in_sample": p}
             for m, us in res.items() for u in us if u["stage"] == "loo"
             for k, (a, c, p) in enumerate(zip(u["loo_rmse_by_modes"], u["cv_rmse_by_modes"],
                                               u["projection_rmse_by_modes"]))]
    if modes:
        out["modes"] = pd.DataFrame(modes)
        out["loo"] = pd.DataFrame([{"model": m, "case_id": c, "loo_rmse": a, "leaky_loo_rmse": l}
                                   for m, us in res.items() for u in us if u["stage"] == "loo"
                                   for c, a, l in zip(u["case_id"], u["loo_rmse"], u["leaky_loo_rmse"])])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset")
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", default="nearest,idw,linear,tps,podgp")
    ap.add_argument("--runs", default="~/m6/runs/sur_models")
    ap.add_argument("--stages", help="comma list out of cv,curve,loo,test (default: all)")
    ap.add_argument("--final", action="store_true", help="also score the held-out test runs")
    ap.add_argument("--reopen", help="reason for scoring the test set again")
    ap.add_argument("--time-limit", type=float, default=np.inf, help="seconds; start no unit that would pass it")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    models = {}
    for m in a.models.split(","):
        n, _, s = m.partition("=")
        models[n] = s or REGISTRY[n]
    b = Bench(a.dataset, a.runs, a.seed)
    res, left = compute(b, models, a.final, a.reopen, a.time_limit, a.stages.split(",") if a.stages else None)
    if left:
        print(f"{left} units left: repeat the same command")
        return 3
    if not any(u["stage"] in ("cv", "test") for us in res.values() for u in us):
        print("units stored; tables need the cv or test stage")
        return 0
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tab = tables(res)
    for k, d in tab.items():
        d.to_csv(out / f"{k}.csv", index=False, float_format="%.6g", lineterminator="\n")
    from .evalplots import figures
    figures(b, res, tab, out)
    with pd.option_context("display.width", 250, "display.max_columns", 50):
        print(tab["summary"].drop(columns=["worst_case"]).round(4).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

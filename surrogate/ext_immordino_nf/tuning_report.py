"""Tuning runs and controls on the same split, with the shock score split into inboard and tip stations.

    python surrogate/ext_immordino_nf/tuning_report.py ~/m6/data/ext_immordino ~/m6/runs/sur_nf/tune OUT.csv      (about 10 s, one core)

Split of tune.json: outer fold 0 is left out completely, the models are fitted without folds 0 and 1 (47 runs) and scored on
fold 1 (5 runs). Networks come from their stored held-out predictions; controls and POD-GP are fitted here on the same 47 runs.
Inboard = eta 0.20 to 0.80, tip = eta 0.90, 0.96, 0.99. Field errors are split at eta 0.85. typical_run_rmse is the geometric mean over
the five runs; the pooled rmse is decided by the hardest of them (067, Mach 0.76, alpha 4.4), so read both.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

from m6sur import metrics as MT
from m6sur.data import SEMISPAN, Dataset
from m6sur.evaluate import REGISTRY, model_class

ds, root, out = Dataset(sys.argv[1]), Path(sys.argv[2]).expanduser(), Path(sys.argv[3])
st, A, eta = MT.Stations(ds), ds.weights / ds.weights.sum(), ds.coords[:, 1] / SEMISPAN
tr, f = ds.train_index, ds.fold[ds.train_index]
fit, val = tr[(f != 0) & (f != 1)], tr[f == 1]
Y = np.asarray(ds.Y[val])
ref = [[MT.detect_shocks(x, c, ds.X[i, 0]) for x, c in zip(st.x_c, st.sections(y))] for i, y in zip(val, Y)]
rows = []


def add(info, M):
    e2 = np.square(M - Y.astype(float))
    row = {**info, "typical_run_rmse": np.exp(0.5 * np.log(e2 @ A).mean()), **{f"rmse_{ds.case_ids[i][-3:]}": v for i, v in zip(val, np.sqrt(e2 @ A))}}
    for name, lo, hi in (("", 0, 2), ("inboard_", 0, 0.85), ("tip_", 0.85, 2)):
        w = A * ((eta > lo) & (eta <= hi) if lo else eta <= hi)
        s = MT.shock_summary([MT.compare_shocks(r, MT.detect_shocks(x, c, ds.X[i, 0])) for i, R, m in zip(val, ref, M)
                              for e, x, r, c in zip(st.etas, st.x_c, R, st.sections(m)) if lo < e <= hi])
        row.update({f"{name}rmse": np.sqrt((e2 @ w).mean() / w.sum()), f"{name}shock_score_pct": s["shock_score_pct"],
                    f"{name}paired_mae_pct": s["paired_mae_pct"], f"{name}n_ref": s["n_ref"], f"{name}n_missed": s["n_missed"],
                    f"{name}n_false": s["n_false"]})
    rows.append(row)


for d in sorted(root.glob("*/f0_s*")):
    if (d / "metrics.json").exists():
        r, met, z = json.loads((d / "run.json").read_text()), json.loads((d / "metrics.json").read_text()), np.load(d / "heldout.npz")
        assert (z["index"] == val).all() and r["fit_runs"] == [ds.case_ids[i] for i in fit]
        n = r["net"]
        add({"model": d.parent.name, "seed": n["seed"], **{k: n[k] for k in ("width", "sigma", "beta", "mirror", "batch", "epochs", "threads")},
             "training_s": r["training_seconds"], "s_per_epoch": r["seconds_per_epoch_median"], "train_rmse": met["train_loss"] ** 0.5 *
             float(np.load(d / "model/weights.npz")["m0/out"][1]) if n["beta"] == 0 else None,
             "rmse_steep5": met["rmse_steep"], "rmse_rest95": met["rmse_rest"]}, z["cp"])
for name, spec in REGISTRY.items():
    add({"model": name}, model_class(spec)(seed=0).fit(ds.X[fit], np.asarray(ds.Y[fit]), dict(ds.mesh, weights=ds.weights)).predict(ds.X[val])[0])
keys = list(dict.fromkeys(k for r in rows for k in r))
with open(out, "w", newline="") as h:
    w = csv.DictWriter(h, keys, lineterminator="\n")
    w.writeheader()
    w.writerows({k: f"{v:.5g}" if isinstance(v, float) else v for k, v in r.items()} for r in rows)
print(f"{len(rows)} rows, area share outboard of eta 0.85: {A[eta > 0.85].sum():.3f}")
for r in rows:
    print(f"{r['model']:14s} s{r.get('seed', '-')} {r.get('training_s') or 0:5.0f} s | rmse {r['rmse']:.4f} typical {r['typical_run_rmse']:.4f} run 067 {r['rmse_067']:.4f} score {r['shock_score_pct']:.2f} missed {r['n_missed']}/{r['n_ref']} false {r['n_false']}"
          f" | inboard {r['inboard_rmse']:.4f} {r['inboard_shock_score_pct']:.2f} {r['inboard_n_missed']}/{r['inboard_n_ref']} {r['inboard_n_false']}"
          f" | tip {r['tip_rmse']:.4f} {r['tip_shock_score_pct']:.2f} {r['tip_n_missed']}/{r['tip_n_ref']} {r['tip_n_false']} | train rmse {r.get('train_rmse') or float('nan'):.4f}")

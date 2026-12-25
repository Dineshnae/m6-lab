"""Network variants on the g2-size rehearsal set, run by run, against each other and against TPS and POD + GP.

    python surrogate/ext_immordino_nf/variants_report.py DATASET REH_ROOT UNITS OUT.csv variant[+variant..] [variant ..]      (one core, seconds)

DATASET: folder of make_rehearsal.py. REH_ROOT/<variant>/f<k>_s<seed>/ are members of train_nf.py. UNITS: --runs folder of m6sur.evaluate with the
out-of-fold fields of tps and podgp. Every available seed of a variant is listed alone and, if there are several, as the mean field.
Then all pairs on the runs they share: difference of RMSE and of shock score with a 95 % bootstrap interval over runs.
Second part, the same for members of fold -1 (trained on all training runs) and for the mean of all fold members ("all folds"), on the
runs with split "test", which none of these models was fitted to. One of the 18, run 067, was scored in the tuning on the external mesh.
Here the runs inside the hull of the training runs are also listed alone. Written to OUT.csv with the prefix "held-out ".
"""
import csv
import sys
from pathlib import Path

import numpy as np

from m6sur import metrics as MT
from m6sur import nfield as NF
from m6sur.data import Dataset, inside_hull
from m6sur.evaluate import REGISTRY, model_class

ds, root, units = Dataset(sys.argv[1]), Path(sys.argv[2]).expanduser(), Path(sys.argv[3]).expanduser()
st, A = MT.Stations(ds), ds.weights / ds.weights.sum()
fields = {}                                             # name -> {case: predicted field}
for m in ("tps", "podgp"):
    fields[m] = {}
    for k in ds.folds:
        with np.load(units / ds.folder.name / m / f"oof_f{k}_seed0.npz") as z:
            fields[m].update(zip(z["case"].tolist(), z["mean"].astype(float)))
for v in sys.argv[5:]:
    seeds = {}
    for d in sorted((root / v).glob("f[0-9]*_s*")):
        if (d / "metrics.json").exists():
            with np.load(d / "heldout.npz") as z:
                seeds.setdefault(d.name.split("_s")[1], {}).update(zip(z["index"].tolist(), z["cp"].astype(float)))
    fields.update({f"{v} s{s}": f for s, f in seeds.items()})
    if len(seeds) > 1:
        both = set.intersection(*(set(f) for f in seeds.values()))
        fields[f"{v} mean of {len(seeds)}"] = {c: np.mean([f[c] for f in seeds.values()], 0) for c in both}
tr, te = ds.train_index, ds.test_index
held = {m: model_class(REGISTRY[m])(seed=0).fit(ds.X[tr], np.asarray(ds.Y[tr]), dict(ds.mesh, weights=ds.weights)).predict(ds.X[te])[0]
        for m in ("tps", "podgp")} if len(te) else {}
for v in sys.argv[5:] if len(te) else []:
    P = {d.name.split("_s")[1]: NF.NeuralFieldEnsemble.from_members([d / "model"]).predict(ds.X[te])[0]
         for d in sorted((root / v).glob("f-1_s*")) if (d / "metrics.json").exists()}
    held.update({f"{v} s{s}": p for s, p in P.items()})
    if len(P) > 1:
        held[f"{v} mean of {len(P)}"] = np.mean(list(P.values()), 0)
    F = [d / "model" for d in sorted((root / v).glob("f[0-9]*_s*")) if (d / "metrics.json").exists()]
    if len({d.parent.name.split("_")[0] for d in F}) == len(ds.folds):              # each network saw nine tenths of the training runs
        held[f"{v} all folds"] = NF.NeuralFieldEnsemble.from_members(F).predict(ds.X[te])[0]
fields.update({f"held-out {n}": dict(zip(te.tolist(), p)) for n, p in held.items()})
inside = dict(zip(te.tolist(), inside_hull(ds.X[te], ds.X[tr]))) if len(te) else {}
ref = {c: [MT.detect_shocks(x, y, ds.X[c, 0]) for x, y in zip(st.x_c, st.sections(ds.Y[c]))] for c in (*tr.tolist(), *te.tolist())}
runs = {}                                               # name -> {case: (mse, score sum, n_ref, missed, false, aft score sum, aft n_ref)}
for n, f in fields.items():
    runs[n] = {}
    for c, p in f.items():
        q = [MT.compare_shocks(r, MT.detect_shocks(x, y, ds.X[c, 0])) for r, x, y in zip(ref[c], st.x_c, st.sections(p))]
        runs[n][c] = (np.square(p - ds.Y[c]) @ A, *(sum(r[k] for r in q) for k in ("score_sum", "n_ref", "n_missed", "n_false", "score_sum_aft", "n_ref_aft")))
print(f"{'model':30s} runs  rmse    score  aft   missed/ref false  worst run   held-out runs inside the hull: rmse score")
for n, r in runs.items():
    t = np.array(list(r.values()), float)
    q = np.array([v for c, v in r.items() if inside.get(c)], float)
    print(f"{n:30s} {len(t):3d}  {t[:, 0].mean() ** .5:.4f}  {100 * t[:, 1].sum() / t[:, 2].sum():.2f}  {100 * t[:, 5].sum() / t[:, 6].sum():.2f}  {t[:, 3].sum():.0f}/{t[:, 2].sum():.0f}  {t[:, 4].sum():.0f}  {t[:, 0].max() ** .5:.4f}"
          + (f"   {len(q)} runs {q[:, 0].mean() ** .5:.4f} {100 * q[:, 1].sum() / q[:, 2].sum():.2f}" if len(q) else ""))
rng, rows, names = np.random.default_rng(0), [], list(runs)
for i, a in enumerate(names):
    for b in names[:i]:
        ids = sorted(set(runs[a]) & set(runs[b]))
        if not ids:
            continue
        P, Q = (np.array([runs[m][c] for c in ids], float) for m in (a, b))
        k = np.r_[[np.arange(len(ids))], rng.integers(0, len(ids), (4000, len(ids)))]
        d = {"rmse_ratio": np.sqrt(P[k, 0].mean(1) / Q[k, 0].mean(1)), "shock_score_pct": 100 * (P[k, 1].sum(1) - Q[k, 1].sum(1)) / np.maximum(P[k, 2].sum(1), 1),
             "n_false": P[k, 4].sum(1) - Q[k, 4].sum(1)}
        for m, x in d.items():
            rows.append({"a": a, "b": b, "n_runs": len(ids), "metric": m, "value": round(float(x[0]), 4), "lo95": round(float(np.quantile(x[1:], .025)), 4),
                         "hi95": round(float(np.quantile(x[1:], .975)), 4), "runs_a_better": int((P[:, 0] < Q[:, 0]).sum()) if m == "rmse_ratio" else ""})
with open(sys.argv[4], "w", newline="") as f:
    w = csv.DictWriter(f, rows[0], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print("\na against b: rmse a/b [95 %], shock score a - b [95 %]")
for r, s, _ in zip(rows[::3], rows[1::3], rows[2::3]):
    print(f"{r['a']:30s} {r['b']:30s} {r['n_runs']:3d} runs  {r['value']:.3f} [{r['lo95']:.3f}, {r['hi95']:.3f}]  better in {r['runs_a_better']}   {s['value']:+.2f} [{s['lo95']:+.2f}, {s['hi95']:+.2f}]")

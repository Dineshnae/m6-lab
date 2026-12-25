"""Calibrated models on runs that took no part in training or calibration.

    python surrogate/ext_immordino_nf/heldout_report.py CONFIG.json RUNS OUT      (about 20 s, one core, 3,840 faces)

CONFIG.json: config of train_nf.py whose fold members are finished. RUNS: the --runs folder of m6sur.evaluate, which holds the out-of-fold
fields of podgp, tps and nfield. OUT: folder for heldout.csv, heldout_cvplus.csv, calibration_<model>.json and nfield.onnx.
Every model is calibrated from its out-of-fold residuals on the training runs only (m6sur.conformal) and judged on the runs with split
"test". tps and podgp are fitted on all training runs. Rows of the neural field:
  nfield                            seeds of fold -1, trained on all training runs (only if the config has fold -1): what ships
  nfield_all_folds, seeds only      mean of all fold members; spread between the seeds of a fold, the kind that was calibrated.
                                    With one seed that spread is zero and the band has a constant width.
  nfield_all_folds, total spread    the same mean with the spread of all members, which is another kind than the calibrated one
Columns pointwise<level>_: coverage = area average; steep_ = steepest 5 % of the area; shock_ = station curves within 0.05 chord of a CFD shock behind
10 % chord; sq_error_outside = share of the squared error outside the band (m6sur.conformal.SteepPlaces). shock_rmse, shock_half_width90 = error and
half-width of the 90 % band near those shocks. wider90_: the 90 % band with its own factor
(factor_ratio times the usual one, from the training runs) within 0.05 chord of the shocks of the prediction, judged at the shocks of the CFD.
Coverage is reported with counts. Rehearsal set: one of the 18 held-out runs (067) was scored in the tuning on the external mesh.
"""
import csv
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from m6sur import conformal as C
from m6sur import metrics as MT
from m6sur import nfield as NF
from m6sur.data import Dataset, inside_hull
from m6sur.evaluate import REGISTRY, model_class

cfg, runs, out = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]).expanduser(), Path(sys.argv[3]).expanduser()
os.environ["M6_NF_CONFIG"] = sys.argv[1]
out.mkdir(parents=True, exist_ok=True)
ds = Dataset(cfg["dataset"])
st, A = MT.Stations(ds), ds.weights / ds.weights.sum()
tr, te, mesh = ds.train_index, ds.test_index, dict(ds.mesh, weights=ds.weights)
X, Y, Xt, Yt = ds.X[tr], np.asarray(ds.Y[tr]), ds.X[te], np.asarray(ds.Y[te])
inside, places = inside_hull(Xt, X), C.SteepPlaces(ds)


def describe(name, M, S, cal):
    s = MT.shock_summary([MT.compare_shocks(MT.detect_shocks(x, r, m), MT.detect_shocks(x, p, m)) for m, y, q in zip(Xt[:, 0], Yt, M)
                          for x, r, p in zip(st.x_c, st.sections(y), st.sections(q))])
    f, c = MT.field_metrics(Yt, M, A), C.coverage(Yt, M, S, A, cal, places, Xt)
    row = {"model": name, "n_runs": len(Yt), "n_inside_hull": int(inside.sum()), **{k: v for k, v in MT.pooled(f).items()},
           "rmse_inside": f["mse"][inside].mean() ** 0.5, "rmse_outside_hull": f["mse"][~inside].mean() ** 0.5 if (~inside).any() else None,
           **{k: s[k] for k in ("shock_score_pct", "n_ref", "n_missed", "n_false", "shock_score_aft_pct", "n_ref_aft")},
           "sd_factor": cal["sd_factor"], "mean_sd_uncalibrated": (S @ A).mean(), "crps_calibrated": (MT.crps_gauss(
               Yt, M, cal["sd_factor"] * C.scale(S, cal["floor"])) @ A).mean()}
    for v, p in c["pointwise"].items():
        row.update({f"pointwise{v}_{k}": p[k] for k in ("coverage", "worst_run", "mean_width", "sq_error_outside", "steep_coverage",
                                                            "steep_worst_run", "shock_coverage", "shock_worst_run")})
        row[f"pointwise{v}_inside"] = C.coverage(Yt[inside], M[inside], S[inside], A, cal)["pointwise"][v]["coverage"]
    for v, p in c["whole_field"].items():
        row.update({f"whole{v}_hits": p["hits"], f"whole{v}_width": p["mean_width"]})
    lam, wide = cal["pointwise"]["0.9"], cal["factor_at_places"]["shock"]["0.9"]
    (Z, W), (_, near) = (places(Xt, Yt, M, S, cal["floor"], at=q)["shock"] for q in (Yt, M))
    k = C.inside(Z / np.where(near > 0, wide, lam), W, 1.0)
    s = 1 / places(Xt, Yt, Yt - 1, S, cal["floor"])["shock"][0]              # an error of 1 everywhere gives sigma on the station curves
    row.update(shock_runs=c["pointwise"]["0.9"]["shock_runs"], shock_rmse=np.average((Z * s) ** 2, weights=W) ** 0.5,
               shock_half_width90=lam * np.average(s, weights=W), wider90_factor_ratio=wide / lam, wider90_shock_coverage=k.mean(), wider90_shock_worst_run=k.min())
    return row


names = {"tps": REGISTRY["tps"], "podgp": REGISTRY["podgp"], "nfield": "m6sur.train_nf:Trained"}
cals, rows = {}, []
for name, spec in names.items():
    cals[name] = C.from_evaluate(cfg["dataset"], runs / ds.folder.name / name)
    C.save(cals[name], out / f"calibration_{name}.json")
    if name != "nfield" or -1 in cfg["folds"]:
        rows.append(describe(name, *model_class(spec)(seed=0).fit(X, Y, mesh).predict(Xt), cals[name]))
root = Path(cfg["out"]).expanduser()
ens = NF.NeuralFieldEnsemble.from_members([root / f"f{k}_s{s}/model" for s in cfg["seeds"] for k in ds.folds])
M, S = ens.predict(Xt)
parts = {k: ens.predict_fold(k, Xt) for k in ds.folds}
within = np.sqrt(np.mean([s**2 for _, s in parts.values()], 0))
rows += [describe("nfield_all_folds, seeds only", M, within, cals["nfield"]), describe("nfield_all_folds, total spread", M, S, cals["nfield"])]
single = [np.sqrt((np.square(p - Yt) @ A).mean()) for p, _ in parts.values()]
print(f"rmse of the {len(single)} fold models alone on the {len(te)} held-out runs: {min(single):.4f} to {max(single):.4f}, mean {np.mean(single):.4f}")
keys = list(dict.fromkeys(k for r in rows for k in r))
with open(out / "heldout.csv", "w", newline="") as f:
    w = csv.DictWriter(f, keys, lineterminator="\n")
    w.writeheader()
    w.writerows({k: f"{v:.5g}" if isinstance(v, float) else v for k, v in r.items()} for r in rows)

# CV+ bands of the network: need all fold members at prediction time, and have a bound for exchangeable runs.
cv, fold = [], ds.fold[tr]
Z = C.standardized(Y, *ens.predict_oof(X, fold))
for level in (0.8, 0.9):
    for kind, R in (("whole field", Z.max(1)), ("each point", Z)):
        lo, hi = C.cvplus_band({k: p[0] for k, p in parts.items()}, {k: p[1] for k, p in parts.items()}, fold, R, level)
        hit = (Yt >= lo) & (Yt <= hi)
        cv.append({"band": kind, "level": level, "n_runs": len(Yt), "area_coverage": float((hit @ A).mean()), "worst_run": float((hit @ A).min()),
                   "runs_fully_inside": int(hit.all(1).sum()), "mean_width": float(((hi - lo) @ A).mean()),
                   "bound_if_exchangeable": C.cvplus_bound(len(tr), len(ds.folds), level)})
with open(out / "heldout_cvplus.csv", "w", newline="") as f:
    w = csv.DictWriter(f, cv[0], lineterminator="\n")
    w.writeheader()
    w.writerows({k: f"{v:.5g}" if isinstance(v, float) else v for k, v in r.items()} for r in cv)
g, nose = C.steep_mask(places.geo, Yt), ds.coords[:, 0] - np.polyval([places.geo.planform[k] for k in ("le1", "le0")], ds.coords[:, 1])
nose = nose < 0.10 * np.polyval([places.geo.planform[f"te{k}"] - places.geo.planform[f"le{k}"] for k in (1, 0)], ds.coords[:, 1])
print(f"share of the steepest 5 % of the area that lies ahead of x/c 0.10: {((g & nose) @ A).sum() / (g @ A).sum():.2f}")
for r in rows:
    print(f"{r['model']:32s} rmse {r['rmse']:.4f} (inside hull {r['rmse_inside']:.4f}, {r['n_inside_hull']} runs) mae {r['mae']:.4f} worst {r['worst_rmse']:.4f} score {r['shock_score_pct']:.2f}"
          f" missed {r['n_missed']}/{r['n_ref']} false {r['n_false']} | sd factor {r['sd_factor']:.2f} crps {r['crps_calibrated']:.4f}")
    print("   points, coverage (inside hull; worst run; width): " + ", ".join(
        f"{v} %: {r[f'pointwise{k}_coverage']:.3f} ({r[f'pointwise{k}_inside']:.3f}; {r[f'pointwise{k}_worst_run']:.2f}; {r[f'pointwise{k}_mean_width']:.3f})" for k, v in (("0.6827", 68), ("0.9", 90), ("0.95", 95)))
          + "   whole field, hits (width): " + ", ".join(f"{v} %: {r[f'whole{k}_hits']}/{r['n_runs']} ({r[f'whole{k}_width']:.2f})" for k, v in (("0.6827", 68), ("0.9", 90), ("0.95", 95))))
    q = {k[13:]: v for k, v in r.items() if k.startswith("pointwise0.9_")}
    print(f"   90 % band where Cp changes fastest: steepest 5 % of the area {q['steep_coverage']:.3f} (worst run {q['steep_worst_run']:.2f}); near shocks {q['shock_coverage']:.3f} "
          f"(worst {q['shock_worst_run']:.2f}, {r['shock_runs']} runs; rms error {r['shock_rmse']:.3f}, half-width {r['shock_half_width90']:.3f}); squared error outside {q['sq_error_outside']:.2f}; {r['wider90_factor_ratio']:.1f} times wider near predicted "
          f"shocks: {r['wider90_shock_coverage']:.3f} (worst {r['wider90_shock_worst_run']:.2f})")
print("area mean on held-out runs: total spread %.4f, spread between seeds %.4f" % ((S @ A).mean(), (within @ A).mean()))
for r in cv:
    print({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()})
e = NF.NeuralFieldEnsemble().load(root / "ensemble") if -1 in cfg["folds"] else ens
NF.export_onnx(e, out / "nfield.onnx")
print("onnx", {**NF.check_onnx(e, out / "nfield.onnx", Xt), "bytes": (out / "nfield.onnx").stat().st_size, "members": len(e.members)})
import onnxruntime as ort  # noqa: E402

o, sec = ort.SessionOptions(), []
o.intra_op_num_threads = 1
q = ort.InferenceSession(str(out / "nfield.onnx"), o, providers=["CPUExecutionProvider"])
for x in Xt.astype(np.float32):
    t0 = time.perf_counter()
    q.run(None, {"points": e.features.astype(np.float32), "cond": x[None]})
    sec.append(time.perf_counter() - t0)
print(f"onnx, one condition, {ds.Y.shape[1]} points, one core: median {1e3 * np.median(sec):.1f} ms")

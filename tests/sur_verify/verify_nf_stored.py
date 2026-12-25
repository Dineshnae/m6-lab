"""Independent audit of the stored neural-field members: who was in the training, normalisation, held-out errors, times. No training.

    python verify_nf_stored.py [members|times|errors ...]        (machine 1, one core, under a minute, PYTHONPATH = code under test)
Own formulas; from m6sur only the dataset reader (areas, folds) and, where stated, its fingerprint.
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from m6sur import data as D

H = Path.home() / "m6/runs"
ROOTS = [H / "sur_nf/reh", H / "sur_nf/tune", H / "sur_nf/time", H / "sur_m6/dry_ext/work/nf"]
sets = {}


def dataset(path):
    if path not in sets:
        sets[path] = D.Dataset(path)
    return sets[path]


def forward(w, F, cond):
    """The documented network, written again in numpy (double precision)."""
    a = F[:, :3].astype(float) @ w["B"].astype(float)
    c = (np.asarray(cond, float) - w["cond_mid"]) / w["cond_half"]
    h, j = np.c_[np.sin(a), np.cos(a), F, np.tile(c, (len(F), 1))], 0
    while f"hidden.{j}.weight" in w:
        z = h @ w[f"hidden.{j}.weight"].T.astype(float) + w[f"hidden.{j}.bias"]
        h, j = z / (1 + np.exp(-z)), j + 1
    return w["out"][0] + w["out"][1] * (h @ w["last.weight"].T.astype(float) + w["last.bias"])[:, 0]


def weights(folder):
    with np.load(Path(folder) / "weights.npz") as z:
        return {k.split("/", 1)[1]: z[k] for k in z.files if k != "features"}, z["features"]


def members():
    """Every stored member: fitted runs, epochs, normalisation, against the dataset."""
    n, bad, norm, unfinished = defaultdict(int), [], defaultdict(float), []
    for root in ROOTS:
        for p in sorted(root.rglob("run.json")):
            r, tag = json.loads(p.read_text()), str(p.parent.relative_to(H))
            ds = dataset(r["dataset"])
            tr = ds.train_index
            drop = {r["fold"]} | ({r["inner_fold"]} if r["inner_fold"] is not None else set())
            want = [ds.case_ids[i] for i in tr if ds.fold[i] not in drop]
            group = str(p.parent.parent.relative_to(H))
            n[group] += 1
            if r["fit_runs"] != want:
                bad.append((tag, "fitted runs are not the training runs without the held-out fold(s)"))
            forbidden = {ds.case_ids[i] for i in range(len(ds.X)) if ds.split[i] != "train"}
            if set(r["fit_runs"]) & forbidden:
                bad.append((tag, "test or tunnel run in the fit"))
            done = (p.parent / "metrics.json").exists()
            if not done:
                unfinished.append((tag, r["epochs_done"], r["net"]["epochs"]))
                continue
            if r["epochs_done"] != r["net"]["epochs"]:
                bad.append((tag, "finished with another number of epochs"))
            m = json.loads((p.parent / "metrics.json").read_text())
            scored = [ds.case_ids[i] for i in tr if ds.fold[i] == m["scored_fold"]] if m["scored_fold"] >= 0 else []
            if m["runs"] != scored or set(scored) & set(r["fit_runs"]):
                bad.append((tag, "scored runs are wrong or were fitted"))
            w, _ = weights(p.parent / "model")
            fit = [i for i in tr if ds.fold[i] not in drop]
            Y, A, X = np.asarray(ds.Y[fit], float), ds.weights / ds.weights.sum(), ds.X[fit]
            mu = (Y @ A).mean()
            sd = np.sqrt(((Y - mu) ** 2 @ A).mean())
            mirror = r["net"]["mirror"]
            hi, lo = X.max(0), X.min(0)
            mid = [(lo[0] + hi[0]) / 2, 0 if mirror else (lo[1] + hi[1]) / 2]
            half = [(hi[0] - lo[0]) / 2, np.abs(X[:, 1]).max() if mirror else (hi[1] - lo[1]) / 2]
            norm[group] = max(norm[group], abs(w["out"][0] - mu), abs(w["out"][1] - sd), np.abs(w["cond_mid"] - mid).max(), np.abs(w["cond_half"] - half).max())
            all_mu = (np.asarray(ds.Y[tr], float) @ A).mean()
            norm[group + " (if all training runs had been used)"] = max(norm[group + " (if all training runs had been used)"], abs(w["out"][0] - all_mu))
    print("members per folder:", dict(n))
    print("violations:", bad or "none")
    print("unfinished:", unfinished)
    print("largest difference of the stored normalisation from my values of the fitted runs:")
    for k, v in norm.items():
        print(f"   {k}: {v:.1e}")
    print("test sets opened (record files of evaluate.py):", [str(q) for q in H.rglob("TEST_OPENED.json")] or "none")


def times():
    """Seconds per epoch from log.csv of every member, by setting. First epoch left out."""
    g = defaultdict(list)
    for root in ROOTS:
        for p in sorted(root.rglob("log.csv")):
            r = json.loads((p.parent / "run.json").read_text())
            s = np.array([float(x["seconds"]) for x in csv.DictReader(open(p))])
            q = r["net"]
            where = "ext" if r["surface_points"] > 1e5 else "g2"
            g[where, q["width"], q["batch"], q["threads"], len(r["fit_runs"]), q["epochs"], str(root.relative_to(H)).split("/")[0]].append(
                (np.median(s[1:]), s.sum(), s.max(), 1e6 * np.median(s[1:]) / r["points_per_epoch"], len(r["calls"])))
    print("mesh width batch threads runs epochs source: members, seconds per epoch (min, median, max), slowest epoch, training seconds per member (median), microseconds per point")
    for k, v in sorted(g.items(), key=str):
        v = np.array(v)
        print("  ", *k, f": {len(v)}, {v[:, 0].min():.3f} {np.median(v[:, 0]):.3f} {v[:, 0].max():.3f}, {v[:, 2].max():.2f}, {np.median(v[:, 1]):.1f}, {np.median(v[:, 3]):.2f}")
    for root in (H / "sur_m6/dry_ext/work/nf",):
        t = [json.loads(p.read_text()) for p in root.rglob("run.json")]
        s = sum(r["training_seconds"] for r in t)
        e = {r["net"]["epochs"] for r in t}
        c = sum(q["seconds"] for r in t for q in r["calls"])
        print(f"dry run: {len(t)} members, epochs {e}, training {s:.0f} s, calls {c:.0f} s; scaled to 64 epochs {s * 64 / min(e) / 3600:.3f} core hours")
        print("   by number of fitted runs:", {n: (sum(len(r["fit_runs"]) == n for r in t), round(sum(r["training_seconds"] for r in t if len(r["fit_runs"]) == n), 1)) for n in sorted({len(r["fit_runs"]) for r in t})})


def errors():
    """Held-out predictions from the stored weights with my own network code; pooled errors against the tables."""
    root, ds = H / "sur_nf/reh", dataset(str(H / "sur_nf/reh/g2_40"))
    A = ds.weights / ds.weights.sum()
    for v in ("a", "b"):
        mse, diff, oof, ids = [], 0.0, 0.0, []
        for k in ds.folds:
            d = root / v / f"f{k}_s0"
            w, F = weights(d / "model")
            with np.load(d / "heldout.npz") as z:
                idx, cp = z["index"], z["cp"]
            assert (ds.fold[idx] == k).all() and (ds.split[idx] == "train").all()
            P = np.stack([forward(w, F, x) for x in ds.X[idx]])
            diff = max(diff, np.abs(P - cp).max())
            q = root / f"units_a/g2_40/nfield/oof_f{k}_seed0.npz"
            if v == "a":
                with np.load(q) as z:
                    oof = max(oof, np.abs(z["mean"] - cp).max(), np.abs(z["case"] - idx).max())
            mse += ((P - np.asarray(ds.Y[idx], float)) ** 2 @ A).tolist()
            ids += idx.tolist()
        assert sorted(ids) == ds.train_index.tolist()
        print(f"variant {v}: my network code against stored held-out predictions: {diff:.1e}; pooled RMSE {np.mean(mse) ** .5:.5f} ({len(mse)} runs), worst run {max(mse) ** .5:.4f}"
              + (f"; field used for the calibration against the held-out predictions {oof:.1e}" if v == "a" else ""))
        if v == "a":
            tuned = [i for i, c in enumerate(ids) if ds.case_ids[c][-3:] in ("024", "033", "035", "056", "067")]
            print("   without the runs scored in the tuning:", f"{np.mean(np.delete(mse, tuned)) ** .5:.4f} ({len(mse) - len(tuned)} runs)")
            f = {i: m for i, m in zip(ids, mse)}
            print("   fold 0, rmse per run:", {ds.case_ids[i][-3:]: round(f[i] ** .5, 4) for i in ids if ds.fold[i] == 0})
    for v in ("a_long", "c_long"):
        with np.load(root / v / "f0_s0/heldout.npz") as z:
            print(f"variant {v}, fold 0:", {ds.case_ids[i][-3:]: round(float(((c - np.asarray(ds.Y[i], float)) ** 2 @ A) ** .5), 4) for i, c in zip(z["index"], z["cp"])},
                  f"pooled {np.mean([((c - np.asarray(ds.Y[i], float)) ** 2 @ A) for i, c in zip(z['index'], z['cp'])]) ** .5:.4f}")
    for m in ("podgp", "tps"):
        mse = []
        for k in ds.folds:
            with np.load(root / f"units/g2_40/{m}/oof_f{k}_seed0.npz") as z:
                mse += ((z["mean"].astype(float) - np.asarray(ds.Y[z["case"]], float)) ** 2 @ A).tolist()
        print(f"{m}: pooled RMSE {np.mean(mse) ** .5:.5f}")


for name in (sys.argv[1:] or ["members", "times", "errors"]) if __name__ == "__main__" else []:
    print(f"\n== {name}: {globals()[name].__doc__.splitlines()[0]}", flush=True)
    globals()[name]()

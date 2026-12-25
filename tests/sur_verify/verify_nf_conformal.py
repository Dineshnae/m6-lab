"""Independent check of conformal.py: factors by brute force, coverage on synthetic runs, bounds, stored calibrations. numpy only, no training.

    python verify_nf_conformal.py STAGE ...       (one core, each stage under a minute, PYTHONPATH = code under test)
Bounds were read in the papers: Barber et al. 1905.02928 Theorems 1 and 4, Gupta et al. 1910.10562 Theorem 3, Angelopoulos et al. 2208.02814
equation 4 and Theorems 1 and 2.
"""
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from m6sur import conformal as C

H = Path.home() / "m6/runs"
P = 240
W = np.random.default_rng(100).lognormal(0, 0.7, P)          # uneven point areas
A = W / W.sum()


def brute(Z, w, level):
    """Smallest factor with (sum of missed area fractions + 1) / (n + 1) <= 1 - level, by trying every candidate."""
    a = np.asarray(w, float) / np.sum(w)
    for lam in np.r_[0.0, np.unique(Z)]:
        if (((Z > lam) @ a).sum() + 1) / (len(Z) + 1) <= 1 - level + 1e-12:
            return float(lam)
    return math.inf


def algebra():
    """Factors, quantiles and bounds against own formulas, ties and tiny samples included."""
    rng, n_bad, q_bad, l_bad, m = np.random.default_rng(1), 0, 0, 0, 0
    for t in range(400):
        n, p, level = int(rng.integers(2, 31)), int(rng.integers(1, 26)), float(rng.choice([0.5, 0.6827, 0.8, 0.9, 0.95]))
        Z, w = np.abs(rng.normal(size=(n, p))), rng.uniform(0.01, 2, p)
        if t % 2:
            Z = np.round(Z, 1)                                             # many ties
        a, b = C.pointwise_factor(Z, w, level), brute(Z, w, level)
        n_bad += not (a == b or (math.isinf(a) and math.isinf(b)))
        if n > 2:
            i = int(rng.integers(n))
            a, b = C._Ranked(Z, w).factor(level, leave=i), brute(np.delete(Z, i, 0), w, level)
            l_bad += not (a == b or (math.isinf(a) and math.isinf(b)))
        s = np.sort(Z.max(1))
        own = next((x for x in s if (Z.max(1) <= x).sum() >= (n + 1) * level - 1e-9), math.inf)
        q_bad += C.conformal_quantile(Z.max(1), level) != own
        m += 1
    print(f"{m} random problems (half with ties): pointwise factor differs in {n_bad}, leave-one-out factor in {l_bad}, whole-field quantile in {q_bad}")
    print("smallest n with a finite band:", {v: (next(n for n in range(1, 200) if math.isfinite(C.conformal_quantile(np.arange(n), v))), C.min_runs(v)) for v in (0.6827, 0.9, 0.95)})
    barber = lambda n, K, a: 1 - 2 * a - min(2 * (1 - 1 / K) / (n / K + 1), (1 - K / n) / (K + 1))
    gupta = lambda n, K, a: 1 - 2 * a - min((1 - K / n) / (K + 1), 2 * (K - 1) * (1 - a) / (n + K))
    d, below, c = 0.0, 0, 0
    for n in range(4, 201):
        for K in range(2, n + 1):
            for a in (0.05, 0.1, 0.2, 0.3173) if n % K == 0 else ():
                d, below, c = max(d, abs(C.cvplus_bound(n, K, 1 - a) - barber(n, K, a))), below + (gupta(n, K, a) < barber(n, K, a) - 1e-15), c + 1
    print(f"cvplus_bound against Theorem 4 of 1905.02928 for {c} (n, K, alpha): largest difference {d:.1e}; Theorem 3 of 1910.10562 lies below it in {below} cases")
    print("90 % level:", {(n, K): round(C.cvplus_bound(n, K, 0.9), 4) for n, K in ((60, 10), (60, 5), (40, 10), (58, 10), (40, 40))})


BASIS = np.array([np.cos(np.linspace(0, math.pi, P) * k + k) for k in range(6)])
BASIS /= np.sqrt((BASIS**2).sum(0))


def runs(rng, n, kind):
    """Exchangeable runs. Stated spread S; the true error scale is 2 S. 'independent' points, or 'smooth' (6 modes, run amplitude varies)."""
    S = 0.01 * rng.lognormal(0, 0.5, (n, 1)) * (0.4 + rng.random((n, P)))
    M = rng.normal(size=(n, P))
    if kind == "independent":
        e = rng.normal(size=(n, P))
    else:
        e = rng.normal(size=(n, len(BASIS))) @ BASIS * rng.lognormal(0, 0.6, (n, 1))
    return M + 2 * S * e, M, S


def coverage(sizes=((40, 0.0), (58, 0.005)), reps=1300):
    """Coverage of new runs over many repetitions, calibrate() and coverage() as they are, against the exact expectation."""
    levels = (0.6827, 0.9, 0.95)
    for n, floor in sizes:
        for kind in ("independent", "smooth"):
            rng, pw, wf, loo, t = np.random.default_rng(n), [], [], [], time.time()
            for r in range(reps):
                Y, M, S = runs(rng, n + 6, kind)
                c = C.calibrate(Y[:n], M[:n], S[:n], W, levels, floor)
                q = C.coverage(Y[n:], M[n:], S[n:], W, c)
                pw.append([q["pointwise"][f"{v:g}"]["coverage"] for v in levels])
                wf.append([q["whole_field"][f"{v:g}"]["hits"] / 6 for v in levels])
            pw, wf = np.array(pw), np.array(wf)
            for j, v in enumerate(levels):
                k = math.ceil((n + 1) * v - 1e-9)
                m, se = wf[:, j].mean(), wf[:, j].std(ddof=1) / reps**0.5
                a, sa = pw[:, j].mean(), pw[:, j].std(ddof=1) / reps**0.5
                print(f"n {n} floor {floor} {kind:11s} nominal {v:.4f}: whole field {m:.4f} +- {se:.4f}, exact {k / (n + 1):.4f} ({(m - k / (n + 1)) / se:+.1f} se)"
                      f" | pointwise {a:.4f} +- {sa:.4f}, allowed {v:.4f} to {v + 2 / (n + 1):.4f}: {'ok' if v - 3 * sa <= a <= v + 2 / (n + 1) + 3 * sa else 'OUTSIDE'}")
            print(f"   [{time.time() - t:.0f} s]", flush=True)


def known():
    """Known error scale (2 S, normal): the factors must approach 2 z for many runs."""
    from statistics import NormalDist
    rng = np.random.default_rng(5)
    Y, M, S = runs(rng, 1500, "independent")
    c = C.calibrate(Y, M, S, W, floor=0.0)
    for v in (0.6827, 0.9, 0.95):
        z = NormalDist().inv_cdf((1 + v) / 2)
        print(f"level {v}: factor {c['pointwise'][f'{v:g}']:.4f}, exact {2 * z:.4f}")
    print("sd_factor", round(c["sd_factor"], 4))


def cvplus():
    """CV+ with real refits: own band against cvplus_band, coverage against the bounds, and the factor on a final model for an unstable fit."""
    rng, n, K = np.random.default_rng(8), 40, 10
    p, level = 25, 0.9
    folds = np.arange(n) % K

    def one(d, K, folds, reps, noise):
        wf = np.zeros(4)                                    # CV+ whole field, CV+ each point, cross-conformal set, factor on the final model
        pt, diff, inside_ok = [], 0.0, True
        B = rng.normal(size=(d, p)) / d**0.5
        w = np.ones(p)
        for _ in range(reps):
            X = rng.normal(size=(n + 1, d))
            Y = X @ B + noise * rng.standard_t(4, size=(n + 1, p))
            mu, sd, Z = {}, {}, np.empty((n, p))
            for k in range(K):
                f = folds != k
                b = np.linalg.lstsq(X[:n][f], Y[:n][f], rcond=None)[0]
                s = 0.05 * (1 + 0.5 * np.abs(np.sin(X[:, :1] * (k + 1) + np.arange(p))))       # a spread that differs between folds
                mu[k], sd[k] = X[n:] @ b, s[n:]
                v = np.flatnonzero(~f)
                Z[v] = C.standardized(Y[v], X[v] @ b, s[v], 0.0)
            R = Z.max(1)
            lo, hi = C.cvplus_band(mu, sd, folds, R, level, floor=0.0)
            kk = math.ceil((n + 1) * level - 1e-9)
            up = np.sort([mu[k][0] + R[i] * sd[k][0] for i, k in enumerate(folds)], 0)[kk - 1]
            dn = np.sort([mu[k][0] - R[i] * sd[k][0] for i, k in enumerate(folds)], 0)[n - kk]
            diff = max(diff, np.abs(up - hi[0]).max(), np.abs(dn - lo[0]).max())
            y = Y[n]
            hit = bool(((y >= lo[0]) & (y <= hi[0])).all())
            cross = sum(np.max(np.abs(y - mu[k][0]) / sd[k][0]) > R[i] for i, k in enumerate(folds)) < level * (n + 1)
            inside_ok &= hit or not cross                   # the band must contain the cross-conformal set
            lo2, hi2 = C.cvplus_band(mu, sd, folds, Z, level, floor=0.0)
            pt.append(((y >= lo2[0]) & (y <= hi2[0])).mean())
            b = np.linalg.lstsq(X[:n], Y[:n], rcond=None)[0]
            s = 0.05 * (1 + 0.5 * np.abs(np.sin(X[n:, :1] + np.arange(p))))
            wf += [hit, 0, cross, bool((np.abs(y - X[n] @ b) / s[0] <= C.conformal_quantile(R, level)).all())]
        wf /= reps
        print(f"   {d} inputs, {n} runs, K {K}: own band against cvplus_band {diff:.1e}; coverage of new runs: CV+ whole field {wf[0]:.3f}, cross-conformal {wf[2]:.3f}, "
              f"CV+ each point {np.mean(pt):.3f}, bound {C.cvplus_bound(n, K, level):.3f}; one factor on the final model {wf[3]:.3f}; (standard error {0.3 / reps**.5:.3f}); band contains the cross-conformal set: {inside_ok}")

    one(3, 10, folds, 700, 0.1)
    one(40, 10, folds, 700, 0.1)
    one(36, 10, folds, 700, 0.1)
    one(5, 40, np.arange(n), 200, 0.1)


# ---------------------------------------------------------------- stored results
def sorted_runs(Z, a):
    o = np.argsort(Z, 1)
    z = np.take_along_axis(Z, o, 1)
    return z, np.cumsum(a[o], 1)


def missed(z, cum, lam):
    """Missed area fraction of every run, from its sorted scores."""
    k = np.array([np.searchsorted(q, lam, side="right") for q in z])
    return 1 - np.where(k > 0, cum[np.arange(len(z)), np.maximum(k, 1) - 1], 0)


def bisect(z, cum, level):
    n, lo, hi = len(z), 0.0, float(z.max())
    if ((1 - level) * (n + 1)) < 1:
        return math.inf
    for _ in range(60):
        mid = (lo + hi) / 2
        ok = (missed(z, cum, mid).sum() + 1) / (n + 1) <= 1 - level + 1e-12
        lo, hi = (lo, mid) if ok else (mid, hi)
    return hi


def oof(ds, folder):
    case, M, S = [], [], []
    for k in ds.folds:
        with np.load(folder / f"oof_f{k}_seed0.npz") as z:
            assert (ds.fold[z["case"]] == k).all() and (ds.split[z["case"]] == "train").all()
            case += z["case"].tolist()
            M.append(z["mean"].astype(float))
            S.append(z["sd"].astype(float))
    assert sorted(case) == ds.train_index.tolist()
    return np.array(case), np.concatenate(M), np.concatenate(S)


def stored():
    """The calibration files and the held-out table of the rehearsal, recomputed from the stored fields."""
    from m6sur.data import Dataset
    from m6sur.evaluate import REGISTRY, model_class
    from verify_nf_stored import forward, weights
    root = H / "sur_nf/reh"
    ds = Dataset(root / "g2_40")
    a, te, tr = ds.weights / ds.weights.sum(), ds.test_index, ds.train_index
    Yt = np.asarray(ds.Y[te], float)
    table = {r["model"]: r for r in csv.DictReader(open(root / "held_a/heldout.csv"))}
    for m, units, row in (("nfield", "units_a", "nfield_all_folds, seeds only"), ("podgp", "units_a", "podgp"), ("tps", "units_a", "tps")):
        folder = root / units / "g2_40" / m
        case, M, S = oof(ds, folder)
        cal = json.loads((root / f"held_a/calibration_{m}.json").read_text())
        Z = np.abs(np.asarray(ds.Y[case], float) - M) / np.sqrt(S**2 + 0.005**2)
        z, cum = sorted_runs(Z, a)
        mine = {v: bisect(z, cum, v) for v in (0.6827, 0.9, 0.95)}
        s = np.sort(Z.max(1))
        whole = {v: s[math.ceil(41 * v - 1e-9) - 1] for v in mine}
        dev = max(max(abs(cal["pointwise"][f"{v:g}"] / mine[v] - 1), abs(cal["whole_field"][f"{v:g}"] / whole[v] - 1)) for v in mine)
        same = sorted(cal["runs"]) == sorted(ds.case_ids[i] for i in tr)
        if m == "nfield":
            P_ = []
            for k in ds.folds:
                w, F = weights(root / f"a/f{k}_s0/model")
                P_.append([forward(w, F, x) for x in ds.X[te]])
            Mt, St = np.mean(P_, 0), np.zeros_like(Yt)
        else:
            Mt, St = model_class(REGISTRY[m])(seed=0).fit(ds.X[tr], np.asarray(ds.Y[tr]), dict(ds.mesh, weights=ds.weights)).predict(ds.X[te])
        E = np.abs(Yt - Mt)
        sg = np.sqrt(St**2 + 0.005**2)
        cov = {v: (E <= mine[v] * sg) @ a for v in mine}
        r = table[row]
        print(f"{m}: factors {({v: round(mine[v], 4) for v in mine})}, whole field {({v: round(float(whole[v]), 2) for v in mine})}; largest relative difference from the stored file {dev:.1e}; calibration runs = the 40 training runs: {same}")
        print(f"   18 held-out runs, RMSE {np.mean(E**2 @ a) ** .5:.4f} (table {float(r['rmse']):.4f}); 90 % band covers {cov[0.9].mean():.4f}, worst run {cov[0.9].min():.3f} (table {r['pointwise0.9_coverage']}, {r['pointwise0.9_worst_run']}); "
              f"width {2 * mine[0.9] * (sg @ a).mean():.4f} (table {r['pointwise0.9_mean_width']}); runs inside everywhere {int((E <= whole[0.9] * sg).all(1).sum())} of {len(te)} (table {r['whole0.9_hits']}), width {2 * whole[0.9] * (sg @ a).mean():.3f} (table {r['whole0.9_width']})")
        below = np.sort(cov[0.9])
        print("   coverage of the single runs, lowest five:", np.round(below[:5], 3), "; runs below 90 %:", int((below < 0.9).sum()), "of 18; share of squared error outside the band",
              round(float(((E**2 * (E > mine[0.9] * sg)) @ a).sum() / (E**2 @ a).sum()), 3), "; expected in-sample coverage", round(1 - (0.1 * 41 - 1) / 40, 4))
        print("   68 % and 95 % band:", {v: (round(float(cov[v].mean()), 4), round(float(cov[v].min()), 3)) for v in (0.6827, 0.95)}, "table:", {v: (r[f"pointwise{v:g}_coverage"], r[f"pointwise{v:g}_worst_run"]) for v in (0.6827, 0.95)})


def external():
    """Leave-one-out coverage on the external set, 58 runs, recomputed with own code from the stored out-of-fold fields."""
    from m6sur.data import Dataset
    ds = Dataset(Path.home() / "m6/data/ext_immordino")
    a = ds.weights / ds.weights.sum()
    table = {r["model"]: r for r in csv.DictReader(open(H / "sur_nf/calibration.csv"))}
    for m in ("podgp", "tps"):
        case, M, S = oof(ds, H / "sur_models/ext_immordino" / m)
        Z = np.abs(np.asarray(ds.Y[case], float) - M) / np.sqrt(S**2 + 0.005**2)
        z, cum = sorted_runs(Z, a)
        f = bisect(z, cum, 0.9)
        c = []
        for i in range(len(z)):
            o = np.arange(len(z)) != i
            c.append(1 - missed(z[[i]], cum[[i]], bisect(z[o], cum[o], 0.9))[0])
        r = table[f"external 58 runs: {m}"]
        print(f"{m}: {len(z)} runs, 90 % factor {f:.4f} (table {r['point_factor_90']}), leave-one-out coverage {np.mean(c):.4f}, worst run {min(c):.4f} (table {r['loo_coverage_90']}, {r['loo_worst_run_90']})")


def training_only():
    """What the calibration reads: garbage in the runs that are not training runs, and files that hold a wrong run."""
    import shutil
    from m6sur.data import Dataset
    root, tmp = H / "sur_nf/reh", Path("only_scratch")
    units = root / "units_a/g2_40/nfield"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(root / "g2_40", tmp / "g2_40")
    ds = Dataset(tmp / "g2_40")
    y = np.load(tmp / "g2_40/cp.npy")
    y[ds.test_index] = 1e3 * np.random.default_rng(0).normal(size=y[ds.test_index].shape)
    np.save(tmp / "g2_40/cp.npy", y)
    a, b = C.from_evaluate(root / "g2_40", units), C.from_evaluate(tmp / "g2_40", units)
    changed = np.abs(np.asarray(Dataset(tmp / "g2_40").Y[ds.test_index], float) - np.asarray(Dataset(root / "g2_40").Y[ds.test_index], float)).max()
    print(f"garbage in the {len(ds.test_index)} held-out runs (fields changed by up to {changed:.0f}): calibration identical {a == b}")
    y[ds.train_index[0]] += 1.0
    np.save(tmp / "g2_40/cp.npy", y)
    print("control, one training run shifted by 1: calibration identical", C.from_evaluate(tmp / "g2_40", units) == a)
    for what in ("a held-out run in place of a training run", "one training run twice"):
        shutil.rmtree(tmp / "u", ignore_errors=True)
        shutil.copytree(units, tmp / "u")
        with np.load(tmp / "u/oof_f0_seed0.npz") as z:
            q = {k: z[k].copy() for k in z.files}
        q["case"][0] = ds.test_index[0] if what.startswith("a held") else q["case"][1]
        np.savez(tmp / "u/oof_f0_seed0.npz", **q)
        try:
            C.from_evaluate(root / "g2_40", tmp / "u")
            print(what, "-> ACCEPTED")
        except ValueError as e:
            print(what, "-> refused:", e)
    shutil.rmtree(tmp)


def heldout_cvplus():
    """The CV+ table of the rehearsal, recomputed with sorted lists from the ten stored fold networks."""
    from m6sur.data import Dataset
    from verify_nf_stored import forward, weights
    root = H / "sur_nf/reh"
    ds = Dataset(root / "g2_40")
    a, te, tr = ds.weights / ds.weights.sum(), ds.test_index, ds.train_index
    Yt = np.asarray(ds.Y[te], float)
    mu, R, fold = {}, [], []
    for k in ds.folds:
        w, F = weights(root / f"a/f{k}_s0/model")
        mu[k] = np.array([forward(w, F, x) for x in ds.X[te]])
        for i in tr[ds.fold[tr] == k]:
            R.append(np.abs(np.asarray(ds.Y[i], float) - forward(w, F, ds.X[i])))          # sd = 0 with one seed, so sigma = floor cancels
            fold.append(k)
    R = np.array(R)
    n, table = len(R), {(r["band"], float(r["level"])): r for r in csv.DictReader(open(root / "held_a/heldout_cvplus.csv"))}
    for v in (0.8, 0.9):
        k = math.ceil((n + 1) * v - 1e-9)
        for band in ("whole field", "each point"):
            r = R.max(1)[:, None] if band == "whole field" else R
            hit, width = [], []
            for j in range(len(te)):
                m = np.array([mu[f][j] for f in fold])
                hi, lo = np.sort(m + r, 0)[k - 1], np.sort(m - r, 0)[n - k]
                hit.append((Yt[j] >= lo) & (Yt[j] <= hi))
                width.append((hi - lo) @ a)
            hit, t = np.array(hit), table[(band, v)]
            print(f"{band} {v}: area coverage {(hit @ a).mean():.4f}, worst run {(hit @ a).min():.4f}, runs inside {int(hit.all(1).sum())}, width {np.mean(width):.5g} | table {t['area_coverage']}, {t['worst_run']}, {t['runs_fully_inside']}, {t['mean_width']}")


def steep():
    """Where the 90 % pointwise band fails: coverage on the steepest 5 % and 2 % of the area of each run (out-of-fold, 40 training runs; and 18 held-out runs)."""
    from m6sur.data import Dataset
    from m6sur.evaluate import REGISTRY, model_class
    from m6sur.nfield import Geometry
    from verify_nf_stored import forward, weights
    root = H / "sur_nf/reh"
    ds = Dataset(root / "g2_40")
    a, te, tr = ds.weights / ds.weights.sum(), ds.test_index, ds.train_index
    geo = Geometry(ds)

    def mask(Y, share):
        G = geo.steepness(Y)
        out = np.zeros(G.shape, bool)
        for i, g in enumerate(G):
            o = np.argsort(-g)
            out[i, o[:np.searchsorted(np.cumsum(a[o]), share) + 1]] = True
        return out

    for m in ("nfield", "podgp", "tps"):
        case, M, S = oof(ds, root / "units_a/g2_40" / m)
        cal = json.loads((root / f"held_a/calibration_{m}.json").read_text())
        lam = cal["pointwise"]["0.9"]
        if m == "nfield":
            Mt = np.mean([[forward(*weights(root / f"a/f{k}_s0/model"), x) for x in ds.X[te]] for k in ds.folds], 0)
            St = np.zeros_like(Mt)
        else:
            Mt, St = model_class(REGISTRY[m])(seed=0).fit(ds.X[tr], np.asarray(ds.Y[tr]), dict(ds.mesh, weights=ds.weights)).predict(ds.X[te])
        text = []
        for name, Y, P_, s in (("40 out-of-fold", np.asarray(ds.Y[case], float), M, S), ("18 held out", np.asarray(ds.Y[te], float), Mt, St)):
            ok = np.abs(Y - P_) <= lam * np.sqrt(s**2 + 0.005**2)
            q = {}
            for share in (0.05, 0.02):
                k = mask(Y, share)
                q[share] = (ok * k @ a).sum() / (k @ a).sum()
            k = mask(Y, 0.05)
            text.append(f"{name}: whole surface {(ok @ a).mean():.3f}, steepest 5 % of the area {q[0.05]:.3f}, steepest 2 % {q[0.02]:.3f}, the other 95 % {(ok * ~k @ a).sum() / (~k @ a).sum():.3f}")
        print(f"{m}, nominal 0.90: " + "; ".join(text))


def dry3():
    """Three seeds, the kind that ships (dry run of the pipeline, 12 epochs): calibrated out of fold, judged on 18 stand-in runs by the final fit."""
    from m6sur.data import Dataset
    from verify_nf_stored import forward, weights
    R = H / "sur_m6/dry_ext"
    view = Dataset(R / "work/view")
    a = view.weights / view.weights.sum()
    nf, units = next((R / "work/nf").glob("cv_*")), next((R / "work/units_nf").glob("cv_*")) / "view/nfield"
    case, M, S = oof(view, units)
    Y = np.asarray(view.Y[case], float)
    own = np.empty((3,) + Y.shape)
    for k in view.folds:
        for s in range(3):
            w, F = weights(nf / f"f{k}_s{s}/model")
            for j in np.flatnonzero(view.fold[case] == k):
                own[s, j] = forward(w, F, view.X[case[j]])
    print(f"out-of-fold mean and spread of three seeds, own formula against the stored fields: {np.abs(own.mean(0) - M).max():.1e}, {np.abs(own.std(0, ddof=1) - S).max():.1e}")
    A, B = Dataset(R / "dataset"), Dataset(R / "hidden")
    keep = A.split != "train"
    X, Yt = np.r_[A.X[keep], B.X], np.r_[np.asarray(A.Y)[keep], np.asarray(B.Y)].astype(float)
    final = np.array([[forward(*weights(nf / f"f-1_s{s}/model"), x) for x in X] for s in range(3)])
    m, sd = final.mean(0), final.std(0, ddof=1)
    for name, S1, S2 in (("spread of the seeds", S, sd), ("constant width", 0 * S, 0 * sd)):
        z, cum = sorted_runs(np.abs(Y - M) / np.sqrt(S1**2 + 0.005**2), a)
        lam = bisect(z, cum, 0.9)
        q = np.sort(z[:, -1])[math.ceil(41 * 0.9 - 1e-9) - 1]
        sg = np.sqrt(S2**2 + 0.005**2)
        c = (np.abs(Yt - m) <= lam * sg) @ a
        print(f"{name}: 90 % factor {lam:.4g}, {len(X)} stand-in runs, coverage {c.mean():.4f}, worst {c.min():.3f}, width {2 * lam * (sg @ a).mean():.4f}; whole field {int((np.abs(Yt - m) <= q * sg).all(1).sum())} inside, width {2 * q * (sg @ a).mean():.3f}; RMSE {np.sqrt((np.square(Yt - m) @ a).mean()):.4f}; area-mean spread {(S2 @ a).mean():.4f}")


def paired():
    """Beta 2 against beta 0 on the 40 runs of the cross-validation: paired bootstrap over runs, own errors from the stored fields."""
    from m6sur.data import Dataset
    root = H / "sur_nf/reh"
    ds = Dataset(root / "g2_40")
    a, e = ds.weights / ds.weights.sum(), {}
    for v in "ab":
        for k in ds.folds:
            with np.load(root / f"{v}/f{k}_s0/heldout.npz") as z:
                for i, p in zip(z["index"], z["cp"].astype(float)):
                    e[v, int(i)] = np.square(p - np.asarray(ds.Y[i], float)) @ a
    A, B = (np.array([e[v, i] for i in ds.train_index.tolist()]) for v in "ab")
    pick = np.random.default_rng(0).integers(0, len(A), (20000, len(A)))
    r = np.sqrt(B[pick].mean(1) / A[pick].mean(1))
    print(f"RMSE b {B.mean() ** .5:.5f}, a {A.mean() ** .5:.5f}: ratio {np.sqrt(B.mean() / A.mean()):.3f}, 95 % interval {np.quantile(r, .025):.3f} to {np.quantile(r, .975):.3f}; b worse in {int((B > A).sum())} of {len(A)} runs")


def ratios():
    """RMSE of the networks against the two baselines, with a paired bootstrap over runs, and without the runs that the tuning had scored."""
    from m6sur.data import Dataset
    from m6sur.evaluate import REGISTRY, model_class
    from verify_nf_stored import forward, weights
    root = H / "sur_nf/reh"
    ds = Dataset(root / "g2_40")
    a, te, tr = ds.weights / ds.weights.sum(), ds.test_index, ds.train_index
    Yt, cv, ho = np.asarray(ds.Y[te], float), {}, {}
    for m in ("nfield", "podgp", "tps"):
        case, M, _ = oof(ds, root / "units_a/g2_40" / m)
        cv[m] = (np.square(M - np.asarray(ds.Y[case], float)) @ a)[np.argsort(case)]
        if m == "nfield":
            P_ = np.mean([[forward(*weights(root / f"a/f{k}_s0/model"), x) for x in ds.X[te]] for k in ds.folds], 0)
        else:
            P_ = model_class(REGISTRY[m])(seed=0).fit(ds.X[tr], np.asarray(ds.Y[tr]), dict(ds.mesh, weights=ds.weights)).predict(ds.X[te])[0]
        ho[m] = np.square(P_ - Yt) @ a
    rng = np.random.default_rng(1)
    tuned = ("024", "033", "035", "056", "067")
    for name, e, idx in (("40 runs, cross-validation", cv, np.sort(tr)), ("18 held-out runs", ho, te)):
        keep = np.array([ds.case_ids[i][-3:] not in tuned for i in idx])
        pick = rng.integers(0, len(idx), (20000, len(idx)))
        print(name, {m: round(v.mean() ** 0.5, 5) for m, v in e.items()}, f"; without the {int((~keep).sum())} tuned runs:", {m: round(v[keep].mean() ** 0.5, 5) for m, v in e.items()})
        for b in ("podgp", "tps"):
            r = np.sqrt(e["nfield"][pick].mean(1) / e[b][pick].mean(1))
            print(f"   ratio to {b}: {np.sqrt(e['nfield'].mean() / e[b].mean()):.3f}, 95 % interval {np.quantile(r, .025):.3f} to {np.quantile(r, .975):.3f}; networks better in {int((e['nfield'] < e[b]).sum())} of {len(idx)} runs")


def steep3():
    """The same question for three seeds (dry run, 12 epochs): coverage of the 90 % band on the steepest 5 % of the area."""
    from m6sur.data import Dataset
    from m6sur.nfield import Geometry
    from verify_nf_stored import forward, weights
    R = H / "sur_m6/dry_ext"
    view = Dataset(R / "work/view")
    a, geo = view.weights / view.weights.sum(), Geometry(view)
    nf, units = next((R / "work/nf").glob("cv_*")), next((R / "work/units_nf").glob("cv_*")) / "view/nfield"
    case, M, S = oof(view, units)
    Y = np.asarray(view.Y[case], float)
    A, B = Dataset(R / "dataset"), Dataset(R / "hidden")
    keep = A.split != "train"
    X, Yt = np.r_[A.X[keep], B.X], np.r_[np.asarray(A.Y)[keep], np.asarray(B.Y)].astype(float)
    final = np.array([[forward(*weights(nf / f"f-1_s{s}/model"), x) for x in X] for s in range(3)])
    z, cum = sorted_runs(np.abs(Y - M) / np.sqrt(S**2 + 0.005**2), a)
    lam = bisect(z, cum, 0.9)
    for name, T, P_, s in (("40 out-of-fold", Y, M, S), ("18 stand-in runs, final fit", Yt, final.mean(0), final.std(0, ddof=1))):
        ok, G, k = np.abs(T - P_) <= lam * np.sqrt(s**2 + 0.005**2), geo.steepness(T), np.zeros(T.shape, bool)
        for i, g in enumerate(G):
            o = np.argsort(-g)
            k[i, o[:np.searchsorted(np.cumsum(a[o]), 0.05) + 1]] = True
        print(f"{name}: whole surface {(ok @ a).mean():.3f}, steepest 5 % of the area {(ok * k @ a).sum() / (k @ a).sum():.3f}, the other 95 % {(ok * ~k @ a).sum() / (~k @ a).sum():.3f}")


for name in sys.argv[1:]:
    t = time.time()
    print(f"\n== {name}: {globals()[name].__doc__.splitlines()[0]}", flush=True)
    globals()[name]()
    print(f"   [{name} {time.time() - t:.1f} s]", flush=True)

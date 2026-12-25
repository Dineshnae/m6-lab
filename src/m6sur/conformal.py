"""Calibration of any model's predictive scale from out-of-fold residuals of the training runs.

The unit is the simulation, never the mesh point: n = number of runs with an out-of-fold prediction.
Everything here covers surrogate error against the CFD that trained it, and nothing else.

Input for all functions: truth Y, out-of-fold mean M and spread S, each (n_runs, n_points), and the point areas.
The scale of a run is sigma = sqrt(S**2 + floor**2). `floor` is a constant in Cp units chosen beforehand (default 0.005);
it stops points where all members happen to agree from dominating the whole-field score.

Two kinds of band
  pointwise    mean +- lam * sigma. lam is the smallest factor for which
                   (sum_i miss_i(lam) + 1) / (n + 1) <= alpha,
               miss_i = area fraction of run i outside the band (conformal risk control, Angelopoulos et al.,
               arXiv 2208.02814, with the area fraction as the loss). The target is the area-average coverage of a
               run, not the coverage at each single point. It does NOT hold at shocks: within 0.05 chord of a
               shock the nominal 90 % band held 34 to 68 % in the tests so far (NOTES.md, Calibration). Report the coverage at
               SteepPlaces beside the average.
  whole field  mean +- q * sigma, q = k-th smallest score_i = max over points of |error| / sigma, k = ceil((n+1)(1-alpha)).
               The band counts as a hit only if it contains the run at every point.

What may be said (exchangeable runs, alpha = 1 - nominal level)
  split conformal   separate calibration runs: coverage of a new run at least 1 - alpha.
  jackknife+        at least 1 - 2 alpha (Barber et al., arXiv 1905.02928, Theorem 1).
  CV+               at least 1 - 2 alpha - min{ 2(1-1/K)/(n/K+1), (1-K/n)/(K+1) } (same paper, Theorem 4, K equal folds).
                    See cvplus_bound(). n = 60, alpha = 0.1: 0.724 for 10 folds, 0.677 for 5 folds. NOT 1 - 2 alpha.
  CV scaling        one factor from out-of-fold scores, applied to a final model fitted to all runs: NO finite-sample
                    statement without a stability assumption. This is what `calibrate` gives and what the app uses.
These theorems are for absolute residuals. For scaled residuals and for the whole field use Gupta, Kuchibhotla, Ramdas
(arXiv 1910.10562): Theorem 1 (leave-one-out) and Theorem 3 (K equal folds) give the same bounds for any nested sets; their
K-fold bound is never below the one above. All need exchangeable runs. A designed sweep (Latin hypercube, Sobol, hand-placed
points) and tunnel conditions are not an exchangeable sample, so none of the bounds strictly applies here.
Report the result as "empirical coverage on held-out runs", with counts.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

FLOOR = 0.005
LEVELS = (0.6827, 0.90, 0.95)
STEEP = 0.05      # share of the wing area that counts as steepest
NEAR = 0.05       # chord on each side of a shock, the same as in surrogate/m6/scoring.py


def scale(S, floor=FLOOR):
    return np.sqrt(np.square(np.asarray(S, float)) + floor**2)


def standardized(Y, M, S, floor=FLOOR):
    """|error| / sigma at every point."""
    return np.abs(np.asarray(Y, float) - M) / scale(S, floor)


def min_runs(level):
    """Smallest number of runs that gives a finite whole-field band: 9 for 90 %, 19 for 95 %."""
    a = 1 - level
    return math.ceil((1 - a) / a - 1e-9)


def conformal_quantile(scores, level):
    """k-th smallest score, k = ceil((n+1) level); inf if the sample is too small."""
    s = np.sort(np.asarray(scores, float))
    k = math.ceil((len(s) + 1) * level - 1e-9)
    return float(s[k - 1]) if k <= len(s) else math.inf


def cvplus_bound(n, K, level):
    """Lower bound on the coverage of CV+ for exchangeable runs. K = n gives the jackknife+ value 1 - 2 alpha."""
    a = 1 - level
    if K == n:
        return 1 - 2 * a
    return 1 - 2 * a - min(2 * (1 - 1 / K) / (n / K + 1), (1 - K / n) / (K + 1))


def _missed(Z, A, lam):
    return ((Z > lam) @ A)


# ---------------------------------------------------------------- where the pressure changes fastest
def steep_mask(geo, F, share=STEEP):
    """The `share` of the area with the largest |dCp/ds|, separately for each field of F. geo: m6sur.nfield.Geometry."""
    G, A = geo.steepness(F), geo.weights / geo.weights.sum()
    out = np.zeros(G.shape, bool)
    for g, m in zip(G, out):
        o = np.argsort(-g)
        m[o[:np.searchsorted(np.cumsum(A[o]), share) + 1]] = True
    return out


class SteepPlaces:
    """Scores |error| / sigma and weights, one row per run, at the places where the pressure of a run changes fastest.

    steep   the steepest 5 % of the wing area. On the g2 faces 96 % of it is the nose, so it says little about shocks.
    shock   within 0.05 chord of a shock behind 10 % chord (m6sur.metrics), on the curves of the seven stations, by chord length. Field and band
            are cut alike, so this is what the reader of a section plot sees. A run without such a shock has no weight and is left out.
    The places are those of the CFD, or those of the field `at`: the prediction is what is known when a band is drawn.
    """

    def __init__(self, ds):
        from .metrics import Stations
        from .nfield import Geometry
        self.geo, self.stations = Geometry(ds), Stations(ds)

    def __call__(self, X, Y, M, S, floor=FLOOR, at=None):
        from .metrics import X_SPLIT, detect_shocks
        Y, M, s = np.asarray(Y, float), np.asarray(M, float), scale(S, floor)
        at, t, Z, W = Y if at is None else np.asarray(at, float), np.linspace(0, 1, 1001), [], []
        for x, *fields in zip(X, Y - M, s, at):
            z, w = [], []
            for x_c, e, q, c in zip(self.stations.x_c, *(self.stations.sections(f) for f in fields)):
                o = np.argsort(x_c)
                z.append(np.abs(np.interp(t, x_c[o], e[o])) / np.interp(t, x_c[o], q[o]))
                w.append(sum((np.abs(t - k["x_c"]) <= NEAR for k in detect_shocks(x_c, c, x[0]) if k["x_c"] >= X_SPLIT), np.zeros(len(t))) > 0)
            Z.append(np.concatenate(z))
            W.append(np.concatenate(w))
        return {"steep": (np.abs(Y - M) / s, steep_mask(self.geo, at) * self.geo.weights), "shock": (np.array(Z), np.array(W, float))}


def inside(Z, W, lam):
    """Weighted share of each run inside the band lam * sigma. lam: one value or one per run. Runs without weight are left out."""
    keep = W.sum(1) > 0
    return ((Z <= np.reshape(lam, (-1, 1))) * W).sum(1)[keep] / W.sum(1)[keep]


def _at_places(where, lam):
    """steep_coverage, steep_worst_run, shock_coverage, shock_worst_run and shock_runs of the band lam * sigma."""
    out = {}
    for name, (Z, W) in where.items():
        c = inside(Z, W, lam)
        out.update({f"{name}_coverage": float(c.mean()) if len(c) else None, f"{name}_worst_run": float(c.min()) if len(c) else None})
        if name == "shock":
            out["shock_runs"] = len(c)
    return out


class _Ranked:
    """Scores of all runs sorted once, so that leave-one-out factors cost one pass each. Weights: per point, or per run and point."""

    def __init__(self, Z, weights):
        self.n, m = Z.shape
        A = np.asarray(weights, float)
        A = A / A.sum(-1, keepdims=True)
        order = np.argsort(-Z, axis=None, kind="stable")
        self.z, self.run, self.a = Z.ravel()[order], order // m, np.broadcast_to(A, Z.shape).ravel()[order]

    def factor(self, level, leave=None):
        n = self.n - (leave is not None)
        budget = (1 - level) * (n + 1) - 1      # allowed sum of missed area fractions
        if budget < -1e-12:
            return math.inf
        # The missed area changes only at the values of Z, so the answer is one of them. With the band ending at z[j],
        # the values before j are missed: take the last j whose predecessors add up to no more than the budget.
        a, z = self.a, self.z
        if leave is not None:
            keep = self.run != leave
            a, z = a[keep], z[keep]
        j = int(np.searchsorted(np.cumsum(a), budget + 1e-12, side="right"))
        return float(z[j]) if j < len(z) else 0.0


def pointwise_factor(Z, weights, level):
    """Smallest factor meeting the risk-control condition above; inf if n is too small."""
    return _Ranked(np.asarray(Z, float), weights).factor(level)


def calibrate(Y, M, S, weights, levels=LEVELS, floor=FLOOR, kind="CV", places=None, X=None):
    """Factors for the bands and for the calibrated standard deviation.

    `sd_factor` is the pointwise factor of the 68.27 % level: sd_factor * sigma is the "calibrated sd" of SPEC 8.4.
    The errors are not Gaussian, so use the factor of the wanted level for a band, not a multiple of the sd.
    With places (SteepPlaces) and X = [mach, alpha] the result also has `factor_at_places`: the pointwise factor that is needed at the steep
    places and shocks of the prediction. It is information: the bands do not use it.
    """
    Z = standardized(Y, M, S, floor)
    top, where = Z.max(1), places(X, Y, M, S, floor, at=M) if places else {}
    cal = {"kind": kind, "n_runs": len(Z), "floor": floor, "sd_factor": pointwise_factor(Z, weights, LEVELS[0]),
            "pointwise": {f"{v:g}": pointwise_factor(Z, weights, v) for v in levels},
            "whole_field": {f"{v:g}": conformal_quantile(top, v) for v in levels},
            "scores_whole_field": top.tolist(),
            "statement": "Scale factors from out-of-fold residuals. Report as empirical coverage on held-out runs. "
                         "Surrogate error against CFD only. The pointwise levels are averages over the wing area: near shocks the "
                         "bands hold far less."}
    if where:
        rows = {n: w.any(1) for n, (_, w) in where.items()}
        cal["factor_at_places"] = {n: {f"{v:g}": pointwise_factor(z[rows[n]], w[rows[n]], v) if rows[n].any() else math.inf for v in levels}
                                   for n, (z, w) in where.items()}
    return cal


def coverage(Y, M, S, weights, cal, places=None, X=None):
    """Coverage of held-out runs by the bands of `cal`: area-average pointwise coverage, whole-field hits, widths.

    sq_error_outside = share of the squared error that lies outside the band. With places (SteepPlaces) and X = [mach, alpha] also
    steep_coverage and shock_coverage: what the same band holds where the pressure of the CFD changes fastest, mean over runs.
    """
    A = np.asarray(weights, float) / np.sum(weights)
    Z = standardized(Y, M, S, cal["floor"])
    half = (scale(S, cal["floor"]) @ A).mean()
    E2, where = np.square(np.asarray(Y, float) - M), places(X, Y, M, S, cal["floor"]) if places else {}
    out = {"n_runs": len(Z), "pointwise": {}, "whole_field": {}}
    for k, lam in cal["pointwise"].items():
        c = 1 - _missed(Z, A, lam)
        out["pointwise"][k] = {"coverage": float(c.mean()), "worst_run": float(c.min()), "mean_width": float(2 * lam * half),
                               "sq_error_outside": float(((E2 * (Z > lam)) @ A).sum() / max((E2 @ A).sum(), 1e-300)), **_at_places(where, lam)}
    for k, q in cal["whole_field"].items():
        hit = int((Z.max(1) <= q).sum())
        out["whole_field"][k] = {"hits": hit, "n": len(Z), "mean_width": float(2 * q * half)}
    return out


def leave_one_out_coverage(Y, M, S, weights, levels=LEVELS, floor=FLOOR, places=None, X=None):
    """Coverage estimated inside the training runs: each run is judged by factors from the other n - 1 runs.

    The whole-field hits carry no evidence: leaving one out, they follow from the ranks alone (ceil(n * level) of n without
    ties), whatever the model. The mean pointwise coverage is close to nominal for the same reason. The informative value
    here is the worst run. Real evidence needs runs that took no part in the calibration.
    With places (SteepPlaces) and X also the coverage at the steep places, as in coverage(). The calibration does not fix that, so it does tell.
    """
    A = np.asarray(weights, float) / np.sum(weights)
    Z = standardized(Y, M, S, floor)
    top, n, ranked, where = Z.max(1), len(Z), _Ranked(Z, weights), places(X, Y, M, S, floor) if places else {}
    out = {"n_runs": n, "pointwise": {}, "whole_field": {}}
    for v in levels:
        lam, hit = [ranked.factor(v, leave=i) for i in range(n)], 0
        c = [1 - float(_missed(Z[i], A, lam[i])) for i in range(n)]
        for i in range(n):
            hit += bool(top[i] <= conformal_quantile(top[np.arange(n) != i], v))
        out["pointwise"][f"{v:g}"] = {"coverage": float(np.mean(c)), "worst_run": float(np.min(c)), **_at_places(where, lam)}
        out["whole_field"][f"{v:g}"] = {"hits": hit, "n": n}
    return out


def cvplus_band(fold_means, fold_spreads, folds, scores, level, floor=FLOOR):
    """CV+ band for new runs (jackknife+ if every run is its own fold).

    fold_means, fold_spreads: dict fold -> (m, n_points), prediction of the new runs by the model fitted without that fold.
    folds: fold of each training run. scores: |error| / sigma of each training run, (n,) for the whole-field band
    (maximum over the points) or (n, n_points) for a separate band at each point.
    Bound: cvplus_bound(n, K, level), under exchangeability. It also holds for the whole field: a field that leaves the band
    at some point there exceeds the scores of at least k runs, so the band contains the cross-conformal set.
    Needs all fold models at prediction time.
    """
    folds, R = np.asarray(folds), np.asarray(scores, float)
    n = len(folds)
    k_hi = math.ceil((n + 1) * level - 1e-9)
    shape = next(iter(fold_means.values())).shape
    if k_hi > n:
        return np.full(shape, -np.inf), np.full(shape, np.inf)
    lo, hi = np.empty(shape), np.empty(shape)
    for j in range(shape[0]):
        mu = np.stack([fold_means[k][j] for k in folds.tolist()])
        w = np.stack([scale(fold_spreads[k][j], floor) for k in folds.tolist()]) * (R[:, None] if R.ndim == 1 else R)
        hi[j] = np.partition(mu + w, k_hi - 1, axis=0)[k_hi - 1]
        lo[j] = -np.partition(w - mu, k_hi - 1, axis=0)[k_hi - 1]
    return lo, hi


def save(cal, path):
    Path(path).write_text(json.dumps(cal, indent=1) + "\n", newline="\n")


def load(path):
    return json.loads(Path(path).read_text())


def from_evaluate(dataset, folder, levels=LEVELS, floor=FLOOR, seed=0):
    """Calibrate a model scored by m6sur.evaluate from its out-of-fold fields (oof_f<k>_seed<seed>.npz in `folder`)."""
    from .data import Dataset

    ds, case, M, S, fold = Dataset(dataset), [], [], [], []
    for k in ds.folds:
        with np.load(Path(folder).expanduser() / f"oof_f{k}_seed{seed}.npz") as z:
            case.append(z["case"])
            M.append(z["mean"])
            S.append(z["sd"])
            fold += [k] * len(z["case"])
    case, M, S = np.concatenate(case), np.concatenate(M), np.concatenate(S)
    if sorted(case.tolist()) != sorted(ds.train_index.tolist()):
        raise ValueError("the out-of-fold files do not cover the training runs exactly once")
    Y = np.asarray(ds.Y[case])
    n, K, at = len(case), len(ds.folds), {"places": SteepPlaces(ds), "X": ds.X[case]}
    cal = calibrate(Y, M, S, ds.weights, levels, floor, **at)
    cal.update(runs=[ds.case_ids[i] for i in case], folds=fold,
               leave_one_out=leave_one_out_coverage(Y, M, S, ds.weights, levels, floor, **at),
               in_sample=coverage(Y, M, S, ds.weights, cal, **at),
               uncalibrated_mean_sd=float((S @ (ds.weights / ds.weights.sum())).mean()),
               cvplus_bound_if_exchangeable={f"{v:g}": cvplus_bound(n, K, v) for v in levels})
    return cal


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Calibration factors from the out-of-fold fields of m6sur.evaluate")
    ap.add_argument("dataset")
    ap.add_argument("folder", help="<runs>/<dataset name>/<model>, holding oof_f<k>_seed<seed>.npz")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True, help="calibration file (json)")
    ap.add_argument("--floor", type=float, default=FLOOR)
    a = ap.parse_args(argv)
    cal = from_evaluate(a.dataset, a.folder, floor=a.floor, seed=a.seed)
    save(cal, a.out)
    print(json.dumps({k: v for k, v in cal.items() if k not in ("scores_whole_field", "runs", "folds")}, indent=1))


if __name__ == "__main__":
    main()

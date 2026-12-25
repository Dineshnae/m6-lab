"""Metrics for surface-pressure surrogates: field errors, shock position, calibration.

Shock detection rule (upper surface, one span station). Fixed on CFD fields before any surrogate was scored.
1. slope(x) = [Cp(x + h/2) - Cp(x - h/2)] / h on a 0.001-chord grid, h = max(0.02, 1.5 x median point spacing).
2. A candidate is a local maximum of slope of at least SLOPE_MIN = 3 per chord.
3. Its rise is the interval around it where slope stays above a quarter of the peak, ending at the latest at the
   lowest slope between it and the next candidate, so no pressure rise is counted twice. Two candidates are separate
   only if the slope between them falls below half of the smaller one; otherwise the steeper one is kept.
4. It is a shock if Cp at the start of the rise is below the critical value Cp*(M) and the rise is at least 0.1.
5. Position = middle of the interval around the peak where slope is at least 99 % of it.
The steepest shock is the main shock. All shocks are kept, because the M6 has two branches over much of the span.
Shocks of the reference count when they lie in x/c 0.05 to 0.95; the search covers 0.03 to 0.97, so that a
prediction just across the border is matched and not called missed.
Predicted and reference shocks are paired one to one with least total distance, at most MATCH_TOL = 0.10 chord.
Unpaired reference shock = missed. Unpaired predicted shock inside 0.05 to 0.95 = false.
Shock score = mean over reference shocks of the paired distance, with MATCH_TOL for a missed one. It cannot be improved
by failing to predict a shock. False shocks are not in it and must be quoted beside it.
Score and counts are also split at X_SPLIT = 0.10 chord into nose (steep recompressions behind the suction peak, small
position errors) and aft. A reference shock belongs to the side it lies on, a false shock to the side it is predicted on.
The split was added after the controls and POD-GP had been scored. It changes no rule above and no total.
Window, range, Cp* and the 0.1 rise are those of m6lab.post.shock_position; the pairing of branches is new here.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.optimize import linear_sum_assignment
from scipy.special import erf, erfinv

from .data import ETA_STATIONS, SEMISPAN, face_to_node, section_cut

SLOPE_MIN, RISE_MIN, MATCH_TOL = 3.0, 0.1, 0.10
X_COUNT, X_SEARCH = (0.05, 0.95), (0.03, 0.97)
X_SPLIT = 0.10
LEVELS = (0.50, 0.80, 0.90, 0.95)
RELIABILITY = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99)


# ---------------------------------------------------------------- field
def field_metrics(y, p, w, ref_mean=None):
    """Per run (rows). r2 is about the run's own area mean; r2_mean_field about ref_mean (the training mean field)."""
    y, p = np.atleast_2d(y).astype(float), np.atleast_2d(p).astype(float)
    w = np.asarray(w, float) / np.sum(w)
    e = p - y
    mse = e**2 @ w
    mu = y @ w
    out = {"mse": mse, "rmse": np.sqrt(mse), "mae": np.abs(e) @ w, "bias": e @ w, "max_abs": np.abs(e).max(1),
           "y_mean": mu, "y_ms": y**2 @ w}
    out["r2"] = 1 - mse / np.maximum(out["y_ms"] - mu**2, 1e-300)
    if ref_mean is not None:
        out["ms_mean_field"] = (y - ref_mean) ** 2 @ w
    return out


def pooled(rows):
    """Overall values from per-run columns (arrays): every run has the same weight."""
    g = {k: np.asarray(v, float) for k, v in rows.items()}
    mse = g["mse"].mean()
    r = {"rmse": np.sqrt(mse), "mae": g["mae"].mean(), "worst_rmse": g["rmse"].max(),
         "r2": 1 - mse / (g["y_ms"].mean() - g["y_mean"].mean() ** 2)}
    if "ms_mean_field" in g:
        r["r2_mean_field"] = 1 - mse / g["ms_mean_field"].mean()
    return r


# ---------------------------------------------------------------- calibration
def z_value(level):
    return np.sqrt(2) * erfinv(level)


def crps_gauss(y, m, s):
    """Continuous ranked probability score of N(m, s^2) at y (closed form). s = 0 gives |y - m|."""
    s0 = np.maximum(s, 1e-12)
    z = (y - m) / s0
    return s0 * (z * erf(z / np.sqrt(2)) + np.sqrt(2 / np.pi) * np.exp(-z * z / 2) - 1 / np.sqrt(np.pi))


def calibration_metrics(y, m, s, w):
    """Per run: pointwise coverage (share of area), whole-field coverage (all points inside), widths, CRPS, z."""
    y, m, s = (np.atleast_2d(a).astype(float) for a in (y, m, s))
    w = np.asarray(w, float) / np.sum(w)
    z = np.abs(y - m) / np.maximum(s, 1e-12)
    out = {"crps": crps_gauss(y, m, s) @ w, "sd_mean": s @ w, "z_rms": np.sqrt(z**2 @ w), "z_max": z.max(1),
           "width90": 2 * z_value(0.9) * (s @ w)}
    for q in sorted(set(LEVELS + RELIABILITY)):
        out[f"cov{100 * q:g}"] = (z <= z_value(q)) @ w
    for q in LEVELS:
        out[f"whole{100 * q:g}"] = (z.max(1) <= z_value(q)).astype(float)
    return out


# ---------------------------------------------------------------- shocks
def cp_critical(mach, gamma=1.4):
    g = gamma
    return 2 / (g * mach**2) * (((2 + (g - 1) * mach**2) / (g + 1)) ** (g / (g - 1)) - 1)


def detect_shocks(x_c, cp, mach):
    """List of dicts (x_c, slope, rise, spacing), steepest first, by the rule in the module header."""
    x, first = np.unique(np.asarray(x_c, float), return_index=True)
    c = np.asarray(cp, float)[first]
    dx = np.diff(x)
    mid = (x[1:] + x[:-1]) / 2
    h = max(0.02, 1.5 * float(np.median(dx[(mid > X_COUNT[0]) & (mid < X_COUNT[1])])))
    t = np.linspace(*X_SEARCH, round((X_SEARCH[1] - X_SEARCH[0]) / 1e-3) + 1)
    a, b = np.interp(t - h / 2, x, c), np.interp(t + h / 2, x, c)
    g = (b - a) / h
    n = len(g)
    peaks = []
    for i in np.argsort(-g, kind="stable"):                 # steepest first
        if g[i] < SLOPE_MIN:
            break
        if any(g[min(i, j):max(i, j) + 1].min() >= 0.5 * g[i] for j in peaks):
            continue
        peaks.append(i)
    out = []
    for i in peaks:
        if i in (0, n - 1):                                 # flank of a region cut by the search range
            continue
        left = max((j + int(g[j:i].argmin()) for j in peaks if j < i), default=0)          # valley to the next peak
        right = min((i + int(g[i:j].argmin()) for j in peaks if j > i), default=n - 1)
        lo = hi = i
        while lo > left and g[lo - 1] >= 0.25 * g[i]:
            lo -= 1
        while hi < right and g[hi + 1] >= 0.25 * g[i]:
            hi += 1
        up = np.interp(t[lo], x, c)
        rise = np.interp(t[hi], x, c) - up
        if up < cp_critical(mach) and rise >= RISE_MIN:
            l = r = i
            while l > 0 and g[l - 1] >= 0.99 * g[i]:
                l -= 1
            while r < n - 1 and g[r + 1] >= 0.99 * g[i]:
                r += 1
            pos = (t[l] + t[r]) / 2
            near = np.abs(mid - pos) <= max(0.02, h)
            out.append({"x_c": float(pos), "slope": float(g[i]), "rise": float(rise),
                        "spacing": float(np.max(dx[near])) if near.any() else float("nan")})
    return out


def compare_shocks(ref, pred):
    """Pair two outputs of detect_shocks. Distances in chord."""
    ref = [r for r in ref if X_COUNT[0] <= r["x_c"] <= X_COUNT[1]]
    a, b = np.array([r["x_c"] for r in ref]), np.array([p["x_c"] for p in pred])
    pairs = []
    if len(a) and len(b):
        d = np.abs(a[:, None] - b[None])
        i, j = linear_sum_assignment(np.where(d <= MATCH_TOL, d, 10.0))
        pairs = [(int(m), int(n)) for m, n in zip(i, j) if d[m, n] <= MATCH_TOL]
    used = {n for _, n in pairs}
    counted = [n for n, x in enumerate(b) if X_COUNT[0] <= x <= X_COUNT[1]]
    err = [float(b[n] - a[m]) for m, n in pairs]
    cost = np.full(len(a), MATCH_TOL)
    for m, n in pairs:
        cost[m] = abs(b[n] - a[m])
    hit = {m for m, _ in pairs}
    split = {}
    for side, on in (("nose", lambda x: x < X_SPLIT), ("aft", lambda x: x >= X_SPLIT)):
        mine = [m for m, x in enumerate(a) if on(x)]
        split.update({f"n_ref_{side}": len(mine), f"n_missed_{side}": sum(m not in hit for m in mine),
                      f"n_false_{side}": sum(n not in used and bool(on(b[n])) for n in counted),
                      f"score_sum_{side}": float(cost[mine].sum())})
    return {"n_ref": len(a), "n_pred": len(counted), "n_paired": len(pairs), "n_missed": len(a) - len(pairs),
            "n_false": sum(n not in used for n in counted), "abs_err_sum": float(np.abs(err).sum()),
            "score_sum": float(np.abs(err).sum() + MATCH_TOL * (len(a) - len(pairs))),
            "n_below_spacing": sum(abs(e) < ref[m]["spacing"] for e, (m, _) in zip(err, pairs)),
            "main_ref": float(a[0]) if len(a) else np.nan, "main_pred": float(b[0]) if len(b) else np.nan,
            "main_err": float(b[0] - a[0]) if len(a) and len(b) else np.nan,
            "spacing": float(np.max([r["spacing"] for r in ref])) if ref else np.nan, **split, "errors": err}


def shock_summary(rows):
    """Totals over sections from a list of compare_shocks dicts. Positions in percent chord."""
    s = {k: sum(r[k] for r in rows) for k in ("n_ref", "n_pred", "n_paired", "n_missed", "n_false",
                                              "n_below_spacing", "abs_err_sum", "score_sum",
                                              *(f"{k}_{e}" for e in ("nose", "aft")
                                                for k in ("n_ref", "n_missed", "n_false", "score_sum")))}
    main = np.abs([r["main_err"] for r in rows if np.isfinite(r["main_err"])])
    nan = float("nan")
    split = {}
    for e in ("nose", "aft"):
        split.update({f"{k}_{e}": s[f"{k}_{e}"] for k in ("n_ref", "n_missed", "n_false")})
        split[f"shock_score_{e}_pct"] = 100 * s[f"score_sum_{e}"] / s[f"n_ref_{e}"] if s[f"n_ref_{e}"] else nan
    return {"n_ref": s["n_ref"], "n_pred": s["n_pred"], "n_missed": s["n_missed"], "n_false": s["n_false"],
            "shock_score_pct": 100 * s["score_sum"] / s["n_ref"] if s["n_ref"] else nan,
            "paired_mae_pct": 100 * s["abs_err_sum"] / s["n_paired"] if s["n_paired"] else nan,
            "n_below_spacing": s["n_below_spacing"],
            "main_mae_pct": 100 * main.mean() if len(main) else nan,
            "main_median_pct": 100 * np.median(main) if len(main) else nan, **split}


class Stations:
    """Upper-surface chordwise cuts at the experimental stations, as sparse matrices on the raw field columns."""

    def __init__(self, ds, etas=ETA_STATIONS):
        P, F = ds.mesh["points"], ds.mesh["faces"]
        M = face_to_node(F, ds.weights, len(P)) if ds.location == "face" else None
        self.etas, self.x_c, self.S = tuple(etas), [], []
        for eta in etas:
            v0, v1, w, xyz = section_cut(P, F, eta * SEMISPAN)
            x = (xyz[:, 0] - xyz[:, 0].min()) / np.ptp(xyz[:, 0])
            u = np.flatnonzero(xyz[:, 2] >= 0)
            r = np.arange(len(u))
            S = sparse.csr_matrix((np.r_[w[u], 1 - w[u]], (np.r_[r, r], np.r_[v0[u], v1[u]])), (len(u), len(P)))
            self.x_c.append(x[u])
            self.S.append(S @ M if M is not None else S)

    def sections(self, f):
        """Values of one field at every station (list of arrays, matching x_c)."""
        f = np.asarray(f, float)
        return [S @ f for S in self.S]

    def shocks(self, f, mach):
        return [detect_shocks(x, c, mach) for x, c in zip(self.x_c, self.sections(f))]

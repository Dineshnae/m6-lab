"""Errors of predicted surface pressure where a wing engineer looks. The same code scores cross-validation, tunnel and hidden runs.

Field errors, coverage and shocks come from m6sur.metrics, summaries from m6sur.evaluate. Added here: errors by region, errors near
shocks, loads with counts, and the comparison with the tunnel taps.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from m6lab import exp, io, post, ref
from m6sur import conformal
from m6sur import metrics as M
from m6sur.evaluate import LOADS, paired, pressure_loads, summarise

NEAR = 0.05                               # half width of "near a shock", in chord
FINE = np.linspace(0, 1, 1001)


def clean(o):
    """Plain JSON types. NaN and infinity become null."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [clean(v) for v in o]
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    if isinstance(o, (np.integer, int)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return float(o) if math.isfinite(o) else None
    return o


class Wing:
    """Mesh of a dataset folder with everything the scores need."""

    def __init__(self, ds):
        self.ds, self.w, self.stations, self.places = ds, ds.weights, M.Stations(ds), conformal.SteepPlaces(ds)
        x, y, z = np.asarray(ds.coords, float).T
        t, eta, w = ref.x_over_c(x, y), y / ref.B_SEMI, ds.weights
        self.regions = {"upper side": z > 0, "lower side": z < 0,
                        "x/c below 0.10": t < 0.10, "x/c 0.10 to 0.70": (t >= 0.10) & (t < 0.70), "x/c above 0.70": t >= 0.70,
                        "eta below 0.50": eta < 0.50, "eta 0.50 to 0.95": (eta >= 0.50) & (eta < 0.95), "eta above 0.95": eta >= 0.95}
        self.share = {k: float(w[m].sum() / w.sum()) for k, m in self.regions.items()}
        self.region_weights = {k: np.where(m, w, 0) / w[m].sum() for k, m in self.regions.items()}

    def score(self, ids, X, Y, mean, sd, edge, ref_mean, **tag):
        """Two tables: one row per run, one row per run and station."""
        Y, mean = np.asarray(Y, float), np.asarray(mean, float)
        f, c, E2 = M.field_metrics(Y, mean, self.w, ref_mean), M.calibration_metrics(Y, mean, sd, self.w), (mean - Y) ** 2
        runs, secs = [], []
        for i, name in enumerate(ids):
            base = {**tag, "case_id": name, "mach": float(X[i][0]), "alpha_deg": float(X[i][1]), "region": "edge" if edge[i] else "interior"}
            runs.append({**base, **{k: float(v[i]) for k, v in {**f, **c}.items()},
                         **{f"mse|{k}": float(E2[i] @ w) for k, w in self.region_weights.items()}})
            for eta, x, p, r in zip(self.stations.etas, self.stations.x_c, self.stations.sections(mean[i]), self.stations.sections(Y[i])):
                a = M.detect_shocks(x, r, X[i][0])
                q = M.compare_shocks(a, M.detect_shocks(x, p, X[i][0]))
                q.pop("errors")
                o = np.argsort(x)
                e2 = np.interp(FINE, x[o], (p - r)[o]) ** 2
                near = np.zeros(len(FINE), bool)
                for s in a:
                    near |= np.abs(FINE - s["x_c"]) <= NEAR
                secs.append({**base, "eta": eta, "section_rmse": float(np.sqrt(e2.mean())), "near_sum": float(e2[near].sum()),
                             "near_n": int(near.sum()), "far_sum": float(e2[~near].sum()), "far_n": int((~near).sum()), **q})
        return pd.DataFrame(runs), pd.DataFrame(secs)

    def pressure_loads(self, X, fields):
        return pressure_loads(self.ds, fields, np.asarray(X, float)[:, 1])


def groups(df):
    yield "all", df
    for g in ("interior", "edge"):
        if (df.region == g).any():
            yield g, df[df.region == g]


def summary(runs, secs):
    """{all, interior, edge: numbers} for one model."""
    out = {}
    for g, r in groups(runs):
        s = secs[secs.case_id.isin(r.case_id)]
        q = summarise(r, s)
        q["regions"] = {c[4:]: float(np.sqrt(r[c].mean())) for c in r.columns if c.startswith("mse|")}
        q["regions_worst"] = {c[4:]: {"rmse": math.sqrt(r[c].max()), "case": r.case_id.iloc[int(np.argmax(r[c]))]} for c in r.columns if c.startswith("mse|")}
        q["runs_with_shocks"], q["runs_with_matched_shocks"] = (int((s.groupby("case_id")[k].sum() > 0).sum()) for k in ("n_ref", "n_paired"))
        q["rmse_near_shocks"] = math.sqrt(s.near_sum.sum() / s.near_n.sum()) if s.near_n.sum() else None
        q["rmse_away_from_shocks"] = math.sqrt(s.far_sum.sum() / s.far_n.sum())
        out[g] = q
    return clean(out)


def by_station(secs):
    return clean([{"eta": e, "section_rmse": float(np.sqrt((d.section_rmse**2).mean())), "worst_rmse": d.section_rmse.max(),
                   "worst_case": d.case_id.iloc[int(np.argmax(d.section_rmse))], "cell_pct_chord": 100 * d.spacing.median(),
                   **M.shock_summary(d.to_dict("records"))} for e, d in secs.groupby("eta")])


def compare(runs, secs, seed=0):
    """All pairs of models on the same runs, 95 % bootstrap intervals over runs (information, not part of the selection rule)."""
    return paired(runs.assign(stage="s"), secs.assign(stage="s"), seed).drop(columns="stage")


# ---------------------------------------------------------------- loads
def load_factors(ref_, pred, sd):
    """Band factors per load from out-of-fold errors: k-th smallest |error| / sd, as in m6sur.export."""
    z = np.abs(np.asarray(pred) - ref_) / np.maximum(sd, 1e-300)
    return {n: {f"{v:g}": conformal.conformal_quantile(z[:, j], v) for v in conformal.LEVELS} for j, n in enumerate(LOADS)}


def load_table(ids, edge, ref_, pred, sd=None, factors=None, **tag):
    rows = []
    for i, name in enumerate(ids):
        for j, n in enumerate(LOADS):
            r = {**tag, "case_id": name, "region": "edge" if edge[i] else "interior", "load": n, "ref": float(ref_[i][j]),
                 "pred": float(pred[i][j]), "error": float(pred[i][j] - ref_[i][j]), "sd": float(sd[i][j]) if sd is not None else np.nan}
            if factors:
                r.update({f"in{100 * float(v):g}": bool(abs(r["error"]) <= k * r["sd"]) for v, k in factors[n].items()})
            rows.append(r)
    return pd.DataFrame(rows)


def load_summary(t):
    out = {}
    for g, d in groups(t):
        out[g] = {}
        for n, e in d.groupby("load", sort=False):
            q = {"n_runs": len(e), "mae": e.error.abs().mean(), "max_abs": e.error.abs().max(), "bias": e.error.mean(),
                 "worst_case": e.case_id.iloc[int(np.argmax(e.error.abs()))]}
            q.update({f"hits_{c[2:]}": int(e[c].sum()) for c in e.columns if c.startswith("in") and c[2:3].isdigit()})
            out[g][n] = q
    return clean(out)


# ---------------------------------------------------------------- uncertainty
def coverage(Y, mean, sd, weights, cal, edge, places=None, X=None):
    """Counts and area shares inside the calibrated bands, all, interior and edge runs. With places (Wing.places) and X also the shares held on
    the steepest 5 % of the area and near shocks."""
    Y, mean, sd, edge = np.asarray(Y, float), np.asarray(mean, float), np.asarray(sd, float), np.asarray(edge, bool)
    out = {}
    for g, k in (("all", np.ones(len(Y), bool)), ("interior", ~edge), ("edge", edge)):
        if k.any():
            out[g] = conformal.coverage(Y[k], mean[k], sd[k], weights, cal, places, None if X is None else np.asarray(X)[k])
    return clean(out)


# ---------------------------------------------------------------- measured pressures (information, not a score of the surrogate)
def against_taps(ds, tests, fields, table):
    """Cp of `fields` ({name: (n, faces)}) at the pressure taps of each test: RMS differences against the measured values.

    All taps count, the two that the experiment notes flag as suspect included. One row per test, one row per station, and the taps.
    """
    g = ds.mesh
    wing = lambda cp: io.Surface(g["points"], g["faces"], {"cp": np.asarray(cp, float)}, {}, g["centres"], g["normals"], g["areas"])
    taps = []
    for i, test in enumerate(tests):
        t = exp.load_csv(table, tests=int(test))
        t = t.assign(**{n: post.at_taps(post.cut_stations(wing(F[i])), t) for n, F in fields.items()})
        taps.append(t)
    t = pd.concat(taps, ignore_index=True)
    rms = lambda d: float(np.sqrt(np.mean(np.square(d))))
    a, b = list(fields)                                                      # CFD first, then the surrogate

    def row(d):
        return {"n_taps": len(d), f"{b} - {a}": rms(d[b] - d[a]), f"{a} - tunnel": rms(d[a] - d.cp), f"{b} - tunnel": rms(d[b] - d.cp)}
    per_test = [{"test": int(k), "mach": d.mach.iloc[0], "alpha_deg": d.alpha_deg.iloc[0], **row(d)} for k, d in t.groupby("test", sort=False)]
    per_station = [{"section": int(k), "eta": ref.STATIONS[int(k)], **row(d)} for k, d in t.groupby("section")]
    return clean({"all": row(t), "tests": per_test, "stations": per_station}), t

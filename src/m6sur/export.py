"""Export a POD-GP surrogate and its surface mesh for the browser (SPEC 8.4).

    python -m m6sur.export DATASET --out APP_DATA --work WORKDIR --label "text for model.json" [--tunnel FILE ...]

Writes mesh.json, model.json, cases.csv, tunnel.csv, reference.json to --out and export_report.json (every measured
number quoted in NOTES.md) to --work. Only runs with split = train are used. The fields of test and tunnel runs are never read.

Rendering mesh
  Up to MAX_VERTICES the dataset's own points are used. A larger surface must have a `grid_index` (chordwise x spanwise);
  whole spanwise lines are then dropped and no point is moved. All chordwise points stay. The lines on both sides of each
  station also stay, so a station cut uses the same vertices, and gives the same values, as on the full mesh. So do all
  lines outboard of the last station.
  Face data are averaged to the vertices with area weights. The mean, the modes and hence the predicted mean are averaged
  exactly; the truncation part of the sd is averaged as a variance.
Uncertainty `sd`
  sd(x) = sd_factor * sqrt(sum_k phi_k(x)^2 s_k^2 + trunc(x)^2 + floor^2), the calibrated sd of conformal.py, with the factor
  taken from out-of-fold predictions on the stored folds. It covers surrogate error against CFD only.
  It is the half-width of a 68 % band (share of the surface of a run, averaged over the runs), NOT the RMS error: most of the
  squared error sits in small areas at the shocks, which a factor chosen by area hardly sees. cv.cp_sd_rms and cv.cp_rmse
  give both. The band of another level is calibration.pointwise[level] / sd_factor times sd, not a normal quantile times sd.
  Measured coverage: cv.band_coverage for these bands, cv.coverage_1sd and cv.coverage_2sd for 1 and 2 sd.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull

from . import conformal
from . import metrics as M
from .controls import Scaler
from .data import (ETA_STATIONS, SEMISPAN, Dataset, as_quads, face_to_node, inside_hull, node_geometry, section_cut,
                   triangulate)
from .podgp import PODGP, LoadsGP

MAX_VERTICES = 60_000
LOADS = ("CL", "CD", "CMy")
QUANT_CP, QUANT_SD = 1e-4, 1e-3          # largest loss for which int16 modes are accepted: Cp, relative sd
START = (0.8395, 3.06)                   # AR-138 test 2308, start value of the sliders
TUNNEL_COLUMNS = ("test", "mach", "alpha_deg", "section", "eta", "x_c", "surface", "cp", "flag")


# ---------------------------------------------------------------- typed arrays
def encode(a, dtype, **extra):
    """{"dtype", "shape", "b64"} with little-endian, row-major content. extra: scale, offset."""
    a = np.asarray(a)
    b = np.ascontiguousarray(a, np.dtype(dtype).newbyteorder("<"))
    if np.issubdtype(np.dtype(dtype), np.integer) and not np.array_equal(b, a):
        raise ValueError(f"values do not fit {dtype}")
    return {"dtype": dtype, "shape": list(a.shape), **extra, "b64": base64.b64encode(b.tobytes()).decode()}


def decode(d):
    a = np.frombuffer(base64.b64decode(d["b64"]), np.dtype(d["dtype"]).newbyteorder("<")).reshape(d["shape"])
    if "scale" not in d and "offset" not in d:
        return a
    return a * np.asarray(d.get("scale", 1.0)) + np.asarray(d.get("offset", 0.0))


def quantise(A):
    """int16 with one scale per column. |A - raw * scale| <= scale / 2 = max|column| / 65534."""
    A = np.asarray(A, float)
    s = np.abs(A).max(0) / 32767
    s = np.where(s > 0, s, 1.0)
    return np.rint(A / s).astype(np.int16), s


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False) + "\n", newline="\n")


def finite(v):
    """None for values that JSON cannot hold (a band that needs more runs than there are is infinite)."""
    return float(v) if math.isfinite(v) else None


# ---------------------------------------------------------------- rendering mesh
class RenderMesh:
    """Vertices, faces and the linear map from dataset fields to vertices.

    keep: indices of the kept dataset points. lines: kept spanwise lines, None if nothing was dropped.
    """

    def __init__(self, ds, max_vertices=MAX_VERTICES):
        P, F = np.asarray(ds.mesh["points"], float), as_quads(ds.mesh["faces"])
        self.location = ds.location
        self.keep, self.lines = np.arange(len(P)), None
        self._average = face_to_node(ds.mesh["faces"], ds.weights, len(P)) if ds.location == "face" else None
        if len(P) > max_vertices:
            if "grid_index" not in ds.mesh:
                raise ValueError(f"{len(P)} points and no grid_index: thinning needs a structured surface")
            self.keep, F, self.lines = thin(P, F, ds.mesh["grid_index"], max_vertices)
            P = P[self.keep]
        if len(np.unique(F)) != len(P):
            raise ValueError("the surface has points without a face")
        # outward = into the fluid. An OpenFOAM wall patch points the other way.
        vec, area = node_geometry(P, F)
        if (vec[:, 2] * np.sign(P[:, 2])).sum() < 0:
            F, vec = F[:, ::-1], -vec
        self.points, self.faces = P, F
        self.normals = vec / np.maximum(np.linalg.norm(vec, axis=1), 1e-300)[:, None]
        self.triangles = triangulate(F)[0]

    def fields(self, Y):
        """Dataset field(s) (..., n) at the vertices."""
        Y = np.asarray(Y)
        if self._average is not None:
            Y = (self._average @ Y.T).T
        return Y[..., self.keep]

    def stations(self):
        out = []
        for eta in ETA_STATIONS:
            y = eta * SEMISPAN
            v0, v1, w, xyz = section_cut(self.points, self.faces, y)
            x_le, chord = xyz[:, 0].min(), np.ptp(xyz[:, 0])
            x_c, z = (xyz[:, 0] - x_le) / chord, xyz[:, 2]
            s = {"eta": eta, "y": y, "x_le": x_le, "chord": chord}
            # points on z = 0 (leading edge, sharp trailing edge) close both sides
            for side, on in (("upper", z >= -1e-9), ("lower", z <= 1e-9)):
                s[side] = {"x_c": x_c[on], "v0": v0[on], "v1": v1[on], "w": w[on]}
            out.append(s)
        return out

    def to_json(self):
        stations = [{**s, **{k: {"x_c": encode(s[k]["x_c"], "float32"), "v0": encode(s[k]["v0"], "uint32"),
                                 "v1": encode(s[k]["v1"], "uint32"), "w": encode(s[k]["w"], "float32")}
                             for k in ("upper", "lower")}} for s in self.stations()]
        V = len(self.points)
        return {"version": 1, "units": "m", "n_vertices": V, "n_triangles": len(self.triangles),
                "bbox": [self.points.min(0).tolist(), self.points.max(0).tolist()],
                "positions": encode(self.points, "float32"),
                "normals": encode(np.rint(self.normals * 32767).astype(int), "int16", scale=1 / 32767, offset=0),
                "indices": encode(self.triangles, "uint16" if V <= 65536 else "uint32"), "stations": stations}


def choose_lines(y, etas, n_lines, blend=0.25):
    """Spanwise lines to keep. y (n_chordwise, n_lines_total).

    Always kept: both ends, all lines next to a station, every line outboard of the last station (the tip suction changes
    from line to line). The rest is even in a blend of line number and span
    position; 0.25 gave the lowest surface RMS error of 0, 0.25, 0.5, 0.75 on 15 training runs of ext_immordino (120 lines).
    """
    n = y.shape[1]
    must = {0, n - 1} | set(np.flatnonzero(y.max(0) >= max(etas) * SEMISPAN).tolist())
    for eta in etas:
        d = y - eta * SEMISPAN
        j = np.flatnonzero((d[:, :-1] * d[:, 1:] <= 0).any(0))
        must |= set(j.tolist()) | set((j + 1).tolist())
    if len(must) > n_lines:
        raise ValueError(f"{len(must)} lines are needed at the stations and the tip, only {n_lines} fit")
    i, s = np.arange(n), np.abs(y.mean(0) - y[:, 0].mean())
    s = (1 - blend) * i / (n - 1) + blend * s / s[-1]
    for m in range(n_lines, 1, -1):
        keep = must | set(np.rint(np.interp(np.linspace(0, 1, m), s, i)).astype(int).tolist())
        if len(keep) <= n_lines:
            return np.array(sorted(keep))
    return np.array(sorted(must))


def thin(P, F, grid_index, max_vertices):
    """Drop spanwise lines of a structured surface. Returns kept point indices, faces on them, kept lines."""
    gi = np.asarray(grid_index)
    if gi.size != len(P) or len(np.unique(gi)) != len(P):
        raise ValueError("grid_index must name every point once")
    lines = choose_lines(P[gi, 1], ETA_STATIONS, max_vertices // gi.shape[0])
    row, col = np.empty(len(P), int), np.empty(len(P), int)
    row[gi], col[gi] = np.indices(gi.shape)
    strip = F[col[F].max(1) == 1]                        # faces between lines 0 and 1, repeated for every kept pair
    r, c = row[strip], col[strip]
    n, m = gi.shape[0], len(lines)
    faces = np.concatenate([r + n * (c + k) for k in range(m - 1)])
    return gi[:, lines].T.ravel(), faces, lines


def thinning_error(ds, mesh, cases):
    """Cp error of the thinned mesh over the given runs, against the full mesh.

    surface: dropped points, by interpolation along the span between kept lines (what the renderer shows).
    stations: curves of the seven cuts, compared at the x/c of the full mesh.
    """
    P, gi = np.asarray(ds.mesh["points"], float), np.asarray(ds.mesh["grid_index"])
    L = mesh.lines
    y = P[gi, 1]
    j = np.clip(np.searchsorted(L, np.arange(gi.shape[1]), side="right") - 1, 0, len(L) - 2)
    a, b = L[j], L[j + 1]
    t = (y - y[:, a]) / (y[:, b] - y[:, a])
    w = ds.weights[gi] / ds.weights.sum()
    full = [section_cut(P, ds.mesh["faces"], e * SEMISPAN) for e in ETA_STATIONS]
    thin_ = [section_cut(mesh.points, mesh.faces, e * SEMISPAN) for e in ETA_STATIONS]
    mse, worst, above, station = [], 0.0, 0.0, 0.0
    for i in cases:
        f = np.asarray(ds.Y[i], float)
        g = f[gi]
        e = np.abs((1 - t) * g[:, a] + t * g[:, b] - g)
        mse.append((w * e**2).sum())
        worst, above = max(worst, e.max()), max(above, (w * (e > 0.02)).sum())
        fv = mesh.fields(f)
        for (p0, p1, q, X), (v0, v1, r, Z) in zip(full, thin_):
            A, B = q * f[p0] + (1 - q) * f[p1], r * fv[v0] + (1 - r) * fv[v1]
            for on, oz in ((X[:, 2] > 0, Z[:, 2] > 0), (X[:, 2] < 0, Z[:, 2] < 0)):
                station = max(station, np.abs(np.interp(X[on, 0], Z[oz, 0], B[oz]) - A[on]).max())
    return {"n_runs": len(cases), "lines_kept": len(L), "lines_total": int(gi.shape[1]), "surface_rms": float(np.sqrt(np.mean(mse))),
            "surface_worst_run_rms": float(np.sqrt(np.max(mse))), "surface_max": float(worst),
            "worst_run_area_fraction_above_0.02": float(above), "station_max": float(station)}


# ---------------------------------------------------------------- model on the vertices
class VertexModel:
    """The exported model in float64: the reference for the browser."""

    def __init__(self, podgp, mesh, cal, loads=None, loads_scale=None, loads_factor=None):
        self.gp, self.floor, self.sd_factor = podgp, cal["floor"], cal["sd_factor"]
        self.mean = mesh.fields(podgp.mean)
        self.modes = mesh.fields(podgp.modes).T                       # (V, K)
        self.trunc = np.sqrt(mesh.fields(podgp.trunc**2))
        self.loads, self.loads_scale, self.loads_factor = loads, loads_scale, loads_factor

    def field(self, X, modes=None):
        P = self.modes if modes is None else modes
        a, s = self.gp.predict_coefs(X)
        return self.mean + a @ P.T, self.sd_factor * np.sqrt(s**2 @ (P**2).T + self.trunc**2 + self.floor**2)

    def predict_loads(self, X):
        m, s = self.loads.predict(X)
        return m * self.loads_scale, s * self.loads_scale * self.loads_factor


def quantisation_loss(vm, X, modes):
    """Largest |dCp| and largest relative sd change over the conditions X when `modes` replace the exact ones."""
    d, r = 0.0, 0.0
    for x in np.array_split(np.asarray(X), max(1, len(X) // 25)):
        (m, s), (mq, sq) = vm.field(x), vm.field(x, modes)
        d, r = max(d, np.abs(m - mq).max()), max(r, np.abs(sq / s - 1).max())
    return float(d), float(r)


def gp_json(gps, scale=None):
    """Bank of GPs on shared inputs. chol: lower triangle of K / s2, packed row by row."""
    c = np.ones(len(gps)) if scale is None else np.asarray(scale, float)
    tri = np.tril_indices(len(gps[0].y))
    return {"length_scales": [g.ls.tolist() for g in gps], "nugget": [g.g for g in gps],
            "signal_variance": [g.s2 * k**2 for g, k in zip(gps, c)], "mean": [g.mean * k for g, k in zip(gps, c)],
            "alpha": encode(np.stack([g.alpha * k for g, k in zip(gps, c)]), "float64"),
            "chol": encode(np.stack([g.L[tri] for g in gps]), "float64")}


def envelope(X):
    """Corners of the convex hull of the training conditions, counter-clockwise."""
    U = Scaler(X)(X)
    return X[ConvexHull(U).vertices].tolist()


# ---------------------------------------------------------------- fit, out-of-fold predictions, calibration
def fit_all(ds, work, seed=0):
    """Final model, loads and out-of-fold predictions. Kept in `work` and reused while code and data are unchanged."""
    from .evaluate import REGISTRY, fingerprint
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    key = fingerprint(ds, REGISTRY["podgp"], seed)
    tr, mesh = ds.train_index, dict(ds.mesh, weights=ds.weights)
    L = read_loads(ds)
    model, loads = PODGP(seed=seed), LoadsGP(seed)
    stamp = work / "fit_key.txt"
    if not (stamp.exists() and stamp.read_text() == key):
        stamp.unlink(missing_ok=True)
        n = len(ds.case_ids)
        oof = {"mean": np.full((n, ds.Y.shape[1]), np.nan, np.float32), "sd": np.full((n, ds.Y.shape[1]), np.nan, np.float32),
               "edge": np.zeros(n, bool), "load_mean": np.full((n, 3), np.nan), "load_sd": np.full((n, 3), np.nan)}
        for k, fit, val in ds.cv():
            t0 = time.perf_counter()
            m = PODGP(seed=seed).fit(ds.X[fit], np.asarray(ds.Y[fit]), mesh)
            oof["mean"][val], oof["sd"][val] = m.predict(ds.X[val])
            oof["edge"][val] = ~inside_hull(ds.X[val], ds.X[fit])
            if L is not None:
                sc = L[fit].std(0)
                a, b = LoadsGP(seed).fit(ds.X[fit], L[fit] / sc).predict(ds.X[val])
                oof["load_mean"][val], oof["load_sd"][val] = a * sc, b * sc
            print(f"fold {k}: {m.n_modes} modes, {time.perf_counter() - t0:.1f} s", flush=True)
        np.savez(work / "oof.npz", **oof)
        model.fit(ds.X[tr], np.asarray(ds.Y[tr]), mesh).save(work / "podgp")
        if L is not None:
            loads.fit(ds.X[tr], L[tr] / L[tr].std(0)).save(work / "loadsgp")
        stamp.write_text(key)
    model.load(work / "podgp")                        # always from disk, so that a repeated export is identical
    with np.load(work / "oof.npz") as z:
        oof = {k: z[k] for k in z.files}
    return model, (loads.load(work / "loadsgp") if L is not None else None), L, oof, key


def read_loads(ds):
    """CL, CD, CMy per case (n, 3), or None if loads.csv or a column is missing."""
    p = ds.folder / "loads.csv"
    if not p.exists():
        return None
    with open(p, newline="") as f:
        rows = {r["case_id"]: r for r in csv.DictReader(f)}
    if not all(i in rows and all(rows[i].get(c) for c in LOADS) for i in ds.case_ids):
        return None
    return np.array([[float(rows[i][c]) for c in LOADS] for i in ds.case_ids])


def sd_band_coverage(Y, Mean, S, weights, multiple, where):
    """Area-average share of a held-out run inside mean +- multiple * calibrated sd, factor from the other runs. Third value: the shares held
    at the steep places and near shocks (`where` from conformal.SteepPlaces)."""
    Z = conformal.standardized(Y, Mean, S)
    A = np.asarray(weights) / np.sum(weights)
    r = conformal._Ranked(Z, weights)
    lam = [multiple * r.factor(conformal.LEVELS[0], leave=i) for i in range(len(Z))]
    c = [1 - ((Z[i] > lam[i]) @ A) for i in range(len(Z))]
    return float(np.mean(c)), float(np.min(c)), conformal._at_places(where, lam)


def cross_validation(ds, oof, L):
    """Calibration and the summary shown by the app. Training runs only."""
    tr, w = ds.train_index, ds.weights
    Y, mean, sd = np.asarray(ds.Y[tr]), oof["mean"][tr], oof["sd"][tr]
    cal = conformal.calibrate(Y, mean, sd, w)
    places = conformal.SteepPlaces(ds)
    loo = conformal.leave_one_out_coverage(Y, mean, sd, w, places=places, X=ds.X[tr])
    f = M.field_metrics(Y, mean, w)
    st = M.Stations(ds)
    shocks = []
    for i, m, y in zip(tr, mean, Y):
        a, b = st.shocks(y, ds.X[i, 0]), st.shocks(m, ds.X[i, 0])
        shocks += [M.compare_shocks(p, q) for p, q in zip(a, b)]
    s, p = M.shock_summary(shocks), M.pooled({k: f[k] for k in ("mse", "rmse", "mae", "y_mean", "y_ms")})
    edge = oof["edge"][tr]
    cv = {"scheme": f"{len(ds.folds)} folds by simulation, everything refitted in each fold", "n_runs": len(tr),
          "n_edge_runs": int(edge.sum()), "cp_rmse": p["rmse"], "cp_mae": p["mae"], "cp_worst_run_rmse": p["worst_rmse"],
          "cp_rmse_interior": float(np.sqrt(f["mse"][~edge].mean())) if (~edge).any() else None,
          "cp_rmse_edge": float(np.sqrt(f["mse"][edge].mean())) if edge.any() else None, "r2": p["r2"],
          "shock_score_pct_chord": finite(s["shock_score_pct"]), "shock_score_aft_pct_chord": finite(s["shock_score_aft_pct"]),
          "shocks_reference": s["n_ref"], "shocks_missed": s["n_missed"], "shocks_false": s["n_false"]}
    for k in (1, 2):
        c, worst, at = sd_band_coverage(Y, mean, sd, w, k, places(ds.X[tr], Y, mean, sd))
        cv[f"coverage_{k}sd"], cv[f"coverage_{k}sd_worst_run"] = c, worst
        cv[f"coverage_{k}sd_steep"], cv[f"coverage_{k}sd_shock"], cv["shock_runs"] = at["steep_coverage"], at["shock_coverage"], at["shock_runs"]
    cv["band_coverage"] = loo["pointwise"]                # the bands of conformal.LEVELS, factors from the other runs
    A, s2, e2 = w / w.sum(), (cal["sd_factor"] * conformal.scale(sd)) ** 2, (np.asarray(Y, float) - mean) ** 2
    cv["cp_sd_rms"] = float(np.sqrt((s2 @ A).mean()))     # RMS of sd over the same runs and weights as cp_rmse
    cv["sq_error_share_outside_2sd"] = float(((e2 * (e2 > 4 * s2)) @ A).sum() / (e2 @ A).sum())
    factor = None
    if L is not None:
        e = np.abs(oof["load_mean"][tr] - L[tr])
        factor = np.array([conformal.conformal_quantile(z, conformal.LEVELS[0]) for z in (e / oof["load_sd"][tr]).T])
        cv["loads_mae"] = dict(zip(LOADS, e.mean(0).tolist()))
    return cal, cv, factor, f["rmse"]


def sd_statement(cal, cv):
    """What `sd` is, in measured numbers. First part of `notes` in model.json, written to be shown on the page."""
    pct = lambda v: f"{100 * v:.0f} %"
    wider = [f"{cal['pointwise'][f'{v:g}'] / cal['sd_factor']:.2f} for {pct(v)}" for v in conformal.LEVELS[1:]
             if math.isfinite(cal["pointwise"][f"{v:g}"])]
    shock = "" if cv.get("coverage_2sd_shock") is None else (
        f"The band does not hold at shocks: within {conformal.NEAR:g} chord of a shock mean \u00b1 2 sd holds {pct(cv['coverage_2sd_shock'])} "
        f"({cv['shock_runs']} runs with a shock behind 10 % chord), on the steepest 5 % of the surface {pct(cv['coverage_2sd_steep'])}. ")
    return (f"sd is the half-width of a {pct(conformal.LEVELS[0])} band, not the RMS error. Over {cv['n_runs']} runs, each "
            f"predicted by a model fitted without it, mean \u00b1 sd holds {pct(cv['coverage_1sd'])} of the surface on average and "
            f"{pct(cv['coverage_1sd_worst_run'])} in the worst run, mean \u00b1 2 sd {pct(cv['coverage_2sd'])} and "
            f"{pct(cv['coverage_2sd_worst_run'])}. RMS in Cp: sd {cv['cp_sd_rms']:.4f}, error {cv['cp_rmse']:.4f}; "
            f"{pct(cv['sq_error_share_outside_2sd'])} of the squared error lies outside \u00b1 2 sd. {shock}"
            + (f"Wider bands: multiply sd by {' and '.join(wider)}. " if wider else ""))


# ---------------------------------------------------------------- tables
def tunnel_rows(files, stations):
    """Tap table on the chord of the mesh stations.

    The report's X/L uses the chord of the blunt-edge tunnel model. A tap is a physical hole, so its x is kept and divided by
    the chord of the mesh at that station (sharp trailing edge: about 0.994 X/L; the external dataset: unchanged).
    `flag` also carries status low_confidence, which SPEC 8.4 has no column for.
    """
    from m6lab import exp, ref
    rows, shift = [], 0.0
    for path in files:
        t = exp.load_csv(path) if str(path).endswith(".csv") else exp.load_tmr_dat(path)
        for r in t.itertuples():
            s = stations[int(r.section) - 1]
            y = np.array([r.eta * ref.B_EXP])
            x = (r.x_c * ref.chord(y, "blunt")[0] + ref.x_le(y)[0] - s["x_le"]) / s["chord"]
            shift = max(shift, abs(x - r.x_c))
            flag = r.flag or ("low_confidence" if r.status == "low_confidence" else "")
            rows.append((r.test, r.mach, r.alpha_deg, r.section, r.eta, f"{x:.6f}", r.surface, f"{r.cp:.6g}", flag))
    return rows, float(shift)


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def case_rows(ds, L, cv_rmse, edge):
    """One row per run. status and accepted_by (the rule that let the run in) are empty when the dataset does not give them. Test and tunnel runs
    get no error value."""
    rmse = dict(zip(ds.train_index.tolist(), cv_rmse))
    rows = []
    for i, r in enumerate(ds.rows):
        load = [f"{v:.7g}" for v in L[i]] if L is not None else [""] * 3
        rows.append([r["case_id"], r["mach"], r["alpha_deg"], r.get("split", ""), r.get("fold", ""), r.get("status", ""), r.get("accepted_by", ""), *load,
                     f"{rmse[i]:.5f}" if i in rmse else "", ("edge" if edge[i] else "interior") if i in rmse else ""])
    return ["case_id", "mach", "alpha_deg", "split", "fold", "status", "accepted_by", *LOADS, "surrogate_cv_rmse", "surrogate_cv_region"], rows


def reference_conditions(X):
    """Test 2308, three interior points, one training run, one hull corner, one point outside."""
    U, lo, span = Scaler(X)(X), X.min(0), np.ptp(X, axis=0)
    centre = X[((U - U.mean(0)) ** 2).sum(1).argmin()]
    hull = X[ConvexHull(U).vertices]
    mid = hull.mean(0)
    corner = hull[(hull[:, 0] - lo[0]).argmax()]
    return np.array([START, *(mid + 0.5 * (hull[k] - mid) for k in (0, len(hull) // 3, 2 * len(hull) // 3)),
                     centre, corner, lo + span * [1.05, 1.1]]).round(12)


def reference_json(vm, ds, X, sd_dtype="float32"):
    tr = ds.train_index
    T = ds.X[tr]
    m, s = vm.field(X)
    inside = inside_hull(X, T)
    near = [int(tr[(((T - x) / np.ptp(T, axis=0)) ** 2).sum(1).argmin()]) for x in X]
    out = []
    for i, x in enumerate(X):
        c = {"mach": float(x[0]), "alpha_deg": float(x[1]), "inside": bool(inside[i]), "nearest": ds.case_ids[near[i]],
             "cp": encode(m[i], "float32"), "sd": encode(s[i], sd_dtype)}
        if vm.loads is not None:
            a, b = vm.predict_loads(x)
            c["loads"] = {n: {"mean": float(a[0, k]), "sd": float(b[0, k])} for k, n in enumerate(LOADS)}
        out.append(c)
    return {"version": 1, "source": "m6sur.export.VertexModel, float64", "cases": out}


# ---------------------------------------------------------------- main
def export(dataset, out, work, label, tunnel=(), note="", max_vertices=MAX_VERTICES, extra_reference=0, seed=0):
    out, work = Path(out).expanduser(), Path(work).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    ds = Dataset(dataset)
    tr = ds.train_index
    X = ds.X[tr]
    model, loads, L, oof, key = fit_all(ds, work, seed)
    cal, cv, load_factor, cv_rmse = cross_validation(ds, oof, L)
    mesh = RenderMesh(ds, max_vertices)
    vm = VertexModel(model, mesh, cal, loads, L[tr].std(0) if L is not None else None, load_factor)
    report = {"dataset": str(ds.folder.name), "fit_key": key, "location": ds.location, "n_points_dataset": len(ds.mesh["points"]),
              "n_vertices": len(mesh.points), "n_triangles": len(mesh.triangles), "n_modes": model.n_modes, "cv": cv,
              "sd_factor": cal["sd_factor"], "loads_sd_factor": None if load_factor is None else load_factor.tolist(),
              "thinning": thinning_error(ds, mesh, tr) if mesh.lines is not None else None}

    # modes: int16 only if the measured loss allows it
    lo, span = X.min(0), np.ptp(X, axis=0)
    g = np.linspace(0, 1, 21)
    grid = np.r_[lo + span * np.stack(np.meshgrid(g, g), -1).reshape(-1, 2), X]
    raw, scale = quantise(vm.modes)
    dcp, dsd = quantisation_loss(vm, grid, raw * scale)
    use16 = dcp < QUANT_CP and dsd < QUANT_SD
    modes = encode(raw, "int16", scale=scale.tolist(), offset=0) if use16 else encode(vm.modes, "float32")
    report["quantisation"] = {"n_conditions": len(grid), "int16_max_dcp": dcp, "int16_max_relative_dsd": dsd,
                              "used": modes["dtype"]}

    m = {"version": 1, "kind": "POD + Gaussian process", "dataset": label, "n_vertices": len(mesh.points),
         "n_modes": model.n_modes, "n_train": len(tr),
         "inputs": [{"name": n, "min": float(a), "max": float(b), "value": float(np.clip(v, a, b))}
                    for n, a, b, v in zip(("mach", "alpha"), lo, X.max(0), START)],
         "input_lo": model.scale.lo.tolist(), "input_span": model.scale.span.tolist(),
         "mean": encode(vm.mean, "float32"), "modes": modes, "trunc": encode(vm.trunc, "float32"),
         "gp": {"kernel": "matern52 on (x - lo) / span; variance = s2 * (1 + nugget - |inv(chol) k|^2)",
                "train_x": encode(model.scale(X), "float64"), **gp_json(model.gps)},
         "loads": None if loads is None else {"names": list(LOADS), "sd_factor": load_factor.tolist(),
                                              **gp_json(loads.gps, vm.loads_scale)},
         "calibration": {"sd": "half-width of the 68 % band, sd_factor * sqrt(modes^2 @ s^2 + trunc^2 + floor^2)",
                         "floor": cal["floor"], "sd_factor": cal["sd_factor"],
                         "pointwise": {k: finite(v) for k, v in cal["pointwise"].items()},
                         "whole_field": {k: finite(v) for k, v in cal["whole_field"].items()}, "statement": cal["statement"]},
         "train": [{"case_id": ds.case_ids[i], "mach": float(ds.X[i, 0]), "alpha_deg": float(ds.X[i, 1])} for i in tr],
         "envelope": {"polygon": envelope(X)}, "cv": cv,
         "notes": (sd_statement(cal, cv) + "sd covers surrogate error against the CFD runs only, not grid, turbulence-model or "
                   "wind-tunnel error. Outside the training envelope it is not calibrated. " + note).strip(),
         "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "source": {"fit_key": key, "cp_npy_sha256": hashlib.sha256((ds.folder / "cp.npy").read_bytes()).hexdigest()}}
    write_json(out / "mesh.json", mesh.to_json())
    write_json(out / "model.json", m)
    write_csv(out / "cases.csv", *case_rows(ds, L, cv_rmse, oof["edge"]))
    write_json(out / "reference.json", reference_json(vm, ds, reference_conditions(X)))
    if extra_reference:                               # a larger parity set, not shipped
        q = lo - 0.05 * span + 1.1 * span * np.random.default_rng(seed).random((extra_reference, 2))
        write_json(work / "reference_extra.json", reference_json(vm, ds, q))
    if tunnel:
        rows, shift = tunnel_rows(tunnel, mesh.stations())
        write_csv(out / "tunnel.csv", TUNNEL_COLUMNS, rows)
        report["tunnel"] = {"n_rows": len(rows), "files": [Path(p).name for p in tunnel], "max_shift_x_c": shift}
    report["bytes"] = {n: (out / n).stat().st_size for n in ("mesh.json", "model.json", "cases.csv", "tunnel.csv", "reference.json")
                       if (out / n).exists()}
    (work / "export_report.json").write_text(json.dumps(report, indent=1) + "\n", newline="\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("dataset")
    p.add_argument("--out", required=True, help="folder for the app data files")
    p.add_argument("--work", required=True, help="folder for the fitted model, out-of-fold fields and the report")
    p.add_argument("--label", required=True, help='text for "dataset" in model.json')
    p.add_argument("--note", default="", help="sentence added to the notes in model.json")
    p.add_argument("--tunnel", nargs="*", default=[], help="agard_ar138_m6.csv, or NASA TMR case_*.dat files")
    p.add_argument("--max-vertices", type=int, default=MAX_VERTICES)
    p.add_argument("--extra-reference", type=int, default=0, help="random conditions for a larger parity file in --work")
    a = p.parse_args()
    print(json.dumps(export(a.dataset, a.out, a.work, a.label, a.tunnel, a.note, a.max_vertices, a.extra_reference), indent=1))


if __name__ == "__main__":
    main()

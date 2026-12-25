"""Export the neural-field ensemble for the browser as a compressed copy (SPEC 8.4, "field": {"type": "table"} in model.json).

    export(dataset, out, work, label, ensemble, oof, loads, loads_scale, tunnel=...)      called by surrogate/m6/pipeline.py

The files and the meaning of their fields are those of export.py. Calibration, cross-validation and errors per run come from the out-of-fold
predictions of the ensemble through the same functions as for POD + GP. New is the way to Cp and sd, because the networks are too slow for a slider:

1. The full ensemble is evaluated at a table of conditions that covers the sliders of the page. Face data are averaged to the vertices, member
   by member, as export.py does with the modes. Then come the mean and sd = sd_factor * sqrt(variance over the members + floor^2).
2. Mean and sd are each compressed by a singular value decomposition, weighted with the area around the vertices.
3. The coefficient of every mode is a cubic spline in Mach and alpha through its values in the table (tensor product, not-a-knot ends).
   Cp = mean + modes @ c(Mach, alpha). sd has its own mean, modes and coefficients, and is cut off at its smallest possible value.

Numbers of modes: the fewest that bring the copy within AIM of the full ensemble at N_CHOICE random conditions. The finished file is read back and
compared with the full ensemble at N_CHECK other random conditions; these differences are "compression" in model.json. The random conditions are
spread evenly over the range of the sliders, and none is a point of the table. LIMITS were given with the task, before anything was measured. A limit
that is missed is named. No limit on accuracy was changed afterwards. The size of the file was, from 3 to 4.5 MB on 24 December 2026: the first
export of the real model kept the size and missed both limits on sd (7.4 and 8.9 % instead of 5 %).

The spacing of the table was chosen on the rehearsal ensemble of 24 December 2026 (3 networks, 24 runs) at 300 random conditions, with all modes. RMS difference
of Cp in percent of its cross-validated RMS error, and of sd in percent of its RMS: 0.05 and 0.6 with this table, 1.2 and 3.2 with
half as many Mach numbers, 0.4 and 2.0 with half as many angles.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.interpolate import BSpline, make_interp_spline

from . import export as E
from . import metrics as M
from .controls import Scaler
from .data import Dataset, inside_hull, node_geometry
from .nfield import point_features, predict_net

KIND = "Conditional neural field, ensemble"            # the name the page's colours know
SLIDERS = np.array([[0.68, -0.5], [0.94, 6.5]])        # CONFIG.range in app/js/config.js; app/dev/test.mjs compares them
STEP = (0.005, 0.25)                                   # of the table: Mach, alpha in degrees
N_CHOICE, N_CHECK = 300, 400                           # random conditions: to choose the numbers of modes, to measure the finished copy
# cp: RMS difference in percent of the cross-validated RMS error of Cp, over all conditions and in the worst one inside the envelope.
# sd: "5 % RMS" is held in both ways it can be read: RMS difference in percent of the RMS of sd, and RMS of the difference in percent of sd at each point.
LIMITS = {"cp_rms_pct": 5.0, "cp_worst_inside_pct": 10.0, "sd_rms_pct": 5.0, "sd_relative_pct": 5.0, "bytes": 4_500_000}
AIM = {"cp_rms_pct": 2.0, "cp_worst_inside_pct": 4.0, "sd_rms_pct": 4.0, "sd_relative_pct": 4.0}     # Cp gains more from another mode than sd
NEAR = 0.05                                            # "near a shock", in chord, as in surrogate/m6/scoring.py


# ---------------------------------------------------------------- the full ensemble
class VertexEnsemble:
    """Mean Cp and calibrated sd of the full ensemble at the vertices of the page, in float64."""

    def __init__(self, ensemble, mesh, cal):
        self.nets, self.features, self.mesh = [e["net"] for e in ensemble.members], ensemble.features, mesh
        self.factor, self.floor = cal["sd_factor"], cal["floor"]

    def field(self, X, chunk=100):
        X = np.atleast_2d(X)
        mean, sd = (np.empty((len(X), len(self.mesh.points))) for _ in range(2))
        for i in range(0, len(X), chunk):
            F = np.stack([np.asarray(self.mesh.fields(predict_net(n, self.features, X[i:i + chunk])), float) for n in self.nets])
            spread2 = F.var(0, ddof=1) if len(F) > 1 else 0.0
            mean[i:i + chunk], sd[i:i + chunk] = F.mean(0), self.factor * np.sqrt(spread2 + self.floor**2)
        return mean, sd


# ---------------------------------------------------------------- compression
def svd(F, w):
    """F (conditions, vertices) = mean + coefficients @ modes.T, largest part first. The modes (vertices, K) have RMS 1 under the weights w."""
    mean = F.mean(0)
    D = F - mean
    lam, U = np.linalg.eigh((D * w) @ D.T)
    keep = np.flatnonzero(lam > 1e-12 * lam[-1])[::-1]
    U, s = U[:, keep], np.sqrt(lam[keep])
    return mean, D.T @ (U / s), U * s


def splines(axes, C):
    """Knots of both axes and B-spline coefficients of the cubic splines through C (Mach, alpha, mode)."""
    a = make_interp_spline(axes[0], C, 3)
    b = make_interp_spline(axes[1], np.moveaxis(a.c, 1, 0), 3)
    return (a.t, b.t), np.moveaxis(b.c, 1, 0)


def evaluate(knots, c, X):
    """Values (conditions, modes) of the splines. NaN outside the table, where the copy knows nothing."""
    X = np.atleast_2d(np.asarray(X, float))
    ok = np.all([(x >= t[3]) & (x <= t[-4]) for x, t in zip(X.T, knots)], axis=0)
    out = np.full((len(X), c.shape[-1]), np.nan)
    if ok.any():
        A, B = (BSpline.design_matrix(x, t, 3).toarray() for x, t in zip(X[ok].T, knots))
        out[ok] = np.einsum("ni,nj,ijk->nk", A, B, c, optimize=True)
    return out


def fewest_modes(part, knots, X, enough):
    """The fewest modes for which enough(field at the conditions X) is true; all of them if it never is."""
    mean, modes, c = part
    C, f = evaluate(knots, c, X), np.tile(mean, (len(X), 1))
    for k in range(modes.shape[1]):
        f += C[:, k:k + 1] * modes[:, k]
        if enough(f):
            return k + 1
    return modes.shape[1]


def pack(A, dtype):
    """Integers with one scale per column (last axis). No value moves by more than half a step."""
    A = np.asarray(A, float)
    s = np.abs(A).max(tuple(range(A.ndim - 1))) / np.iinfo(dtype).max
    s = np.where(s > 0, s, 1.0)
    return E.encode(np.rint(A / s).astype(dtype), dtype, scale=s.tolist(), offset=0)


class Table:
    """The compressed copy as model.json holds it, evaluated in float64: the reference for the browser."""

    def __init__(self, m, loads=None, loads_scale=None):
        f, g = m["field"], m["field"]["sd"]
        self.knots, self.least = [np.array(f[k]["knots"]) for k in ("mach", "alpha")], g["least"]
        self.cp = [E.decode(a) for a in (m["mean"], m["modes"], f["coefficients"])]
        self.sd = [E.decode(a) for a in (g["mean"], g["modes"], g["coefficients"])]
        self.loads, self.loads_scale, self.loads_factor = loads, loads_scale, np.array((m["loads"] or {}).get("sd_factor"))

    def field(self, X):
        (m, P, c), (n, Q, d) = self.cp, self.sd
        return m + evaluate(self.knots, c, X) @ P.T, np.maximum(n + evaluate(self.knots, d, X) @ Q.T, self.least)

    predict_loads = E.VertexModel.predict_loads


# ---------------------------------------------------------------- how far the copy is from the full ensemble
def random_conditions(n, seed):
    return SLIDERS[0] + np.ptp(SLIDERS, axis=0) * np.random.default_rng([20261224, seed]).random((n, 2))


def rms(v):
    return float(np.sqrt(np.mean(np.square(v)))) if np.size(v) else None


def differences(full, copy, X, w, inside, cp_rmse):
    """RMS over the surface (weights w) for every condition, then RMS over the conditions."""
    (F, S), (f, s), pct = full, copy, 100 / cp_rmse
    e, d, q, size = (np.sqrt(v**2 @ w) for v in (f - F, s - S, s / S - 1, S))
    i, j = int(np.argmax(np.where(inside, e, -1))), int(np.argmax(e))
    return {"cp_rms": rms(e), "cp_rms_pct": pct * rms(e), "cp_rms_inside": rms(e[inside]), "cp_rms_outside": rms(e[~inside]),
            "cp_worst_inside": float(e[i]), "cp_worst_inside_pct": pct * float(e[i]), "cp_worst_inside_at": X[i].tolist(),
            "cp_worst": float(e[j]), "cp_worst_pct": pct * float(e[j]), "cp_worst_at": X[j].tolist(),
            "cp_largest_inside": float(np.abs(f - F)[inside].max(initial=0)), "sd_rms_pct": 100 * rms(d) / rms(size), "sd_relative_pct": 100 * rms(q)}


def at_shocks(full, copy, X, stations):
    """Cp of the copy minus Cp of the full ensemble on the upper side of the seven stations, near the shocks of the full ensemble and away from them
    (by chord length, as in surrogate/m6/scoring.py), and how far the shocks move."""
    t, near, far, pairs = np.linspace(0, 1, 1001), [], [], []
    for x, f, g in zip(X, full, copy):
        here = []
        for u in (s["upper"] for s in stations):
            a, b = (u["w"] * v[u["v0"]] + (1 - u["w"]) * v[u["v1"]] for v in (f, g))
            shocks = M.detect_shocks(u["x_c"], a, x[0])
            pairs.append(M.compare_shocks(shocks, M.detect_shocks(u["x_c"], b, x[0])))
            d, on = np.interp(t, u["x_c"], b - a), np.zeros(len(t), bool)
            for q in shocks:
                on |= np.abs(t - q["x_c"]) <= NEAR
            here.append(d[on])
            far.append(d[~on])
        near.append(np.concatenate(here))
    s, worst = M.shock_summary(pairs), [rms(v) for v in near if len(v)]
    return {"chord": NEAR, "conditions_with_a_shock": len(worst), "cp_rms": rms(np.concatenate(near)), "cp_worst_condition": max(worst, default=None),
            "cp_rms_away": rms(np.concatenate(far)), "shocks": s["n_ref"], "missed": s["n_missed"], "false": s["n_false"],
            "position_pct_chord": E.finite(s["paired_mae_pct"]), "score_pct_chord": E.finite(s["shock_score_pct"])}


def statement(c, members):
    near = c["near_shocks"]["cp_rms"]
    return (f"The page runs a compressed copy of the {members} networks ({c['modes']['cp']} modes for Cp, {c['modes']['sd']} for sd). At {c['n_conditions']} random "
            f"conditions its Cp differs from the networks by {c['cp_rms']:.4f} RMS, {c['cp_rms_pct']:.1f} % of their own error in cross-validation"
            + (f", and by {near:.4f} within {NEAR:g} chord of a shock" if near is not None else "") + f"; its sd differs by {c['sd_rms_pct']:.1f} %. "
            + (f"Limits missed: {', '.join(c['limits_missed'])}. " if c["limits_missed"] else ""))


# ---------------------------------------------------------------- main
def all_rows(ds, oof):
    """Out-of-fold predictions in the rows of the dataset, as export.cross_validation reads them."""
    where = np.array([ds.case_ids.index(c) for c in oof["case_ids"]])
    if sorted(where.tolist()) != sorted(ds.train_index.tolist()):
        raise ValueError("the out-of-fold predictions do not belong to the training runs of this dataset")
    out = {"edge": np.zeros(len(ds.case_ids), bool)}
    for k in ("mean", "sd", "load_mean", "load_sd"):
        if k in oof:
            v = np.asarray(oof[k])
            out[k] = np.full((len(ds.case_ids), v.shape[1]), np.nan, v.dtype)
            out[k][where] = v
    for _, fit, val in ds.cv():
        out["edge"][val] = ~inside_hull(ds.X[val], ds.X[fit])
    return out


def weights_hash(ensemble):
    h = hashlib.sha256()
    for e in ensemble.members:
        for k, v in e["net"].state_dict().items():
            h.update(k.encode() + v.numpy().tobytes())
    return h.hexdigest()


def export(dataset, out, work, label, ensemble, oof, loads=None, loads_scale=None, tunnel=(), note="", max_vertices=E.MAX_VERTICES,
           extra_reference=0, seed=0):
    """Write the app data with a compressed copy of `ensemble`, whose members were trained on all training runs. Returns the report.

    oof: predictions for every training run by members that had not seen it: case_ids, mean, sd (spread, not calibrated); with loads also load_mean, load_sd.
    loads: the final LoadsGP, fitted to the loads divided by loads_scale.
    """
    out, work = Path(out).expanduser(), Path(work).expanduser()
    for d in (out, work):
        d.mkdir(parents=True, exist_ok=True)
    ds = Dataset(dataset)
    if not np.allclose(point_features(ds.coords, ds.normals, ensemble.planform), ensemble.features, atol=1e-5):
        raise ValueError("the ensemble was trained on another surface")
    tr, T = ds.train_index, ds.X[ds.train_index]
    L, rows = E.read_loads(ds) if loads is not None else None, all_rows(ds, oof)
    cal, cv, load_factor, cv_rmse = E.cross_validation(ds, rows, L)
    mesh = E.RenderMesh(ds, max_vertices)
    area = node_geometry(mesh.points, mesh.faces)[1]
    w, full, lo, span = area / area.sum(), VertexEnsemble(ensemble, mesh, cal), T.min(0), np.ptp(T, axis=0)
    stored = E.reference_conditions(T)
    extra = lo - 0.05 * span + 1.1 * span * np.random.default_rng(seed).random((extra_reference, 2))     # a larger parity set, not shipped

    # The table covers the sliders and the reference conditions.
    ends = np.r_[SLIDERS, stored, extra]
    axes = [np.linspace(a, b, max(4, math.ceil((b - a) / d - 1e-9) + 1)) for a, b, d in zip(ends.min(0), ends.max(0), STEP)]
    grid, parts = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 2), []
    for F in full.field(grid):
        mean, modes, C = svd(F, w)
        knots, c = splines(axes, C.reshape(*map(len, axes), -1))
        parts.append((mean, modes, c))

    # Numbers of modes.
    X, least = random_conditions(N_CHOICE, 0), cal["sd_factor"] * cal["floor"]
    inside, (F, S) = inside_hull(X, T), full.field(X)

    def close(f, s):
        d = differences((F, S), (f, s), X, w, inside, cv["cp_rmse"])
        return all(d[k] <= v for k, v in AIM.items())
    wanted = fewest_modes(parts[0], knots, X, lambda f: close(f, S)), fewest_modes(parts[1], knots, X, lambda s: close(F, np.maximum(s, least)))

    scaler = Scaler(T)
    m = {"version": 1, "kind": KIND, "dataset": label, "n_vertices": len(mesh.points), "n_modes": 0, "n_train": len(tr),
         "inputs": [{"name": n, "min": float(a), "max": float(b), "value": float(np.clip(v, a, b))}
                    for n, a, b, v in zip(("mach", "alpha"), lo, T.max(0), E.START)],
         "input_lo": scaler.lo.tolist(), "input_span": scaler.span.tolist(), "mean": E.encode(parts[0][0], "float32"), "modes": None,
         "field": {"type": "table", "rule": "Cp = mean + modes @ c. c: one cubic spline per mode in Mach and alpha (degrees), tensor product of B-splines on these knots, "
                   "coefficients in the order Mach, alpha, mode. sd: the same with the arrays under sd, and not below sd.least. No value outside the knots.",
                   **{k: {"min": float(a[0]), "max": float(a[-1]), "n": len(a), "knots": t.tolist()} for k, a, t in zip(("mach", "alpha"), axes, knots)},
                   "coefficients": None, "sd": {"least": least, "mean": E.encode(parts[1][0], "float32"), "modes": None, "coefficients": None}},
         "loads": None if loads is None else {"names": list(E.LOADS), "sd_factor": load_factor.tolist(), **E.gp_json(loads.gps, loads_scale)},
         "calibration": {"sd": "half-width of the 68 % band, sd_factor * sqrt(variance over the networks + floor^2)", "floor": cal["floor"],
                         "sd_factor": cal["sd_factor"], "pointwise": {k: E.finite(v) for k, v in cal["pointwise"].items()},
                         "whole_field": {k: E.finite(v) for k, v in cal["whole_field"].items()}, "statement": cal["statement"]},
         "train": [{"case_id": ds.case_ids[i], "mach": float(ds.X[i, 0]), "alpha_deg": float(ds.X[i, 1])} for i in tr],
         "envelope": {"polygon": E.envelope(T)}, "cv": cv, "compression": None, "notes": "",
         "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "source": {"ensemble_sha256": weights_hash(ensemble), "cp_npy_sha256": hashlib.sha256((ds.folder / "cp.npy").read_bytes()).hexdigest()}}

    def fill(k_cp, k_sd):
        (_, P, c), (_, Q, d) = parts
        m.update(n_modes=k_cp, modes=pack(P[:, :k_cp], "int16"))
        m["field"].update(coefficients=pack(c[..., :k_cp], "int16"))
        m["field"]["sd"].update(modes=pack(Q[:, :k_sd], "int8"), coefficients=pack(d[..., :k_sd], "int16"))
        return len(json.dumps(m, separators=(",", ":")))

    size = [fill(1, 1), fill(2, 1), fill(1, 2)]
    room, per_cp, per_sd = LIMITS["bytes"] - 6000 - 3 * size[0] + size[1] + size[2], size[1] - size[0] + 30, size[2] - size[0] + 30     # 6000: compression, notes
    k_cp = max(1, min(wanted[0], int(room / per_cp)))
    k_sd = max(1, min(wanted[1], int((room - k_cp * per_cp) / per_sd)))
    fill(k_cp, k_sd)

    # The finished copy against the full ensemble, at other conditions.
    copy, X = Table(json.loads(json.dumps(m)), loads, loads_scale), random_conditions(N_CHECK, 1)
    inside, ref, got = inside_hull(X, T), full.field(X), copy.field(X)
    c = {"n_conditions": len(X), "n_inside": int(inside.sum()), "modes": {"cp": k_cp, "sd": k_sd}, "modes_wanted": dict(zip(("cp", "sd"), wanted)),
         "table": [len(a) for a in axes], **differences(ref, got, X, w, inside, cv["cp_rmse"]), "near_shocks": at_shocks(ref[0], got[0], X, mesh.stations()),
         "limits": LIMITS, "how": f"This file, read back, against the full ensemble at the vertices, weighted with their area. {len(X)} random conditions spread evenly over "
         f"Mach {SLIDERS[0, 0]:g} to {SLIDERS[1, 0]:g} and alpha {SLIDERS[0, 1]:g} to {SLIDERS[1, 1]:g} deg, none of them in the table or used to choose the numbers of "
         "modes. cp_*_pct: percent of cv.cp_rmse. inside: conditions inside the envelope. near_shocks: upper side of the seven stations."}
    c["limits_missed"] = [k for k, v in LIMITS.items() if k in c and c[k] > v]
    m["compression"] = c
    m["notes"] = (E.sd_statement(cal, cv) + "sd covers surrogate error against the CFD runs only, not grid, turbulence-model or wind-tunnel error. "
                  "Outside the training envelope it is not calibrated. " + statement(c, len(ensemble.members)) + note).strip()
    if len(json.dumps(m, separators=(",", ":"))) > LIMITS["bytes"]:
        c["limits_missed"].append("bytes")

    E.write_json(out / "mesh.json", mesh.to_json())
    E.write_json(out / "model.json", m)
    E.write_csv(out / "cases.csv", *E.case_rows(ds, L, cv_rmse, rows["edge"]))
    reference = lambda X: {**E.reference_json(copy, ds, X), "source": "m6sur.export_field.Table, float64"}
    E.write_json(out / "reference.json", reference(stored))
    if extra_reference:
        E.write_json(work / "reference_extra.json", reference(extra))
    report = {"dataset": str(ds.folder.name), "location": ds.location, "n_vertices": len(mesh.points), "n_triangles": len(mesh.triangles), "n_modes": k_cp,
              "cv": cv, "sd_factor": cal["sd_factor"], "loads_sd_factor": None if load_factor is None else load_factor.tolist(),
              "quantisation": {"used": "int16, modes of sd int8"}, "compression": c}
    if tunnel:
        t, shift = E.tunnel_rows(tunnel, mesh.stations())
        E.write_csv(out / "tunnel.csv", E.TUNNEL_COLUMNS, t)
        report["tunnel"] = {"n_rows": len(t), "files": [Path(p).name for p in tunnel], "max_shift_x_c": shift}
    report["bytes"] = {n: (out / n).stat().st_size for n in ("mesh.json", "model.json", "cases.csv", "tunnel.csv", "reference.json") if (out / n).exists()}
    (work / "export_report.json").write_text(json.dumps(report, indent=1) + "\n", newline="\n")
    return report

"""Where the surrogate is weakest in cross-validation: runs at a high Mach number, and runs that separate behind the leading edge.

Separated: the wall shear points upstream on at least LIMIT of the area of a patch of the upper surface, PATCH in local chord and SPAN in semispan.
Beside it stand the error of Cp in front of NOSE, on the same part of the span (rmse_nose) and on the whole wing with both sides (rmse_nose_wing),
and the share of the first of these two areas that the 90 % band holds, with a factor from the other runs only (band90_nose).
Behind the shock: not separated by this rule, but the wall shear points upstream on at least LIMIT_CHORD of the upper surface over the whole chord, on the
same part of the span. That limit was drawn after the errors were known; no training run lies close to it.
High Mach number: from HIGH_MACH on. This limit was drawn after the errors were known. It describes the runs with the largest errors and tests nothing.

Every run is predicted by a model that has not seen it. Training runs only: nothing of a hidden run is read here. `mark` needs no surrogate. It
marks the separated runs of the dataset, accepted tunnel conditions included, in the file regimes.csv beside it."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from m6lab import ref
from m6sur import conformal
from m6sur.data import Dataset

LIMIT, SPAN, PATCH, NOSE, HIGH_MACH = 0.05, (0.50, 0.95), (0.02, 0.25), 0.10, 0.91
LIMIT_CHORD = 0.10
SPAN_TEXT, NOSE_TEXT = f"{SPAN[0]:.2f} and {SPAN[1]:.2f}", f"{100 * NOSE:.0f}"
PLACE = f"on the upper side in front of {NOSE_TEXT} % chord, between {SPAN_TEXT} of the semispan"
COLUMNS = ("case_id", "mach", "alpha_deg", "in_hull", "reversed_share", "separated", "rmse", "rmse_nose", "rmse_nose_wing", "band90_nose")
MARKS = ("case_id", "mach", "alpha_deg", "reversed_share", "separated", "friction_minimum_x_c", "reversed_share_chord", "kind")


def places(ds):
    """x/c of the faces, and masks: the patch that decides, the nose on the same part of the span, the nose on the whole wing."""
    x, y, z = np.asarray(ds.coords, float).T
    t, eta = ref.x_over_c(x, y), y / ref.B_SEMI
    outer = (z > 0) & (eta >= SPAN[0]) & (eta < SPAN[1])
    return t, outer & (t >= PATCH[0]) & (t < PATCH[1]), outer & (t < NOSE), t < NOSE


def outer_wing(ds):
    """Mask: the upper side over the whole chord on the part of the span that decides."""
    _, y, z = np.asarray(ds.coords, float).T
    eta = y / ref.B_SEMI
    return (z > 0) & (eta >= SPAN[0]) & (eta < SPAN[1])


def mean_over(ds, F, k):
    """Mean of each run over the area of the faces k."""
    w = np.asarray(ds.weights, float)[k]
    return np.asarray(F, float)[:, k] @ w / w.sum()


def table(p):
    """One row per training run. p: the pipeline after its step 'select'."""
    ds, (mean, sd), floor = p.ds, p.oof[p.selected], p.cal[p.selected]["floor"]
    _, patch, nose, nose_wing = places(ds)
    e2 = (np.asarray(mean, float) - np.asarray(p.Y, float)) ** 2
    Z = conformal.standardized(np.asarray(p.Y, float), mean, sd, floor)
    held = Z <= np.array([conformal.pointwise_factor(np.delete(Z, i, 0), ds.weights, 0.9) for i in range(len(Z))])[:, None]
    back = mean_over(ds, np.load(p.view / "cf.npy")[:, :, 0] < 0, patch)
    err = [np.sqrt(mean_over(ds, e2, k)) for k in (np.ones(len(nose), bool), nose, nose_wing)]
    return [dict(zip(COLUMNS, (n, float(m), float(a), int(not o), float(b), int(b >= LIMIT), *map(float, r))))
            for n, (m, a), o, b, *r in zip(ds.case_ids, p.X, p.edge, back, *err, mean_over(ds, held, nose))]


def friction_minimum(ds, nose):
    """x/c where the skin friction on the faces `nose` stops falling and rises again by a twentieth or more, one value per run, nan if it does not.
    The faces stand in columns of equal x/c. A laminar boundary layer that turns turbulent leaves this mark."""
    t, k = places(ds)[0], np.flatnonzero(nose)
    x, col = np.unique(np.round(t[k], 3), return_inverse=True)
    f = np.linalg.norm(np.asarray(ds.cf[:, k], float), axis=2)
    out = np.full(len(f), np.nan)
    for i, q in enumerate(f):
        q = np.bincount(col, q * ds.weights[k]) / np.bincount(col, ds.weights[k])
        low = int(np.argmax(np.where(x < PATCH[0], q, -1)))
        while low < len(x) - 1 and q[low + 1] <= q[low]:
            low += 1
        if q[low:].max() > 1.05 * q[low]:
            out[i] = x[low]
    return out


def mark(folder):
    """Write regimes.csv into the folder of a dataset: a property of the flow for every run in it, no error of a surrogate."""
    ds = Dataset(folder)
    _, patch, nose, _ = places(ds)
    back = ds.cf[:, :, 0] < 0
    rows = [dict(zip(MARKS, (r["case_id"], r["mach"], r["alpha_deg"], f"{b:.6f}", int(b >= LIMIT), "" if np.isnan(d) or b >= LIMIT else f"{d:.3f}",
                             f"{c:.6f}", "nose" if b >= LIMIT else "shock" if c >= LIMIT_CHORD else "")))
            for r, b, c, d in zip(ds.rows, mean_over(ds, back, patch), mean_over(ds, back, outer_wing(ds)), friction_minimum(ds, nose))]
    write(rows, Path(folder) / "regimes.csv", MARKS)
    return rows


def write(rows, path, columns=COLUMNS):
    with open(path, "w", newline="") as f:
        out = csv.DictWriter(f, columns, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def read(path):
    kind = {"case_id": str, "separated": int, "in_hull": int, "kind": str}
    with open(path, newline="") as f:
        return [{k: None if v == "" else kind.get(k, float)(v) for k, v in r.items()} for r in csv.DictReader(f)]


def rms(rows, key):
    """RMS over the runs of a group."""
    return float(np.sqrt(np.mean([r[key] ** 2 for r in rows])))


def summary(rows):
    """What the card and the web page say about the separated runs. None if the runs are all of one kind."""
    sep, rest = [r for r in rows if r["separated"]], [r for r in rows if not r["separated"]]
    if not sep or not rest:
        return None
    return {"n": len(rows), "n_separated": len(sep), "n_rest": len(rest), **{f"{k}_{g}": f(q) for g, q in (("separated", sep), ("rest", rest)) for k, f in (
                ("rmse", lambda q: rms(q, "rmse_nose")), ("wing", lambda q: rms(q, "rmse_nose_wing")), ("band", lambda q: 100 * float(np.mean([r["band90_nose"] for r in q]))))},
            "alpha_from": min(r["alpha_deg"] for r in sep), "mach_from": min(r["mach"] for r in sep), "mach_to": max(r["mach"] for r in sep),
            "limit_pct": 100 * LIMIT, "span": SPAN_TEXT, "patch_pct": f"{100 * PATCH[0]:.0f} and {100 * PATCH[1]:.0f}", "nose_pct": NOSE_TEXT, "place": PLACE}


def ranks(v):
    """Ranks from 1 on; equal values share their mean rank."""
    _, inv, n = np.unique(np.asarray(v, float), return_inverse=True, return_counts=True)
    return (np.cumsum(n) - (n - 1) / 2.0)[inv]


def by_area(rows, marks):
    """The error of a training run over the whole wing against the reversed flow over the whole chord of the outer wing: the three kinds of runs and the rank
    correlation (Spearman). rows: `table`, marks: regimes.csv of the dataset. None if a kind is missing."""
    at = {m["case_id"]: m for m in marks}
    if any("kind" not in at.get(r["case_id"], {}) for r in rows):
        return None
    group = {k: [r for r in rows if at[r["case_id"]]["kind"] == k] for k in ("nose", "shock", None)}
    if not all(group.values()):
        return None
    err, area = [r["rmse"] for r in rows], {k: [at[r["case_id"]][k] for r in rows] for k in ("reversed_share_chord", "reversed_share")}
    rho = {k: float(np.corrcoef(ranks(v), ranks(err))[0, 1]) for k, v in area.items()}
    share = {k: [100 * at[r["case_id"]]["reversed_share_chord"] for r in q] for k, q in group.items()}
    high = [100 * at[r["case_id"]]["reversed_share_chord"] for r in rows if r["mach"] >= HIGH_MACH]
    return {**{f"n_{k or 'rest'}": len(q) for k, q in group.items()}, **{f"rmse_{k or 'rest'}": rms(q, "rmse") for k, q in group.items()}, "rank_chord": rho["reversed_share_chord"],
            "rank_nose": rho["reversed_share"], "shock_from": min(share["shock"]), "shock_to": max(share["shock"]), "next": max(share[None]), "limit_pct": 100 * LIMIT_CHORD,
            "high_from": min(high) if high else None, "high_to": max(high) if high else None}


def high_mach(rows):
    """The runs from HIGH_MACH on against the others, over the whole wing. None if there are none, or no others."""
    high, rest = [r for r in rows if r["mach"] >= HIGH_MACH], [r for r in rows if r["mach"] < HIGH_MACH]
    if not high or not rest:
        return None
    share = sum(r["rmse"] ** 2 for r in high) / sum(r["rmse"] ** 2 for r in rows)
    return {"from": HIGH_MACH, "n": len(high), "n_rest": len(rest), "rmse": rms(high, "rmse"), "rmse_rest": rms(rest, "rmse"), "share_pct": 100 * share,
            "alpha_from": min(r["alpha_deg"] for r in high), "alpha_to": max(r["alpha_deg"] for r in high), "n_outside": sum(not r["in_hull"] for r in high),
            "are_the_worst": min(r["rmse"] for r in high) > max(r["rmse"] for r in rest)}

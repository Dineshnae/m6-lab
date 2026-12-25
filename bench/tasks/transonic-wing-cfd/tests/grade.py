# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Grader of the CFD task. Reads the files of /app/output and the hidden reference; runs nothing the agent wrote.

Paths (environment variables override them for tests): M6_SUBMISSION /app/output, M6_LOGS /logs/verifier,
M6_HIDDEN /hidden, or /tests/hidden when /hidden does not exist.
Each part is scored on its own. A file that cannot be used gives 0 for the parts or checks that need it.
The files alone cannot prove that a solver ran on t3. authoring/check_run.py looks at the run itself; a trial is solved only when both agree.
details.json gives errors in units of the band, for the owner. It names no reference value, but with the submission at hand the hidden values
can be calculated from it: never publish it.
"""
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from m6grade import (SubmissionError, band_score, cp_critical, history_stats, interval_score, loads,  # noqa: E402
                     match_faces, read_csv, read_json, run_grader, station_cut)
from m6grade.readers import _bytes, _text  # noqa: E402

W = {"fields": 0.40, "pressure": 0.20, "consistency": 0.10, "convergence": 0.10, "uncertainty": 0.20}
GRIDS = ("t1", "t2", "t3")
K = ("CL", "CD", "CMy")
FRICTION = "CD_friction"                                 # the part of CD that comes from the wall shear
# The part "fields" in hundredths of the total. Whole numbers: the sum of full credits is then exactly the full credit.
POINTS = {"t3": {"CL": 10, "CD": 8, FRICTION: 4, "CMy": 8}, "t1": {"CL": 2, "CD": 1, "CMy": 2}, "t2": {"CL": 2, "CD": 1, "CMy": 2}}
CONSISTENCY = {"CL": (0.005, 0.0), "CD": (0.0, 1e-4), "CMy": (0.005, 0.0)}      # (relative, absolute)
STATE = ("p", "rho", "U", "mu")                          # reported free stream in SI units
STATE_TOLERANCE = 0.005                                  # relative
SURFACE = ("x", "y", "z", "p", "taux", "tauy", "tauz")
LIMIT = 1e7                                              # Pa and m; larger numbers are refused, so nothing can overflow
MIN_ROWS, MAX_ROWS = 100, 200_000                        # of the history
MAX_TEXT = 20_000_000                                    # bytes of the history, the force file and the log
MAX_COLUMNS = 100                                        # of the force file; with as many columns as rows any history could be formed


class Reference:
    def __init__(self, folder):
        self.d = json.loads((folder / "reference.json").read_text(encoding="utf-8"))
        a = np.load(folder / "reference_t3.npz", allow_pickle=False)
        self.faces = {g: (a[f"face_centre_{g}"], a[f"area_vector_{g}"]) for g in GRIDS}
        self.p = a["p"]
        self.cp = self.sections(self.p)

    def loads(self, grid, p, tau):
        c, (x, area) = self.d["condition"], self.faces[grid]
        r = loads(x, area, p, tau, alpha_deg=c["alpha_deg"], p_inf=c["p_inf"], q_inf=c["q_inf"], s_ref=c["s_ref"],
                  c_ref=c["c_ref"], centre=c["centre"])
        return {**{k: r[k] for k in K}, FRICTION: r["CDv"]}

    def sections(self, p):
        """Cp at the stations, on t3."""
        c = self.d["condition"]
        cp = (p - c["p_inf"]) / c["q_inf"]
        return [station_cut(self.faces["t3"][0], cp, s["y"], self.d["n_ring"], s["x_le"], s["chord"]) for s in self.d["stations"]]


def shock(x_c, cp, critical):
    """x/c of the last point, going downstream, where Cp rises through the critical value. None without such a point."""
    i = np.flatnonzero((cp[:-1] < critical) & (cp[1:] >= critical))
    if not len(i):
        return None
    i = i[-1]
    return float(x_c[i] + (critical - cp[i]) / (cp[i + 1] - cp[i]) * (x_c[i + 1] - x_c[i]))


def read_surface(path, x):
    """p and tau in the order of the grader's own faces, whose centres are x."""
    t = read_csv(path, SURFACE, max_bytes=5_000_000, max_rows=20_000)
    v = np.column_stack([t[c] for c in SURFACE])
    if np.abs(v).max() > LIMIT:
        raise SubmissionError(f"{path.name}: a value is larger than {LIMIT:g}")
    m = match_faces(v[:, :3], x)
    if not m["ok"]:
        raise SubmissionError(f"{path.name}: {100 * m['fraction']:.2f} % of the wing faces matched once, 99.5 % needed "
                              f"({m['stray']} rows match no face, {m['duplicates']} faces have several rows)")
    row, have = m["row"], m["row"] >= 0
    if not have.all():                                   # at most 0.5 % of the faces: take the nearest matched face
        near = cKDTree(x[have]).query(x[~have])[1]
        row = row.copy()
        row[~have] = m["row"][have][near]
    return v[row, 3], v[row, 4:7]


def read_history(path):
    """Iteration numbers, and one column each for CL, CD and CMy."""
    t = read_csv(path, ("iteration", *K), max_bytes=MAX_TEXT, max_rows=MAX_ROWS, min_rows=MIN_ROWS)
    if (np.diff(t["iteration"]) <= 0).any():
        raise SubmissionError(f"{path.name}: iteration must increase from row to row")
    h = np.column_stack([t[k] for k in K])
    if np.abs(h).max() > LIMIT:
        raise SubmissionError(f"{path.name}: a value is larger than {LIMIT:g}")
    return t["iteration"], h


def read_forces(path):
    """The solver's own force file: {iteration: the numbers of all lines with it, in order}. A restarted run may have several.
    A line counts when it consists of numbers only; headers and comments are skipped."""
    name, text = _text(path, MAX_TEXT)
    rows = []
    for line in text.splitlines():
        try:
            v = [float(w) for w in re.split(r"[\s,;()]+", line.strip(" \t,;()"))]
        except ValueError:
            continue
        if all(math.isfinite(x) and abs(x) < 1e12 for x in v):
            rows.append(v)
    width = Counter(map(len, rows)).most_common(1)[0][0] if rows else 0
    rows = [v for v in rows if len(v) == width]
    if width < 2 or len(rows) < MIN_ROWS:
        raise SubmissionError(f"{name}: at least {MIN_ROWS} lines of numbers are needed, first the iteration, then the forces")
    if width > MAX_COLUMNS:
        raise SubmissionError(f"{name}: {width} columns, at most {MAX_COLUMNS} are allowed")
    lines = {}
    for v in rows:
        lines.setdefault(v[0], []).append(v[1:])
    return lines


def confirm(history, lines, own):
    """What the solver's own file says for CL, CD and CMy in the last 20 % of the rows of the history. Refuses a history that is not in that file.

    Each coefficient must be one linear combination of the columns, without a constant, over the whole run: the same as the column, a multiple of it,
    or lift and drag from Fx and Fz. A constant column is left out, because it would confirm any flat history. Of an iteration with several lines
    (a restarted run) the last one counts; before the last 20 % of the rows an earlier one is accepted too."""
    it, h = history
    late = np.arange(len(it)) >= len(it) - history_stats(h[:, 0])["window"]
    have = np.array([i in lines for i in it])
    if have.mean() < 0.8 or have[late].mean() < 0.99:
        raise SubmissionError(f"t3_forces.dat has a line for only {100 * have.mean():.0f} % of the iterations of history_t3.csv")
    if max(lines) > it[-1] + 0.01 * len(it):
        raise SubmissionError("t3_forces.dat goes on after the last row of history_t3.csv")
    h, late, given = h[have], late[have], [np.array(lines[i]) for i in it[have]]
    m = np.array([g[-1] for g in given])
    moves = np.ptp(m, axis=0) > 0
    if not moves.any():
        raise SubmissionError("t3_forces.dat has no column that changes")
    scale = np.abs(m[:, moves]).max(0)
    allowed = np.maximum([tolerance(k, own[k]) for k in K], 1e-3 * np.abs(h))
    for _ in range(5):                                       # fit, take the earlier line where it agrees better, fit again
        c = np.linalg.lstsq(m[:, moves] / scale, h, rcond=None)[0]
        fit, before = m[:, moves] / scale @ c, m.copy()
        for n in np.flatnonzero((np.abs(fit - h) > allowed).any(1) & ~late):
            if len(given[n]) > 1:
                m[n] = given[n][(np.abs(given[n][:, moves] / scale @ c - h[n]) / allowed[n]).max(1).argmin()]
        if (m == before).all():
            break
    bad = [k for k, b in zip(K, (np.abs(fit - h) > allowed).any(0)) if b]
    if bad:
        raise SubmissionError(f"history_t3.csv: {', '.join(bad)} cannot be formed from the columns of t3_forces.dat")
    return fit[late]


def numbers(d, keys, what):
    d = d if isinstance(d, dict) else {}
    if not all(isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool) for k in keys):
        raise SubmissionError(f"results.json: {what} must have the numbers {', '.join(keys)}")
    v = {k: float(d[k]) for k in keys}
    if max(map(abs, v.values())) > LIMIT:
        raise SubmissionError(f"results.json: {what}: a value is larger than {LIMIT:g}")
    return v


def reported(res, grid):
    g = res.get("grids")
    return numbers(g.get(grid) if isinstance(g, dict) else None, (*K, "iterations"), f"grids.{grid}")


def band(error, width):
    """Score and error in units of the band."""
    return {"score": band_score(error, width), "error_over_band": round(float(error) / width, 4)}


NOTHING = {"score": 0.0, "error_over_band": None}


def label(grid, k):
    return k if grid == "t3" else f"{grid}_{k}"


def tolerance(k, value):
    rel, ab = CONSISTENCY[k]
    return max(rel * abs(value), ab, 1e-6)


def fields(s, ref):
    c, points = {}, 0
    for g, share in POINTS.items():
        for k, n in share.items():
            name = label(g, k)
            c[name] = band(s["own"][g][k] - ref.d[g][k], ref.d["bands"][name]["value"]) if g in s["own"] else NOTHING
            points += n * c[name]["score"]
    return points / 40, c


def pressure(s, ref):
    b, crit = ref.d["bands"], cp_critical(ref.d["condition"]["mach"])
    cuts = ref.sections(s["surface_t3.csv"][0])
    diff = np.concatenate([a[side][1] - r[side][1] for a, r in zip(cuts, ref.cp) for side in ("upper", "lower")])
    c = {"cp_rms": band(np.sqrt(np.mean(diff**2)), b["cp_rms"]["value"])}
    for i in ref.d["shock_stations"]:
        x, x0 = shock(*cuts[i - 1]["upper"], crit), shock(*ref.cp[i - 1]["upper"], crit)
        c[f"shock_station_{i}"] = NOTHING if x is None else band(x - x0, b["shock"]["value"])
    sh = [v["score"] for k, v in c.items() if k.startswith("shock")]
    return 0.5 * c["cp_rms"]["score"] + 0.5 * sum(sh) / len(sh), c


def consistency(s, ref):
    c = {}
    for g in GRIDS:
        r = reported(s["results.json"], g)
        for k in K:
            c[label(g, k)] = band(r[k] - s["own"][g][k], tolerance(k, s["own"][g][k])) if g in s["own"] else NOTHING
    points = sum(v["score"] for v in c.values())
    want, have = ref.d["condition"]["free_stream"], numbers(s["results.json"].get("free_stream"), STATE, "free_stream")
    c["free_stream"] = band(max(abs(have[k] / want[k] - 1) for k in STATE), STATE_TOLERANCE)
    return (points + 3 * c["free_stream"]["score"]) / 12, c              # a quarter for each grid and for the free stream


def convergence(s, ref):
    (_, h), own, b = s["history_t3.csv"], s["own"]["t3"], ref.d["bands"]
    solver = confirm(s["history_t3.csv"], s["t3_forces.dat"], own)
    c = {f"range_{k}": band(max(history_stats(h[:, j])["range"], np.ptp(solver[:, j])), b[f"range_{k}"]["value"]) for j, k in enumerate(K)}
    c.update({f"last_{k}": band(h[-1, j] - own[k], tolerance(k, own[k])) for j, k in enumerate(K)})
    return sum(v["score"] for v in c.values()) / 6, c


def uncertainty(s, ref):
    res = s["results.json"]
    for g in GRIDS:
        reported(res, g)
    final = res.get("final") if isinstance(res.get("final"), dict) else {}
    v = {k: numbers(final.get(k), ("value", "u95"), f"final.{k}") for k in K}
    if not isinstance(res.get("method"), str) or not res["method"].strip():
        raise SubmissionError("results.json: method must be a text")
    c = {}
    for k in ("CL", "CD"):
        fine, own, cap = ref.d["fine"][k]["value"], ref.d["fine"][k]["uncertainty"], ref.d["bands"][f"cap_{k}"]["value"]
        x, u = v[k]["value"], v[k]["u95"]
        near = min(max(x, fine - own), fine + own)       # the hidden value is an estimate: its uncertainty counts for the submission
        small = u < own                                  # nobody can know the solution better than that from t1, t2 and t3
        c[k] = {"score": 0.0 if small else interval_score(x, u, near, cap), "covered": bool(abs(near - x) <= u), "too_small": bool(small),
                "error_over_u95": round((near - x) / u, 4) if u > 1e-12 else None, "u95_over_cap": round(u / cap, 4)}
    return (c["CL"]["score"] + c["CD"]["score"]) / 2, c


def total(score):
    """The reward. Consistency, convergence and uncertainty describe the solution, so they count only as far as the solution is right."""
    about = sum(W[k] * score[k] for k in ("consistency", "convergence", "uncertainty"))
    return 1.0 if all(score[k] == 1 for k in W) else W["fields"] * score["fields"] + W["pressure"] * score["pressure"] + score["fields"] * about


SURFACES = {g: f"surface_{g}.csv" for g in GRIDS}
PARTS = {"fields": (fields, (SURFACES["t3"],)), "pressure": (pressure, (SURFACES["t3"],)), "consistency": (consistency, (SURFACES["t3"], "results.json")),
         "convergence": (convergence, (SURFACES["t3"], "history_t3.csv", "t3_forces.dat", "t3_solver.log")), "uncertainty": (uncertainty, ("results.json",))}


def grade():
    hidden = Path(os.environ.get("M6_HIDDEN") or ("/hidden" if Path("/hidden").is_dir() else HERE / "hidden"))
    out = Path(os.environ.get("M6_SUBMISSION", "/app/output"))
    ref, s, errors = Reference(hidden), {"own": {}}, {}
    read = {f: lambda p, g=g: read_surface(p, ref.faces[g][0]) for g, f in SURFACES.items()}
    read.update({"history_t3.csv": read_history, "t3_forces.dat": read_forces, "results.json": read_json,
                 "t3_solver.log": lambda p: len(_bytes(p, MAX_TEXT)[1])})
    for name, reader in read.items():
        try:
            s[name] = reader(out / name)
        except SubmissionError as e:
            errors[name] = str(e)
    for g, f in SURFACES.items():
        if f in s:
            s["own"][g] = ref.loads(g, *s[f])            # the coefficients of the submitted field
    score, details = {}, {}
    for name, (part, needs) in PARTS.items():
        try:
            for n in needs:
                if n in errors:
                    raise SubmissionError(errors[n])
            score[name], details[name] = part(s, ref)
        except SubmissionError as e:
            score[name], details[name] = 0.0, {"message": str(e)}
    return ({"reward": total(score), "solved": all(score[k] == 1 for k in W), **score},
            {"status": "graded", "synthetic_reference": bool(ref.d.get("synthetic")), "provisional_bands": bool(ref.d.get("provisional")),
             "parts": details, "files_refused": errors})


if __name__ == "__main__":
    r = run_grader(grade, tuple(W), os.environ.get("M6_LOGS", "/logs/verifier"))
    print(" ".join(f"{k}={v:.4f}" for k, v in r.items()))

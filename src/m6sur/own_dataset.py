"""The project's own dataset: finished runs of the campaign on grid g2 in the format of SPEC 8.3.

    python -m m6sur.own_dataset public --out DIR [--runs DIR ..] [--folds K] [--allow-pending]
    python -m m6sur.own_dataset hidden --out DIR [--public DIR] [--allow-pending]            machine 1 only
    python -m m6sur.own_dataset view DATASET OUT [--first N]

public  training points (split train) and tunnel-condition runs (split tunnel). Writes cases.csv, surface_mesh.npz, cp.npy, cf.npy,
        loads.csv, excluded.csv (runs left out, with the reason) and build.json (counts, largest differences found by the checks).
hidden  the hidden points (split test) under the neutral ids h01 to h12, folder mode 700. Only counts are printed. A failed check
        names the id and the check, never a value.
view    a copy with training rows only. --first N keeps the first N accepted points in design order. Everything that happens before
        the test sets are opened reads such a copy, so no other run can get in.

Which runs are accepted: surrogate/m6/RULES.md, sections 1 to 3. `judge` applies it; it sees run_summary.json and alpha, nothing else.
Faces are in the order of data/grids/g2/surface.npz. cp = (p - p_inf) / q_inf. cf = shear force on the wing per area / q_inf (vector).
loads.csv holds the solver's coefficients at the iteration of the stored fields.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .data import Dataset, hull_vertices, inside_hull, make_folds

REPO = Path(__file__).resolve().parents[2]
COEFFS = ("CL", "CD", "CMy")

# ---- acceptance, RULES.md section 1 -----------------------------------------------------------------------------
U_LIMIT = {"CL": (3.6e-4, 1.35e-3), "CD": (1.4e-4, 0.0), "CMy": (2.4e-4, 1.25e-3)}    # absolute, or this share of the coefficient
LOW_ALPHA = 0.5                                                                       # deg; below it the ranges are read as
LOW_RANGE = {"CL": 2.7e-4, "CMy": 9.5e-4}                                             # absolute values

# ---- checks, RULES.md section 2 ---------------------------------------------------------------------------------
# Measured on the first 8 finished runs: face centres 5.5e-8 m, loads 2.2e-6 (CL), 1.4e-7 (CD), 1.5e-6 (CMy), Cp maximum 0.22 or more
# below stagnation.
TOL_POINT = 2e-7                                      # m; the output is single precision, spacing 1.2e-7 m at x = 1.2 m
TOL_LOAD = {"CL": 2e-5, "CD": 2e-6, "CMy": 2e-5}      # rounding of that output; about ten times the largest difference above,
#                                                       and a tenth or less of the accepted iterative uncertainty
TOL_STAGNATION = 0.02                                 # Cp; total pressure cannot rise in steady adiabatic flow. Slack for numerical
#                                                       error, equal to the stated accuracy of the tunnel data
TOL_CONDITION = {"mach": 5e-5, "alpha_deg": 5e-3}     # half of the last printed digit of the design
TOL_RE = 1e-3                                         # relative; the tables print four digits

COLUMNS = ["case_id", "split", "mach", "alpha_deg", "re_million", "design_order", "test", "fold", "hull_vertex", "in_training_hull",
           "status", "accepted_by", "iterations", "residual_drop_orders", "range_CL_pct", "range_CD_counts", "range_CMy_pct",
           "U_it_CL", "U_it_CD", "U_it_CMy", "start_type", "start_from", "solver_starts", "cfl_max", "y_plus_mean", "y_plus_max",
           "machine", "template_hash"]
LOAD_COLUMNS = ["case_id", "CL", "CD", "CMy", "CDp", "CDv"]


class CheckError(ValueError):
    """A check of section 2 failed. `what` holds no value, `detail` may."""

    def __init__(self, what, detail=""):
        super().__init__(f"{what}{': ' + detail if detail else ''}")
        self.what = what


def _rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _json(path):
    return json.loads(Path(path).read_text())


def sha(path, n=None):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:n]


def stagnation_cp(mach):
    """Isentropic stagnation pressure coefficient, gamma 1.4."""
    return ((1 + 0.2 * mach**2) ** 3.5 - 1) / (0.7 * mach**2)


# ---------------------------------------------------------------- plan
def plan_public(design, cases, tunnel):
    """The 40 training points and the 30 tunnel tests as listed by the campaign, checked against the design and the tunnel table."""
    order = {int(r["order"]): r for r in _rows(design)}
    tests = {}
    for r in _rows(tunnel):
        tests.setdefault(int(r["test"]), r)
    out = []
    for r in _rows(cases):
        if r["grid"] != "g2" or r["solver"] != "hisa":
            continue
        note = r["note"].strip()
        a, b = re.fullmatch(r"training point (\d+)", note), re.fullmatch(r"test (\d{4})", note)
        if not (a or b):
            continue
        ref = order[int(a[1])] if a else tests[int(b[1])]
        w = {"id": r["case_id"], "folder": r["case_id"], "split": "train" if a else "tunnel", "design_order": a[1] if a else "",
             "test": b[1] if b else "", "mach": float(ref["mach"]), "alpha_deg": float(ref["alpha_deg"]), "re": float(r["re"])}
        for k, tol in TOL_CONDITION.items():
            if abs(float(r[k]) - w[k]) > tol:
                raise CheckError("campaign table and design differ", f"{r['case_id']} {k}")
        if b and abs(w["re"] / (1e6 * float(ref["re_million"])) - 1) > TOL_RE:
            raise CheckError("campaign table and tunnel table differ", f"{r['case_id']} Reynolds number")
        out.append(w)
    if sorted(int(w["design_order"]) for w in out if w["split"] == "train") != sorted(order):
        raise CheckError("the campaign table does not hold every training point once")
    if sorted(int(w["test"]) for w in out if w["split"] == "tunnel") != sorted(tests):
        raise CheckError("the campaign table does not hold every tunnel test once")
    return sorted(out, key=lambda w: (w["split"] != "train", int(w["design_order"] or w["test"])))


def plan_hidden(table):
    """Rows of the private table by number. Condition and case name stay inside the returned list."""
    return [{"id": f"h{k:02d}", "folder": f"h{k:02d}", "split": "test", "design_order": "", "test": "", "mach": float(r["mach"]),
             "alpha_deg": float(r["alpha_deg"]), "re": float(r["re"])} for k, r in enumerate(_rows(table), 1)]


# ---------------------------------------------------------------- acceptance
def _u_it(summary, k):
    u = ((summary.get("convergence") or {}).get("iterative_uncertainty") or {}).get(k) or {}
    v = u.get("U_it")
    return float(v) if v is not None and math.isfinite(v) else None


def judge(summary, alpha_deg, values=False):
    """(accepted, how, reason) by RULES.md section 1. `how` is "monitor" or "absolute ranges".

    values: `reason` names everything that is not met, with numbers and limits. For public runs only, because of a hidden run no value of its own may
    be shown. Without it the reason is the status, or the names of what is not met if the status is `converged`.
    """
    status, c = summary.get("status"), summary.get("convergence") or {}
    crit, last = c.get("criteria") or {}, summary.get("coefficients_last") or {}
    usable, low, why = status in ("converged", "not_converged", "limit_cycle"), alpha_deg < LOW_ALPHA, []
    lax = crit.get("cl_tol_pct", 0.1) > 0.1            # near zero lift the lane stops a run on CD and residual only (campaign/prelane.py)

    def above(what, found):
        """`found`: (name, value, limit, unit). A value that is missing or not a number counts as above."""
        bad = [k if not values else f"{k} not recorded" if v is None else f"{k} {v:.3g}{u} (limit {limit:.3g}{u})"
               for k, v, limit, u in found if v is None or not v <= limit]
        if bad:
            why.append(f"{what} above the limit: {', '.join(bad)}")

    how = "monitor" if status == "converged" and not lax else "absolute ranges" if usable and low else ""
    if usable and how != "monitor":
        if not c.get("residual_ok"):
            why.append("residual neither low enough nor flat")
        if summary.get("iterations", 0) < crit.get("window", math.inf):
            why.append("fewer iterations than one window")
        above("range over the last window", [
            ("CL", c.get("CL_window_range"), LOW_RANGE["CL"], "") if low else ("CL", c.get("CL_window_range_pct"), crit.get("cl_tol_pct", 0.1), " %"),
            ("CD", c.get("CD_window_range_counts"), crit.get("cd_tol_counts", 0), " counts"),
            ("CMy", c.get("CM_window_range"), LOW_RANGE["CMy"], "") if low else ("CMy", c.get("CM_window_range_pct"), crit.get("cm_tol_pct", 0.5), " %")])
    if usable:
        above("iterative uncertainty", [(k, None if last.get(k) is None else _u_it(summary, k), max(absolute, share * abs(last.get(k) or 0)), "")
                                        for k, (absolute, share) in U_LIMIT.items()])
    if not how:
        why.insert(0, f"status {status}")
    if why and not values and status != "converged":
        why = [f"status {status}"]
    return (False, "", "; ".join(why)) if why else (True, how, "")


# ---------------------------------------------------------------- one run
def newest_surface(folder):
    """(iteration, path) of the last wing surface written, or None."""
    f = [(float(p.parent.name), p) for p in Path(folder).glob("postProcessing/wingSurface/*/wing.vtp")]
    return max(f) if f else None


def corner_mean(points, faces):
    k = faces >= 0
    return (points[np.where(k, faces, 0)] * k[..., None]).sum(1) / k.sum(1)[:, None]


def read_run(folder, grid, want):
    """Fields and loads of one accepted run. Raises CheckError if a check of section 2 fails."""
    from dataclasses import replace

    from m6lab import io, post, ref

    folder = Path(folder)
    c, s = _json(folder / "conditions.json"), _json(folder / "run_summary.json")
    q, last = c["condition"], s["coefficients_last"]
    if c.get("grid_id") != "g2":
        raise CheckError("the run is not on grid g2")
    for k, tol in TOL_CONDITION.items():
        if not abs(q[k] - want[k]) <= tol:
            raise CheckError("condition of the run differs from the design", k)
    if not abs(q["re"] / want["re"] - 1) <= TOL_RE:
        raise CheckError("condition of the run differs from the design", "Reynolds number")
    found = newest_surface(folder)
    if found is None:
        raise CheckError("no surface output")
    if found[0] != s["iterations"]:
        raise CheckError("surface output and coefficients belong to different iterations")
    fs = ref.freestream(q["mach"], q["alpha_deg"], q["re"], q["re_length_m"], q["T_inf"])
    if abs(fs.p_inf / q["p_inf"] - 1) > 1e-6 or abs(fs.q_inf / q["q_inf"] - 1) > 1e-6:
        raise CheckError("free stream of the run differs from the reference calculator")
    surface = io.read_openfoam_surface(found[1], fs)
    if surface.n_faces != grid.n_faces:
        raise CheckError("number of faces differs from the grid file")
    shift = float(np.abs(corner_mean(surface.points, surface.faces) - corner_mean(grid.points, grid.faces)).max())
    if not shift <= TOL_POINT:
        raise CheckError("face order or geometry differs from the grid file", f"largest shift of a face centre {shift:.2e} m")
    if not {"cp", "cf"} <= set(surface.cell_data):
        raise CheckError("pressure or wall shear stress is missing")
    cp, cf = (np.asarray(surface.cell_data[k], np.float32) for k in ("cp", "cf"))
    if not (np.isfinite(cp).all() and np.isfinite(cf).all()):
        raise CheckError("a value is not finite")
    above = float(cp.max() - stagnation_cp(q["mach"]))
    if above > TOL_STAGNATION:
        raise CheckError("Cp above the isentropic stagnation value", f"{above:.3f}")
    if cp.min() <= -1 / (0.7 * q["mach"] ** 2):
        raise CheckError("Cp below vacuum")
    load = post.forces(replace(grid, cell_data={"cp": cp.astype(float), "cf": cf.astype(float)}), q["alpha_deg"])
    diff = {k: float(load[k] - last[k]) for k in COEFFS}
    for k, tol in TOL_LOAD.items():
        if not abs(diff[k]) <= tol:
            raise CheckError("loads from the faces differ from the solver's loads", f"{k} by {diff[k]:.2e}")
    return {"cp": cp, "cf": cf, "loads": {k: float(last[k]) for k in LOAD_COLUMNS[1:]}, "shift": shift, "above": above, "diff": diff,
            "template_hash": c["provenance"]["template_hash"]}


def solver_starts(folder):
    """How often the solver was started for this case (a run that was continued counts twice)."""
    p = Path(folder) / "solver_starts.txt"                    # written by surrogate/m6/sync.sh for cases of machine 2
    return int(p.read_text()) if p.exists() else len(list(Path(folder).glob("log.hisa.*")))


def record(want, folder, public_ids):
    """The columns of cases.csv that describe the run, also for a run that is left out."""
    folder = Path(folder)
    s = _json(folder / "run_summary.json")
    c = _json(folder / "conditions.json") if (folder / "conditions.json").exists() else {}
    v, start, y = s.get("convergence") or {}, c.get("start") or {}, s.get("y_plus") or {}
    source = str(start.get("from") or "")
    num = lambda x, f: format(x, f) if isinstance(x, (int, float)) and math.isfinite(x) else ""
    return {"case_id": want["id"], "split": want["split"], "mach": f"{want['mach']:.4f}", "alpha_deg": f"{want['alpha_deg']:.2f}",
            "re_million": f"{want['re'] / 1e6:.2f}", "design_order": want["design_order"], "test": want["test"],
            "status": s.get("status", ""), "iterations": s.get("iterations", ""),
            "residual_drop_orders": num(v.get("residual_drop_orders"), ".2f"), "range_CL_pct": num(v.get("CL_window_range_pct"), ".3g"),
            "range_CD_counts": num(v.get("CD_window_range_counts"), ".3g"), "range_CMy_pct": num(v.get("CM_window_range_pct"), ".3g"),
            **{f"U_it_{k}": num(_u_it(s, k), ".3g") for k in COEFFS}, "start_type": start.get("type", ""),
            "start_from": source if source in public_ids else ("not in the public list" if source else ""),
            "solver_starts": solver_starts(folder),
            "cfl_max": num((c.get("numerics") or {}).get("cfl_max"), "g"), "y_plus_mean": num(y.get("mean"), ".3g"),
            "y_plus_max": num(y.get("max"), ".3g"), "machine": (folder / "machine.txt").read_text().strip() if
            (folder / "machine.txt").exists() else "1", "template_hash": str((c.get("provenance") or {}).get("template_hash", ""))[:12]}


# ---------------------------------------------------------------- all runs
def collect(plan, roots, grid, private=False, public_ids=(), given_up=None):
    """(accepted, left_out, pending). accepted: list of (row, run). In private mode an error names the id and the check only.

    given_up: {id: reason} for runs that will never finish; without a finished run they are listed as left out, not as pending.
    """
    accepted, left_out, pending = [], [], []
    for w in plan:
        try:
            dirs = [Path(r).expanduser() / w["folder"] for r in roots]
            dirs = [d for d in dirs if (d / "run_summary.json").exists()]
            if not dirs:
                lost = (given_up or {}).get(w["id"])
                (left_out if lost else pending).append({
                    "case_id": w["id"], "split": w["split"], "mach": f"{w['mach']:.4f}", "alpha_deg": f"{w['alpha_deg']:.2f}",
                    "design_order": w["design_order"], "test": w["test"], "status": "given up" if lost else "pending",
                    "reason": lost or "not finished"})
                continue
            s = [_json(d / "run_summary.json") for d in dirs]
            if any((x["status"], x["iterations"], x["coefficients_last"]) != (s[0]["status"], s[0]["iterations"], s[0]["coefficients_last"])
                   for x in s[1:]):
                raise CheckError("two different runs of one case")
            d = next((d for d in dirs if solver_starts(d)), dirs[0])      # a copied case may have come without its logs
            row = record(w, d, public_ids)
            ok, how, why = judge(s[0], w["alpha_deg"], values=not private)
            if ok:
                accepted.append(({**row, "accepted_by": how}, read_run(d, grid, w)))
            else:
                left_out.append({**row, "reason": why})
        except Exception as e:
            if private:                                # a message or a path could hold the condition
                raise CheckError(f"{w['id']}: {e.what if isinstance(e, CheckError) else type(e).__name__}") from None
            raise CheckError(f"{w['id']}: {e}") from e
    check_together(accepted)
    return accepted, left_out, pending


def check_together(accepted):
    key = [(r["mach"], r["alpha_deg"]) for r, _ in accepted]
    if len(set(key)) != len(key):
        raise CheckError("two accepted runs have the same condition")
    if len({x["template_hash"] for _, x in accepted}) > 1:
        raise CheckError("the accepted runs were made with different solver templates")


def n_folds(n_train):
    """RULES.md section 5."""
    return 10 if n_train >= 20 else 5


def write_csv(path, columns, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n", restval="", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def fingerprint(folder):
    """Hash of everything a model or a score can depend on."""
    h = hashlib.sha256()
    for n in ("cases.csv", "cp.npy", "cf.npy", "loads.csv", "surface_mesh.npz"):
        h.update(f"|{n}|".encode() + (Path(folder).expanduser() / n).read_bytes())
    return h.hexdigest()


def replace_folder(new, out):
    """Put the finished folder `new` in the place of `out`; the previous one is kept as <out>.prev."""
    if out.exists():
        prev = out.with_name(out.name + ".prev")
        shutil.rmtree(prev, ignore_errors=True)
        os.replace(out, prev)
    os.replace(new, out)


def write_dataset(out, accepted, left_out, pending, grid, folds=None, meta=None):
    """Write the folder. Folds and hull come from the conditions of the accepted training runs alone."""
    out = Path(out).expanduser()
    new = out.with_name(out.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    rows = [dict(r) for r, _ in accepted]
    X = np.array([[float(r["mach"]), float(r["alpha_deg"])] for r in rows]).reshape(-1, 2)
    tr = np.array([r["split"] == "train" for r in rows], bool)
    if tr.sum() >= 4:
        k = folds or n_folds(int(tr.sum()))
        for i, f, h in zip(np.flatnonzero(tr), make_folds(X[tr], k), hull_vertices(X[tr])):
            rows[i].update(fold=int(f), hull_vertex=int(h))
        for i, a in zip(np.flatnonzero(~tr), inside_hull(X[~tr], X[tr]) if (~tr).any() else []):
            rows[i]["in_training_hull"] = int(a)
    write_csv(new / "cases.csv", COLUMNS, rows)
    write_csv(new / "loads.csv", LOAD_COLUMNS, [{"case_id": r["case_id"], **{k: f"{v:.9g}" for k, v in x["loads"].items()}}
                                                for r, x in accepted])
    write_csv(new / "excluded.csv", [c for c in COLUMNS if c not in ("fold", "hull_vertex", "in_training_hull", "accepted_by")]
              + ["reason"], left_out + pending)
    n = grid.n_faces
    np.save(new / "cp.npy", np.stack([x["cp"] for _, x in accepted]) if accepted else np.zeros((0, n), np.float32))
    np.save(new / "cf.npy", np.stack([x["cf"] for _, x in accepted]) if accepted else np.zeros((0, n, 3), np.float32))
    np.savez(new / "surface_mesh.npz", points=grid.points, faces=grid.faces.astype(np.int32), location=np.array("face"),
             centres=grid.centres, normals=grid.normals, areas=grid.areas)
    count = lambda rs, s: sum(r["split"] == s for r in rs)
    info = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "fingerprint": fingerprint(new),
            "accepted": {s: count(rows, s) for s in ("train", "tunnel", "test")},
            "left_out": {s: count(left_out, s) for s in ("train", "tunnel", "test")},
            "pending": {s: count(pending, s) for s in ("train", "tunnel", "test")},
            "folds": len({r["fold"] for r in rows if r.get("fold", "") != ""}),
            "checks": {"largest_shift_of_a_face_centre_m": max((x["shift"] for _, x in accepted), default=None),
                       "largest_load_difference": {k: max((abs(x["diff"][k]) for _, x in accepted), default=None) for k in COEFFS},
                       "largest_cp_minus_stagnation": max((x["above"] for _, x in accepted), default=None)},
            "tolerances": {"face_centre_m": TOL_POINT, "loads": TOL_LOAD, "cp_above_stagnation": TOL_STAGNATION,
                           "mach": TOL_CONDITION["mach"], "alpha_deg": TOL_CONDITION["alpha_deg"], "re_relative": TOL_RE},
            "acceptance": {"U_it_absolute": {k: v[0] for k, v in U_LIMIT.items()}, "U_it_share": {k: v[1] for k, v in U_LIMIT.items()},
                           "low_alpha_deg": LOW_ALPHA, "low_alpha_range": LOW_RANGE},
            "template_hash": accepted[0][1]["template_hash"] if accepted else None, "code_sha256": sha(__file__), **(meta or {})}
    (new / "build.json").write_text(json.dumps(info, indent=1) + "\n", newline="\n")
    if (out / "build.json").exists() and _json(out / "build.json").get("fingerprint") == info["fingerprint"] \
            and (out / "excluded.csv").read_bytes() == (new / "excluded.csv").read_bytes():
        shutil.rmtree(new)                             # nothing changed: keep the folder and its time
        return _json(out / "build.json")
    replace_folder(new, out)
    return info


def refuse_pending(pending, allow, private=False):
    if pending and not allow:
        names = "" if private else ": " + ", ".join(p["case_id"] for p in pending)
        raise SystemExit(f"{len(pending)} runs are not finished{names}. Wait, or pass --allow-pending (they are then listed as pending).")


def stored(folder, split):
    """(accepted, left_out, pending) of one split of a finished dataset folder, in the form `collect` returns them."""
    folder = Path(folder).expanduser()
    ds, info, loads = Dataset(folder), _json(folder / "build.json"), {r["case_id"]: r for r in _rows(folder / "loads.csv")}
    c = info["checks"]
    run = {"shift": c["largest_shift_of_a_face_centre_m"], "above": c["largest_cp_minus_stagnation"], "diff": c["largest_load_difference"],
           "template_hash": info["template_hash"]}
    out = [r for r in _rows(folder / "excluded.csv") if r["split"] == split]
    return ([(r, {**run, "cp": np.array(ds.Y[i], np.float32), "cf": np.array(ds.cf[i], np.float32),
                  "loads": {k: float(loads[r["case_id"]][k]) for k in LOAD_COLUMNS[1:]}}) for i, r in enumerate(ds.rows) if r["split"] == split],
            [r for r in out if r["status"] != "pending"], [r for r in out if r["status"] == "pending"])


def build_public(out, runs, design, cases, tunnel, grid, folds=None, allow_pending=False, given_up=None, keep_training=False):
    """keep_training: training runs are taken from the existing folder `out`, whatever has happened to the run folders since."""
    from m6lab import io

    g = io.read_grid_surface(Path(grid).expanduser())
    plan = plan_public(design, cases, tunnel)
    ids = {w["id"] for w in plan} | {r["case_id"] for r in _rows(cases)}
    kept = stored(out, "train") if keep_training else ([], [], [])
    found = collect([w for w in plan if not (keep_training and w["split"] == "train")], runs, g, public_ids=ids, given_up=given_up)
    accepted, left_out, pending = (a + b for a, b in zip(kept, found))
    check_together(accepted)
    refuse_pending(pending, allow_pending)
    return write_dataset(out, accepted, left_out, pending, g, folds,
                         {"grid_sha256": sha(Path(grid).expanduser()), "design_sha256": sha(design), "planned": {
                             s: sum(w["split"] == s for w in plan) for s in ("train", "tunnel")}})


def build_hidden(out, runs, table, grid, public=None, allow_pending=False, given_up=None, design=None):
    """Same code for the hidden points. `runs`: one folder or several (one per machine). Returns counts only.

    design: table of the planned training points; then the number of planned hidden points outside their hull is counted too.
    """
    from m6lab import io

    os.umask(0o077)
    g = io.read_grid_surface(Path(grid).expanduser())
    plan = plan_hidden(Path(table).expanduser())
    roots = [runs] if isinstance(runs, (str, Path)) else runs
    accepted, left_out, pending = collect(plan, roots, g, private=True, given_up=given_up)
    refuse_pending(pending, allow_pending, private=True)
    if public:
        X = Dataset(public).X.round(4).tolist()
        if any([float(r["mach"]), float(r["alpha_deg"])] in X for r, _ in accepted):
            raise CheckError("a hidden run has the condition of a public run")
    info = write_dataset(out, accepted, left_out, pending, g, meta={"planned": {"test": len(plan)}})
    os.chmod(Path(out).expanduser(), 0o700)
    n = {"accepted": info["accepted"]["test"], "left_out": info["left_out"]["test"], "pending": info["pending"]["test"], "planned": len(plan)}
    if design:
        H, D = (np.array([[float(r["mach"]), float(r["alpha_deg"])] for r in t]) for t in (plan, _rows(design)))
        n["outside_design"] = int((~inside_hull(H, D)).sum())
    return n


# ---------------------------------------------------------------- training rows only
def training_view(dataset, out, first=None):
    """Copy with training rows only (the first `first` in design order). Fold numbers are kept. Same input, same bytes."""
    ds, out = Dataset(dataset), Path(out).expanduser()
    tr = ds.train_index
    if first is not None:
        rank = np.array([int(ds.rows[i]["design_order"]) for i in tr])
        tr = np.sort(tr[np.argsort(rank, kind="stable")[:first]])
    new = out.with_name(out.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    write_csv(new / "cases.csv", ds.columns, [ds.rows[i] for i in tr])
    np.save(new / "cp.npy", np.asarray(ds.Y[tr], np.float32))
    if ds.cf is not None:
        np.save(new / "cf.npy", np.asarray(ds.cf[tr], np.float32))
    shutil.copyfile(ds.folder / "surface_mesh.npz", new / "surface_mesh.npz")
    loads = {r["case_id"]: r for r in _rows(ds.folder / "loads.csv")}
    write_csv(new / "loads.csv", list(next(iter(loads.values()))), [loads[ds.case_ids[i]] for i in tr])
    shutil.rmtree(out, ignore_errors=True)
    os.replace(new, out)
    return training_only(out)


def training_only(folder):
    """Open a folder and refuse it if any row is not a training run."""
    ds = Dataset(folder)
    other = sorted(set(ds.split.tolist()) - {"train"})
    if other or not len(ds.rows):
        raise RuntimeError(f"{folder}: only training runs may be used here, found split {other or 'nothing'}")
    return ds


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("public")
    p.add_argument("--out", required=True)
    p.add_argument("--runs", nargs="+", default=["~/m6/runs/campaign", "~/m6/runs/sur_m6/from_m2"])
    p.add_argument("--design", default=REPO / "campaign/design_train.csv")
    p.add_argument("--cases", default=REPO / "campaign/cases.csv")
    p.add_argument("--tunnel", default=REPO / "data/exp/agard_ar138_m6.csv")
    p.add_argument("--folds", type=int)
    h = sub.add_parser("hidden")
    h.add_argument("--out", default="~/m6/bench/hidden/dataset")
    h.add_argument("--runs", nargs="+", default=["~/m6/bench/hidden/runs", "~/m6/bench/hidden/from_m2"])
    h.add_argument("--table", default="~/m6/bench/hidden/cases_hidden.csv")
    h.add_argument("--public", help="public dataset, to check that no condition is in both")
    for q in (p, h):
        q.add_argument("--grid", default="~/m6/data/grids/g2/surface.npz")
        q.add_argument("--allow-pending", action="store_true")
    v = sub.add_parser("view")
    v.add_argument("dataset")
    v.add_argument("out")
    v.add_argument("--first", type=int)
    a = ap.parse_args(argv)
    try:
        if a.what == "public":
            r = build_public(a.out, a.runs, a.design, a.cases, a.tunnel, a.grid, a.folds, a.allow_pending)
            print(json.dumps({k: r[k] for k in ("accepted", "left_out", "pending", "folds", "checks", "fingerprint")}, indent=1))
        elif a.what == "hidden":
            print("hidden runs:", json.dumps(build_hidden(a.out, a.runs, a.table, a.grid, a.public, a.allow_pending)))
        else:
            print(f"{len(training_view(a.dataset, a.out, a.first).rows)} training runs in {a.out}")
    except CheckError as e:
        print(f"BUILD STOPPED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

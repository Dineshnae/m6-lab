"""Own dataset and surrogate pipeline on a made-up campaign: acceptance rule, checks that stop the build, and the proof that no
test run can enter training, tuning, selection or calibration. No project data needed."""
import csv
import hashlib
import json
import math
import os
import re
import shutil
import stat
import sys
import types
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "surrogate/m6")]
from conftest import thickness, wing_arrays  # noqa: E402

from m6lab import exp, io, post, ref  # noqa: E402
from m6sur import own_dataset as own  # noqa: E402

pv = pytest.importorskip("pyvista")
make_cards = pytest.importorskip("make_cards")
pipeline = pytest.importorskip("pipeline")

TRAIN = [(0.70, 0.0), (0.92, 0.0), (0.92, 6.0), (0.70, 6.0), (0.81, 3.1), (0.76, 1.6), (0.87, 4.4), (0.75, 4.5), (0.86, 1.4), (0.80, 5.2),
         (0.82, 0.9), (0.72, 3.0), (0.90, 2.9), (0.78, 2.4), (0.84, 3.7), (0.79, 3.9)]
TUNNEL = {2308: (0.8395, 3.06), 2565: (0.9190, 3.07), 2311: (0.7001, 2.06)}
HIDDEN = [(0.7712, 3.33), (0.8317, 2.27), (0.8871, 3.59), (0.7432, 2.11), (0.6803, 3.01), (0.9351, 1.52)]
TEMPLATE = "c7f4" * 16


# ---------------------------------------------------------------- a made-up campaign
def cp_model(c, mach, alpha):
    """Smooth pressure with an upper-surface shock that moves with Mach number, angle and span."""
    t, eta, up = ref.x_over_c(c[:, 0], c[:, 1]), c[:, 1] / ref.B_SEMI, c[:, 2] > 0
    s = 0.30 + 1.6 * (mach - 0.70) - 0.2 * eta + 0.02 * alpha
    upper = -(0.35 + 0.12 * alpha) * (1 - 0.5 * (1 + np.tanh((t - s) / 0.03))) - 0.1 * (1 - t) + 0.15 * t
    return np.where(up, upper, 0.06 * alpha * (1 - t) - 0.15 * (1 - t) * t)


def cf_model(c, alpha):
    """Friction with a minimum near 3 % chord, as where a laminar nose turns turbulent. From 5 degrees on the flow over the outer wing is reversed behind it."""
    t = ref.x_over_c(c[:, 0], c[:, 1])
    f = 0.003 * (1.2 - 0.5 * t) * (1 - 0.4 * np.exp(-(((t - 0.028) / 0.01) ** 2)))
    back = (alpha >= 5) & (c[:, 2] > 0) & (c[:, 1] > 0.5 * ref.B_SEMI) & (t > 0.04) & (t < 0.2)
    return np.column_stack([np.where(back, -0.2, 1.0) * f, 0.0002 * alpha * np.ones(len(t)), np.zeros(len(t))])


def write_run(folder, grid, mach, alpha, re_=11.72e6, status="converged", n_iter=900, u=None, ranges=(2e-5, 0.05, 2e-5), edit=None):
    """A run folder as the campaign leaves it. `edit(conditions, summary, p, points)` may spoil it."""
    fs = ref.freestream(mach, alpha, re_)
    cp, cf = cp_model(grid.centres, mach, alpha), cf_model(grid.centres, alpha)
    L = post.forces(replace(grid, cell_data={"cp": cp, "cf": cf}), alpha)
    cond = {"grid_id": "g2", "condition": {"mach": mach, "alpha_deg": alpha, "re": re_, "re_length_m": ref.MAC_EXP, "T_inf": ref.T_INF, "p_inf": fs.p_inf,
                                           "q_inf": fs.q_inf, "re_mac_064607": re_},
            "gas": {"gamma": 1.4}, "reference": {"S_ref": ref.S_REF, "c_ref": ref.C_REF}, "model": {"turbulence": "SA", "variant": "made up"},
            "numerics": {"cfl_max": 50, "flux": "x", "limiter": "y", "turb_convection": "z"}, "start": {"type": "warm", "from": "g2_t01"},
            "provenance": {"template_hash": TEMPLATE}}
    u = u or {"CL": 2e-5, "CD": 3e-6, "CMy": 2e-5}
    summ = {"status": status, "iterations": n_iter, "coefficients_last": {k: float(L[k]) for k in own.LOAD_COLUMNS[1:]}, "y_plus": {"mean": 0.6, "max": 1.1},
            "convergence": {"residual_ok": True, "residual_drop_orders": 2.1, "CL_window_range": ranges[0], "CD_window_range_counts": ranges[1],
                            "CM_window_range": ranges[2], **{f"{k}_window_range_pct": 100 * r / max(abs(L[c]), 1e-9) for k, c, r in (("CL", "CL", ranges[0]), ("CM", "CMy", ranges[2]))},
                            "criteria": {"window": 500, "cl_tol_pct": 0.1, "cd_tol_counts": 0.5, "cm_tol_pct": 0.5},
                            "iterative_uncertainty": {k: {"U_it": v} for k, v in u.items()}}}
    p, points = cp * fs.q_inf + fs.p_inf, grid.points.copy()
    faces, tau, out = grid.faces, -cf * fs.q_inf, folder / f"postProcessing/wingSurface/{n_iter}"
    if edit:
        q = edit(cond, summ, p, points)
        if q is not None:                                                # a new order of the faces
            faces, p, tau = faces[q], p[q], tau[q]
    out.mkdir(parents=True)
    cells = np.concatenate([np.r_[(f >= 0).sum(), f[f >= 0]] for f in faces])
    m = pv.PolyData(points.astype(np.float32), cells)
    m.cell_data["p"], m.cell_data["wallShearStress"] = p.astype(np.float32), tau.astype(np.float32)
    m.save(out / "wing.vtp")
    (folder / "conditions.json").write_text(json.dumps(cond))
    (folder / "run_summary.json").write_text(json.dumps(summ))
    (folder / "log.hisa.1").write_text("")
    return folder


def table(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def tap_rows():
    for test, (m, a) in TUNNEL.items():
        for k, eta in ref.STATIONS.items():
            y = eta * ref.B_SEMI
            for j, x in enumerate(np.r_[0.02:0.95:9j, 0.05:0.95:5j], 1):
                z = (1 if j <= 9 else -1) * thickness(x)
                at = np.array([[ref.x_from_xc(x, y), y, z]])
                yield {"test": test, "mach": f"{m:.4f}", "alpha_deg": f"{a:.2f}", "re_million": 11.72, "section": k, "eta": f"{eta:.2f}", "tap": j, "x_c": f"{x:.5f}",
                       "z_c": f"{z:.5f}", "surface": "upper" if z > 0 else "lower", "cp": f"{cp_model(at, m, a)[0] + 0.02:.3f}", "source": "made_up", "status": "agreed",
                       "flag": ""}


@pytest.fixture(scope="session")
def campaign(tmp_path_factory):
    """Run folders, tables and configuration of a complete made-up project."""
    d = tmp_path_factory.mktemp("m6")
    P, F = wing_arrays(24, 16)
    grid = io.make_surface(P, F)
    io.write_grid_surface(d / "surface.npz", grid)
    table(d / "design.csv", [{"order": i, "mach": f"{m:.4f}", "alpha_deg": f"{a:.2f}"} for i, (m, a) in enumerate(TRAIN, 1)])
    rows = [(f"g2_t{i:02d}", m, a, f"training point {i}") for i, (m, a) in enumerate(TRAIN, 1)]
    rows += [(f"g2_e{t}", m, a, f"test {t}") for t, (m, a) in TUNNEL.items()]
    line = lambda n, m, a, note: {"case_id": n, "solver": "hisa", "grid": "g2", "mach": f"{m:.4f}", "alpha_deg": f"{a:.2f}", "re": "1.172e+07", "note": note}
    table(d / "cases.csv", [line(*r) for r in rows] + [line("g3_other", 0.84, 3.06, "") | {"grid": "g3"}])
    table(d / "hidden.csv", [line(f"secret_{m}", m, a, "") for m, a in HIDDEN])
    table(d / "taps.csv", list(tap_rows()))
    for n, m, a, _ in rows:
        write_run(d / "runs" / n, grid, m, a)
    for k, (m, a) in enumerate(HIDDEN, 1):                               # the last two were computed on the second machine
        write_run(d / ("secret/from_m2" if k > 4 else "secret/runs") / f"h{k:02d}", grid, m, a)
    for g in ("hisa_g2_m08400_a0306_nasa", "hisa_g3_m08400_a0306_nasa", "hisa_g2_m08395_a0306_tun"):
        write_run(d / "study" / g, grid, 0.84, 3.06)
    grid_json = {"family": "made up", "cells": 1000, "wing_faces": len(F), "internal_faces": 900, "first_cell_height_m": 2e-6, "wall_normal_growth": {"median": 1.2},
                 "lines_root_chord_units": {"wing_points": len(P), "faces_around_section": 48, "faces_along_span_incl_tip": 17, "nre": 9, "farfield_distance": {"max": 100}},
                 "checkmesh": {"max_non_orthogonality_deg": 80.0, "faces_over_70_deg": 9, "max_skewness": 2.0}}
    (d / "grid.json").write_text(json.dumps(grid_json))
    net = {"width": 16, "depth": 1, "n_freq": 8, "points_per_case": 256, "batch": 512, "epochs": 2, "lr": 0.003, "threads": 1}
    (d / "nf.json").write_text(json.dumps({"seeds": [0], "net": net}))
    config = {"mode": "real", "label": "made-up runs", "work": "work", "out": "out", "dataset": "dataset", "hidden": "secret/dataset", "app": "app", "tunnel_table": "taps.csv",
              "design_hull": "design.csv", "grid_study": "study", "grid_record": "grid.json", "models": ["nearest", "linear", "podgp", "nfield"], "curve": [8], "nf": "nf.json",
              "build": {"runs": ["runs"], "design": "design.csv", "design_sha256": own.sha(d / "design.csv"), "cases": "cases.csv", "tunnel": "taps.csv", "grid": "surface.npz",
                        "hidden_runs": ["secret/runs", "secret/from_m2"], "hidden_table": "hidden.csv"}}
    return d, grid, config


PATHS = ("work", "out", "dataset", "hidden", "app", "tunnel_table", "design_hull", "grid_study", "grid_record", "nf")


def configure(campaign, home, **changes):
    """Config file whose outputs go below `home` and whose inputs are those of the campaign."""
    d, _, c = campaign
    c = json.loads(json.dumps({**c, **changes}))
    own_ = lambda k: k in ("work", "out", "dataset", "hidden", "app") and k not in changes
    for k in PATHS:
        if c.get(k):
            c[k] = str((home if own_(k) else d) / c[k])
    for k in ("design", "cases", "tunnel", "grid", "hidden_table"):
        if (c.get("build") or {}).get(k):
            c["build"][k] = str(d / c["build"][k])
    if c.get("build"):
        for k in ("runs", "hidden_runs"):
            c["build"][k] = [str(d / r) for r in c["build"][k]]
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.json").write_text(json.dumps(c))
    return home / "config.json"


def build(campaign, out, runs="runs", **kw):
    d, _, _ = campaign
    return own.build_public(out, [d / runs] if isinstance(runs, str) else runs, d / "design.csv", d / "cases.csv", d / "taps.csv", d / "surface.npz", **kw)


# ---------------------------------------------------------------- dataset
def test_dataset_holds_the_accepted_runs_in_order(campaign, tmp_path):
    d, grid, _ = campaign
    info = build(campaign, tmp_path / "ds")
    ds = own.Dataset(tmp_path / "ds")
    assert info["accepted"] == {"train": 16, "tunnel": 3, "test": 0} and info["folds"] == 5
    assert [r["split"] for r in ds.rows] == ["train"] * 16 + ["tunnel"] * 3 and [r["test"] for r in ds.rows[16:]] == ["2308", "2311", "2565"]
    assert [r["design_order"] for r in ds.rows[:16]] == [str(i) for i in range(1, 17)]
    np.testing.assert_allclose(ds.Y[4], cp_model(grid.centres, *TRAIN[4]), atol=2e-6)
    np.testing.assert_allclose(ds.cf[4], cf_model(grid.centres, TRAIN[4][1]), atol=1e-8)
    assert sorted({r["fold"] for r in ds.rows[:16]}) == ["0", "1", "2", "3", "4"] and {r["fold"] for r in ds.rows[16:]} == {""}
    assert sum(r["hull_vertex"] == "1" for r in ds.rows) == 4 and [r["in_training_hull"] for r in ds.rows[16:]] == ["1", "1", "1"]
    assert build(campaign, tmp_path / "ds")["utc"] == info["utc"]                     # nothing changed: the folder is kept


def test_runs_left_out_are_listed_and_never_fill_the_dataset(campaign, tmp_path):
    d, grid, _ = campaign
    runs = tmp_path / "runs"
    shutil.copytree(d / "runs", runs)
    for n, kw in (("g2_t05", {"status": "limit_cycle", "ranges": (2e-5, 0.612, 2e-5)}), ("g2_t07", {"u": {"CL": 9e-3, "CD": 3e-6, "CMy": 2e-5}})):
        shutil.rmtree(runs / n)
        write_run(runs / n, grid, *TRAIN[int(n[-2:]) - 1], **kw)
    shutil.rmtree(runs / "g2_t09")
    shutil.rmtree(runs / "g2_t10")
    with pytest.raises(SystemExit, match="g2_t09, g2_t10"):
        build(campaign, tmp_path / "ds", [runs])
    assert not (tmp_path / "ds").exists()
    info = build(campaign, tmp_path / "ds", [runs], allow_pending=True, given_up={"g2_t10": "diverged twice"})
    out = {r["case_id"]: (r["status"], r["reason"]) for r in own._rows(tmp_path / "ds/excluded.csv")}
    assert re.fullmatch(r"iterative uncertainty above the limit: CL 0\.009 \(limit 0\.000\d+\)", out["g2_t07"][1]) and out.pop("g2_t07")[0] == "converged"
    assert out == {"g2_t05": ("limit_cycle", "status limit_cycle; range over the last window above the limit: CD 0.612 counts (limit 0.5 counts)"),
                   "g2_t09": ("pending", "not finished"), "g2_t10": ("given up", "diverged twice")}
    assert info["accepted"]["train"] == 12 and not set(out) & set(own.Dataset(tmp_path / "ds").case_ids)


@pytest.mark.parametrize("change, accepted, how", [
    ({}, True, "monitor"), ({"status": "failed"}, False, ""), ({"status": "limit_cycle"}, False, ""),
    ({"status": "limit_cycle", "alpha": 0.42}, True, "absolute ranges"), ({"status": "not_converged", "alpha": 0.0}, True, "absolute ranges"),
    ({"status": "limit_cycle", "alpha": 0.5}, False, ""), ({"status": "limit_cycle", "alpha": 0.42, "CL_window_range": 3e-4}, False, ""),
    ({"status": "limit_cycle", "alpha": 0.42, "residual_ok": False}, False, ""), ({"status": "failed", "alpha": 0.0}, False, ""),
    ({"u_cd": 1.5e-4}, False, ""), ({"u_cd": None}, False, ""), ({"u_cd": math.nan}, False, "")])
def test_acceptance_rule(change, accepted, how):
    c = {"residual_ok": True, "CL_window_range": 2e-4, "CM_window_range": 9e-4, "CD_window_range_counts": 0.4, "criteria": {"window": 500, "cd_tol_counts": 0.5},
         "iterative_uncertainty": {"CL": {"U_it": 3.7e-4}, "CD": {"U_it": change.pop("u_cd", 1e-5)}, "CMy": {"U_it": 1e-4}}}
    alpha, status = change.pop("alpha", 3.0), change.pop("status", "converged")
    s = {"status": status, "iterations": 900, "convergence": {**c, **change}, "coefficients_last": {"CL": 0.4, "CD": 0.02, "CMy": -0.3}}
    if alpha < 0.5:
        s["convergence"]["iterative_uncertainty"]["CL"]["U_it"] = 1e-4               # the share of CL does not help near zero lift
        s["coefficients_last"]["CL"] = 0.01
    assert own.judge(s, alpha)[:2] == (accepted, how)


def test_the_reason_names_everything_that_is_not_met():
    """The numbers of hisa_g2_m09300_a0000_swp after 2500 iterations. Near zero lift the lane stops a run on CD and residual, so the monitor's word is `converged`."""
    conv = {"residual_ok": True, "CL_window_range": 8.517e-4, "CL_window_range_pct": 69.7, "CM_window_range": 1.1663e-3, "CM_window_range_pct": 77.0, "CD_window_range_counts": 0.04,
            "criteria": {"window": 500, "cl_tol_pct": 1e12, "cd_tol_counts": 0.5, "cm_tol_pct": 1e12},
            "iterative_uncertainty": {"CL": {"U_it": 1.3634e-3}, "CD": {"U_it": 2e-6}, "CMy": {"U_it": 1.714e-3}}}
    s = {"status": "converged", "iterations": 2500, "coefficients_last": {"CL": -0.0012, "CD": 0.0147, "CMy": 0.0015}, "convergence": conv}
    assert own.judge(s, 0.0, values=True) == (False, "", (
        "range over the last window above the limit: CL 0.000852 (limit 0.00027), CMy 0.00117 (limit 0.00095); "
        "iterative uncertainty above the limit: CL 0.00136 (limit 0.00036), CMy 0.00171 (limit 0.00024)"))
    # without `values`, as for a hidden run: no number
    assert own.judge(s, 0.0)[2] == "range over the last window above the limit: CL, CMy; iterative uncertainty above the limit: CL, CMy"
    cycle = {**s, "status": "limit_cycle", "convergence": {**conv, "criteria": {"window": 500, "cl_tol_pct": 0.1, "cd_tol_counts": 0.5, "cm_tol_pct": 0.5}}}
    assert own.judge(cycle, 3.0)[2] == own.judge({**s, "status": "limit_cycle"}, 0.0)[2] == "status limit_cycle" and own.judge(cycle, 3.0, values=True)[2].startswith(
        "status limit_cycle; range over the last window above the limit: CL 69.7 % (limit 0.1 %), CMy 77 % (limit 0.5 %); iterative")
    assert own.judge({**s, "convergence": {**conv, "iterative_uncertainty": {}, "residual_ok": False}}, 0.0, values=True)[2].endswith("CL not recorded, CD not recorded, CMy not recorded")
    calm = {**cycle, "convergence": {**cycle["convergence"], "CL_window_range_pct": 0.0, "CM_window_range_pct": 0.0, "iterative_uncertainty": dict.fromkeys(("CL", "CD", "CMy"), {"U_it": 1e-6})}}
    assert own.judge(calm, 3.0) == own.judge(calm, 3.0, values=True) == (False, "", "status limit_cycle")                 # the status alone is enough above 0.5 deg
    fine = {**s, "convergence": {**conv, "criteria": cycle["convergence"]["criteria"], "iterative_uncertainty": dict.fromkeys(("CL", "CD", "CMy"), {"U_it": 1e-6})}}
    assert own.judge(fine, 3.0) == (True, "monitor", "")
    assert own.judge({**fine, "coefficients_last": {**s["coefficients_last"], "CD": None}}, 3.0)[2] == "iterative uncertainty above the limit: CD"      # no value, not accepted
    assert own.judge({"status": "failed"}, 0.0, values=True)[2] == own.judge({"status": "failed"}, 3.0)[2] == "status failed"


def swap_faces(cond, summ, p, points):
    q = np.arange(len(p))
    q[[3, 40]] = q[[40, 3]]
    return q


def edit(f):
    return lambda cond, summ, p, points: f(cond, summ, p, points) and None


def put(o, k, v):
    o[k] = v


@pytest.mark.parametrize("spoil, message", [
    (swap_faces, "face order or geometry"),
    (edit(lambda c, s, p, x: put(x, 200, x[200] + 5e-6)), "face order or geometry"),
    (edit(lambda c, s, p, x: put(c["condition"], "mach", 0.8101)), "condition of the run differs from the design: mach"),
    (edit(lambda c, s, p, x: put(c["condition"], "re", 14.6e6)), "condition of the run differs from the design: Reynolds"),
    (edit(lambda c, s, p, x: put(s["coefficients_last"], "CL", s["coefficients_last"]["CL"] + 5e-5)), "loads from the faces"),
    (edit(lambda c, s, p, x: put(p, 7, c["condition"]["p_inf"] + 1.25 * c["condition"]["q_inf"])), "stagnation"),
    (edit(lambda c, s, p, x: put(p, 7, -1.0)), "below vacuum"),
    (edit(lambda c, s, p, x: put(p, 7, np.nan)), "not finite"),
    (edit(lambda c, s, p, x: put(s, "iterations", 950)), "different iterations"),
    (edit(lambda c, s, p, x: put(c, "grid_id", "g3")), "not on grid g2"),
    (edit(lambda c, s, p, x: put(c["provenance"], "template_hash", "other")), "different solver templates")])
def test_each_check_stops_the_build(campaign, tmp_path, spoil, message):
    d, grid, _ = campaign
    runs = tmp_path / "runs"
    runs.mkdir()
    for n in (4, 5):
        os.symlink(d / "runs" / f"g2_t{n:02d}", runs / f"g2_t{n:02d}")
    os.unlink(runs / "g2_t05")
    write_run(runs / "g2_t05", grid, *TRAIN[4], edit=spoil)
    with pytest.raises(own.CheckError, match=message):
        build(campaign, tmp_path / "ds", [runs], allow_pending=True)
    assert not (tmp_path / "ds").exists()


def test_duplicates_and_two_versions_of_a_run_stop_the_build(campaign, tmp_path):
    d, grid, _ = campaign
    write_run(tmp_path / "again/g2_t05", grid, *TRAIN[4], n_iter=1200)
    with pytest.raises(own.CheckError, match="two different runs of one case"):
        build(campaign, tmp_path / "ds", [d / "runs", tmp_path / "again"])
    g = io.read_grid_surface(d / "surface.npz")
    w = {"split": "train", "design_order": "1", "test": "", "mach": TRAIN[4][0], "alpha_deg": TRAIN[4][1], "re": 11.72e6}
    with pytest.raises(own.CheckError, match="same condition"):
        own.collect([{**w, "id": "a", "folder": "g2_t05"}, {**w, "id": "b", "folder": "g2_t05"}], [d / "runs"], g)


def test_hidden_runs_use_the_same_code_and_a_failed_check_names_no_value(campaign, tmp_path):
    d, grid, _ = campaign
    out, both = tmp_path / "hidden", [d / "secret/runs", d / "secret/from_m2"]
    n = own.build_hidden(out, both, d / "hidden.csv", d / "surface.npz")
    os.umask(0o022)
    assert n == {"accepted": 6, "left_out": 0, "pending": 0, "planned": 6} and stat.S_IMODE(out.stat().st_mode) == 0o700
    assert own.build_hidden(out, both, d / "hidden.csv", d / "surface.npz", design=d / "design.csv") == {**n, "outside_design": 2}
    os.umask(0o022)
    ds = own.Dataset(out)
    assert ds.case_ids == [f"h{k:02d}" for k in range(1, 7)] and set(ds.split) == {"test"} and "secret" not in (out / "cases.csv").read_text()
    runs = tmp_path / "runs"
    shutil.copytree(d / "secret/runs", runs)
    shutil.rmtree(runs / "h03")
    write_run(runs / "h03", grid, HIDDEN[2][0] + 0.01, HIDDEN[2][1])
    with pytest.raises(SystemExit, match="^2 runs are not finished. Wait"):                # one folder alone is not complete
        own.build_hidden(tmp_path / "x", d / "secret/runs", d / "hidden.csv", d / "surface.npz")
    with pytest.raises(own.CheckError) as e:
        own.build_hidden(tmp_path / "x", [runs, both[1]], d / "hidden.csv", d / "surface.npz")
    os.umask(0o022)
    assert str(e.value) == "h03: condition of the run differs from the design"


# ---------------------------------------------------------------- no test run gets in
def test_only_training_rows_pass_the_gate(campaign, tmp_path):
    build(campaign, tmp_path / "ds")
    with pytest.raises(RuntimeError, match="only training runs may be used here, found split .*tunnel"):
        own.training_only(tmp_path / "ds")
    with pytest.raises(RuntimeError):
        pipeline.DesignBench(tmp_path / "ds", tmp_path / "units")
    v = own.training_view(tmp_path / "ds", tmp_path / "view", 8)
    assert [r["design_order"] for r in v.rows] == [str(i) for i in range(1, 9)]


def state(home):
    """Everything that is decided before a test set is opened, as bytes."""
    w = home / "work"
    files = sorted([w / "calibration.json", *(w / "models").rglob("*.*"), *(w / "nf").rglob("weights.npz")])
    assert len(files) > 12
    r = {str(f.relative_to(w)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    return r


def test_no_test_run_can_influence_training_selection_or_calibration(campaign, tmp_path):
    """The same training runs beside (a) the real tunnel runs, (b) tunnel rows full of NaN, (c) no tunnel row at all, and beside a
    hidden folder that does not exist: every model file, the selection and the calibration are identical to the last bit."""
    build(campaign, tmp_path / "a/dataset")
    for k in "bc":
        shutil.copytree(tmp_path / "a/dataset", tmp_path / k / "dataset")
    ds = own.Dataset(tmp_path / "a/dataset")
    t = ds.tunnel_index
    for name in ("cp.npy", "cf.npy"):
        F = np.load(tmp_path / "b/dataset" / name)
        F[t] = np.nan
        np.save(tmp_path / "b/dataset" / name, F)
        np.save(tmp_path / "c/dataset" / name, np.delete(F, t, 0))
    text = (tmp_path / "b/dataset/loads.csv").read_text().splitlines()
    (tmp_path / "b/dataset/loads.csv").write_text("\n".join([x if "_e" not in x else x.split(",")[0] + ",nan" * 5 for x in text]) + "\n")
    for f in ("loads.csv", "cases.csv"):
        x = (tmp_path / "c/dataset" / f).read_text().splitlines()
        (tmp_path / "c/dataset" / f).write_text("\n".join(q for q in x if not q.startswith("g2_e")) + "\n")
    got, chosen = {}, {}
    for k in "abc":
        p = pipeline.Pipeline(configure(campaign, tmp_path / k, build=None, hidden="nowhere", dataset=str(tmp_path / k / "dataset")), procs=1)
        p.run("lock")
        got[k], chosen[k] = state(tmp_path / k), (p.r["selection"], p.r["calibration"], p.r["curve"], p.model_hash)
        assert not p.locked["openings"] and p.r["selection"]["final"]
    assert got["a"] == got["b"] == got["c"]
    assert json.dumps(pipeline.S.clean(chosen["a"])) == json.dumps(pipeline.S.clean(chosen["b"])) == json.dumps(pipeline.S.clean(chosen["c"]))
    # the comparison can fail: one changed value of one training run changes the models
    shutil.copytree(tmp_path / "a/dataset", tmp_path / "e/dataset")
    F = np.load(tmp_path / "e/dataset/cp.npy")
    F[3, 10] += 0.01
    np.save(tmp_path / "e/dataset/cp.npy", F)
    p = pipeline.Pipeline(configure(campaign, tmp_path / "e", build=None, dataset=str(tmp_path / "e/dataset"), nf=None), procs=1)
    p.run("lock")
    assert p.model_hash != chosen["a"][3] and state(tmp_path / "e")["models/podgp/all/field.npz"] != got["a"]["models/podgp/all/field.npz"]


# ---------------------------------------------------------------- the whole chain
@pytest.fixture(scope="session")
def finished(campaign, tmp_path_factory):
    """The sequence of the real campaign. First pass: all training runs (one of them a limit cycle) and all hidden runs are there, a
    tunnel run is missing. Then the run folders change behind the dataset: that limit cycle has converged, another training run and a
    hidden run have been repeated, the tunnel run arrives, and an old state of the folder `out` is put back. Second pass."""
    d, grid, c = campaign
    home = tmp_path_factory.mktemp("chain")
    runs, secret = home / "runs", home / "secret/runs"
    shutil.copytree(d / "runs", runs, ignore=shutil.ignore_patterns("g2_e2565", "g2_t16"))
    shutil.copytree(d / "secret/runs", secret)
    write_run(runs / "g2_t16", grid, *TRAIN[15], status="limit_cycle")
    cfg = configure(campaign, home, build={**c["build"], "runs": [str(runs)], "hidden_runs": [str(secret), "secret/from_m2"]})
    assert pipeline.main([str(cfg), "--procs", "1"]) == 0
    first = {k: json.loads((home / k).read_text()) for k in ("out/results.json", "out/LOCK.json")}
    first["app"] = [r["split"] for r in own._rows(home / "app/cases.csv")]
    for f, (m, a) in ((runs / "g2_t16", TRAIN[15]), (runs / "g2_t03", TRAIN[2]), (secret / "h02", HIDDEN[1])):
        shutil.rmtree(f)
        write_run(f, grid, m, a, n_iter=1300)
    shutil.copytree(d / "runs/g2_e2565", runs / "g2_e2565")
    (home / "out/LOCK.json").unlink()
    assert pipeline.main([str(cfg), "--procs", "1"]) == 0
    os.umask(0o022)
    (home / "first.json").write_text(json.dumps(first))
    return home, cfg, json.loads((home / "out/results.json").read_text())


def test_second_pass_opens_the_tunnel_set_with_the_models_of_the_first(finished):
    """RULES.md section 3: after an opening no run is added, redone or removed."""
    home, _, r = finished
    first = json.loads((home / "first.json").read_text())
    a, b = first["out/LOCK.json"], json.loads((home / "out/LOCK.json").read_text())
    assert [o["set"] for o in a["openings"]] == ["hidden"] and first["out/results.json"]["waiting"] == ["tunnel set not opened: 1 runs are not finished"]
    assert set(first["app"]) == {"train"}                                             # nothing of the tunnel runs leaves before the opening
    assert b["models"] == a["models"] and len(b["models"]) == 1 and b["openings"][0] == a["openings"][0] and len(b["openings"]) == 2
    assert first["out/results.json"]["test"]["hidden"] == r["test"]["hidden"] and first["out/results.json"]["cv"] == r["cv"]
    rows = {x["case_id"]: x for x in own._rows(home / "dataset/cases.csv")}
    assert rows["g2_t03"]["iterations"] == "900" and "g2_t16" not in rows and rows["g2_e2565"]["split"] == "tunnel" and len(rows) == 18
    assert [(x["case_id"], x["status"]) for x in own._rows(home / "dataset/excluded.csv")] == [("g2_t16", "limit_cycle")]
    assert b == json.loads((home / "work/LOCK.json").read_text())


def test_chain_scores_both_sets_once_and_a_repeat_changes_nothing(finished, capsys):
    home, cfg, r = finished
    lock = (home / "out/LOCK.json").read_text()
    assert [o["set"] for o in json.loads(lock)["openings"]] == ["hidden", "tunnel"] and r["waiting"] == []
    assert r["selection"]["final"] and set(r["cv"]["models"]) == {"nearest", "linear", "podgp", "nfield"}
    assert [d["n_fit"] for d in r["curve"]["tunnel"]["nfield"]] == [8, 15] and r["cv"]["n_runs"] == 15
    assert json.loads(lock)["models"][0]["utc"] <= json.loads(lock)["openings"][0]["utc"]
    assert pipeline.main([str(cfg), "--procs", "1"]) == 0
    assert (home / "out/LOCK.json").read_text() == lock and "stored scores are used" in capsys.readouterr().out
    again = json.loads((home / "out/results.json").read_text())
    assert again["test"] == r["test"] and again["selection"] == r["selection"]
    shutil.rmtree(home / "out")                                          # results lost: scored again with the same models, no new opening
    assert pipeline.main([str(cfg), "--procs", "1"]) == 0
    assert (home / "out/LOCK.json").read_text() == lock and json.loads((home / "out/results.json").read_text())["test"] == r["test"]


def copy_of(finished, new):
    """A finished chain in another folder, without the step that builds the dataset."""
    home, cfg, _ = finished
    shutil.copytree(home, new)
    c = json.loads(cfg.read_text())
    for k in ("work", "out", "dataset", "hidden", "app"):
        c[k] = c[k].replace(str(home), str(new))
    c.update(build=None)
    (new / "config.json").write_text(json.dumps(c))
    return new, c


def edited(monkeypatch, tmp_path, which, name, old, new):
    """Let the pipeline see a changed source file in the list `which` (its hash only; the running code stays)."""
    files = getattr(pipeline, which)
    f = next(q for q in files if q.name == name)
    text = f.read_text(encoding="utf-8")
    assert old in text
    (tmp_path / name).write_text(text.replace(old, new), encoding="utf-8")
    monkeypatch.setattr(pipeline, which, [tmp_path / name if q == f else q for q in files])


def test_networks_are_trained_again_when_the_network_code_changes(finished, tmp_path, monkeypatch, capsys):
    new, _ = copy_of(finished, tmp_path / "copy")
    for f in (new / "out/LOCK.json", new / "work/LOCK.json"):            # as before the first opening
        f.unlink()
    folders = lambda: {f.parent.parent.name for f in (new / "work/nf").glob("*/ensemble/weights.npz")}
    run = lambda: pipeline.main([str(new / "config.json"), "--procs", "1", "--until", "nf"])
    first = folders()
    with monkeypatch.context() as m:                                     # a comment and a docstring cost no training
        edited(m, tmp_path, "NETWORK_CODE", "nfield.py", '"""Normalised output. ', '"""Another text. ')
        assert run() == 0 and folders() == first and "epochs" not in capsys.readouterr().out
    edited(monkeypatch, tmp_path, "NETWORK_CODE", "nfield.py", "nn.functional.silu(m(h))", "nn.functional.relu(m(h))")
    assert run() == 0
    later = folders() - first
    assert {n.split("_")[0] for n in later} == {"cv", "n8"} and len(later) == 2 and len(list((new / "work/nf").glob("*/f*_s*/run.json"))) == 2 * (5 + 1 + 1)
    assert capsys.readouterr().out.count("2/2 epochs") == 5 + 1 + 1


def test_changed_code_after_an_opening_stops_the_run_until_the_sets_are_scored_again(finished, tmp_path, monkeypatch, capsys):
    new, _ = copy_of(finished, tmp_path / "copy")
    run = lambda *a: pipeline.main([str(new / "config.json"), "--procs", "1", *a])
    state_ = lambda: {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in (new / "out").rglob("*") if f.is_file()}
    k = json.loads((new / "out/LOCK.json").read_text())["openings"]
    assert len({(o["scoring_code_sha256"], o["network_code_sha256"]) for o in k}) == 1
    with monkeypatch.context() as m:
        edited(m, tmp_path, "SCORING_CODE", "metrics.py", "# ---------------------------------------------------------------- shocks", "# another comment")
        assert run("--until", "build") == 0
    before = state_()
    with monkeypatch.context() as m:
        edited(m, tmp_path, "NETWORK_CODE", "nfield.py", "nn.functional.silu(m(h))", "nn.functional.relu(m(h))")
        assert run() == 1 and state_() == before and "the network code has changed since the hidden" in capsys.readouterr().out
    edited(monkeypatch, tmp_path, "SCORING_CODE", "metrics.py", "MATCH_TOL = 3.0, 0.1, 0.10", "MATCH_TOL = 3.0, 0.1, 0.05")
    for args, which in (((), "both"), (("--reopen", "tunnel", "x"), "both")):
        assert run(*args) == 1 and state_() == before                    # nothing is computed or written
        text = capsys.readouterr().out
        assert "the scoring code has changed since the hidden" in text and f"--reopen {which}" in text
    assert run("--reopen", "both", "shock metric changed", "--until", "hidden") == 0 and run("--until", "hidden") == 0
    k = json.loads((new / "out/LOCK.json").read_text())["openings"]
    assert [(o["set"], o["reason"]) for o in k[2:]] == [("tunnel", "shock metric changed"), ("hidden", "shock metric changed")]
    assert len({o["scoring_code_sha256"] for o in k}) == 2 and k[2]["scoring_code_sha256"] == k[3]["scoring_code_sha256"]


def test_changed_test_data_or_models_need_a_recorded_reason(campaign, finished, tmp_path, capsys):
    new, c = copy_of(finished, tmp_path / "copy")
    F = np.load(new / "dataset/cp.npy")
    F[-1, 5] += 0.01                                                     # a tunnel run
    np.save(new / "dataset/cp.npy", F)
    run = lambda *a: pipeline.main([str(new / "config.json"), "--procs", "1", "--until", "hidden", *a])
    assert run() == 1 and "tunnel set was opened on" in capsys.readouterr().out
    assert run("--reopen", "tunnel", "face 5 corrected") == 0
    k = json.loads((new / "out/LOCK.json").read_text())["openings"]
    assert [(o["set"], o["reason"]) for o in k] == [("hidden", "first opening"), ("tunnel", "first opening"), ("tunnel", "face 5 corrected")]
    F[2, 5] += 0.01                                                      # a training run: the models change
    np.save(new / "dataset/cp.npy", F)
    c.update(nf=None, models=["nearest", "podgp"])
    (new / "config.json").write_text(json.dumps(c))
    assert run() == 1 and "the models differ from those scored" in capsys.readouterr().out


def test_hidden_output_holds_totals_only(finished):
    """Allowed keys only, and none of the hidden conditions, loads or neutral ids in any file outside the hidden folder."""
    home, _, r = finished
    h = r["test"]["hidden"]
    allowed = {"n_runs", "rmse", "mae", "shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false", "regions", "rmse_near_shocks", "rmse_away_from_shocks"}
    assert set(h) == {"n_runs", "n_edge", "models"} and h["n_runs"] == 6 and h["n_edge"] == 2 and r["hidden_counts"]["outside_design"] == 2
    card = (home / "out/MODEL_CARD.md").read_text()
    assert "2 of the planned points lie outside the envelope" in card and ("The blind test is the row" in card) == ("edge" in h["models"][r["selection"]["selected"]]["field"])
    for v in h["models"].values():
        assert set(v) == {"field", "loads", "coverage"} and all(set(d) <= allowed for d in v["field"].values())
        assert all(set(q) <= {"n_runs", "mae", "hits_68.27", "hits_90", "hits_95"} for g in v["loads"].values() for q in g.values())
    rows = own._rows(home / "secret/dataset/loads.csv")
    secret = [f"{m:g}" for m, _ in HIDDEN] + [f"{float(x['CL']):.{k}g}" for x in rows for k in (5, 6, 9)]
    word = re.compile(r"(?<![\d.])(?:" + "|".join(map(re.escape, secret)) + r")(?!\d)|\bh0[1-6]\b")
    assert all(word.search((home / "secret/dataset" / n).read_text()) for n in ("cases.csv", "loads.csv"))      # the search can find them
    files = [f for f in home.rglob("*") if f.is_file() and "secret" not in f.parts and f.suffix in (".json", ".csv", ".md")]
    assert len(files) > 40 and not [f for f in files if word.search(f.read_text())]


def test_hidden_set_waits_for_its_last_run_and_two_runs_do_not_mix(campaign, finished, tmp_path):
    cfg = configure(campaign, tmp_path / "x", build={**campaign[2]["build"], "hidden_runs": ["secret/runs"]}, dataset=str(finished[0] / "dataset"))
    p = pipeline.Pipeline(cfg)
    p.r["selection"], p.model_hash = {"final": True}, "0"
    p.open_hidden()                                                      # two of the six runs are on the other machine
    os.umask(0o022)
    assert p.waiting == ["hidden set not opened: 2 of 6 runs are not finished"] and "test" not in p.r and not p.locked["openings"]
    with open(tmp_path / "x/work/.running", "w") as f:
        pipeline.fcntl.flock(f, pipeline.fcntl.LOCK_EX)
        with pytest.raises(pipeline.Stop, match="another run is using"):
            p.run("build")


def test_one_run_outside_the_hull_is_not_split_off():
    field = {"n_runs": 1, "rmse": 1.0, "worst_rmse": 2.0, "worst_case": "h01", "runs_with_shocks": 2, "runs_with_matched_shocks": 2}
    load = {"CL": {"n_runs": 1, "mae": 1.0, "max_abs": 2.0, "worst_case": "h01"}}
    cov = {"n_runs": 1, "whole_field": {}, "pointwise": {"0.9": {"coverage": 0.9, "mean_width": 0.1, "worst_run": 0.5}}}
    groups = lambda x: {"all": x, "interior": x, "edge": x}
    res = lambda edge: {"n_runs": 6, "n_edge": edge, "models": {"m": {"field": groups(field), "loads": groups(load), "coverage": groups(cov)}}, "curve": {}}
    one, two = (pipeline.aggregate_only(res(k))["models"]["m"] for k in (1, 2))
    assert all(set(v) == {"all"} for v in one.values()) and all(set(v) == {"all", "interior", "edge"} for v in two.values())
    for n, given in ((1, False), (2, True)):                             # near shocks: never the value of a single run, and no groups to subtract
        cov["pointwise"]["0.9"].update(steep_coverage=0.7, steep_worst_run=0.4, shock_coverage=0.5, shock_worst_run=0.2, shock_runs=n)
        q = {g: v["pointwise"]["0.9"] for g, v in pipeline.aggregate_only(res(2))["models"]["m"]["coverage"].items()}
        assert ("shock_coverage" in q["all"]) == given and not any("shock_coverage" in q[g] for g in ("interior", "edge"))
        assert all(v["steep_coverage"] == 0.7 and "worst" not in json.dumps(v) for v in q.values())
    assert "h01" not in json.dumps(two) and "worst" not in json.dumps(two) and "max_abs" not in json.dumps(two)


def test_shock_values_of_a_single_hidden_run_are_not_published():
    """Two runs lie outside the hull. If only one of them has a matched shock, the shock values outside are those of this run, and they would also follow from
    the total and the values inside."""
    ids, region = ["a", "b", "c", "d"], ["interior", "interior", "edge", "edge"]
    none = pipeline.M.compare_shocks([], [])
    hit, miss = (pipeline.M.compare_shocks([{"x_c": 0.5, "spacing": 0.02}], [{"x_c": x}]) for x in (0.53, 0.7))
    runs = pipeline.pd.DataFrame([{"case_id": n, "region": g, "mse|upper side": 1e-4, **{k: 1e-2 for k in (
        "mse", "rmse", "mae", "y_ms", "y_mean", "ms_mean_field", "crps", "width90", "sd_mean", "z_rms", "cov50", "cov80", "cov90", "cov95", "whole50", "whole80", "whole90", "whole95")}}
        for n, g in zip(ids, region)])

    shock = ("shock_score_pct", "paired_mae_pct", "n_ref", "n_missed", "n_false", "rmse_near_shocks")

    def published(*shocks):
        secs = pipeline.pd.DataFrame([{"case_id": n, "region": g, "near_sum": 1.0, "near_n": 100 * q["n_ref"], "far_sum": 1.0, "far_n": 900, **q} for n, g, q in zip(ids, region, shocks)])
        f = pipeline.S.summary(runs, secs)
        res = pipeline.aggregate_only({"n_runs": 4, "n_edge": 2, "models": {"m": {"field": f, "loads": {}, "coverage": {}}},
                                       "curve": {"m": [{"n_fit": 10, **f["all"], **dict.fromkeys(("mae_CL", "mae_CD", "mae_CMy"), 1e-3)}]}})
        row, total = res["curve"]["m"][0], res["models"]["m"]["field"]["all"]
        assert "runs_with_shocks" not in row and [row[k] for k in shock[:5]] == [total[k] for k in shock[:5]]      # the learning curve follows the same rule
        return res["models"]["m"]["field"]
    f = published(hit, hit, hit, hit)
    assert all(f[g][k] is not None for g in f for k in shock) and set(f) == {"all", "interior", "edge"} and round(f["edge"]["shock_score_pct"], 6) == 3
    f = published(hit, hit, miss, miss)                                  # a model that misses the shocks of both runs is not spared
    assert f["edge"]["shock_score_pct"] == 10 and f["edge"]["n_missed"] == f["edge"]["n_ref"] == 2 and f["interior"]["n_ref"] == 2
    for other in (none, miss):                                           # with a missed shock the error of the matched one follows from the score and the counts
        f = published(hit, hit, hit, other)
        assert all(f[g][k] is None for g in ("interior", "edge") for k in shock) and all(f["all"][k] is not None for k in shock)
        assert all(f[g][k] is not None for g in f for k in ("n_runs", "rmse", "mae", "regions", "rmse_away_from_shocks"))
    f = published(none, none, none, hit)                                 # one run of the whole set has a shock: no shock value at all
    assert all(f[g][k] is None for g in f for k in shock) and f["all"]["rmse"] is not None


def test_no_opening_before_the_selection_is_final(campaign, tmp_path):
    cfg = configure(campaign, tmp_path / "x", nf=None, models=["nearest", "podgp"])
    p = pipeline.Pipeline(cfg, procs=1)
    p.run("hidden")
    assert not p.r["selection"]["final"] and p.r["selection"]["selected"] == "podgp" and len(p.waiting) == 2
    assert json.loads((tmp_path / "x/out/LOCK.json").read_text())["openings"] == [] and not (tmp_path / "x/secret").exists()


@pytest.mark.parametrize("nf, better, chosen", [
    ((0.9, 1.9), (True, True), "nfield"), ((0.9, 2.0), (True, False), "podgp"), ((1.0, 1.0), (False, True), "podgp"), ((1.1, 2.1), (False, False), "podgp"),
    ((0.9, None), (True, False), "podgp"), (None, None, "podgp")])
def test_selection_rule(nf, better, chosen):
    v = {"podgp": {"rmse": 1.0, "shock_score_pct": 2.0}, "tps": {"rmse": 0.1, "shock_score_pct": 9.0}}
    if nf:
        v["nfield"] = {"rmse": nf[0], "shock_score_pct": nf[1]}
    s = pipeline.select(v)
    assert s["selected"] == chosen and s["final"] == (nf is not None) and s["controls_ahead_of_selected"]["field RMSE"] == ["tps"]
    assert (tuple(s["neural_field_better"].values()) if nf else s["neural_field_better"]) == better


def test_a_dry_run_cannot_touch_final_or_hidden_folders(campaign, tmp_path):
    for k, bad in (("out", "surrogate/m6"), ("app", "app/data_m6"), ("dataset", "~/m6/data/dataset"), ("hidden", "~/m6/bench/hidden/dataset")):
        cfg = configure(campaign, tmp_path / k, mode="DRY RUN")
        cfg.write_text(json.dumps({**json.loads(cfg.read_text()), k: bad}))
        with pytest.raises(pipeline.Stop, match="a dry run must not use"):
            pipeline.Pipeline(cfg)
    cfg = configure(campaign, tmp_path / "dry_x")
    with pytest.raises(pipeline.Stop, match="folders of a dry run"):
        pipeline.Pipeline(cfg)


# ---------------------------------------------------------------- cards
def test_cards_are_complete_and_leave_the_decisions_to_the_owner(finished):
    home, _, r = finished
    card, sheet = (home / "out/MODEL_CARD.md").read_text(), (home / "dataset/README.md").read_text()
    assert f"{r['cv']['models'][r['selection']['selected']]['field']['all']['rmse']:.4f}" in card and "{{" not in card + sheet
    for t in (card, sheet):
        assert t.count("OWNER TO FILL IN") >= 3 and "Not for design decisions" in t and "0.96 and 0.99" in t and not make_cards.claims(t)
    assert all(n in sheet for n in own.Dataset(home / "dataset").case_ids)
    q = json.loads((home / "dataset/croissant.json").read_text())
    assert {f["name"] for f in q["distribution"]} == {p.name for p in (home / "dataset").iterdir()} - {"README.md", "croissant.json"}
    assert all(f["sha256"] == own.sha(home / "dataset" / f["name"]) for f in q["distribution"])


def test_weak_places_and_marked_runs(finished, tmp_path):
    """Files for the page and the dataset against an own computation from the stored out-of-fold predictions."""
    home, _, r = finished
    page, card = json.loads((home / "app/surrogate_report.json").read_text()), (home / "out/MODEL_CARD.md").read_text()
    new, _ = copy_of(finished, tmp_path / "copy")
    p = pipeline.Pipeline(new / "config.json", procs=1)
    p.run("select")
    (mean, sd), ds, m, floor = p.oof[p.selected], own.Dataset(home / "work/view"), p.selected, p.cal[p.selected]["floor"]
    x, y, z = ds.coords.T
    t, eta, A, e = ref.x_over_c(x, y), y / ref.B_SEMI, ds.weights, mean - np.asarray(ds.Y, float)
    outer, high, sep = (z > 0) & (eta >= 0.5) & (eta < 0.95) & (t < 0.1), ds.X[:, 0] > 0.905, ds.X[:, 1] > 5
    rms = lambda runs, k: math.sqrt(np.average((e[runs][:, k] ** 2).mean(0), weights=A[k]))
    s, rows = page["surrogate_weak_spot"], {q["case_id"]: q for q in make_cards.regimes.read(home / "out/tables/regimes.csv")}
    assert (sep.sum(), high.sum(), len(ds.X)) == (3, 2, 15) and {n for n, q in rows.items() if q["separated"]} == {"g2_t03", "g2_t04", "g2_t10"}
    assert (s["runs"], s["separated"], s["from_deg"], s["high_mach"]["from"], s["high_mach"]["n"], s["high_mach"]["rest_n"]) == (15, 3, 5.2, 0.91, 2, 13)
    every = t < 9
    want = [rms(sep, outer), rms(~sep, outer), rms(high, every), rms(~high, every)]
    np.testing.assert_allclose([s["nose_sep"], s["nose_rest"], s["high_mach"]["rmse"], s["high_mach"]["rest_rmse"]], want, atol=6e-5)
    assert all(f"{v:.3f}" in card for v in (*want, rms(sep, t < 0.1), rms(~sep, t < 0.1))) and s["place"] in card
    f, c = (q["models"][m]["field"]["interior"] for q in (r["test"]["hidden"], r["cv"]))
    np.testing.assert_allclose(list(s["hidden"].values()), [f["regions"]["x/c below 0.10"], c["regions"]["x/c below 0.10"], f["rmse"], c["rmse"]], atol=6e-5)
    assert list(s["hidden"]) == ["nose", "nose_cv", "inside", "inside_cv"]
    # the band of a run is set by the others: smallest factor whose missed area, summed over them plus one, stays below a tenth of their number plus one
    Z, held = np.abs(e) / np.hypot(sd, floor), []
    for i in range(len(Z)):
        q, lo, hi = np.delete(Z, i, 0), 0.0, Z.max()
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if ((q > mid) @ A).sum() / A.sum() + 1 <= 0.1 * (len(q) + 1) + 1e-12 else (mid, hi)
        held.append(np.average(Z[i, outer] <= hi, weights=A[outer]))
    np.testing.assert_allclose([q["band90_nose"] for q in rows.values()], held, atol=1e-9)
    assert f"| {100 * np.mean(np.array(held)[sep]):.0f} % | {100 * np.mean(np.array(held)[~sep]):.0f} % |" in card
    # the dataset marks the same runs and the tunnel conditions, from the wall shear alone
    marks, cases = {q["case_id"]: q for q in make_cards.regimes.read(home / "dataset/regimes.csv")}, own._rows(home / "dataset/cases.csv")
    assert list(marks) == [q["case_id"] for q in cases] and {n for n, q in marks.items() if q["separated"]} == {"g2_t03", "g2_t04", "g2_t10"}
    assert {q["friction_minimum_x_c"] for q in marks.values() if not q["separated"]} == {0.028} and all(abs(marks[n]["reversed_share"] - q["reversed_share"]) < 6e-5 for n, q in rows.items())
    ds.cf = np.abs(np.asarray(ds.cf)) * 0 + 1 - t[None, :, None]
    assert np.isnan(make_cards.regimes.friction_minimum(ds, outer)).all()                # friction that only falls has no such minimum
    cases = make_cards.read(home / "dataset/cases.csv")
    starts = lambda **new: make_cards.flow_marks({"_regimes": list(marks.values()), "_cases": [q | {"start_from": new.get(q["case_id"], q["start_from"])} for q in cases]})["starts"]
    assert starts() == {"separated": 0, "attached": 3, "tests": False} and starts(g2_t03="g2_t04") == {"separated": 1, "attached": 2, "tests": False}
    assert starts(g2_t03="") is None and starts(g2_t03="not in the public list") is None
    sheet = (home / "dataset/README.md").read_text()
    assert "0 of them from a run that is separated itself, the other 3 from one that is not (counted for the separation behind the nose)." in sheet and "In 3 runs the flow over the outer wing separates" in sheet and "about the first 2.8 % of" in sheet and "fully turbulent, no transition" not in sheet


def test_kinds_of_separation_and_the_error_against_their_area(tmp_path, monkeypatch):
    """Separated behind the nose, behind the shock or not at all, from the wall shear alone. The error against the separated area is a rank correlation."""
    R = make_cards.regimes
    t, eta, z = (q.ravel() for q in np.meshgrid(np.linspace(0.005, 0.995, 100), [0.3, 0.55, 0.7, 0.9, 0.97], [0.01, -0.01], indexing="ij"))
    y = ref.station_y(eta)
    ds = types.SimpleNamespace(coords=np.stack([ref.x_from_xc(t, y), y, z], 1), weights=np.ones(t.size))
    outer = (z > 0) & (eta >= 0.5) & (eta < 0.95)
    assert (R.outer_wing(ds) == outer).all()
    cf = np.ones((4, t.size, 3), "f4")
    cf[1][(t > 0.05) & (t < 0.2) & outer, 0] = -1                                         # behind the nose only
    cf[2][(t > 0.6) & outer, 0] = -1                                                      # behind a shock at mid-chord
    cf[3][(t > 0.6) & (z < 0), 0] = -1                                                    # on the lower side: does not count
    ds.cf, ds.rows = cf, [{"case_id": f"r{i}", "mach": "0.80", "alpha_deg": "3.00"} for i in range(4)]
    monkeypatch.setattr(R, "Dataset", lambda folder: ds)
    rows = R.mark(tmp_path)
    assert [q["kind"] for q in rows] == ["", "nose", "shock", ""] and [q["separated"] for q in rows] == [0, 1, 0, 0]
    back = R.read(tmp_path / "regimes.csv")
    assert [q["kind"] for q in back] == [None, "nose", "shock", None] and abs(back[2]["reversed_share_chord"] - (t[outer] > 0.6).mean()) < 1e-6
    np.testing.assert_allclose(R.ranks([3.0, 1.0, 3.0, 2.0]), [3.5, 1.0, 3.5, 2.0])
    err = [{"case_id": f"r{i}", "mach": m, "rmse": e} for i, (m, e) in enumerate(((0.8, 0.01), (0.8, 0.03), (0.92, 0.05), (0.8, 0.02)))]
    s = R.by_area(err, back)
    assert (s["n_nose"], s["n_shock"], s["n_rest"]) == (1, 1, 2) and abs(s["rmse_rest"] - math.sqrt(2.5e-4)) < 1e-12 and s["high_from"] == s["high_to"] == s["shock_from"]
    x_, y_ = R.ranks([q["reversed_share_chord"] for q in back]), R.ranks([q["rmse"] for q in err])
    assert abs(s["rank_chord"] - np.corrcoef(x_, y_)[0, 1]) < 1e-12
    assert R.by_area(err, [{k: v for k, v in q.items() if k != "kind"} for q in back]) is None and R.by_area(err[:2], back) is None


def test_page_shows_bands_on_test_sets_only_and_the_use_of_every_run(finished):
    home, _, r = finished
    page, m = json.loads((home / "app/surrogate_report.json").read_text()), r["selection"]["selected"]
    assert "calibration" not in page and not any({"covered", "total", "nominal_percent"} & set(q) for q in page["surrogate_models"])
    assert "whole_field_hits" not in (home / "app/model.json").read_text()
    assert [(q["set"], q["n"], [w["level"] for w in q["rows"]]) for q in page["surrogate_coverage"]][0][:2] == ("hidden", 6) and [q["set"] for q in page["surrogate_coverage"]] == ["hidden", "tunnel"]
    for q in page["surrogate_coverage"]:
        d = r["test"][q["set"]]["models"][m]["coverage"]["all"]
        for w in q["rows"]:
            lv = {68: "0.6827", 90: "0.9", 95: "0.95"}[w["level"]]
            a, shock = d["pointwise"][lv], d["pointwise"][lv].get("shock_coverage")
            assert set(w) == {"level", "area", "steep", "shock", "shock_runs", "whole_hits"} and w["whole_hits"] == d["whole_field"][lv]["hits"] <= q["n"]
            assert abs(w["area"] - 100 * a["coverage"]) < 6e-4 and abs(w["steep"] - 100 * a["steep_coverage"]) < 6e-4 and (w["shock"] is None if shock is None else abs(w["shock"] - 100 * shock) < 6e-4)
        assert q["rows"]
    assert page["headline"]["surrogate_rmse"]["context"].startswith("6 runs kept aside until the model was final, 4 of them blind.")
    l = r["cv"]["models"][m]["loads"]["all"]
    np.testing.assert_allclose([page["surrogate_load_error"][k] for k in ("CL", "CD_counts", "CMy")], [l["CL"]["mae"], 1e4 * l["CD"]["mae"], l["CMy"]["mae"]], atol=6e-3, rtol=2e-2)
    want = {q["case_id"]: q for q in own._rows(home / "dataset/cases.csv")}
    assert {q["case_id"]: q["set"] for q in json.loads((home / "app/cfd.json").read_text())["cases"]} == {n: {"train": "training", "tunnel": "tunnel"}[q["split"]] for n, q in want.items()}
    assert {q["case_id"]: q["accepted_by"] for q in own._rows(home / "app/cases.csv")} == {n: q["accepted_by"] for n, q in want.items()} and any(q["accepted_by"] for q in want.values())


def test_card_says_why_hidden_runs_are_missing(finished, tmp_path):
    """Blind and announced conditions beside the total. The reasons are texts: they stand in the card only if their number is that of the missing runs."""
    home, _, r = finished
    m, why = r["selection"]["selected"], json.loads((ROOT / "surrogate/m6/page_texts.json").read_text(encoding="utf-8"))["hidden_left_out"]
    shutil.copytree(home / "dataset", tmp_path / "ds")
    h, cards = r["test"]["hidden"]["models"][m], {}
    for n in (0, 1, len(why)):
        shutil.copytree(home / "out", tmp_path / f"o{n}")
        (tmp_path / f"o{n}/results.json").write_text(json.dumps({**r, "hidden_counts": {**r["hidden_counts"], "planned": 6 + n, "left_out": n}}))
        make_cards.make(tmp_path / f"o{n}", tmp_path / "ds")
        cards[n] = " ".join((tmp_path / f"o{n}/MODEL_CARD.md").read_text().split())
    for n, card in cards.items():
        assert (f"The {n} missing runs did not settle." in card) == (n > 0) and all((q in card) == (n == len(why)) for q in why)
        assert f"The 4 blind conditions alone: Cp RMSE {h['field']['interior']['rmse']:.4f}, CL {h['loads']['interior']['CL']['mae']:.5f}" in card
        assert f"The 2 announced ones: Cp RMSE {h['field']['edge']['rmse']:.4f}, CL {h['loads']['edge']['CL']['mae']:.5f}" in card
    assert f"{len(why)} of the {6 + len(why)} hidden runs are missing; they are blind conditions." in cards[len(why)]


def test_card_says_that_the_tunnel_conditions_are_easier_only_if_they_are():
    train = [dict(split="train", mach="0.80", alpha_deg="2.0"), dict(split="tunnel", mach="0.90", alpha_deg="2.0")]              # a tunnel run is no training run
    at = lambda m, a, e: dict(mach=m, alpha_deg=a, rmse=e)
    near, far = [at(0.805, 2.1, 0.01), at(0.80, 2.34, 0.01), at(0.79, 1.7, 0.01)], [at(0.90, 2.0, 0.02), at(0.80, 2.35, 0.02), at(0.813, 2.0, 0.02)]
    c = lambda runs: {"_cases": train, "test": {"tunnel": {"runs": runs}}}
    x = make_cards.easier(c(near + far))
    assert (x["n"], x["of"], x["n_rest"]) == (3, 6, 3) and x["near"] == pytest.approx(0.01) and x["rest"] == pytest.approx(0.02)
    assert make_cards.easier(c(near + far[:2])) is None and make_cards.easier(c([q | {"rmse": 0.02} for q in near + far])) is None and make_cards.easier({"_cases": train, "test": {}}) is None


def test_croissant_file_is_valid_and_gives_back_every_run(finished):
    pytest.importorskip("mlcroissant")
    assert "18 runs, no error, no warning" in make_cards.check_croissant(finished[0] / "dataset/croissant.json", 18)


def test_exported_model_does_not_depend_on_tunnel_rows(campaign, finished, tmp_path):
    """The app model from the training view equals the one from the full folder."""
    from m6sur import export
    home, cfg, r = finished
    export.export(home / "work/view", tmp_path / "app", tmp_path / "w", "made-up runs", [campaign[0] / "taps.csv"], "", extra_reference=0)
    a, b = (json.loads((q / "model.json").read_text()) for q in (tmp_path / "app", home / "app"))
    assert [k for k in a if a[k] != b[k]] == ["created_utc", "source"] and set(a) == set(b)     # "source" holds hashes of the folder
    e = r["test"]["tunnel"]["experiment"]["all"]                                      # the taps are the CFD formula plus 0.02
    assert e["n_taps"] == 3 * 7 * 14 and 0.015 < e["CFD - tunnel"] < 0.08


def test_grid_uncertainty_comes_from_the_table_of_the_report():
    """Only conditions whose grid study could be evaluated count; a percentage is left out where the value is close to zero."""
    row = lambda cond, q, g2, g3, u, pct: {"condition": cond, "quantity": q, "value on G2": g2, "value on G3": g3, "U95 on G2": u, "U95, %": pct, "method": ""}
    rows = [row("A", "CL", "0.25", "0.26", "0.02", "8.0"), row("A", "CD", "0.0200", "0.0185", "0.0100", "50.0"), row("A", "CMy", "-0.2", "-0.21", "0.03", "15.0"), row("A", "Cp at the taps (RMS of U95)", "", "", "0.2", ""),
            row("B", "CL", "0.0", "0.0", "0.0001", ""), row("B", "CD", "0.0100", "0.0102", "0.0100", "100.0"), row("B", "CMy", "0.0", "0.0", "0.0002", ""), row("C", "all", "", "", "", "")]
    u = make_cards.grid_u95(rows)
    assert u["n"] == 2 and list(u["at"]) == ["A", "B"] and u["cd_from"] == pytest.approx(-15) and u["cd_to"] == pytest.approx(2)
    head, table = make_cards.t_u95({"x": {"u95": u}})
    assert table == [["A", "0.2500 ± 0.0200 (8 %)", "200 ± 100 (50 %)", "-0.2000 ± 0.0300 (15 %)", "-15.0"], ["B", "close to zero", "100 ± 100 (100 %)", "close to zero", "+2.0"]] and len(head) == 5
    assert make_cards.grid_u95([]) is None and make_cards.grid_u95(rows[-1:]) is None


def test_typed_numbers_and_claims_are_refused():
    with pytest.raises(make_cards.CardError, match="numbers typed"):
        make_cards.render("The error is 0.01.", {}, {})
    with pytest.raises(make_cards.CardError, match="does not make"):
        make_cards.render("The {{x}} is excellent.", {"x": "model"}, {})
    with pytest.raises(make_cards.CardError, match="no entry"):
        make_cards.render("{{y}}", {}, {})
    assert make_cards.render("{{#if a}}A {{b|.2f}}{{else}}none{{/if}}", {"a": 1, "b": 0.123}, {}) == "A 0.12\n"


def test_made_up_taps_have_the_format_of_the_tunnel_table(campaign):
    d, _, _ = campaign
    assert len(exp.load_csv(d / "taps.csv")) == 3 * 7 * 14

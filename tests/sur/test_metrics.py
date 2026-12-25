"""Metric identities and the evaluation command on a small synthetic wing."""
import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from m6sur import data as D  # noqa: E402
from m6sur import evaluate as E  # noqa: E402
from m6sur import metrics as M  # noqa: E402

RNG = np.random.default_rng(5)
XC = np.sort(np.r_[0, RNG.uniform(0, 1, 300), 1])


def profile(shocks, x=XC, width=0.004, base=-1.2):
    return base + sum(0.5 * j * (1 + np.tanh((x - s) / width)) for s, j in shocks)


# ------------------------------------------------------------- field and calibration
def test_field_metric_identities():
    y, w = RNG.normal(size=(4, 500)), RNG.uniform(0.1, 1, 500)
    m = M.field_metrics(y, y + 0.1, w, y.mean(0))
    np.testing.assert_allclose(m["rmse"], 0.1)
    np.testing.assert_allclose(m["mae"], 0.1)
    np.testing.assert_allclose(m["bias"], 0.1)
    c = np.average(y, axis=1, weights=w)[:, None] * np.ones((1, 500))
    np.testing.assert_allclose(M.field_metrics(y, c, w)["r2"], 0, atol=1e-12)
    p = M.pooled(M.field_metrics(y, np.full_like(y, np.average(y.mean(0), weights=w)), w, y.mean(0)))
    assert p["r2"] == pytest.approx(0, abs=1e-12)
    assert M.pooled(M.field_metrics(y, np.tile(y.mean(0), (4, 1)), w, y.mean(0)))["r2_mean_field"] == pytest.approx(0, abs=1e-12)


def test_splitting_a_cell_changes_nothing():
    y, p, w = RNG.normal(size=50), RNG.normal(size=50), RNG.uniform(0.1, 1, 50)
    a = M.field_metrics(y, p, w)["rmse"]
    b = M.field_metrics(np.r_[y, y[0]], np.r_[p, p[0]], np.r_[w[0] / 2, w[1:], w[0] / 2])["rmse"]
    np.testing.assert_allclose(a, b)


def test_calibration_of_a_true_gaussian():
    s = RNG.uniform(0.5, 2, (3, 200000))
    y = s * RNG.normal(size=s.shape)
    c = M.calibration_metrics(y, np.zeros_like(y), s, np.ones(200000))
    for q in M.LEVELS:
        np.testing.assert_allclose(c[f"cov{100 * q:g}"], q, atol=0.005)
    np.testing.assert_allclose(c["z_rms"], 1, atol=0.01)
    np.testing.assert_allclose(c["whole95"], 0)
    np.testing.assert_allclose(c["crps"], s.mean(1) / np.sqrt(np.pi), rtol=0.01)      # expected CRPS of N(0, s)


def test_crps_against_integration():
    t = np.linspace(-12, 12, 200001)
    for y, m, s in ((0.3, 0.0, 1.0), (2.0, -1.0, 0.7)):
        F = 0.5 * (1 + M.erf((t - m) / s / np.sqrt(2)))
        assert M.crps_gauss(y, m, s) == pytest.approx(np.trapezoid((F - (t >= y)) ** 2, t), abs=2e-4)
    assert M.crps_gauss(1.0, 0.2, 0.0) == pytest.approx(0.8)


# ------------------------------------------------------------- shocks
def test_critical_cp():
    assert M.cp_critical(1.0) == pytest.approx(0, abs=1e-12)
    # from the tabulated sonic pressure ratio p*/p0 = 0.528282
    p = (1 + 0.2 * 0.84**2) ** -3.5
    assert M.cp_critical(0.84) == pytest.approx((0.528282 / p - 1) / (0.7 * 0.84**2), abs=1e-5)


def test_two_branches_found_at_the_right_place():
    s = M.detect_shocks(XC, profile([(0.22, 0.4), (0.51, 0.5)]), 0.84)
    assert [round(q["x_c"], 2) for q in s] == [0.51, 0.22]
    assert s[0]["rise"] == pytest.approx(0.5, abs=0.03)


def test_not_a_shock():
    assert M.detect_shocks(XC, -1 + XC, 0.84) == []                                      # gentle recompression
    assert M.detect_shocks(XC, profile([(0.5, 0.08)]), 0.84) == []                       # rise below 0.1
    assert M.detect_shocks(XC, profile([(0.5, 0.3)], base=-0.2), 0.84) == []             # subsonic ahead
    assert M.detect_shocks(XC, profile([(0.01, 0.8)]), 0.84) == []                       # nose, outside the search


def test_coarse_mesh():
    x = np.linspace(0, 1, 29)
    s = M.detect_shocks(x, profile([(0.52, 0.5)], x), 0.84)
    assert len(s) == 1 and abs(s[0]["x_c"] - 0.52) <= s[0]["spacing"]
    assert s[0]["spacing"] == pytest.approx(1 / 28)


def test_shock_pairing_missed_and_false():
    q = lambda *x: [{"x_c": v, "spacing": 0.005} for v in x]
    r = M.compare_shocks(q(0.5, 0.2), q(0.21, 0.52))                  # branches swapped in strength
    assert (r["n_missed"], r["n_false"]) == (0, 0) and r["abs_err_sum"] == pytest.approx(0.03)
    assert abs(r["main_err"]) == pytest.approx(0.29)
    r = M.compare_shocks(q(0.5), q(0.45, 0.55, 0.80))
    assert (r["n_paired"], r["n_missed"], r["n_false"]) == (1, 0, 2)
    r = M.compare_shocks(q(0.5), q(0.7))
    assert (r["n_missed"], r["n_false"]) == (1, 1) and r["score_sum"] == pytest.approx(M.MATCH_TOL)
    r = M.compare_shocks(q(0.051), q(0.045))                          # just across the border: matched
    assert (r["n_missed"], r["n_false"]) == (0, 0)
    assert M.compare_shocks([], [])["n_ref"] == 0
    assert M.shock_summary([M.compare_shocks(q(0.5), [])])["shock_score_pct"] == pytest.approx(10)


def test_nose_and_aft_split():
    q = lambda *x: [{"x_c": v, "spacing": 0.005} for v in x]
    rows = [M.compare_shocks(q(0.07, 0.50), q(0.08, 0.53)),           # both paired: 1 % at the nose, 3 % aft
            M.compare_shocks(q(0.06, 0.40), q(0.25)),                 # both missed, one false aft
            M.compare_shocks(q(0.10), q(0.09)),                       # the border belongs to aft; pair across it
            M.compare_shocks([], q(0.099))]                           # one false at the nose
    s = M.shock_summary(rows)
    assert [s[f"{k}_nose"] for k in ("n_ref", "n_missed", "n_false")] == [2, 1, 1]
    assert [s[f"{k}_aft"] for k in ("n_ref", "n_missed", "n_false")] == [3, 1, 1]
    assert s["shock_score_nose_pct"] == pytest.approx((1 + 10) / 2)
    assert s["shock_score_aft_pct"] == pytest.approx((3 + 10 + 1) / 3)
    for k in ("n_ref", "n_missed", "n_false"):
        assert s[k] == s[f"{k}_nose"] + s[f"{k}_aft"]
    assert s["shock_score_pct"] * s["n_ref"] == pytest.approx(
        s["shock_score_nose_pct"] * s["n_ref_nose"] + s["shock_score_aft_pct"] * s["n_ref_aft"])
    assert np.isnan(M.shock_summary([M.compare_shocks([], [])])["shock_score_aft_pct"])


# ------------------------------------------------------------- evaluation command
def wing_dataset(folder, location):
    """Thin swept wing with a shock that moves aft with Mach and alpha."""
    nc, ns = 40, 12
    th = 2 * np.pi * np.arange(2 * nc) / (2 * nc)
    y = np.linspace(0, D.SEMISPAN, ns)
    t, yy = np.meshgrid(th, y, indexing="ij")
    c = 0.8 - 0.3 * yy
    P = np.stack([0.5 * yy + c * (0.5 + 0.5 * np.cos(t)), yy, 0.05 * c * np.sin(t)], -1).reshape(-1, 3)
    I = np.arange(len(P)).reshape(2 * nc, ns)
    J = np.roll(I, -1, 0)
    F = np.stack([I[:, :-1], J[:, :-1], J[:, 1:], I[:, 1:]], -1).reshape(-1, 4)[:, ::-1]
    X = np.c_[RNG.uniform(0.72, 0.88, 30), RNG.uniform(1, 5, 30)]
    pts = P if location == "node" else D.face_geometry(P, F)[0]
    xc = (pts[:, 0] - 0.5 * pts[:, 1]) / (0.8 - 0.3 * pts[:, 1])
    u = (X - [0.72, 1]) / [0.16, 4]
    cp = np.stack([np.where(pts[:, 2] >= 0, profile([(0.3 + 0.15 * a + 0.2 * b, 0.7)], xc, 0.03), 0.1 * b) for a, b in u])
    np.savez(folder / "surface_mesh.npz", points=P, faces=F, location=np.array(location))
    np.save(folder / "cp.npy", cp.astype(np.float32))
    with open(folder / "cases.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "mach", "alpha_deg"])
        w.writerows([[f"c{i:02d}", *x] for i, x in enumerate(X)])
    ds = D.Dataset(folder)
    ds.assign_splits(n_test=6, n_folds=4, n_edge=2)
    with open(folder / "loads.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "CL", "CD", "CMy"])
        w.writerows([[f"c{i:02d}", *E.pressure_loads(ds, ds.Y[[i]], X[[i], 1])[0]] for i in range(30)])
    return ds


@pytest.mark.parametrize("location", ["node", "face"])
def test_evaluate_command(tmp_path, location, monkeypatch, capsys):
    monkeypatch.setattr(E, "SIZES", (10,))
    d = tmp_path / "toy"
    d.mkdir()
    ds = wing_dataset(d, location)
    # pressure loads agree with the data layer
    L = ds.loads(3)
    np.testing.assert_allclose(E.pressure_loads(ds, ds.Y[[3]], ds.X[[3], 1])[0], [L["CL"], L["CDp"], L["CMy"]], rtol=1e-6)
    args = [str(d), "--runs", str(tmp_path / "runs"), "--models", "linear,tps,podgp"]
    assert E.main(args + ["--out", str(tmp_path / "x"), "--time-limit", "0"]) == 3
    assert E.main(args + ["--out", str(tmp_path / "a")]) == 0
    s = pd.read_csv(tmp_path / "a" / "summary.csv")
    assert set(s.stage) == {"cv"} and not list((tmp_path / "runs").rglob("TEST_OPENED.json"))
    a = s[s.region == "all"]
    assert (a.n_runs == 24).all() and (a.n_ref == 24 * 7).all() and (a.rmse < 0.3).all()
    parts = s[s.region != "all"].groupby("model").n_runs.sum()
    assert (parts == 24).all()
    # a second computation from scratch gives the same tables
    args2 = [*args[:2], str(tmp_path / "runs2"), *args[3:]]
    assert E.main(args2 + ["--out", str(tmp_path / "b"), "--final"]) == 0
    for n in ("learning_curve", "modes", "shock_by_station"):
        x, y = (pd.read_csv(tmp_path / q / f"{n}.csv") for q in "ab")
        x, y = (q[q.stage == "cv"].reset_index(drop=True) if n == "shock_by_station" else q for q in (x, y))
        pd.testing.assert_frame_equal(x, y)
    t = pd.read_csv(tmp_path / "b" / "summary.csv")
    assert (t[(t.stage == "test") & (t.region == "all")].n_runs == 6).all()
    assert (tmp_path / "b" / "fig_worst_section.png").exists()
    # the test set opens once: cached results are reused, changed code is refused
    assert E.main(args2 + ["--out", str(tmp_path / "b"), "--final"]) == 0
    monkeypatch.setattr(E, "UNIT_VERSION", 99)
    with pytest.raises(SystemExit):
        E.main(args2 + ["--out", str(tmp_path / "c"), "--final"])


def test_cache_depends_on_seed_loads_and_mesh(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(E, "SIZES", (10,))
    d = tmp_path / "toy"
    d.mkdir()
    wing_dataset(d, "node")

    def run(seed, out):
        capsys.readouterr()
        assert E.main([str(d), "--runs", str(tmp_path / "r"), "--models", "linear", "--seed", str(seed), "--out", str(tmp_path / out)]) == 0
        log = capsys.readouterr().out
        return log.count("linear cv fold"), log.count("linear curve fold"), pd.read_csv(tmp_path / out / "learning_curve.csv")

    cv, curve, a = run(0, "a")
    assert cv == 4 and curve == 12
    assert run(0, "a")[:2] == (0, 0)
    n, _, b = run(1, "b")
    assert n == 4 and not a[a.stage == "curve"].rmse.equals(b[b.stage == "curve"].rmse)      # other subsets, other scores
    assert a[a.stage == "cv"].rmse.equals(b[b.stage == "cv"].rmse)                           # the folds do not change
    n, m, c = run(0, "c")
    assert (n, m) == (0, 0) and c.equals(a)                                                  # seed 1 did not replace seed 0
    t = pd.read_csv(d / "loads.csv")
    t["CL"] += 1.0
    t.to_csv(d / "loads.csv", index=False)
    assert run(0, "d")[0] == 4
    with np.load(d / "surface_mesh.npz") as z:
        q = dict(z)
    q["points"] = q["points"] * [1, 1, 1.1]
    np.savez(d / "surface_mesh.npz", **q)
    assert run(0, "e")[0] == 4
    (d / "loads.csv").unlink()
    assert run(0, "f")[0] == 4


def test_subsets_are_nested(tmp_path):
    d = tmp_path / "toy"
    d.mkdir()
    wing_dataset(d, "node")
    b = E.Bench(d, tmp_path)
    for k, fit, val in b.ds.cv():
        s = [set(b.subset(fit, n, 1)) for n in (6, 12, None)]
        assert s[0] < s[1] < s[2] == set(fit) and len(s[0]) == 6 and not s[2] & set(val)

"""Export for the browser: encoding, quantisation, stations, thinning, and a full export checked under Node."""
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from m6sur import export as E  # noqa: E402
from m6sur.data import SEMISPAN, Dataset, face_geometry  # noqa: E402

B = SEMISPAN


def wing(ni=40, nj=60):
    """Structured symmetric wing: ring of 2 ni points x nj spanwise lines, swept and tapered. Faces point outward."""
    t = 0.5 * (1 - np.cos(np.linspace(0, np.pi, ni + 1)))
    ring = np.r_[t[::-1], t[1:-1]]                                    # TE, lower side, LE, upper side
    side = np.r_[-np.ones(ni + 1), np.ones(ni - 1)]
    z = side * 0.17 * (np.sqrt(ring) - ring)
    y = np.linspace(0, B, nj)
    chord, le = 0.8 - 0.3 * y, 0.58 * y
    n = len(ring)
    P = np.stack([le + ring[:, None] * chord, np.broadcast_to(y, (n, nj)), z[:, None] * chord], -1)
    gi = np.arange(n * nj).reshape(n, nj)
    a, b = gi, np.roll(gi, -1, 0)
    F = np.stack([a[:, :-1], b[:, :-1], b[:, 1:], a[:, 1:]], -1).reshape(-1, 4)
    return P.reshape(-1, 3), F[:, ::-1], gi


def write_dataset(folder, location, n=26, flip=False, **size):
    P, F, gi = wing(**size)
    if flip:                                                          # as an OpenFOAM wall patch
        F = F[:, ::-1]
    rng = np.random.default_rng(1)
    X = np.c_[rng.uniform(0.70, 0.92, n), rng.uniform(0, 6, n)].round(4)
    Q = P if location == "node" else face_geometry(P, F)[0]
    x_c = (Q[:, 0] - 0.58 * Q[:, 1]) / (0.8 - 0.3 * Q[:, 1])
    Y = np.stack([-0.1 * a * np.sign(Q[:, 2]) * np.sqrt(np.clip(1 - x_c, 0, 1)) - 0.5 * np.exp(-((x_c - m + 0.3) / 0.1) ** 2)
                  + 0.1 * Q[:, 1] * a * m for m, a in X])
    folder.mkdir()
    np.savez(folder / "surface_mesh.npz", points=P, faces=F, location=location, grid_index=gi)
    np.save(folder / "cp.npy", Y.astype(np.float32))
    with open(folder / "cases.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "mach", "alpha_deg", "split", "status"])
        w.writerows([f"c{i:03d}", m, a, "", "converged"] for i, (m, a) in enumerate(X))
    with open(folder / "loads.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "CL", "CD", "CMy"])
        w.writerows([f"c{i:03d}", 0.08 * a * m, 0.01 + 0.001 * a**2, -0.05 * a - 0.01 * m] for i, (m, a) in enumerate(X))
    Dataset(folder).assign_splits(n_test=5, n_folds=5, n_edge=2)
    return Dataset(folder)


# ------------------------------------------------------------- arrays
@pytest.mark.parametrize("dtype", ["float32", "float64", "int16", "uint16", "uint32"])
def test_encoding_round_trip(dtype):
    a = (np.random.default_rng(0).random((7, 3)) * 1000).astype(dtype)
    d = json.loads(json.dumps(E.encode(a, dtype)))
    b = E.decode(d)
    assert d["shape"] == [7, 3] and b.dtype == np.dtype(dtype)
    np.testing.assert_array_equal(a, b)


def test_encoding_is_little_endian_row_major_and_refuses_overflow():
    assert E.encode(np.array([[1, 2], [3, 4]]).T.T, "uint16")["b64"] == "AQACAAMABAA="
    assert E.encode(np.asfortranarray([[1, 2], [3, 4]]), "uint16")["b64"] == "AQACAAMABAA="
    with pytest.raises(ValueError):
        E.encode([70000], "uint16")


def test_quantisation_error_bound():
    A = np.random.default_rng(0).normal(size=(5000, 4)) * [1e-3, 1, 50, 0]
    raw, scale = E.quantise(A)
    q = E.decode(json.loads(json.dumps(E.encode(raw, "int16", scale=scale.tolist(), offset=0))))
    err = np.abs(q - A).max(0)
    assert (err <= np.abs(A).max(0) / 65534 * (1 + 1e-9)).all()
    assert err[2] > np.abs(A[:, 2]).max() / 65534 * 0.9               # the bound is tight, so the test can fail
    assert (raw[:, 3] == 0).all()


# ------------------------------------------------------------- mesh
def linear(P):
    return 0.3 + 1.7 * P[:, 0] - 0.4 * P[:, 1] + 5 * P[:, 2]


def test_station_weights_reproduce_a_linear_field(tmp_path):
    ds = write_dataset(tmp_path / "d", "node")
    m = E.RenderMesh(ds)
    f = linear(m.points)
    for s in m.stations():
        assert s["y"] == pytest.approx(s["eta"] * B)
        assert s["chord"] == pytest.approx(0.8 - 0.3 * s["y"], abs=1e-9) and s["x_le"] == pytest.approx(0.58 * s["y"], abs=1e-9)
        for side, sign in (("upper", 1), ("lower", -1)):
            q = s[side]
            z = q["w"] * m.points[q["v0"], 2] + (1 - q["w"]) * m.points[q["v1"], 2]
            xyz = np.c_[s["x_le"] + q["x_c"] * s["chord"], np.full(len(z), s["y"]), z]
            assert (sign * z > -1e-9).all()
            np.testing.assert_allclose(q["w"] * f[q["v0"]] + (1 - q["w"]) * f[q["v1"]], linear(xyz), atol=1e-12)
            assert q["x_c"][0] == pytest.approx(0, abs=1e-9) and q["x_c"][-1] == pytest.approx(1, abs=1e-9)
            assert (np.diff(q["x_c"]) > 0).all() and len(z) == 41


@pytest.mark.parametrize("flip", [False, True])
def test_normals_point_into_the_fluid_and_agree_with_the_triangles(tmp_path, flip):
    m = E.RenderMesh(write_dataset(tmp_path / "d", "face", flip=flip))
    p = m.points
    mid = np.abs(p[:, 2]) > 0.02
    assert (m.normals[mid, 2] * np.sign(p[mid, 2]) > 0).all()
    a, b, c = (p[m.triangles[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    assert ((n * m.normals[m.triangles[:, 0]]).sum(1) > 0).mean() > 0.95


def test_face_fields_are_averaged_to_vertices(tmp_path):
    ds = write_dataset(tmp_path / "d", "face")
    m = E.RenderMesh(ds)
    np.testing.assert_allclose(m.fields(np.ones(len(ds.weights))), 1, atol=1e-12)
    inner = (m.points[:, 1] > 0.01) & (m.points[:, 1] < B - 0.01)
    assert np.abs(m.fields(ds.coords[:, 1]) - m.points[:, 1])[inner].max() < 1e-3


def test_thinning_keeps_points_and_station_values(tmp_path):
    ds = write_dataset(tmp_path / "d", "node", nj=120)
    full, m = E.RenderMesh(ds), E.RenderMesh(ds, max_vertices=80 * 50)
    assert full.lines is None and 40 < len(m.lines) <= 50 and len(m.points) == 80 * len(m.lines)
    np.testing.assert_array_equal(m.points, full.points[m.keep])
    y = np.random.default_rng(0).normal(size=len(full.points))        # rough field: only identical cuts can agree
    for s, t in zip(full.stations(), m.stations()):
        for k in ("upper", "lower"):
            np.testing.assert_allclose(t[k]["x_c"], s[k]["x_c"], atol=1e-12)
            a, b = ((q["w"] * f[q["v0"]] + (1 - q["w"]) * f[q["v1"]]) for q, f in ((s[k], y), (t[k], y[m.keep])))
            np.testing.assert_allclose(b, a, atol=1e-10)
    vol = lambda q: (q.points[q.triangles[:, 0]] * np.cross(q.points[q.triangles[:, 1]], q.points[q.triangles[:, 2]])).sum()
    assert vol(m) == pytest.approx(vol(full), rel=1e-6)               # same orientation, no hole, no overlap
    e = E.thinning_error(ds, m, ds.train_index)
    assert e["station_max"] < 1e-6 and 0 < e["surface_max"] < 0.05


def test_large_surface_without_structure_is_refused(tmp_path):
    ds = write_dataset(tmp_path / "d", "node")
    del ds.mesh["grid_index"]
    with pytest.raises(ValueError, match="structured"):
        E.RenderMesh(ds, max_vertices=1000)


# ------------------------------------------------------------- whole export
def test_sd_statement_leaves_out_a_band_that_needs_more_runs():
    cv = {"n_runs": 12, "coverage_1sd": 0.7, "coverage_1sd_worst_run": 0.3, "coverage_2sd": 0.9, "coverage_2sd_worst_run": 0.5,
          "cp_sd_rms": 0.01, "cp_rmse": 0.02, "sq_error_share_outside_2sd": 0.8}
    q = E.sd_statement({"sd_factor": 0.5, "pointwise": {"0.6827": 0.5, "0.9": 1.2, "0.95": np.inf}}, {**cv, "coverage_2sd_shock": 0.42, "coverage_2sd_steep": 0.66, "shock_runs": 5})
    assert "within 0.05 chord of a shock mean \u00b1 2 sd holds 42 % (5 runs" in q and "steepest 5 % of the surface 66 %" in q
    s = E.sd_statement({"sd_factor": 0.5, "pointwise": {"0.6827": 0.5, "0.9": 1.2, "0.95": np.inf}}, cv)
    assert "multiply sd by 2.40 for 90 %. " in s and "95 %" not in s and "inf" not in s


@pytest.mark.parametrize("location", ["face", "node"])
def test_export_and_browser_model_agree(tmp_path, location):
    ds = write_dataset(tmp_path / "d", location, flip=location == "face", ni=24, nj=30)
    Y = np.load(ds.folder / "cp.npy")
    Y[ds.test_index] = np.nan                                         # any use of the held-out runs would spread
    np.save(ds.folder / "cp.npy", Y)
    out, work = tmp_path / "out", tmp_path / "work"
    r = E.export(ds.folder, out, work, "synthetic", extra_reference=20)
    assert r["quantisation"]["used"] in ("int16", "float32") and r["n_vertices"] == 48 * 30
    m = json.loads((out / "model.json").read_text())
    assert m["dataset"] == "synthetic" and len(m["train"]) == 21 and np.isfinite(E.decode(m["modes"])).all()
    rows = list(csv.DictReader(open(out / "cases.csv")))
    assert len(rows) == 26 and all((x["surrogate_cv_rmse"] == "") == (x["split"] == "test") for x in rows)
    # what `sd` is, recomputed from the out-of-fold fields: a 68 % half-width beside the RMS error
    cv, cal, tr, z, A = m["cv"], m["calibration"], ds.train_index, np.load(work / "oof.npz"), ds.weights / ds.weights.sum()
    s = cal["sd_factor"] * np.sqrt(z["sd"][tr].astype(float) ** 2 + cal["floor"] ** 2)
    e = np.abs(Y[tr].astype(float) - z["mean"][tr])
    assert cv["cp_sd_rms"] == pytest.approx(np.sqrt((s**2 @ A).mean())) and cv["cp_rmse"] == pytest.approx(np.sqrt((e**2 @ A).mean()))
    assert cv["sq_error_share_outside_2sd"] == pytest.approx(((e**2 * (e > 2 * s)) @ A).sum() / (e**2 @ A).sum())
    assert set(cv["band_coverage"]) == set(cal["pointwise"]) and cv["band_coverage"]["0.6827"]["coverage"] == pytest.approx(cv["coverage_1sd"])
    assert {"coverage_2sd", "coverage_2sd_worst_run", "coverage_2sd_shock"} <= set(cv)                      # the page reads these three
    assert cv["coverage_1sd_steep"] == pytest.approx(cv["band_coverage"]["0.6827"]["steep_coverage"])
    assert ("at shocks" in m["notes"]) == (cv["shock_runs"] > 0) == (cv["coverage_2sd_shock"] is not None)
    assert "68 % band, not the RMS error" in m["notes"] and f"sd {cv['cp_sd_rms']:.4f}, error {cv['cp_rmse']:.4f}" in m["notes"]
    ref = json.loads((out / "reference.json").read_text())["cases"]
    assert len(ref) >= 5 and {c["inside"] for c in ref} == {True, False}
    if location == "node":                                            # the reference is the model itself
        from m6sur.podgp import PODGP
        mean, sd = PODGP().load(work / "podgp").predict([[c["mach"], c["alpha_deg"]] for c in ref])
        cal = m["calibration"]
        for c, a, s in zip(ref, mean, sd):
            np.testing.assert_allclose(E.decode(c["cp"]), a, atol=1e-6)
            np.testing.assert_allclose(E.decode(c["sd"]), cal["sd_factor"] * np.sqrt(s**2 + cal["floor"]**2), rtol=1e-6)
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed: browser half not tested")
    for extra in ([], [str(work / "reference_extra.json")]):
        p = subprocess.run([node, str(ROOT / "tools/node_parity.mjs"), str(out), *extra], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout + p.stderr

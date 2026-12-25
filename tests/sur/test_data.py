import csv
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from m6sur import data as D  # noqa: E402
from m6sur.convert_immordino import build_faces, grid_index  # noqa: E402

RNG = np.random.default_rng(1)
XC = np.c_[RNG.uniform(0.70, 0.92, 40), RNG.uniform(0, 6, 40)]


def wing(nc=25, ns=15, shift=0.0):
    """Closed-loop thin wing (no caps): loop nodes run TE, upper, LE, lower. shift breaks the mirror pairs."""
    th = 2 * np.pi * (np.arange(2 * nc) + shift) / (2 * nc)
    y = np.linspace(0, D.SEMISPAN, ns)
    t, yy = np.meshgrid(th, y, indexing="ij")
    c = 0.8 - 0.3 * yy
    P = np.stack([0.5 * yy + c * (0.5 + 0.5 * np.cos(t)), yy, 0.05 * c * np.sin(t)], -1).reshape(-1, 3)
    I = np.arange(len(P)).reshape(2 * nc, ns)
    J = np.roll(I, -1, 0)
    F = np.stack([I[:, :-1], J[:, :-1], J[:, 1:], I[:, 1:]], -1).reshape(-1, 4)[:, ::-1]
    return P, F


def field(p, a):
    return 0.3 * np.cos(3 * p[:, 0]) + a * 4 * p[:, 2] * (1 + p[:, 1])


def make(tmp, location="node", shift=0.0, tunnel=()):
    P, F = wing(shift=shift)
    pts = P if location == "node" else D.face_geometry(P, F)[0]
    np.savez(tmp / "surface_mesh.npz", points=P, faces=F, location=np.array(location))
    np.save(tmp / "cp.npy", np.stack([field(pts, a) for _, a in XC]).astype(np.float32))
    np.save(tmp / "cf.npy", np.zeros((len(XC), len(pts), 3), np.float32))
    with open(tmp / "cases.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "mach", "alpha_deg", "split", "note"])
        for i, (m, a) in enumerate(XC):
            w.writerow([f"c{i:03d}", m, a, "tunnel" if i in tunnel else "", "keep"])
    return D.Dataset(tmp)


@pytest.mark.parametrize("location", ["node", "face"])
def test_load_weights_and_orientation(tmp_path, location):
    ds = make(tmp_path, location)
    P, F = wing()
    assert ds.Y.shape == (40, len(ds.weights)) and isinstance(ds.Y, np.memmap)
    assert ds.weights.sum() == pytest.approx(D.face_geometry(P, F)[2].sum(), rel=1e-12)
    up = ds.coords[:, 2] > 0.02
    assert (ds.normals[up, 2] > 0).all()
    planform = 0.5 * np.abs(ds.area_vectors[:, 2]).sum()
    assert planform == pytest.approx((0.8 - 0.15 * D.SEMISPAN) * D.SEMISPAN, rel=0.02)


def test_triangle_faces():
    P, F = wing()
    T, _ = D.triangulate(F)
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    direct = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    assert np.allclose(D.face_geometry(P, T)[2], direct)
    assert D.node_geometry(P, T)[1].sum() == pytest.approx(direct.sum())
    assert D.node_geometry(P, F)[1].sum() == pytest.approx(direct.sum(), rel=1e-3)


def test_triangles_padded_with_minus_one():
    P, F = wing()
    T = D.triangulate(F)[0]
    padded, plain = np.c_[T, np.full(len(T), -1)], np.c_[T, T[:, 2]]             # data/grids format, repeated vertex
    for a, b in zip(D.face_geometry(P, padded) + D.node_geometry(P, padded), D.face_geometry(P, plain) + D.node_geometry(P, plain)):
        assert np.array_equal(a, b)
    assert np.array_equal(D.triangulate(padded)[0], D.triangulate(plain)[0])
    assert np.allclose(D.section_cut(P, padded, 0.5)[3], D.section_cut(P, plain, 0.5)[3])


def test_shape_mismatch_is_rejected(tmp_path):
    make(tmp_path)
    np.save(tmp_path / "cp.npy", np.zeros((40, 7), np.float32))
    with pytest.raises(ValueError):
        D.Dataset(tmp_path)


def test_splits_are_disjoint_deterministic_and_stored(tmp_path):
    ds = make(tmp_path, tunnel=(3, 7))
    ds.assign_splits(n_test=8, n_folds=10, n_edge=3)
    again = D.Dataset(tmp_path)
    assert (again.split == ds.split).all() and (again.fold == ds.fold).all()
    assert again.rows[0]["note"] == "keep"
    assert set(again.tunnel_index) == {3, 7}
    assert len(again.test_index) == 8 and len(again.train_index) == 30
    assert (again.fold[again.test_index] == -1).all() and (again.fold[again.tunnel_index] == -1).all()
    seen = []
    for _, fit, val in again.cv():
        assert not set(fit) & set(val) and len(fit) + len(val) == 30
        assert not (set(fit) | set(val)) & (set(again.test_index) | {3, 7})
        seen += list(val)
    assert sorted(seen) == sorted(again.train_index)
    with pytest.raises(RuntimeError):
        again.assign_splits()


def test_test_set_has_edge_points_and_covers_plane():
    t = D.choose_test(XC, 8, 3)
    assert D.hull_vertices(XC)[t].sum() == 3
    U = D._unit(XC)
    cover = lambda s: np.sqrt(((U[:, None] - U[s][None]) ** 2).sum(-1)).min(1).mean()
    rnd = [cover(RNG.choice(40, 8, replace=False)) for _ in range(200)]
    assert cover(t) < np.quantile(rnd, 0.1)


def test_fold_sizes_and_stratification():
    f = D.make_folds(XC, 10)
    assert np.ptp(np.bincount(f, minlength=10)) <= 1
    f4 = D.make_folds(XC, 4)
    for k in range(4):                      # each fold sees low and high values of both inputs
        assert np.ptp(XC[f4 == k], axis=0) == pytest.approx(np.ptp(XC, axis=0), rel=0.5)


def test_inside_hull():
    sq = np.array([[0.7, 0], [0.9, 0], [0.9, 6], [0.7, 6]])
    assert D.inside_hull([[0.8, 3], [0.95, 3], [0.7, 0]], sq).tolist() == [True, False, True]


@pytest.mark.parametrize("location", ["node", "face"])
def test_mirror_permutation(tmp_path, location):
    ds = make(tmp_path, location)
    assert ds.mirror.kind == "permutation"
    assert np.allclose(ds.mirror.apply(np.asarray(ds.Y[0])), field(ds.coords, -XC[0, 1]), atol=1e-5)
    assert np.allclose(ds.mirror.apply(ds.weights), ds.weights, atol=1e-12)
    v = ds.mirror.apply_vector(ds.normals)
    assert np.allclose(v, ds.normals, atol=1e-9)


def test_mirror_interpolation(tmp_path):
    ds = make(tmp_path, shift=0.3)
    assert ds.mirror.kind == "interpolation"
    y = field(ds.coords, 1.0)
    e = ds.mirror.apply(y) - field(ds.coords, -1.0)
    assert np.sqrt((e**2 * ds.weights).sum() / ds.weights.sum()) < 0.02 * y.std()
    assert ds.mirror.round_trip_rmse(y, ds.weights) < 0.04 * y.std()


def test_mirror_interpolation_does_not_extrapolate_at_the_tip():
    P, F = wing(nc=60, ns=40)
    N = D.node_geometry(P, F)[0]
    N /= np.linalg.norm(N, axis=1)[:, None]
    i = np.sort(np.random.default_rng(0).choice(len(P), 1500, replace=False))   # thinning breaks the pairs
    m = D.MirrorMap(P[i], N[i])
    free = D.MirrorMap(P[i], N[i], max_abs_weight=np.inf)
    size = lambda q: np.asarray(abs(q.matrix).sum(1)).ravel()
    far = size(free) > 1.5
    tip = P[i][:, 1] > D.SEMISPAN - 1e-9
    assert (far & tip).any() and free.n_limited == 0        # without the limit the tip edge extrapolates
    assert m.n_limited == far.sum() and size(m).max() <= 1.5 + 1e-12
    y = field(P[i], 1.0) - 1.5 * (P[i][:, 1] / D.SEMISPAN) ** 60                 # steep suction at the tip edge
    v = m.apply(y)
    assert np.allclose(m.apply(np.ones(len(i))), 1.0)
    assert np.isin(v[far], y).all()                         # limited points carry a value that exists on the mesh
    assert np.array_equal(v[~far], free.apply(y)[~far])     # all other points are unchanged


def test_mirror_kind_is_logged(caplog):
    with caplog.at_level("INFO", logger="m6sur.data"):
        P, F = wing()
        D.MirrorMap(P)
        P, F = wing(shift=0.3)
        D.MirrorMap(P, D.node_geometry(P, F)[0])
    assert [r.levelname for r in caplog.records] == ["INFO", "WARNING"]
    assert "permutation" in caplog.records[0].message and "INTERPOLATION" in caplog.records[1].message


def test_subsample(tmp_path):
    ds = make(tmp_path)
    i, w = ds.subsample(300, seed=2)
    assert len(set(i)) == 300 and w.sum() == pytest.approx(ds.weights.sum())
    assert (i == ds.subsample(300, seed=2)[0]).all()
    assert len(ds.subsample(10**9)[0]) == len(ds.weights)
    y = np.asarray(ds.Y[5], float)
    full = (y * ds.weights).sum() / ds.weights.sum()
    est = [np.average(y[j], weights=v) for j, v in (ds.subsample(300, s) for s in range(20))]
    assert np.mean(est) == pytest.approx(full, abs=0.05 * y.std())


@pytest.mark.parametrize("location,tol", [("node", 0.01), ("face", 0.06)])
def test_section_reproduces_field(tmp_path, location, tol):
    ds = make(tmp_path, location)
    s = ds.section(ds.Y[0], 0.44)
    y = 0.44 * D.SEMISPAN
    c = 0.8 - 0.3 * y
    p = np.c_[0.5 * y + c * s["x_c"], np.full(len(s["z"]), y), s["z"]]
    assert s["chord"] == pytest.approx(c, rel=0.01)
    assert np.abs(s["value"] - field(p, XC[0, 1])).max() < tol * np.ptp(ds.Y[0])


def test_loads_of_known_pressure(tmp_path):
    ds = make(tmp_path)
    ds.Y = -ds.coords[None, :, 2] * np.ones((40, 1))     # Fz = integral of z nz dA = enclosed volume
    ds.X = np.zeros((40, 2))
    y = np.linspace(0, D.SEMISPAN, 4001)
    vol = np.trapezoid(np.pi * 0.5 * 0.05 * (0.8 - 0.3 * y) ** 2, y)
    r = ds.loads(0)
    assert r["CL"] * D.S_REF == pytest.approx(vol, rel=0.02)
    assert abs(r["CDp"]) < 1e-12 and r["CMy"] < 0        # lift aft of the origin pitches the nose down


def test_immordino_topology_is_complete():
    G = grid_index()
    F, region = build_faces(G)
    assert G.shape == (499, 300) and len(F) == 499 * 299 and (region == 2).sum() == 299
    assert np.unique(F).size == 149700

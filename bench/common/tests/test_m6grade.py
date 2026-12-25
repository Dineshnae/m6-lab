# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
import io
import json
import math
import os
import pickle
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import m6grade as g  # noqa: E402

E = g.SubmissionError


# ------------------------------------------------------------ helpers: closed bodies
def quad_geometry(P):
    """P[j, i] corner points, rings closed in i. Area vectors by the right-hand rule, centres area weighted."""
    a, b = P[:-1], P[1:]
    a2, b2 = np.roll(a, -1, 1), np.roll(b, -1, 1)
    q = np.stack([a, a2, b2, b], 2).reshape(-1, 4, 3)
    m = q.mean(1)
    A, C, W = 0, 0, 0
    for k in range(4):
        u, v = q[:, k], q[:, (k + 1) % 4]
        t = 0.5 * np.cross(u - m, v - m)
        w = np.linalg.norm(t, axis=1)
        A = A + t
        C = C + w[:, None] * (m + u + v) / 3
        W = W + w
    return C / W[:, None], A


def ellipsoid(ni=160, nj=120, r=(1.0, 0.6, 0.3), c=(2.0, 0.0, 0.5)):
    th = np.linspace(0, 2 * np.pi, ni, endpoint=False)
    ph = np.linspace(-np.pi / 2, np.pi / 2, nj + 1)
    P = np.stack([np.cos(ph)[:, None] * np.cos(th), np.repeat(np.sin(ph)[:, None], ni, 1),
                  np.cos(ph)[:, None] * np.sin(th)], -1) * r + c
    C, A = quad_geometry(P)
    if (A * (C - c)).sum() < 0:
        A = -A
    return C, A


KW = dict(p_inf=1e5, q_inf=5e4, s_ref=0.75, c_ref=0.65)


# ------------------------------------------------------------ forces
def test_area_vector_and_pressure_sign():
    """Two plates: suction above and overpressure below lift the wing. Area vectors point into the fluid."""
    C = np.array([[0.5, 0, 0.01], [0.5, 0, -0.01]])
    A = np.array([[0, 0, 2.0], [0, 0, -2.0]])
    r = g.loads(C, A, np.array([1e5 - 1000, 1e5 + 500]), None, alpha_deg=0, **KW)
    assert r["CL"] == pytest.approx(1500 * 2 / (5e4 * 0.75))
    assert r["CMy"] == pytest.approx(-0.5 * 3000 / (5e4 * 0.75 * 0.65))      # lift behind the centre: nose down
    assert g.loads(C, -A, np.array([1e5 - 1000, 1e5 + 500]), None, alpha_deg=0, **KW)["CL"] < 0


def test_shear_sign():
    """Shear is the force of the fluid on the wing: a downstream vector gives drag, whichever way the face looks."""
    C = np.array([[0.5, 0, 0.1], [0.5, 0, -0.1]])
    A = np.array([[0, 0, 2.0], [0, 0, -3.0]])
    r = g.loads(C, A, np.full(2, 1e5), np.tile([100.0, 0, 0], (2, 1)), alpha_deg=0, **KW)
    assert r["CDv"] == pytest.approx(500 / (5e4 * 0.75)) and r["CDp"] == 0
    assert r["CMyv"] == pytest.approx((0.1 * 200 - 0.1 * 300) / (5e4 * 0.75 * 0.65))


def test_uniform_pressure_and_hydrostatic():
    C, A = ellipsoid()
    vol = 4 / 3 * math.pi * 1.0 * 0.6 * 0.3
    r = g.loads(C, A, np.full(len(C), 2e5), None, alpha_deg=3, **KW)
    assert abs(r["CL"]) < 1e-12 and abs(r["CD"]) < 1e-12
    p = 1e5 - 4000 * C[:, 2]                                                 # force = 4000 V along +z
    r = g.loads(C, A, p, None, alpha_deg=0, **KW)
    assert r["CL"] == pytest.approx(4000 * vol / (5e4 * 0.75), rel=2e-3)
    assert r["CMy"] == pytest.approx(-2.0 * 4000 * vol / (5e4 * 0.75 * 0.65), rel=2e-3)   # acts at x = 2
    r = g.loads(C, A, p, None, alpha_deg=0, centre=(2.0, 0, 0), **KW)
    assert abs(r["CMy"]) < 1e-9


def test_rotation_by_alpha():
    C, A = np.array([[0, 0, 0.0]]), np.array([[0, 0, 1.0]])
    r = g.loads(C, A, np.array([1e5 - 5e4]), None, alpha_deg=30, **KW)       # unit normal force
    assert r["CL"] == pytest.approx(math.cos(math.pi / 6) / 0.75)
    assert r["CD"] == pytest.approx(0.5 / 0.75)


def test_row_order_does_not_matter():
    C, A = ellipsoid(40, 30)
    rng = np.random.default_rng(1)
    p, t = 1e5 + 1e4 * rng.normal(size=len(C)), rng.normal(size=C.shape)
    k = rng.permutation(len(C))
    assert g.loads(C, A, p, t, alpha_deg=3, **KW) == g.loads(C[k], A[k], p[k], t[k], alpha_deg=3, **KW)


def test_loads_shape_errors():
    with pytest.raises(ValueError):
        g.loads(np.zeros((3, 3)), np.zeros((3, 3)), np.zeros(4), None, alpha_deg=0, **KW)


# ------------------------------------------------------------ matching
def test_match():
    C, _ = ellipsoid(40, 30)
    rng = np.random.default_rng(0)
    k = rng.permutation(len(C))
    m = g.match_faces(C[k] + 1e-6, C)
    assert m["ok"] and m["fraction"] == 1 and np.array_equal(k[m["row"]], np.arange(len(C)))
    s = C.copy()
    s[:3] = s[3]                                                            # duplicates: 4 faces lost
    m = g.match_faces(s, C)
    assert m["duplicates"] == 1 and m["row"][3] == -1 and m["fraction"] == pytest.approx(1 - 4 / len(C))
    assert not g.match_faces(C[: int(0.99 * len(C))], C)["ok"]
    m = g.match_faces(C + 1.0, C)
    assert m["fraction"] == 0 and m["stray"] == len(C)


# ------------------------------------------------------------ cuts and shocks
def wing(ni=96, nj=30, flip=False, start=0):
    """Swept tapered wing: x_le = 0.7 y, chord = 1 - 0.4 y, thin ellipse-like section with a sharp trailing edge."""
    t = np.linspace(0, 2 * np.pi, ni, endpoint=False)
    xc, zc = 0.5 * (1 + np.cos(t)), 0.06 * np.sin(t) * np.sqrt(0.5 * (1 - np.cos(t)))
    y = np.linspace(0, 1.2, nj + 1)[:, None]
    c = 1 - 0.4 * y
    P = np.stack([0.7 * y + c * xc, np.repeat(y, ni, 1), c * zc], -1)
    P = np.roll(P, start, 1)
    if flip:
        P = P[::-1]
    return quad_geometry(P)[0]


@pytest.mark.parametrize("flip,start", [(False, 0), (True, 17), (True, 48), (False, 71)])
def test_station_cut(flip, start):
    C = wing(flip=flip, start=start)
    x_c = (C[:, 0] - 0.7 * C[:, 1]) / (1 - 0.4 * C[:, 1])
    up = C[:, 2] > 0
    v = np.where(up, -1 + x_c, 0.3 * x_c)
    for eta in (0.2, 0.44, 0.65, 0.9):
        y = eta * 1.2
        r = g.station_cut(C, v, y, 96, 0.7 * y, 1 - 0.4 * y)
        assert len(r["upper"][0]) + len(r["lower"][0]) == 96 and len(r["upper"][0]) == 48
        assert np.allclose(r["upper"][1], -1 + r["upper"][0], atol=2e-3)
        assert np.allclose(r["lower"][1], 0.3 * r["lower"][0], atol=2e-3)
        assert np.all(np.diff(r["upper"][0]) >= 0) and r["upper"][0][0] < 0.01 and r["upper"][0][-1] > 0.99


def test_station_cut_errors():
    C = wing()
    with pytest.raises(ValueError):
        g.station_cut(C, C[:, 0], 5.0, 96, 0, 1)
    with pytest.raises(ValueError):
        g.station_cut(C, C[:, 0], 0.5, 97, 0, 1)


def test_shock():
    x = np.linspace(0, 1, 121)
    cp = -1.0 + 0.8 * 0.5 * (1 + np.tanh((x - 0.55) / 0.01))
    r = g.shock_position(x, cp, 0.84)
    assert r["shock"] and r["x_c"] == pytest.approx(0.55, abs=0.005)
    r = g.shock_position(x[::-1], cp[::-1], 0.84)
    assert r["x_c"] == pytest.approx(0.55, abs=0.005)
    r = g.shock_position(x, -0.8 + 0.9 * x, 0.84)                             # smooth recovery
    assert not r["shock"] and r["x_c"] is None
    r = g.shock_position(x, cp + 1.0, 0.84)                                   # jump, but subsonic ahead of it
    assert not r["shock"]
    assert g.cp_critical(1.0) == pytest.approx(0) and g.cp_critical(0.84) == pytest.approx(-0.327, abs=5e-4)


# ------------------------------------------------------------ histories
def test_history():
    n = np.arange(1000)
    s = g.history_stats(0.3 + 0.1 * np.exp(-n / 40))
    assert s["range"] < 1e-9 and s["last"] == pytest.approx(0.3)
    s = g.history_stats(0.3 + 0.001 * np.sin(2 * np.pi * n / 50))
    assert s["range"] == pytest.approx(0.002, rel=0.01) and s["drift"] < 1e-9 and s["crossings"] >= 7
    s = g.history_stats(0.3 + 1e-4 * n)
    assert s["window"] == 200 and s["drift"] == pytest.approx(0.01) and s["crossings"] == 1
    with pytest.raises(ValueError):
        g.history_stats(n[:10])


# ------------------------------------------------------------ grid convergence: reference tests of vv-method.md 11
@pytest.mark.parametrize("N,f,p,gci", [((18000, 8000, 4500), (6.063, 5.972, 5.863), 1.53, 2.2),
                                       ((18000, 4500, 980), (10.7880, 10.7250, 10.6050), 0.75, 1.1),
                                       ((18000, 4500, 980), (6.0042, 5.9624, 6.0909), 1.51, 0.5)])
def test_celik_table1(N, f, p, gci):
    r = g.celik_gci(f, [n**-0.5 for n in N])
    assert r["p"] == pytest.approx(p, abs=0.01) and 100 * r["gci"] == pytest.approx(gci, abs=0.05)


@pytest.mark.parametrize("p", [0.7, 1.4, 2.0, 3.1])
def test_order_unequal_ratios(p):
    h = [1, 4 / 3, 2]
    f = [0.3 + 0.01 * x**p for x in h]
    assert g.order3(f, h)["p"] == pytest.approx(p, abs=1e-6)
    assert g.monotone_order(f, h) == pytest.approx(p, abs=1e-6)


def test_bounded_order():
    h = [1, 1.3, 1.69]
    r = g.gci3([1 + 0.1 * x**2 for x in h], h)
    assert r["Fs"] == 1.25 and r["U"] == pytest.approx(0.125)
    r = g.gci3([1 + 0.1 * x**4 for x in h], h)
    assert r["p"] == pytest.approx(4) and r["p_used"] == 2 and r["Fs"] == 3
    r = g.gci3([1.0, 1.2, 1.1], h)
    assert r["p"] is None and r["U"] == pytest.approx(0.6)
    with pytest.raises(ValueError):
        g.gci3([1, 2, 3], h[::-1])


@pytest.mark.parametrize("f,u,p", [([3.2148, 3.2116, 3.2075, 3.2021, 3.1945], 0.36, 1.717),
                                   ([4.0957, 4.0991, 4.1015, 4.1060, 4.1099], 0.67, 0.7216)])
def test_eca_hoekstra_jbc(f, u, p):
    r = g.eca_hoekstra(f, [1.0, 1.175, 1.396, 1.660, 1.956])
    assert r["est"] == "RE" and 100 * r["U"][0] / f[0] == pytest.approx(u, abs=0.015)
    assert r["p"] == pytest.approx(p, abs=0.08)


@pytest.mark.parametrize("f,u", [([2.8074, 2.8091, 2.8476, 2.8402, 2.8504, 2.8571], 9.6),
                                 ([3.0632, 3.0708, 3.1253, 3.1482, 3.1710, 3.1901], 16.3)])
def test_eca_hoekstra_kcs(f, u):
    r = g.eca_hoekstra(f, g.grid_h([12444794, 7368997, 3432556, 1902446, 1084560, 642810]))
    assert r["Fs"] == 3 and 100 * r["U"][0] / f[0] == pytest.approx(u, abs=0.06)


def test_eca_hoekstra_exact():
    h = np.array([1, 1.3, 1.69, 2.197])
    r = g.eca_hoekstra(1 + 0.1 * h**2, h)
    assert r["p"] == pytest.approx(2, abs=1e-3) and r["U"][0] == pytest.approx(0.125, abs=1e-5)
    assert g.eca_hoekstra([1, 1, 1, 1], h)["U"].max() == 0


# ------------------------------------------------------------ scoring
def test_band_score():
    assert [g.band_score(e, 2.0) for e in (0, 2, -2, 3, 4, 9)] == [1, 1, 1, 0.5, 0, 0]
    assert g.band_score(float("nan"), 1) == 0 and g.band_score(float("inf"), 1) == 0
    with pytest.raises(ValueError):
        g.band_score(1, 0)


def test_interval_score():
    f = g.interval_score
    assert f(1.0, 0.1, 1.05, 0.2) == 1 and f(1.0, 0.1, 1.2, 0.2) == 0
    assert f(1.0, 0.3, 1.05, 0.2) == pytest.approx(0.5) and f(1.0, 0.4, 1.05, 0.2) == pytest.approx(0)
    assert f(1.0, 50, 1.05, 0.2) == 0 and f(1.0, -1, 1.0, 0.2) == 0 and f(float("nan"), 1, 1, 1) == 0


# ------------------------------------------------------------ readers
def put(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return p


@pytest.mark.parametrize("text", ["", "[1]", "{", '{"a": NaN}', '{"a": Infinity}', '{"a": 1e999}', '{"a":1,"a":2}',
                                  "[" * 100000, '{"a": %s}' % ("9" * 5000), "\xff\xfe"])
def test_json_rejects(tmp_path, text):
    with pytest.raises(E):
        g.read_json(put(tmp_path, "a.json", text.encode("latin-1")))


def test_json_ok_and_size(tmp_path):
    p = put(tmp_path, "a.json", '{"a": [1, 2.5, null, true]}')
    assert g.read_json(p) == {"a": [1, 2.5, None, True]}
    with pytest.raises(E, match="limit"):
        g.read_json(p, max_bytes=5)
    with pytest.raises(E, match="missing"):
        g.read_json(tmp_path / "none.json")
    with pytest.raises(E):
        g.read_json(tmp_path)


def test_links_and_pipes_are_refused(tmp_path):
    p = put(tmp_path, "a.json", "{}")
    os.symlink(p, tmp_path / "l.json")
    os.mkfifo(tmp_path / "f.json")
    for n in ("l.json", "f.json"):
        with pytest.raises(E):
            g.read_json(tmp_path / n)


@pytest.mark.parametrize("text", ["x,z\n1,2\n", "x,y\n1\n", "x,y\n1,a\n", "x,y\n1,nan\n", "x,y\n1,inf\n", "x,y\n",
                                  "x,y\n1,2,3\n", 'x,y\n"1,2\n', "x,y\n1,2\x00\n", "", "# only\n"])
def test_csv_rejects(tmp_path, text):
    with pytest.raises(E):
        g.read_csv(put(tmp_path, "a.csv", text), ["x", "y"])


def test_csv_ok(tmp_path):
    p = put(tmp_path, "a.csv", "# note\r\nx, y\r\n1, up\r\n-2e3, lo\r\n\r\n")
    r = g.read_csv(p, ["x", "y"], numeric=["x"])
    assert r["x"].tolist() == [1, -2000] and r["y"].tolist() == ["up", "lo"]
    with pytest.raises(E, match="rows"):
        g.read_csv(p, ["x", "y"], numeric=["x"], max_rows=1)


class Evil:
    def __reduce__(self):
        return (os.system, ("echo pwned > /tmp/m6grade_pwned",))


def test_npy(tmp_path):
    a = np.arange(6, dtype=np.float32).reshape(2, 3)
    np.save(tmp_path / "a.npy", a)
    assert np.array_equal(g.read_npy(tmp_path / "a.npy", (None, 3)), a)
    np.save(tmp_path / "f.npy", np.asfortranarray(a))
    assert np.array_equal(g.read_npy(tmp_path / "f.npy"), a)
    for bad in (np.array([Evil()], object), np.array([1j]), np.array(["x"]), np.array([np.nan])):
        np.save(tmp_path / "b.npy", bad, allow_pickle=True)
        with pytest.raises(E):
            g.read_npy(tmp_path / "b.npy")
    with pytest.raises(E, match="shape"):
        g.read_npy(tmp_path / "a.npy", (3, 3))
    with pytest.raises(E, match="limit"):
        g.read_npy(tmp_path / "a.npy", max_items=5)
    put(tmp_path, "t.npy", (tmp_path / "a.npy").read_bytes()[:-4])
    with pytest.raises(E, match="truncated"):
        g.read_npy(tmp_path / "t.npy")
    put(tmp_path, "p.npy", pickle.dumps(Evil()))
    with pytest.raises(E):
        g.read_npy(tmp_path / "p.npy")
    assert not os.path.exists("/tmp/m6grade_pwned")


def npy_bytes(shape):
    b = io.BytesIO()
    np.lib.format.write_array_header_1_0(b, {"descr": "<f8", "fortran_order": False, "shape": shape})
    return b.getvalue() + bytes(8)


@pytest.mark.parametrize("shape", [(-1, -1), (0, -5), (-1,), (0, 2**70), (0, 2**62), (1,) * 100, (True,)])
def test_npy_header_with_impossible_shape(tmp_path, shape):
    with pytest.raises(E, match="not accepted"):
        g.read_npy(put(tmp_path, "a.npy", npy_bytes(shape)))
    with zipfile.ZipFile(tmp_path / "a.npz", "w") as z:
        z.writestr("p.npy", npy_bytes(shape))
    with pytest.raises(E, match="not accepted"):
        g.read_npz(tmp_path / "a.npz", {"p": None})


def test_npy_empty_array_is_readable(tmp_path):
    assert g.read_npy(put(tmp_path, "a.npy", npy_bytes((0, 3)))).shape == (0, 3)


def test_npz(tmp_path):
    np.savez_compressed(tmp_path / "a.npz", p=np.ones(4), t=np.zeros((4, 3)))
    r = g.read_npz(tmp_path / "a.npz", {"p": (4,), "t": (4, 3)})
    assert r["t"].shape == (4, 3)
    with pytest.raises(E, match="expected"):
        g.read_npz(tmp_path / "a.npz", {"p": (4,)})
    np.savez_compressed(tmp_path / "z.npz", p=np.zeros(5_000_000))           # 40 MB from a small file
    with pytest.raises(E, match="unpacking"):
        g.read_npz(tmp_path / "z.npz", {"p": (None,)}, max_items=1000)
    with zipfile.ZipFile(tmp_path / "o.npz", "w") as z:
        z.writestr("p.npy", pickle.dumps(Evil()))
    with pytest.raises(E):
        g.read_npz(tmp_path / "o.npz", {"p": (None,)})
    with pytest.raises(E):
        g.read_npz(put(tmp_path, "x.npz", "not a zip"), {"p": (None,)})


# ------------------------------------------------------------ reward
def test_reward(tmp_path):
    d = str(tmp_path / "logs")

    def load():
        return json.load(open(d + "/reward.json"))

    g.run_grader(lambda: ({"reward": 0.5, "solved": 0, "a": float("nan")}, {"x": 1}), ("a", "b"), d)
    assert load() == {"reward": 0.5, "solved": 0, "a": 0, "b": 0, "grader_error": 0}

    def bad():
        raise E("no file")

    g.run_grader(bad, ("a",), d)
    assert load() == {"reward": 0, "solved": 0, "a": 0, "grader_error": 0}
    g.run_grader(lambda: 1 / 0, ("a",), d)
    assert load() == {"reward": 0, "solved": 0, "a": 0, "grader_error": 1}
    assert "ZeroDivisionError" in open(d + "/details.json").read()


# ------------------------------------------------------------ cross-check against the project's own post-processing
def test_against_m6lab():
    pytest.importorskip("pandas")
    vv = pytest.importorskip("m6lab.vv")
    post = pytest.importorskip("m6lab.post")
    io = pytest.importorskip("m6lab.io")
    h = [1, 1.35, 1.8]
    for f in ([0.27, 0.268, 0.262], [0.27, 0.271, 0.268], [0.017, 0.0174, 0.0183]):
        assert g.gci3(f, h)["U"] == pytest.approx(vv.gci3(f, h)["U"])
        assert g.celik_gci(f, h)["U"] == pytest.approx(vv.celik_gci(f, h)["U"])
    h4 = [1, 1.35, 1.8, 2.4]
    for f in ([0.27, 0.268, 0.264, 0.255], [0.27, 0.272, 0.269, 0.275]):
        assert np.allclose(g.eca_hoekstra(f, h4)["U"], vv.eca_hoekstra(f, h4)["U"])
    C, A = ellipsoid(40, 30)
    area = np.linalg.norm(A, axis=1)
    rng = np.random.default_rng(3)
    cp, cf = rng.normal(size=len(C)), 0.003 * rng.normal(size=C.shape)
    s = io.Surface(points=np.zeros((1, 3)), faces=np.zeros((len(C), 4), int), cell_data={"cp": cp, "cf": cf},
                   centres=C, normals=A / area[:, None], areas=area)
    a = post.forces(s, 3.06)
    b = g.loads(C, A, 1e5 + 5e4 * cp, 5e4 * cf, alpha_deg=3.06, p_inf=1e5, q_inf=5e4, s_ref=a["S_ref"],
                c_ref=a["c_ref"])
    for k in ("CL", "CD", "CMy", "CDp", "CDv", "CMyv"):
        assert a[k] == pytest.approx(b[k], rel=1e-9, abs=1e-12)
    x = np.linspace(0, 1, 121)
    cpx = -1.0 + 0.4 * (1 + np.tanh((x - 0.55) / 0.01))
    assert g.shock_position(x, cpx, 0.84)["x_c"] == pytest.approx(post.shock_position(x, cpx, 0.84)["x_c"], abs=1e-9)


def test_cut_on_a_project_grid():
    """Real wing patch of grid g1 when present: x/c and side come out right on the ring-structured surface."""
    f = Path.home() / "m6/data/grids/g1/surface.npz"
    if not f.exists():
        pytest.skip("grid g1 is not on this machine")
    z = np.load(f, allow_pickle=False)
    C, b = z["centres"], 1.196300000084
    v = np.where(z["normals"][:, 2] > 0, -1.0, 1.0)
    for eta in (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99):
        y = eta * b
        x_le, chord = y * math.tan(math.radians(30)), 0.810491484086 + (0.455914 - 0.810491484086) * eta
        r = g.station_cut(C, v, y, 72, x_le, chord)
        for side, val in (("upper", -1), ("lower", 1)):
            xc, q = r[side]
            assert len(xc) == 36 and np.allclose(q, val), (eta, side)
            assert -0.01 < xc[0] < 0.02 and 0.97 < xc[-1] < 1.01

import numpy as np
import pytest
from conftest import cp_field, sphere, wing_arrays

from m6lab import io, post, ref


def test_sphere_forces():
    s = sphere()
    assert s.areas.sum() == pytest.approx(4 * np.pi, rel=2e-3)
    assert (np.einsum("ij,ij->i", s.normals, s.centres) > 0).all()             # outward
    vol = np.einsum("i,ij,ij->", s.areas, s.normals, s.centres) / 3
    s.cell_data["cp"] = np.ones(s.n_faces)
    f = post.forces(s, 0, 1, 1)
    assert abs(f["CL"]) < 1e-12 and abs(f["CD"]) < 1e-12                       # closed body, constant p
    s.cell_data["cp"] = s.centres[:, 2]                                        # buoyancy: F = -V z
    f = post.forces(s, 0, 1, 1)
    assert f["CL"] == pytest.approx(-vol, rel=1e-12) and abs(f["CD"]) < 1e-12
    a = np.radians(30)
    f = post.forces(s, 30, 1, 1)
    assert f["CL"] == pytest.approx(-vol * np.cos(a)) and f["CD"] == pytest.approx(-vol * np.sin(a))
    assert vol == pytest.approx(4 * np.pi / 3, rel=4e-3)


def test_half_sphere_open_at_root():
    s = sphere(half=True)
    assert (np.einsum("ij,ij->i", s.normals, s.centres) > 0).all()
    s.cell_data["cp"] = np.ones(s.n_faces)
    f = post.forces(s, 3, 1, 1)
    assert abs(f["CL"]) < 1e-12 and abs(f["CD"]) < 1e-12 and abs(f["CMy"]) < 1e-12


def plate(n=10):
    """Thin two-sided unit plate, 0 <= x, y <= 1."""
    g = np.linspace(0, 1, n + 1)
    X, Y = np.meshgrid(g, g, indexing="ij")
    P = np.column_stack([X.ravel(), Y.ravel(), np.zeros(X.size)])
    i = (np.arange(n)[:, None] * (n + 1) + np.arange(n)[None]).ravel()
    F = np.column_stack([i, i + n + 1, i + n + 2, i + 1])                      # normal +z
    N = len(P)
    return io.Surface(np.r_[P, P - [0, 0, 1e-9]], np.r_[F, io._reverse(F) + N])


def test_plate_lift_drag_moment():
    s = plate()
    up = s.normals[:, 2] > 0
    s.cell_data["cp"] = np.where(up, -0.5, 0.3)
    s.cell_data["cf"] = np.tile([0.003, 0, 0], (s.n_faces, 1))
    f = post.forces(s, 5, 1, 1)
    a = np.radians(5)
    assert f["CLp"] == pytest.approx(0.8 * np.cos(a)) and f["CDp"] == pytest.approx(0.8 * np.sin(a))
    assert f["CDv"] == pytest.approx(0.006 * np.cos(a)) and f["CLv"] == pytest.approx(-0.006 * np.sin(a))
    assert f["CMy"] == pytest.approx(-0.4, abs=1e-6)       # lift aft of the centre: nose down
    f = post.forces(s, 5, 1, 1, centre=(0.5, 0, 0))
    assert f["CMy"] == pytest.approx(0, abs=1e-6)


def test_orientation_is_repaired(wing):
    P, F = wing_arrays(40, 10)
    rng = np.random.default_rng(1)
    k = rng.random(len(F)) < 0.4
    G = F.copy()
    G[k] = io._reverse(F[k])
    a, b = io.make_surface(P, F), io.make_surface(P, G)
    assert np.allclose(a.normals, b.normals)
    top = a.centres[:, 1] < 1.0
    assert (a.normals[top, 2] * a.centres[top, 2] > 0).mean() > 0.97


def test_axis_conversion_keeps_forces(wing):
    P = wing.points[:, [0, 2, 1]]                          # file with y lift, z span
    t = io.make_surface(P, wing.faces, {"cp": wing.cell_data["cp"]}, axes="y_up")
    a, b = post.forces(wing, 3), post.forces(t, 3)
    assert b["CL"] == pytest.approx(a["CL"], rel=1e-12) and b["CMy"] == pytest.approx(a["CMy"], rel=1e-12)


@pytest.mark.parametrize("station", [1, 4, 7])
@pytest.mark.parametrize("kind", ["face", "node"])
def test_section_cut(wing, station, kind):
    y = ref.STATIONS[station] * ref.B_SEMI
    s = wing
    if kind == "node":
        p = wing.points
        v = cp_field(np.clip(ref.x_over_c(p[:, 0], p[:, 1]), 0, 1), p[:, 1], np.where(p[:, 2] >= 0, 1, -1))
        s = io.Surface(p, wing.faces, {}, {"cp": v})
    sec = post.cut(s, y)
    assert sec.x_c.min() == pytest.approx(0, abs=1e-3) and sec.x_c.max() == pytest.approx(1, abs=1e-3)
    assert set(sec.surface) == {"upper", "lower"}
    assert (sec.z[sec.surface == "upper"] > -1e-9).all() and (sec.z[sec.surface == "lower"] < 1e-9).all()
    for sf, side in (("upper", 1), ("lower", -1)):
        x, v = sec.branch(sf)
        exact = cp_field(x, y, side)
        away = np.abs(x - (0.65 - 0.25 * ref.STATIONS[station])) > 0.06
        away &= (x > 0.01) & (x < 0.99)
        assert np.abs(v - exact)[away].max() < 5e-3
        assert np.sqrt(((v - exact)[x > 0.01] ** 2).mean()) < 0.02


def test_cut_on_a_grid_line(wing):
    y = float(np.unique(wing.points[:, 1])[20])
    sec = post.cut(wing, y)
    assert set(sec.surface) == {"upper", "lower"} and len(sec.value) > 300


def test_taps_shocks_cn(wing, taps):
    sec = post.cut_stations(wing)
    for method in ("x", "position"):
        v = post.at_taps(sec, taps, method)
        e = v - taps.cp.to_numpy()
        away = ~post.shock_region(taps, taps.cp, 0.8395) & (taps.tap > 1).to_numpy()
        assert np.abs(e[away]).max() < 0.02
        assert np.isfinite(v).all()
    t = post.shock_table(sec, 0.8395)
    for r in t[t.surface == "upper"].itertuples():
        assert r.x_c == pytest.approx(0.65 - 0.25 * r.eta, abs=0.01) and r.is_shock
    assert not t[t.surface == "lower"].is_shock.any()
    tt = post.shock_table_taps(taps, taps.cp, 0.8395)
    for r in tt[tt.surface == "upper"].itertuples():
        assert abs(r.x_c - (0.65 - 0.25 * r.eta)) <= r.half_width + 1e-9
    a, b = post.section_cn(taps, post.at_taps(sec, taps)), post.section_cn(taps, taps.cp)
    assert np.allclose(a.cn, b.cn, atol=0.01)
    assert (b.cn > 0).all()


def test_shifted_wing_aligned(wing, taps):
    """A foreign grid 3 mm upstream: 'aligned' gives the answers of the unshifted wing."""
    s = io.Surface(wing.points - [0.003, 0, 0], wing.faces, wing.cell_data)
    a = post.at_taps(post.cut_stations(wing), taps)
    b = post.at_taps(post.cut_stations(s, chord="aligned"), taps)
    c = post.at_taps(post.cut_stations(s), taps)
    assert np.allclose(a, b, atol=2e-4) and np.abs(a - c).max() > 0.02


def test_dense_cn_exact(wing):
    from scipy.integrate import quad
    y = 0.44 * ref.B_SEMI
    exact = quad(lambda x: float(cp_field(x, y, -1) - cp_field(x, y, 1)), 0, 1, points=[0.54], limit=200)[0]
    assert post.section_cn_dense(post.cut(wing, y)) == pytest.approx(exact, abs=4e-3)


def test_section_forces_integrate_to_wing(wing):
    """Spanwise integral of dense Cn times chord equals the normal force of the face integral."""
    ys = np.linspace(0.01, ref.B_TIP - 0.01, 60)
    cn = [post.section_cn_dense(post.cut(wing, y)) * ref.chord(y) for y in ys]
    total = np.trapezoid(np.r_[cn[0], cn, cn[-1]], np.r_[0, ys, ref.B_TIP]) / ref.S_REF
    assert total == pytest.approx(post.forces(wing, 0)["CL"], rel=5e-3)

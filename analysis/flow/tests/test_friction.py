"""Surface lines on patches where the exact line is known."""
from types import SimpleNamespace

import numpy as np
import pytest
from m6flow import friction as fr
from synthetic import case, pocket


def patch(shear, n=40, warp=0.0, size=1.0):
    """A flat square patch in the plane z = 0 with normals up, optionally with an uneven, skewed mesh."""
    u, v = np.meshgrid(np.linspace(0, 1, n + 1), np.linspace(0, 1, n + 1), indexing="ij")
    x = u + warp * np.sin(np.pi * u) * np.sin(2 * np.pi * v)
    y = v + warp * np.sin(2 * np.pi * u) * np.sin(np.pi * v)
    node = size * np.stack([x, y, 0 * x], -1)
    wall = 0.25 * (node[1:, 1:] + node[1:, :-1] + node[:-1, 1:] + node[:-1, :-1])
    return fr.WallField(SimpleNamespace(node=node, tau=shear(wall), j_tip=n, rho_w=np.ones((n, n))))


def index_of(f, p):
    """Index position of points in the plane, by Newton steps."""
    q = np.stack([p[:, 0], p[:, 1]], 1) * f.ni
    for _ in range(30):
        i, j, u, v = f._cell(q)
        n = f.node
        e1 = ((1 - v) * (n[i + 1, j] - n[i, j]) + v * (n[i + 1, j + 1] - n[i, j + 1]))[:, :2]
        e2 = ((1 - u) * (n[i, j + 1] - n[i, j]) + u * (n[i + 1, j + 1] - n[i + 1, j]))[:, :2]
        d = np.linalg.solve(np.stack([e1, e2], 2), (p[:, :2] - f.point(q)[:, :2])[..., None])[..., 0]
        q = np.clip(q + d, 0, f.ni)
    return q


def turn(w):
    return np.stack([-(w[..., 1] - 0.5), w[..., 0] - 0.5, 0 * w[..., 0]], -1)


@pytest.mark.parametrize("radius", [0.1, 0.25, 0.4])
def test_circles_stay_circles(radius):
    f = patch(turn)
    start = index_of(f, np.array([[0.5 + radius, 0.5, 0.0]]))
    err = []
    for step in (0.5, 0.25):
        line = fr.trace(f, start, step=step, max_length=2 * np.pi * radius)[0]
        p = f.point(line)
        err.append(np.abs(np.linalg.norm(p[:, :2] - 0.5, axis=1) - radius).max())
    assert err[1] < 2e-6
    assert err[0] < 1e-9 or err[1] < err[0] / 8                         # better than second order


def test_uniform_shear_gives_straight_lines_on_a_skewed_mesh():
    """The mesh lines bend at every face edge. Steps across the edges would leave the straight line by 0.2 mm here."""
    d = np.array([0.8, 0.6, 0.0])
    f = patch(lambda w: np.broadcast_to(3e-3 * d, w.shape).copy(), warp=0.06)
    seeds = np.array([[0.1, 0.2, 0], [0.3, 0.1, 0], [0.15, 0.25, 0]])
    for s, line in zip(seeds, fr.trace(f, index_of(f, seeds))):
        r = f.point(line) - s
        assert np.abs(r[:, 0] * d[1] - r[:, 1] * d[0]).max() < 1e-6     # distance from the straight line
        assert (np.diff(r @ d) > 0).all()                               # runs with the shear
        end = f.point(line[-1:])[0]
        assert min(abs(end[0] - 1), abs(end[1] - 1)) < 1e-6             # ends on the edge of the patch


def roof(height, tau, n=20):
    """Two flat halves that meet in a ridge at y = 0.5, with constant shear."""
    u, v = np.meshgrid(np.linspace(0, 1, n + 1), np.linspace(0, 1, n + 1), indexing="ij")
    node = np.stack([u, v, height * (1 - 2 * np.abs(v - 0.5))], -1)
    return fr.WallField(SimpleNamespace(node=node, tau=np.broadcast_to(np.array(tau, float), (n, n, 3)).copy(), j_tip=n,
                                        rho_w=np.ones((n, n))))


@pytest.mark.parametrize("height,ends_at_ridge", [(0.05, False), (0.2, True)])
def test_a_line_that_both_faces_send_to_an_edge(height, ends_at_ridge):
    """The shear points up and out of the ridge: on both halves the line runs to the ridge. Where the fold is gentle
    (11 degrees) it goes on along the ridge, at a sharp fold (44 degrees) it ends there."""
    f = roof(height, [1.0, 0.0, 8.0])
    for eta in (5.0, 15.0):
        q = fr.trace(f, np.array([[2.0, eta]]))[0]
        p = f.point(q)
        on = np.abs(p[:, 1] - 0.5) < 1e-9
        assert on.any() and len(q) < 200
        if ends_at_ridge:
            assert on.sum() == 1 and on[-1] and p[-1, 0] < 0.9
        else:
            assert p[-1, 0] == pytest.approx(1.0) and on[np.argmax(on):].all()


def test_a_gentle_ridge_is_crossed():
    f = roof(0.05, [1.0, 0.5, 0.0])
    p = f.point(fr.trace(f, np.array([[2.0, 5.0]]))[0])
    assert p[0, 1] == 0.25 and p[-1, 1] > 0.6 and p[-1, 0] == pytest.approx(1.0)


def test_lines_end_at_a_point_without_shear():
    """A sink with rotation: every line spirals into the middle and must stop there."""
    f = patch(lambda w: turn(w) - 0.5 * (w - 0.5) * [1.0, 1.0, 0.0], warp=0.03)
    for q in fr.trace(f, index_of(f, np.array([[0.9, 0.5, 0], [0.2, 0.3, 0], [0.5, 0.512, 0]])), max_length=5.0):
        assert len(q) < 1500 and np.linalg.norm(f.point(q[-1:])[0, :2] - 0.5) < 0.03


@pytest.mark.parametrize("sign", [1, -1])
def test_a_line_that_attracts_its_neighbours(sign):
    """Separation line (sign 1) or, traced upstream, attachment line at y = 0.513: neighbours approach it as
    exp(-300 s), too fast for steps of a quarter of a face. They must not swing across it, and must not leave it."""
    f = patch(lambda w: sign * np.stack([np.ones(w.shape[:2]), -300 * (w[..., 1] - 0.513), 0 * w[..., 0]], -1), n=8)
    for y0 in (0.6, 0.513 + 1e-7):
        q = fr.trace(f, index_of(f, np.array([[0.01, y0, 0.0]])), sign)[0]
        p = f.point(q)
        assert p[-1, 0] == pytest.approx(1.0) and len(q) < 600
        y = 8 * (p[:, 1] - 0.513)                                       # in faces
        assert y.min() > -1e-3 and np.diff(y).max() < 1e-3 and abs(y[-1]) < 1e-5


def test_across_the_pole_and_the_seam():
    """A flat disc with a polar mesh, closed like the rounded tip: with uniform shear every line is straight."""
    ni, nj = 24, 10
    t, r = 2 * np.pi * np.arange(ni + 1) / ni, 1 - np.arange(nj + 1) / nj
    node = np.stack([np.outer(np.cos(t), r), np.outer(np.sin(t), r), np.zeros((ni + 1, nj + 1))], -1)
    node[-1] = node[0]
    f = fr.WallField(SimpleNamespace(node=node, tau=np.broadcast_to([1.0, 0.0, 0.0], (ni, nj, 3)).copy(), j_tip=0,
                                     rho_w=np.ones((ni, nj))))
    # the first one meets the pole on a mesh line, the others pass it at 1e-4 and at 0.3
    seeds = np.array([[12.0, 2.0], [12 - np.arctan2(1e-4, 0.8) * ni / (2 * np.pi), 2.0], [10.5, 2.0]])
    for s, q in zip(seeds, fr.trace(f, seeds)):
        p = f.point(q)
        assert np.ptp(p[:, 1]) < 1e-7 and (np.diff(p[:, 0]) > -1e-9).all()
        assert p[-1, 0] > 0.9 and np.linalg.norm(p[-1, :2]) > 0.98      # it leaves the disc on the other side


def test_along_the_outer_edge_of_the_tip():
    """Uniform shear along x on the closed wing: over the rounded tip, past the pole, to the trailing edge."""
    c = case(pocket(), nk=8, shear=lambda w: np.broadcast_to([3e-3, 0.0, 0.0], w.shape).copy())
    f = fr.WallField(c)
    q = fr.trace(f, np.array([[48.0, 22.0]]))[0]
    p = f.point(q)
    assert np.abs(p[:, 2]).max() < 2e-4 and (np.diff(p[:, 0]) > -1e-9).all()
    assert q[:, 1].max() > f.nj - 0.3 and p[-1, 0] == pytest.approx(1.1466, abs=1e-4)


def test_shear_out_of_the_plane_is_projected():
    f = patch(lambda w: np.broadcast_to([1.0, 0.0, 5.0], w.shape).copy())
    p = f.point(fr.trace(f, np.array([[4.0, 20.3]]))[0])
    assert np.ptp(p[:, 1]) < 1e-9 and np.ptp(p[:, 2]) < 1e-12


@pytest.mark.parametrize("shear", [lambda w: np.broadcast_to([1e-3, 2e-4, 0.0], w.shape).copy(), turn])
def test_even_spacing(shear):
    """No place is farther than `sep` from a line, and no two lines come closer than 0.55 `sep`."""
    from checks_data import dense
    from scipy.spatial import cKDTree
    f, sep = patch(shear), 0.04
    P = [dense(f.point(q), 0.002) for q in fr.Placer(f, sep).fill(index_of(f, np.array([[0.5, 0.7, 0.0]])))]
    g = np.stack(np.meshgrid(np.linspace(0, 1, 60), np.linspace(0, 1, 60)), -1).reshape(-1, 2)
    corner = np.linalg.norm(np.abs(g - 0.5) - 0.5, axis=1) < 0.12       # lines shorter than 2.5 sep are not drawn
    d = cKDTree(np.concatenate(P)).query(np.c_[g, 0 * g[:, 0]][~corner])[0]
    assert np.percentile(d, 99) < 1.05 * sep and d.max() < 1.6 * sep
    for a in range(len(P)):
        rest = np.concatenate([P[b] for b in range(len(P)) if b != a])
        assert cKDTree(rest).query(P[a])[0].min() > 0.5 * sep


def test_lines_round_the_tip_of_a_closed_wing():
    """Uniform flow along x: on the straight wing the shear along the surface runs from the nose to the trailing edge."""
    c = case(pocket(), nk=24, shear=lambda w: np.broadcast_to([3e-3, 0.0, 0.0], w.shape).copy())
    f = fr.WallField(c)
    seeds = fr.first_seeds(f, 0.05)
    lines, at = fr.both_ways(f, seeds)
    for q in lines:
        p = f.point(q)
        # near the nose of a line the direction is a small part of the shear; it still must not run upstream
        assert (np.diff(p[:, 0]) > -1e-6).all()
        assert p[-1, 0] - p[0, 0] > 0.9 * (0.81 * (1 - p[0, 1] / 2.7345))
    n = f.normal(np.array([[72.0, 5.0], [24.0, 5.0], [48.0, 5.0], [10.0, 23.9]]))
    assert n[0, 2] > 0.9 and n[1, 2] < -0.9 and n[2, 0] < -0.8 and n[3, 1] > 0.9     # out of the wing


def test_time_and_lift():
    f = patch(lambda w: np.broadcast_to([4e-3, 0.0, 0.0], w.shape).copy())
    p, cf, t, s = fr.finish(f, fr.trace(f, np.array([[0.0, 20.0]]))[0])
    np.testing.assert_allclose(p[:, 2], fr.LIFT, atol=1e-12)
    np.testing.assert_allclose(cf, 4e-3, rtol=1e-12)
    assert t[0] == 0 and s[-1] == pytest.approx(1.0)
    assert t[-1] == pytest.approx(1.0 / fr.C_REF / (fr.SPEED * np.sqrt(4e-3 / 2)))      # length / speed


def test_thinning_stays_within_the_tolerance():
    a = np.linspace(0, 3, 4000)
    p = np.stack([np.cos(a), np.sin(a), 0.1 * a], 1)
    c = np.sin(5 * a)
    k = fr.thin(p, (c,), 1e-3, (0.02,))
    assert k[0] == 0 and k[-1] == len(p) - 1 and len(k) < 200
    q = np.stack([np.interp(a, a[k], p[k, d]) for d in range(3)], 1)
    assert np.linalg.norm(q - p, axis=1).max() < 2.5e-3 and np.abs(np.interp(a, a[k], c[k]) - c).max() < 0.03

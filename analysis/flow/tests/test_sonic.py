"""The sonic surface of flows whose Mach number is known everywhere.

Distances are given in cells: from values at cell centres the place of a shock is known to a part of a cell only.
"""
import numpy as np
import pytest
from checks_data import cell_size, distance, exact_points, to_exact, wall_distance
from m6flow import checks, sonic
from m6flow.case import cp_critical, pad, sample
from synthetic import case, pocket


@pytest.fixture(scope="module")
def result():
    f = pocket()
    c = case(f)
    return f, c, sonic.surface(c)


def test_every_part_of_the_exact_surface_is_there(result):
    f, c, s = result
    p = exact_points(f, [-0.1, 0.02, 0.0], [1.4, 1.25, 0.5])
    p = p[wall_distance(p) > 0.004]                                     # the layer is 1.5 mm thick
    assert len(p) > 1500
    d = distance(p, s[0], s[1]) / cell_size(c, p)
    assert np.median(d) < 0.25 and np.percentile(d, 95) < 0.5 and d.max() < 1.5


def test_nothing_is_added(result):
    f, c, s = result
    d = to_exact(f, s[0]) / cell_size(c, s[0])
    assert np.isnan(d).mean() < 0.01
    assert np.nanmedian(d) < 0.25 and np.nanpercentile(d, 95) < 0.5


def test_no_steps_at_a_shock_thinner_than_a_cell(result):
    """The shock is 4 mm thick, the cells are 20 to 30 mm long and up to 100 mm wide. A plain contour shows steps."""
    f, c, s = result
    P = s[0]
    rear = (P[:, 2] > 0.06) & (P[:, 2] < 0.16) & (P[:, 0] > 0.45 + 0.35 * P[:, 1]) & (P[:, 1] > 0.2) & (P[:, 1] < 0.95)
    assert rear.sum() > 200
    x = P[rear, 0] - 0.35 * P[rear, 1]                                  # constant on the exact shock plane
    chordwise = np.linalg.norm(c.X[70, 8, 40] - c.X[69, 8, 40])
    assert np.std(x) < 0.25 * chordwise
    assert abs(np.median(x) - 0.55) < 0.35 * chordwise


def test_boundary_layer_is_left_out(result):
    f, c, s = result
    h = sample(pad(c.height), s[4]["v"])                                # along the grid lines, which are not normal to the nose
    fast = c.M.max(2) > 1.15
    m = c.M[fast]
    sheet = c.height[fast][np.arange(len(m)), (m > 1).argmax(1)].max()  # Mach 1 inside the layer
    assert h.min() > 1.2 * sheet
    assert wall_distance(s[0]).min() > 0.0005                           # nowhere in the wing
    assert len(np.unique(s[1])) == len(s[0]) and len(s[1]) <= 25000


def test_foot_meets_the_critical_wall_pressure(result):
    f, c, s = result
    r = checks.sonic_checks(c, s, raw=False)
    assert r["foot_to_critical_pressure_rear_cells"]["max"] < 1.0
    assert r["crossings_to_surface_cells"]["median"] < 0.1


def test_pressure_on_the_surface_is_critical(result):
    """No loss of total pressure outside the layer in this flow, so Cp on the surface is the critical one."""
    f, c, s = result
    assert np.median(np.abs(s[2] - cp_critical(0.84))) < 1e-3


def test_triangles_turn_the_same_way(result):
    """Seen from the subsonic side the corners run anticlockwise: normals point to lower Mach numbers."""
    f, c, s = result
    P, T = s[0], s[1]
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    g = P[T].mean(1)
    u = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    assert (f(g + 2e-3 * u) < f(g - 2e-3 * u)).mean() > 0.97


def test_subsonic_flow_has_no_surface():
    assert sonic.surface(case(lambda x: 0.6 + 0 * x[:, 0], nk=40)) is None


def test_decimation_keeps_the_surface(result):
    f, c, s = result
    r = sonic.surface(c, max_triangles=3000)
    assert len(r[1]) <= 3000
    assert np.nanmedian(1e3 * to_exact(f, r[0])) < 4.0


# ---- a smooth pocket that reaches beyond the tip, across the axis of the grid (which starts at y = 1.216 m)
def egg(x):
    r = ((x[:, 0] - 0.86) / 0.42) ** 2 + ((x[:, 1] - 0.95) / 0.62) ** 2 + ((x[:, 2] - 0.03) / 0.26) ** 2
    return 1.0 + 0.35 * np.tanh(1.2 * (1 - r))


@pytest.fixture(scope="module")
def over_the_tip():
    c = case(egg, nk=70)
    return c, sonic.surface(c)


def test_smooth_across_the_tip_axis(over_the_tip):
    c, s = over_the_tip
    P, T = s[0], s[1]
    d = to_exact(egg, P) / cell_size(c, P)
    beyond = P[:, 1] > 1.3
    assert beyond.sum() > 300 and np.nanmedian(d[beyond]) < 0.1 and np.nanmax(d[beyond]) < 0.5
    # directions of the triangles near the axis against the exact normals
    a, b, e = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    n, g = np.cross(b - a, e - a), (a + b + e) / 3
    area = 0.5 * np.linalg.norm(n, axis=1)
    near = (g[:, 1] > 1.3) & (np.hypot(g[:, 0] - 0.927, g[:, 2]) < 0.10) & (area > 1e-9)
    exact = -np.stack([egg(g + v) - egg(g - v) for v in 1e-4 * np.eye(3)], 1)
    cos = (n * exact).sum(1) / np.maximum(2 * area * np.linalg.norm(exact, axis=1), 1e-30)
    assert near.sum() > 100
    angle = np.degrees(np.arccos(np.clip(cos[near], -1, 1)))
    assert np.average(angle, weights=area[near]) < 6.0 and np.percentile(angle, 95) < 20.0


def test_no_seam_in_the_wake_or_on_the_axis(over_the_tip):
    """Every edge belongs to two triangles, except where the surface is cut at the symmetry plane or at the wing."""
    c, s = over_the_tip
    P, T = s[0], s[1]
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    u, m = np.unique(e, axis=0, return_counts=True)
    mid = P[u[m == 1]].mean(1)
    inner = c.X[0, 0, 0, 1]
    assert (m <= 2).all() and ((wall_distance(mid) > 0.01) & (mid[:, 1] > 0.5 * inner)).sum() == 0

"""Streamlines in a flow with exact helices, by both methods."""
import numpy as np
import pytest
from m6flow import stats, vortex
from synthetic import case, pocket

SPIN, AXIS = 6.0, np.array([1.17, 0.03])                                # turns 6 rad per metre round the line y, z = AXIS


def helix(x):
    return np.stack([np.ones(len(x)), -SPIN * (x[:, 2] - AXIS[1]), SPIN * (x[:, 1] - AXIS[0])], 1)


@pytest.fixture(scope="module")
def flow():
    c = case(pocket(), nk=70, far=8.0, velocity=helix)
    return c, vortex.block(c, 66)


def exact(seed, x):
    r, a = np.hypot(*(seed[1:] - AXIS)), np.arctan2(seed[2] - AXIS[1], seed[1] - AXIS[0])
    a = a + SPIN * (x - seed[0])
    return np.array([x, AXIS[0] + r * np.cos(a), AXIS[1] + r * np.sin(a)])


SEEDS = np.array([[1.30, 1.17 + 0.02, 0.03], [1.30, 1.17, 0.03 + 0.05], [1.30, 1.17 - 0.04, 0.03 - 0.03], [1.30, 1.17, 0.03]])


def test_vtk_lines_are_the_exact_helices(flow):
    c, g = flow
    lines = vortex.stream(g, SEEDS, 1.25, 1.9)
    assert len(lines) == len(SEEDS)
    for s, (p, v, t) in zip(SEEDS, lines):
        assert p[0, 0] == pytest.approx(1.25, abs=1e-9) and p[-1, 0] == pytest.approx(1.9, abs=1e-9)
        assert t[0] == 0 and (np.diff(t) > 0).all()
        assert t[-1] == pytest.approx(0.65 / vortex.C_REF, rel=1e-3)                       # unit speed along x
        want = np.array([exact(s, x) for x in p[:, 0]])
        assert np.linalg.norm(p - want, axis=1).max() < 5e-4


@pytest.mark.parametrize("x_end,side", [(1.9, 1), (1.25, -1)])
def test_own_integrator_gives_the_same_ends(flow, x_end, side):
    c, g = flow
    p, t = vortex.march(c, 66, SEEDS, side, x_end)
    want = np.array([exact(s, x_end) for s in SEEDS])
    assert np.linalg.norm(p - want, axis=1).max() < 5e-4
    np.testing.assert_allclose(t, abs(x_end - 1.30) / vortex.C_REF, rtol=5e-3)


def test_a_line_that_runs_into_the_wing_ends_there():
    """Straight flow along x: the line aimed at the nose ends, those beside it in the same call are not affected."""
    c = case(pocket(), nk=70, far=8.0, velocity=lambda x: np.tile([1.0, 0.0, 0.0], (len(x), 1)))
    nose, y = c.wall[c.shape[0] // 2, 5], c.wall[c.shape[0] // 2, 5, 1]
    seeds = np.array([[nose[0] - 0.05, y, 0.25], [nose[0] - 0.05, y, 0.0], [nose[0] - 0.05, y, -0.25]])
    p, t = vortex.march(c, 66, seeds, 1, nose[0] + 0.1)
    assert np.isnan(p[1]).all()
    np.testing.assert_allclose(p[[0, 2]], seeds[[0, 2]] + [0.15, 0, 0], atol=1e-9)
    np.testing.assert_allclose(t[[0, 2]], 0.15 / vortex.C_REF, rtol=1e-9)


def test_the_loss_one_chord_behind_belongs_to_the_vortex():
    """The vortex climbs 0.25 m per metre: one root chord behind the tip it lies 0.2 m above it. The core has lost 20 %."""
    te, climb = vortex.tip_edge(), 0.25
    off = lambda x: np.stack([x[:, 1] - te[1], x[:, 2] - climb * (x[:, 0] - te[0])], 1)                   # from the axis
    c = case(pocket(), nk=70, far=8.0,
             velocity=lambda x: np.stack([np.ones(len(x)), -SPIN * off(x)[:, 1], climb + SPIN * off(x)[:, 0]], 1))
    c.p0r[...] = 1 - 0.2 * np.exp(-((off(c.X.reshape(-1, 3)) / 0.3) ** 2).sum(1)).reshape(c.shape)
    g = vortex.block(c, 66)
    wake = vortex.stream(g, vortex.rings(te + [0.01, 0.0, 0.01 * climb]), te[0] - 0.1, te[0] + vortex.C_ROOT)
    s, meaning = stats.numbers(c, None, g, wake)
    assert s["p0_core_one_chord"] == pytest.approx(0.8, abs=0.01) and "p0_core_one_chord" in meaning


def test_a_vortex_outside_the_window_is_refused():
    """Lamb-Oseen vortices of 40 mm radius, the axis along x: 20 mm above the tip it is found, 150 mm above it refused."""
    te = vortex.tip_edge()

    def flow(height):
        def velocity(x):
            y, z = x[:, 1] - te[1], x[:, 2] - height
            q = np.maximum((y * y + z * z) / 0.04**2, 1e-12)
            w = -np.expm1(-q) / q
            return np.stack([np.ones(len(x)), -w * z, w * y], 1)
        return vortex.block(case(pocket(), nk=70, far=8.0, velocity=velocity), 66)

    centre = vortex.core(flow(0.02), te[0] + 0.05)[0]
    assert np.linalg.norm(centre - te - [0.05, 0.0, 0.02]) < 0.01
    with pytest.raises(SystemExit, match="window"):
        vortex.core(flow(0.15), te[0] + 0.05)


def test_rings_lie_round_the_centre():
    c = np.array([1.15, 1.19, 0.01])
    r = vortex.rings(c)
    assert 30 <= len(r) <= 60 and np.ptp(r[:, 0]) == 0
    assert np.linalg.norm(r - c, axis=1).max() == pytest.approx(0.032)

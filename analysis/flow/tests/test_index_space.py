"""Padding and sampling of the block, and the reader on a real case if one is on this machine."""
from pathlib import Path

import numpy as np
import pytest
from m6flow import case as mc
from synthetic import case, pocket


@pytest.fixture(scope="module")
def c():
    return case(pocket(), nk=24)


def symmetry_plane(c):
    """Where the grid lines of the first cells meet y = 0: the middle of the wall edges there, 5 micrometres off the wall."""
    n = c.node[:, 0]
    m = 0.5 * (n[1:] + n[:-1])
    a, b = c.X[:, 0, 0], c.X[:, 1, 0]
    assert np.abs((a - (b - a) * (a[:, 1:2] / (b - a)[:, 1:2])) - m).max() < 1.1e-5
    p = a - (b - a) * (a[:, 1:2] / (b - a)[:, 1:2])
    return np.concatenate([p, p[:1]])


def test_block_is_closed(c):
    X = mc.pad_points(c.X)
    ni, nj, nk = c.shape
    assert X.shape == (ni + 1, nj + 2, nk, 3)
    np.testing.assert_allclose(X[-1], X[0], atol=1e-12)                                    # wake
    np.testing.assert_allclose(0.5 * (X[:, 0] + X[:, 1])[:, 0], symmetry_plane(c), atol=1e-6)     # y = 0, on the swept wing
    np.testing.assert_allclose(mc.pad(c.U, True)[:, 0] * [1, -1, 1], mc.pad(c.U)[:, 1])    # mirror image of the flow
    assert np.ptp(X[:, -1], axis=0).max() < 1e-12                                          # one point per pole layer


def test_sampling_is_exact_for_linear_data_and_at_the_data(c):
    i, j, k = np.indices((8, 7, 6)).astype(float)
    a = 2.0 + 0.5 * i - 1.5 * j + 0.25 * k
    q = np.random.default_rng(1).uniform([0, 0, 0], [7, 6, 5], (200, 3))
    exact = 2.0 + q @ [0.5, -1.5, 0.25]
    np.testing.assert_allclose(mc.sample(a, q, 1), exact, atol=1e-12)
    inner = (q[:, 0] > 1) & (q[:, 0] < 6)                                                  # index i closes on itself
    np.testing.assert_allclose(mc.sample(a, q[inner], 3), exact[inner], atol=1e-12)
    M = mc.pad(c.M)
    at = np.random.default_rng(2).integers([0, 0, 0], M.shape, (300, 3))
    np.testing.assert_allclose(mc.sample(M, at, 3), M[tuple(at.T)], atol=1e-12)


def test_planform_and_critical_pressure(c):
    assert c.j_tip == 16
    assert mc.x_over_c(mc.x_le(0.7) + 0.3 * mc.chord(0.7), 0.7) == pytest.approx(0.3)
    assert mc.cp_critical(0.84) == pytest.approx(-0.32689, abs=1e-5)                       # 2.024619 (0.950933^3.5 - 1)


REAL = Path("~/m6/runs/campaign/hisa_g1_m08400_a0306_nasa").expanduser()


@pytest.mark.skipif(not (REAL / "run_summary.json").exists(), reason="the case is not on this machine")
def test_reader_on_a_real_case():
    c = mc.load(REAL)
    assert c.status == "converged" and c.M.size == c.n_cells
    assert c.checks["wall_shear_sign"] == -1.0                                             # OpenFOAM's sign in this solver
    assert c.checks["cos_shear_to_first_cell_velocity"]["p1"] > 0.99
    assert c.checks["first_cell_shear_over_wall_shear"]["median"] == pytest.approx(1.0, abs=2e-3)
    np.testing.assert_allclose(c.node[0], c.node[-1])                                      # closed trailing edge
    np.testing.assert_allclose(c.node[0, -1], [0.92739, 1.216746, 0], atol=1e-4)           # pole of the rounded tip


@pytest.mark.parametrize("name", ["hidden/runs/x", "x"])
def test_reader_refuses(tmp_path, name):
    import json
    d = tmp_path / name
    d.mkdir(parents=True)
    (d / "conditions.json").write_text(json.dumps({"grid_id": "s35_r1" if name == "x" else "g2", "condition": {}}))
    with pytest.raises(SystemExit, match="refused"):
        mc.load(d)

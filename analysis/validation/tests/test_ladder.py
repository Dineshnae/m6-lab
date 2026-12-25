"""Grid ladders with a known order and a known value at zero cell size."""
import numpy as np
import pytest
from m6lab import vv

from m6val import ladder

N4 = [2430000, 958320, 368640, 155520]
N3 = N4[1:]


@pytest.mark.parametrize("p", [1.0, 2.0])
def test_four_grids_known_order(p):
    h = vv.grid_size(N4)
    r = ladder.scalar(0.27 + 0.01 * h**p, N4)
    assert r["p"] == pytest.approx(p, abs=2e-3) and r["reliable_order"] and r["est"] == "RE"
    assert r["extrapolated"] == pytest.approx(0.27, abs=1e-6)
    assert r["U95"][0] == pytest.approx(1.25 * 0.01, rel=1e-3)                 # Fs times the error of the finest grid
    assert r["U95"][3] == pytest.approx(1.25 * 0.01 * h[3] ** p, rel=1e-3)
    assert r["U95_percent"][0] == pytest.approx(100 * r["U95"][0] / r["values"][0])
    assert r["celik"]["valid"] and r["celik"]["p"] == pytest.approx(p, abs=1e-3)
    assert ladder.order_text(r) == f"{p:.2f}"


def test_no_order_is_not_claimed():
    r = ladder.scalar([0.270, 0.272, 0.269, 0.275], N4)
    assert not r["reliable_order"] and ladder.order_text(r) in ("none reliable", "none found")
    assert r["U95"][0] > 0
    assert not r["celik"]["valid"] and r["celik"]["p"] is None and r["celik"]["gci"] is None


def test_three_grids_have_an_uncertainty_on_every_grid():
    h = vv.grid_size(N3)
    f = 0.27 + 0.01 * h**2
    r = ladder.scalar(f, N3)
    assert r["extrapolated"] == pytest.approx(0.27, abs=1e-9)
    assert np.allclose(r["U95"], 1.25 * np.abs(f - 0.27))
    assert r["U95"][0] == pytest.approx(vv.gci3(f, h)["U"])                    # agrees with the library on the finest grid
    assert ladder.order_text(r) == "2.00 (three grids)"


def test_three_grids_without_order_use_three_times_the_range():
    r = ladder.scalar([0.270, 0.272, 0.269], N3)
    assert r["extrapolated"] is None and np.allclose(r["U95"], 3 * 0.003)


def test_two_grids_give_no_uncertainty():
    r = ladder.scalar([0.27, 0.28], N3[:2])
    assert r["U95"] == [None, None] and r["extrapolated"] is None


def test_taps_match_the_library():
    h = vv.grid_size(N4)
    rng = np.random.default_rng(3)
    F = [0.1 + c * h**2 + 2e-3 * rng.standard_normal(4) for c in np.linspace(0.005, 0.05, 6)]
    t = ladder.taps(np.array(F).T, N4)
    for j, f in enumerate(F):
        e = vv.eca_hoekstra(f, h)
        assert np.allclose(t["U"][:, j], e["U"]) and t["reliable"][j] == e["reliable_order"]
    assert sum(t["branch_count"].values()) == 6
    t3 = ladder.taps(np.array(F).T[1:], N3)
    assert t3["U"].shape == (3, 6) and np.isfinite(t3["U"]).all()


def test_rule_is_named_in_words_with_its_factor():
    h = vv.grid_size(N3)
    text = lambda f, n=N3: ladder.rule_text(ladder.scalar(f, n))
    assert text(0.27 + 0.01 * h**2) == "order within 10 % of 2, factor 1.25"
    assert text(0.27 + 0.01 * h**1) == "order more than 10 % from 2, factor 3"
    assert text([0.270, 0.272, 0.269]) == "no order; 3 x range, a precautionary bound"
    assert text(0.27 + 0.01 * vv.grid_size(N4) ** 2, N4) == "power law with fitted order, factor 1.25"
    assert text([0.27, 0.28], N3[:2]) is None

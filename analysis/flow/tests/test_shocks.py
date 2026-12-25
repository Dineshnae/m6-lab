"""Shock positions of made-up pressure rows."""
import numpy as np
import pytest
from m6flow import shocks


def row(places, n=48, kink=0.0):
    """Wall pressure with a smooth nose and one steep rise at each (x/c, height)."""
    x = 0.5 * (1 - np.cos(np.linspace(0.02, np.pi - 0.02, n)))
    cp = -1.2 + 0.9 * np.exp(-x / 0.004)
    for at, rise in places:
        cp += rise * 0.5 * (1 + np.tanh((x - at) / 0.016))
    cp += 0.25 * x                                                      # gentle recompression, not a shock
    return x, cp + kink * np.exp(-(((x - 0.05) / 0.01) ** 2))


def test_two_shocks_are_found_where_they_are():
    s = shocks.shocks(*row([(0.2, 0.35), (0.5, 0.5)]), 0.84)
    assert [round(v[0], 2) for v in s] == pytest.approx([0.2, 0.5], abs=0.015)
    assert all(v[1] > shocks.RATIO for v in s)


def test_a_gentle_recompression_is_not_a_shock():
    x, cp = row([])
    assert shocks.shocks(x, cp + 0.5 * x, 0.84) == []


def test_a_rise_in_subsonic_flow_is_not_a_shock():
    x, cp = row([(0.5, 0.4)])
    assert shocks.shocks(x, cp + 1.0, 0.84) == []


def rows(front, rear, n=20):
    out = []
    for e in np.linspace(0.05, 0.99, n):
        a, b = front(e), rear(e)
        out.append((e, (a, 1.3) if a is not None and b - a > 0.10 else None, (b, 1.4)))
    return out


def test_merging_position():
    r = rows(lambda e: 0.05 + 0.28 * e, lambda e: 0.68 - 0.40 * e)      # 0.10 apart at eta = 0.779
    eta, half = shocks.merging(r)
    assert abs(eta - 0.779) <= half + 1e-9 and half < 0.03


def test_no_merging_if_the_rear_shock_only_fades():
    r = rows(lambda e: 0.05, lambda e: 0.6 - 0.2 * e if e < 0.7 else 0.055)
    assert shocks.merging(r) is None


def test_no_merging_with_a_single_shock():
    assert shocks.merging([(e, None, (0.5, 1.4)) for e in np.linspace(0.05, 0.99, 20)]) is None

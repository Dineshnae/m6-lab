"""Calibration on synthetic residuals with known scale."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m6sur import conformal as C  # noqa: E402
from test_data import make  # noqa: E402

P = 200
W = np.random.default_rng(0).uniform(0.2, 1.8, P)
A = W / W.sum()


def runs(rng, n, true_over_stated=2.0):
    """Exchangeable runs: the true error scale is `true_over_stated` times the stated S."""
    S = rng.uniform(0.01, 0.05, (n, P))
    M = rng.normal(size=(n, P))
    return M + true_over_stated * S * rng.normal(size=(n, P)), M, S


def test_factor_recovers_known_scale():
    Y, M, S = runs(np.random.default_rng(1), 400)
    c = C.calibrate(Y, M, S, W, floor=0.0)
    assert c["sd_factor"] == pytest.approx(2.0, rel=0.03)
    assert c["pointwise"]["0.9"] == pytest.approx(2 * 1.645, rel=0.03)
    assert c["pointwise"]["0.95"] == pytest.approx(2 * 1.960, rel=0.03)


def test_coverage_of_new_runs():
    """Mean coverage over many repetitions with n = 40 calibration runs meets the nominal level, without large excess."""
    rng = np.random.default_rng(2)
    pw, wf = [], []
    for _ in range(400):
        c = C.calibrate(*runs(rng, 40), W, levels=(0.9,))
        r = C.coverage(*runs(rng, 5), W, c)
        pw.append(r["pointwise"]["0.9"]["coverage"])
        wf.append(r["whole_field"]["0.9"]["hits"] / 5)
    se = np.std(wf, ddof=1) / math.sqrt(len(wf))
    # expected whole-field coverage is ceil(41 * 0.9) / 41 = 0.9024; pointwise: 0.9 to 0.9 + 2/41
    assert abs(np.mean(wf) - 37 / 41) < 3.5 * se
    assert 0.9 <= np.mean(pw) < 0.9 + 2 / 41


def test_pointwise_factor_against_brute_force():
    rng = np.random.default_rng(3)
    Z = np.abs(rng.normal(size=(12, 30)))
    w = rng.uniform(0.5, 2, 30)
    for level in (0.6827, 0.9):
        ok = [z for z in np.sort(Z.ravel()) if ((Z > z) @ (w / w.sum())).sum() + 1 <= (1 - level) * 13 + 1e-9]
        assert C.pointwise_factor(Z, w, level) == ok[0]
    keep = np.arange(12) != 5
    assert C._Ranked(Z, w).factor(0.9, leave=5) == C.pointwise_factor(Z[keep], w, 0.9)


def test_weights_per_run_against_brute_force():
    """Factor and share for places that differ from run to run; runs without weight are left out of the share."""
    rng = np.random.default_rng(7)
    Z, w = np.abs(rng.normal(size=(12, 30))), rng.uniform(0.5, 2, (12, 30)) * (rng.random((12, 30)) < 0.3)
    w[:, 0] = 1
    a = w / w.sum(1, keepdims=True)
    ok = [z for z in np.sort(Z.ravel()) if ((Z > z) * a).sum() + 1 <= 0.1 * 13 + 1e-9]
    assert C.pointwise_factor(Z, w, 0.9) == ok[0]
    w[3] = 0
    lam = rng.uniform(0.5, 2, 12)
    want = [sum(w[i, j] for j in range(30) if Z[i, j] <= lam[i]) / w[i].sum() for i in range(12) if i != 3]
    np.testing.assert_allclose(C.inside(Z, w, lam), want)


def test_area_average_hides_a_steep_place():
    """5 % of the points have 8 times the stated error: the band holds on average and fails there. The separate factor holds there."""
    rng, k = np.random.default_rng(8), np.arange(P) < P // 20

    def draw(n):
        S = rng.uniform(0.01, 0.05, (n, P))
        M = rng.normal(size=(n, P))
        return M + S * (1 + 7 * k) * rng.normal(size=(n, P)), M, S

    def places(X, Y, M, S, floor, at=None):
        seen.append(at is M)                                                 # whose places are asked for: the prediction or the CFD
        Z, shock = C.standardized(Y, M, S, floor), np.tile(k * A, (len(Y), 1))
        shock[::2] = 0                                                       # every second run has no shock
        return {"steep": (Z, np.tile(k * A, (len(Y), 1))), "shock": (Z, shock)}

    got, seen = [], []
    for _ in range(200):
        run, new = draw(40), draw(4)
        c = C.calibrate(*run, W, levels=(0.9,), places=places, X=None)
        q = C.coverage(*new, W, c, places, None)["pointwise"]["0.9"]
        assert q["shock_runs"] == 2
        plain = C.coverage(*new, W, c)["pointwise"]["0.9"]
        assert {n: q[n] for n in plain} == plain and not any(n.startswith(("steep", "shock")) for n in plain)
        z, w = places(None, *new, c["floor"])["steep"]
        loo = C.leave_one_out_coverage(*run, W, levels=(0.9,), places=places, X=None)["pointwise"]["0.9"]
        got.append([q["coverage"], q["steep_coverage"], q["shock_coverage"], loo["steep_coverage"], q["sq_error_outside"],
                    C.inside(z, w, c["factor_at_places"]["steep"]["0.9"]).mean()])
    assert seen == [True, False, False, False] * 200                         # a factor is for places known when the band is drawn
    area, steep, shock, loo, outside, separate = np.mean(got, 0)
    assert 0.9 <= area < 0.95 and steep < 0.3 and outside > 0.7
    assert shock == pytest.approx(steep, abs=0.02) and loo == pytest.approx(steep, abs=0.02)
    assert 0.9 <= separate < 0.96


@pytest.mark.parametrize("location", ["node", "face"])
def test_band_at_the_shock_of_a_wing(tmp_path, location):
    """The model puts the shock 0.04 chord too far downstream: the band holds over the wing and fails at the shock."""
    ds = make(tmp_path, location)
    y = ds.coords[:, 1]
    x_c, up = (ds.coords[:, 0] - 0.5 * y) / (0.8 - 0.3 * y), ds.coords[:, 2] > 0
    field = lambda s: np.where(up & (x_c < 0.95), -1.2 + 0.5 * (1 + np.tanh((x_c - s) / 0.03)), -0.2)      # supersonic, then a jump at s
    Y, M = np.stack([field(0.5), field(0.6), field(-1)]), np.stack([field(0.54), field(0.64), field(-1)])   # the third run has no shock
    X, places = np.array([[0.84, 3.0]] * 3), C.SteepPlaces(ds)
    t = np.tile(np.linspace(0, 1, 1001), 7)
    for at, shift in ((None, 0), (M, 0.04)):
        steep, (_, w) = places(X, Y, M, 0 * Y, at=at)["steep"][1], places(X, Y, M, 0 * Y, at=at)["shock"]
        for i, s in enumerate((0.5, 0.6)):
            on = t[w[i] > 0]
            assert on.mean() == pytest.approx(s + shift, abs=0.02) and on.min() > s + shift - 0.09 and on.max() < s + shift + 0.09
        assert not w[2].any()
        share = (steep > 0) @ ds.weights / ds.weights.sum()
        assert (share >= 0.05).all() and (share < 0.07).all()
    cal = {"floor": 0.005, "pointwise": {"0.9": 2.0}, "whole_field": {}}
    q = C.coverage(Y, M, 0 * Y, ds.weights, cal, places, X)["pointwise"]["0.9"]
    assert q["coverage"] > 0.85 and q["shock_coverage"] < 0.5 and q["shock_runs"] == 2 and q["sq_error_outside"] > 0.95


def test_small_samples_give_no_finite_band():
    assert (C.min_runs(0.9), C.min_runs(0.95)) == (9, 19)
    s = np.arange(1.0, 20)
    assert C.conformal_quantile(s[:8], 0.9) == math.inf and C.conformal_quantile(s[:9], 0.9) == 9
    assert C.conformal_quantile(s[:18], 0.95) == math.inf and C.conformal_quantile(s[:19], 0.95) == 19
    assert C.pointwise_factor(np.ones((8, 5)), np.ones(5), 0.9) == math.inf


def test_cvplus_bound_values():
    """Values of an independent check of docs/research/ml-surrogate.md."""
    assert C.cvplus_bound(60, 10, 0.9) == pytest.approx(0.724, abs=5e-4)
    assert C.cvplus_bound(60, 5, 0.9) == pytest.approx(0.677, abs=5e-4)
    assert C.cvplus_bound(60, 60, 0.9) == pytest.approx(0.8)


def test_leave_one_out_coverage():
    r = C.leave_one_out_coverage(*runs(np.random.default_rng(4), 60), W, levels=(0.9,))
    # leaving one out, the whole-field hits are fixed by the ranks: k = ceil(60 * 0.9) = 54 of 60
    assert r["whole_field"]["0.9"] == {"hits": 54, "n": 60}
    assert r["pointwise"]["0.9"]["coverage"] == pytest.approx(0.91, abs=0.02)


def test_cvplus_band_real_refits():
    """CV+ with a least-squares model refitted per fold: whole-field coverage near nominal, above the bound."""
    rng = np.random.default_rng(5)
    n, K, hit, N = 40, 10, 0, 300
    B = rng.normal(size=(3, 20))
    folds = np.arange(n) % K
    for _ in range(N):
        X = np.c_[np.ones(n + 1), rng.normal(size=(n + 1, 2))]
        Y = X @ B + 0.1 * rng.normal(size=(n + 1, 20))
        mu, sd, score = {}, {}, np.empty(n)
        for k in range(K):
            f = np.flatnonzero(folds != k)
            b = np.linalg.lstsq(X[f], Y[f], rcond=None)[0]
            mu[k], sd[k] = X[n:] @ b, np.full((1, 20), 0.05)
            v = folds == k
            score[v] = C.standardized(Y[:n][v], X[:n][v] @ b, np.full((v.sum(), 20), 0.05)).max(1)
        lo, hi = C.cvplus_band(mu, sd, folds, score, 0.9)
        hit += bool(((Y[n:] >= lo) & (Y[n:] <= hi)).all())
    assert hit / N > C.cvplus_bound(n, K, 0.9)
    assert hit / N == pytest.approx(0.91, abs=0.06)


def test_save_load(tmp_path):
    c = C.calibrate(*runs(np.random.default_rng(6), 20), W)
    C.save(c, tmp_path / "c.json")
    assert C.load(tmp_path / "c.json") == c

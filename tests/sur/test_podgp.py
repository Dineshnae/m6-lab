"""Controls, GP and POD-GP on synthetic data with known answers."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from m6sur import controls as C  # noqa: E402
from m6sur import gp as G  # noqa: E402
from m6sur import podgp as P  # noqa: E402

RNG = np.random.default_rng(3)
X = np.c_[RNG.uniform(0.70, 0.84, 24), RNG.uniform(0, 5, 24)]
U = (X - [0.70, 0]) / [0.14, 5]
XQ = np.array([[0.75, 2.0], [0.80, 3.0], [0.77, 1.5]])
UQ = (XQ - [0.70, 0]) / [0.14, 5]
S = np.linspace(0, 1, 400)
W = {"weights": 0.2 + S}                                      # deliberately non-uniform areas


def low_rank(u):
    """Rank 3 after centring, smooth in the inputs."""
    return (np.sin(2 * u[:, [0]]) * np.cos(3 * S) + u[:, [1]] ** 2 * S + u[:, [0]] * u[:, [1]] * np.sin(5 * S) + 1.0)


def step(u):
    """A step whose position moves linearly with the inputs: not low rank."""
    return np.tanh((S - 0.3 - 0.4 * (u[:, [0]] + u[:, [1]]) / 2) / 0.01)


# ------------------------------------------------------------- GP
def test_gp_matches_scikit_learn():
    sk = pytest.importorskip("sklearn.gaussian_process")
    k = sk.kernels
    y = np.sin(4 * U[:, 0]) + U[:, 1] ** 2
    g = G.GP(U, y, [0.7, 1.3], 1e-3)
    kern = k.ConstantKernel(g.s2) * k.Matern([0.7, 1.3], nu=2.5) + k.WhiteKernel(1e-3 * g.s2)
    r = sk.GaussianProcessRegressor(kern, alpha=0, optimizer=None).fit(U, y - y.mean())
    m, s = r.predict(UQ, return_std=True)
    a, b = g.predict(UQ)
    np.testing.assert_allclose(a, m + y.mean(), atol=1e-9)
    np.testing.assert_allclose(b, s, rtol=1e-6)
    assert g.nll == pytest.approx(-r.log_marginal_likelihood_value_, rel=1e-9)


def test_gp_search_is_at_least_as_good_as_scikit_learn_with_restarts():
    sk = pytest.importorskip("sklearn.gaussian_process")
    k = sk.kernels
    y = np.sin(4 * U[:, 0]) + U[:, 1] ** 2 + 0.02 * RNG.normal(size=len(U))
    kern = k.ConstantKernel(1, (1e-3, 1e4)) * k.Matern([1, 1], (0.05, 30), nu=2.5) + k.WhiteKernel(1e-3, (1e-9, 1e2))
    r = sk.GaussianProcessRegressor(kern, alpha=0, n_restarts_optimizer=10, random_state=0).fit(U, y - y.mean())
    assert G.fit_gp(U, y).nll <= -r.log_marginal_likelihood_value_ + 1e-3


def test_gp_gradient():
    y = np.sin(4 * U[:, 0]) + U[:, 1]
    D2 = (U[:, None] - U[None]) ** 2
    t = np.log([0.5, 0.9, 1e-2])
    num = [(G._nll(t + h, D2, y)[0] - G._nll(t - h, D2, y)[0]) / 2e-5 for h in 1e-5 * np.eye(3)]
    np.testing.assert_allclose(G._nll(t, D2, y)[1], num, rtol=1e-5)


def test_gp_leave_one_out_identity():
    y = np.sin(4 * U[:, 0]) + U[:, 1] ** 2
    g = G.fit_gp(U, y)
    m, s = g.loo()
    for i in range(len(y)):
        o = np.arange(len(y)) != i
        K = G.matern52(U[o], U[o], g.ls) + g.g * np.eye(o.sum())
        k = G.matern52(U[[i]], U[o], g.ls)[0]
        assert m[i] == pytest.approx(g.mean + k @ np.linalg.solve(K, y[o] - g.mean), abs=1e-7)
        assert s[i] ** 2 == pytest.approx(g.s2 * (1 + g.g - k @ np.linalg.solve(K, k)), rel=1e-4)


def test_gp_on_noise_returns_to_the_mean():
    y = np.random.default_rng(0).normal(size=len(U))
    m, s = G.fit_gp(U, y).predict(UQ)
    assert np.abs(m - y.mean()).max() < 1.0 and (s > 0.4).all()


# ------------------------------------------------------------- POD
def test_modes_are_orthonormal_and_match_weighted_svd():
    Y = low_rank(U)
    m = P.PODGP(n_modes=3).fit(X, Y, W)
    w = C.area_weights(W, len(S))
    np.testing.assert_allclose((m.modes * w) @ m.modes.T, np.eye(3), atol=1e-8)
    s = np.linalg.svd((Y - Y.mean(0)) * np.sqrt(w), compute_uv=False)
    np.testing.assert_allclose(np.sqrt((m.coefs**2).sum(0)), s[:3], rtol=1e-9)
    np.testing.assert_allclose(m.mean + m.coefs @ m.modes, Y, atol=1e-7)


def test_recovers_low_rank_field():
    m = P.PODGP().fit(X, low_rank(U), W)
    assert m.n_modes <= 3 and m.trunc.max() < 0.05
    p, s = m.predict(XQ)
    assert np.abs(p - low_rank(UQ)).max() < 0.02 and (s >= 0).all()


def test_gram_cross_validation_equals_explicit_refits():
    """Error and truncation from the Gram matrix = those of models refitted on the full fields of each fold."""
    Y = step(U)
    m = P.PODGP(n_modes=5, n_inner=4).fit(X, Y, W)
    folds = P.make_folds(X, 4, 0)
    e2, t2, coefs = m._cv(X, m.gram, folds, n_polish=1)
    w = C.area_weights(W, len(S))
    R = coefs(5) @ Y
    for f in range(4):
        v, o = folds == f, folds != f
        q = P.PODGP(n_modes=5, n_inner=4, n_polish=1).fit(X[o], Y[o], W)
        np.testing.assert_allclose((q.predict(X[v])[0] - Y[v]) ** 2 @ w, e2[v, 5], rtol=1e-5)
        d = Y[v] - q.mean
        r = d - (d * w) @ q.modes.T @ q.modes
        np.testing.assert_allclose(r, R[v], atol=1e-7)
        np.testing.assert_allclose(r**2 @ w, t2[v, 5], rtol=1e-6)


def test_leaky_basis_looks_better_on_a_moving_step():
    m = P.PODGP().fit(X, step(U), W)
    honest = np.sqrt((m.leave_one_out()[:, m.n_modes] ** 2).mean())
    assert np.sqrt((m.leaky_leave_one_out() ** 2).mean()) < honest


def test_moving_step_is_smeared_and_the_band_knows_it():
    m = P.PODGP().fit(X, step(U), W)
    p, s = m.predict(XQ)
    e = np.abs(p - step(UQ))
    assert e.max() > 0.3                                       # linear reduction cannot move a step
    assert s[:, (S > 0.35) & (S < 0.6)].mean() > 3 * s[:, S < 0.2].mean()


@pytest.mark.parametrize("cls", [C.Nearest, C.IDW, C.Linear, C.TPS, P.PODGP, P.LoadsGP])
def test_save_load_and_determinism(cls, tmp_path):
    Y = low_rank(U)[:, ::40]
    a, b = cls(seed=1).fit(X, Y), cls(seed=1).fit(X, Y)
    a.save(tmp_path / "m")
    c = cls().load(tmp_path / "m")
    for u, v, t in zip(a.predict(XQ), b.predict(XQ), c.predict(XQ)):
        np.testing.assert_array_equal(u, v)
        np.testing.assert_allclose(u, t, atol=1e-9)
        assert u.shape == (3, Y.shape[1])


def test_loads_gp():
    Y = np.c_[0.08 * X[:, 1], 0.01 + 0.002 * X[:, 1] ** 2, -0.05 * X[:, 1] * X[:, 0]]
    p, _ = P.LoadsGP().fit(X, Y).predict(XQ)
    np.testing.assert_allclose(p, np.c_[0.08 * XQ[:, 1], 0.01 + 0.002 * XQ[:, 1] ** 2, -0.05 * XQ[:, 1] * XQ[:, 0]], atol=2e-3)


# ------------------------------------------------------------- controls
def test_linear_is_exact_on_planes_inside_and_bounded_outside():
    Y = np.c_[1 + 2 * U[:, 0] - U[:, 1], U[:, 1]]
    m = C.Linear().fit(X, Y)
    inside = np.array([U[[0, 1, 2]].mean(0), U.mean(0)]) * [0.14, 5] + [0.70, 0]
    u = (inside - [0.70, 0]) / [0.14, 5]
    np.testing.assert_allclose(m.predict(inside)[0], np.c_[1 + 2 * u[:, 0] - u[:, 1], u[:, 1]], atol=1e-6)
    out = m.predict([[0.95, 9.0]])[0][0]
    assert (out <= Y.max(0) + 1e-6).all() and (out >= Y.min(0) - 1e-6).all()


def test_tps_solves_the_spline_equations():
    """Against the textbook system: phi(r) = r^2 log r, weights orthogonal to 1, x, y. Planes are exact everywhere."""
    def phi(a, b):
        r = np.sqrt(((a[:, None] - b[None]) ** 2).sum(-1))
        return np.where(r > 0, r**2 * np.log(np.where(r > 0, r, 1)), 0)

    Y = low_rank(U)
    m = C.TPS().fit(X, Y, W)
    V, q = m.scale(X), m.scale(XQ)
    T = np.c_[np.ones(len(V)), V]
    A = np.block([[phi(V, V), T], [T.T, np.zeros((3, 3))]])
    c = np.linalg.solve(A, np.r_[Y, np.zeros((3, Y.shape[1]))])
    np.testing.assert_allclose(m.predict(XQ)[0], np.c_[phi(q, V), np.ones(len(q)), q] @ c, atol=1e-5)
    plane = np.c_[1 + 2 * U[:, 0] - U[:, 1]]
    np.testing.assert_allclose(C.TPS().fit(X, plane).predict([[0.95, 9.0]])[0], 1 + 2 * 0.25 / 0.14 - 1.8, atol=1e-5)
    line = np.c_[X[:, 0], 2 * X[:, 0]]                        # no unique plane: falls back to the nearest run
    np.testing.assert_allclose(C.TPS().fit(line, Y).predict(line)[0], Y, atol=1e-6)


@pytest.mark.parametrize("cls", [C.Nearest, C.IDW, C.Linear, C.TPS])
def test_controls_reproduce_training_runs_and_loo_sd(cls):
    Y = low_rank(U)
    m = cls().fit(X, Y, W)
    np.testing.assert_allclose(m.predict(X)[0], Y, atol=1e-5)
    e = []
    for i in range(len(X)):
        o = np.arange(len(X)) != i
        e.append(m._weights(m.scale(X[o]), m.scale(X[[i]]))[0] @ Y[o] - Y[i])
    np.testing.assert_allclose(m.sd, np.sqrt(np.mean(np.square(e), 0)), rtol=1e-4)

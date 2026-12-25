"""Exact Gaussian-process regression for a scalar output, and a fast fit of many outputs on the same inputs.

Kernel: s2 * [ Matern 5/2 (one length scale per input) + g * I ], g = nugget relative to the signal variance.
s2 is profiled out of the marginal likelihood, so the search is over (log l_1 .. log l_d, log g).
Search: every combination on a fixed grid (via one eigendecomposition per length-scale pair, shared by all
outputs), then L-BFGS-B with analytic gradients from the best distinct grid minima. No random numbers.
Inputs are expected in [0, 1]. The output mean is subtracted (plug-in, not marginalised).
Predictive variance includes the nugget.
"""
from __future__ import annotations

import itertools

import numpy as np
from scipy.linalg import cho_factor, cho_solve, solve_triangular
from scipy.optimize import minimize

L_BOUNDS = (0.05, 30.0)     # in units of the input range
G_BOUNDS = (1e-8, 1e2)
S5 = np.sqrt(5.0)


def matern52(A, B, ls):
    r = np.sqrt((((A[:, None] - B[None]) / ls) ** 2).sum(-1))
    return (1 + S5 * r + 5 / 3 * r * r) * np.exp(-S5 * r)


def _nll(theta, D2, z):
    """Negative log marginal likelihood per theta = (log l.., log g) with s2 profiled out, and its gradient."""
    n = len(z)
    inv_l2 = np.exp(-2 * theta[:-1])
    g = np.exp(theta[-1])
    T = D2 * inv_l2                                   # (n, n, d)
    r = np.sqrt(T.sum(-1))
    e = np.exp(-S5 * r)
    C = (1 + S5 * r + 5 / 3 * r * r) * e
    C[np.diag_indices(n)] += g
    try:
        cf = cho_factor(C, lower=True, check_finite=False)
    except np.linalg.LinAlgError:
        return 1e10, np.zeros_like(theta)
    Ci = cho_solve(cf, np.eye(n), check_finite=False)
    a = Ci @ z
    s2 = max(z @ a / n, 1e-300)
    f = 0.5 * n * (np.log(s2) + 1 + np.log(2 * np.pi)) + np.log(np.diag(cf[0])).sum()
    W = 0.5 * (Ci - np.outer(a, a) / s2)
    q = W * (5 / 3 * (1 + S5 * r) * e)
    return f, np.r_[np.einsum("ij,ijk->k", q, T), g * np.trace(W)]


class GP:
    """One fitted process. Arrays needed for prediction are plain attributes, so export is simple."""

    def __init__(self, X, y, ls, g):
        self.X, self.ls, self.g = np.asarray(X, float), np.asarray(ls, float), float(g)
        self.y = np.asarray(y, float)
        self.mean = float(self.y.mean())
        n = len(self.y)
        C = matern52(self.X, self.X, self.ls) + self.g * np.eye(n)
        self.L = np.linalg.cholesky(C)
        self.alpha = cho_solve((self.L, True), self.y - self.mean)
        self.s2 = float((self.y - self.mean) @ self.alpha / n)

    @property
    def nll(self):
        n = len(self.y)
        return 0.5 * n * (np.log(max(self.s2, 1e-300)) + 1 + np.log(2 * np.pi)) + np.log(np.diag(self.L)).sum()

    def predict(self, Xq):
        """Mean and standard deviation (nugget included) at each query."""
        k = matern52(np.atleast_2d(np.asarray(Xq, float)), self.X, self.ls)
        v = solve_triangular(self.L, k.T, lower=True)
        var = self.s2 * np.maximum(1 + self.g - (v * v).sum(0), 0.0)
        return self.mean + k @ self.alpha, np.sqrt(var)

    def loo(self):
        """Exact leave-one-out mean and sd with hyperparameters, s2 and output mean held at their fitted values."""
        d = np.diag(cho_solve((self.L, True), np.eye(len(self.y))))
        return self.y - self.alpha / d, np.sqrt(self.s2 / d)

    def params(self):
        return {"length_scales": self.ls.tolist(), "nugget": self.g, "signal_variance": self.s2,
                "mean": self.mean, "nll": float(self.nll)}


def fit_bank(X, Y, n_polish=3, n_l=9, n_g=11):
    """Fit one GP per column of Y (n, q). Deterministic. Returns a list of GP."""
    X, Y = np.asarray(X, float), np.asarray(Y, float)
    n, d = X.shape
    sd = Y.std(0)
    Z = (Y - Y.mean(0)) / np.where(sd > 0, sd, 1.0)
    D2 = (X[:, None] - X[None]) ** 2
    lg = np.linspace(np.log(0.1), np.log(L_BOUNDS[1]), n_l)
    gg = np.linspace(np.log(G_BOUNDS[0]), np.log(G_BOUNDS[1]), n_g)
    combos = np.array(list(itertools.product(lg, repeat=d)))
    F = np.empty((len(combos), n_g, Y.shape[1]))
    for i, t in enumerate(combos):
        lam, Q = np.linalg.eigh(matern52(X, X, np.exp(t)))
        S = np.maximum(lam, 0)[None] + np.exp(gg)[:, None]            # (n_g, n)
        s2 = (1 / S) @ (Q.T @ Z) ** 2 / n
        F[i] = 0.5 * n * np.log(np.maximum(s2, 1e-300)) + 0.5 * np.log(S).sum(1)[:, None]
    T = np.array([np.r_[t, g] for t in combos for g in gg])
    F = F.reshape(len(T), -1)
    step = np.r_[np.full(d, lg[1] - lg[0]), gg[1] - gg[0]]
    bounds = [np.log(L_BOUNDS)] * d + [np.log(G_BOUNDS)]
    out = []
    for q in range(Y.shape[1]):
        if sd[q] == 0:
            out.append(GP(X, Y[:, q], np.ones(d), 1.0))
            continue
        starts = []
        for i in np.argsort(F[:, q], kind="stable"):
            if all((np.abs(T[i] - s) / step).max() > 1.5 for s in starts):
                starts.append(T[i])
            if len(starts) == n_polish:
                break
        best = min((minimize(_nll, s, (D2, Z[:, q]), jac=True, method="L-BFGS-B", bounds=bounds,
                             options={"maxiter": 60}) for s in starts), key=lambda r: r.fun)
        out.append(GP(X, Y[:, q], np.exp(best.x[:-1]), np.exp(best.x[-1])))
    return out


def fit_gp(X, y, **kw):
    return fit_bank(X, np.asarray(y, float)[:, None], **kw)[0]

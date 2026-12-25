"""POD + one Gaussian process per modal coefficient, and direct GPs for the loads.

Fields are centred with the training mean. Modes are orthonormal in the area-weighted inner product and come from
the eigenvectors of the (n x n) Gram matrix, so every cross-validation step works on that matrix and never needs the
full fields. Inside each fold the mean, the basis, the input scaling and the GP hyperparameters are all recomputed.

Number of modes: the smallest K whose cross-validated area-weighted RMSE is within `tol` (1 %) of the minimum.
Predictive variance at a point: sum_k phi_k(x)^2 s_k^2 + trunc(x)^2, where trunc(x)^2 is the mean over held-out
runs of the squared part of the field that the K modes of that fold cannot represent.
"""
from __future__ import annotations

import numpy as np

from .controls import Scaler, area_weights, load_arrays, save_arrays
from .data import make_folds
from .gp import GP, fit_bank


def pod_from_gram(G, rtol=1e-10):
    """Eigen-decomposition of the centred Gram matrix. Returns U (n, r) and singular values s (r,), descending."""
    n = len(G)
    H = np.eye(n) - 1.0 / n
    lam, U = np.linalg.eigh(H @ G @ H)
    lam, U = lam[::-1], U[:, ::-1]
    r = min(int((lam > rtol * lam[0]).sum()), n - 1) if lam[0] > 0 else 0
    if r == 0:
        raise ValueError("training fields do not vary")
    U = U[:, :r]
    U = U * np.sign(U[np.abs(U).argmax(0), np.arange(r)])       # fixed sign: reproducible
    return U, np.sqrt(lam[:r])


class PODGP:
    name = "podgp"

    def __init__(self, seed=0, n_inner=10, tol=0.01, n_modes=None, max_modes=None, n_polish=3):
        self.seed, self.n_inner, self.tol = seed, n_inner, tol
        self.n_modes_fixed, self.max_modes, self.n_polish = n_modes, max_modes, n_polish

    # ---------------------------------------------------------- cross-validation on the Gram matrix
    def _cv(self, X, G, folds, n_polish=1):
        """Squared field error for every held-out run and every K, and what is needed for the truncation term.

        Returns err2 (n, R+1), trunc2 (n, R+1), and coefs(K) -> (n, n) matrix whose rows combine the training
        fields into the unrepresentable part of each held-out field. R = most modes available in all folds.
        """
        n = len(X)
        parts = []
        for f in np.unique(folds):
            v, o = np.flatnonzero(folds == f), np.flatnonzero(folds != f)
            Goo, Gvo = G[np.ix_(o, o)], G[np.ix_(v, o)]
            U, s = pod_from_gram(Goo)
            U, s = U[:, :self.max_modes], s[:self.max_modes]
            total = G[v, v] - 2 * Gvo.mean(1) + Goo.mean()                 # |y_v - fold mean|^2
            b = (Gvo - Goo.mean(0)) @ U / s                               # true coefficients of the held-out runs
            sc = Scaler(X[o])
            bank = fit_bank(sc(X[o]), U * s, n_polish)
            q = sc(X[v])
            a = np.stack([g.predict(q)[0] for g in bank], 1)
            parts.append((v, o, U / s, b, a, total))
        R = min(p[3].shape[1] for p in parts)
        err2, trunc2 = np.empty((n, R + 1)), np.empty((n, R + 1))
        for v, o, Us, b, a, total in parts:
            z = np.zeros((len(v), 1))
            t = total[:, None] - np.c_[z, np.cumsum(b[:, :R] ** 2, 1)]
            trunc2[v] = np.maximum(t, 0)
            err2[v] = trunc2[v] + np.c_[z, np.cumsum((b - a)[:, :R] ** 2, 1)]

        def coefs(K):
            C = np.eye(n)
            for v, o, Us, b, *_ in parts:
                C[np.ix_(v, o)] = -1.0 / len(o) - b[:, :K] @ Us[:, :K].T
            return C
        return err2, trunc2, coefs

    def fit(self, X, Y, mesh=None, **kw):
        X = np.asarray(X, float)
        D = np.array(Y, float)
        n = len(X)
        self.X = X
        self.mean = D.mean(0)
        D -= self.mean
        w = area_weights(mesh, D.shape[1])
        G = (D * w) @ D.T
        self.gram = G
        k = min(self.n_inner, n)
        err2, _, coefs = self._cv(X, G, make_folds(X, k, self.seed))
        self.cv_rmse = np.sqrt(err2.mean(0))                                # index = number of modes
        if self.n_modes_fixed is not None:
            K = min(self.n_modes_fixed, len(self.cv_rmse) - 1)
        else:
            K = int(np.flatnonzero(self.cv_rmse <= self.cv_rmse.min() * (1 + self.tol))[0])
        K = max(K, 1)
        self.trunc = np.sqrt(((coefs(K) @ D) ** 2).mean(0))
        U, s = pod_from_gram(G)
        self.energy = np.cumsum(s**2) / (s**2).sum()
        self.modes = (U[:, :K] / s[:K]).T @ D                               # (K, N), orthonormal under w
        self.coefs = U[:, :K] * s[:K]
        self.scale = Scaler(X)
        self.gps = fit_bank(self.scale(X), self.coefs, self.n_polish)
        self._tail2 = ((U * s) ** 2)[:, K:].sum(1)
        return self

    @property
    def n_modes(self):
        return len(self.gps)

    def predict_coefs(self, Xnew):
        q = self.scale(Xnew)
        r = [g.predict(q) for g in self.gps]
        return np.stack([a for a, _ in r], 1), np.stack([b for _, b in r], 1)

    def predict(self, Xnew):
        a, s = self.predict_coefs(Xnew)
        return self.mean + a @ self.modes, np.sqrt(s**2 @ self.modes**2 + self.trunc**2)

    def leave_one_out(self):
        """Leave-one-out with mean, basis, scaling and hyperparameters recomputed for every left-out run.

        Returns RMSE per run and K: (n, R+1). Exact as a leave-one-out for each fixed K; picking K from the same
        table makes that one number slightly optimistic.
        """
        return np.sqrt(self._cv(self.X, self.gram, np.arange(len(self.X)))[0])

    def leaky_leave_one_out(self):
        """Closed-form GP leave-one-out on the final basis. The basis saw the left-out run: for comparison only."""
        e2 = sum((g.loo()[0] - g.y) ** 2 for g in self.gps)
        return np.sqrt(e2 + self._tail2)

    def save(self, path):
        save_arrays(path, {
            "model": self.name, "n_modes": self.n_modes, "cv_rmse_by_n_modes": self.cv_rmse.tolist(),
            "input_lo": self.scale.lo.tolist(), "input_span": self.scale.span.tolist(),
            "kernel": "s2*(matern52(|du/l|) + nugget*I), u = (x-lo)/span; mean = m + matern52(u, U) @ alpha",
            "gps": [g.params() for g in self.gps]},
            X=self.X, mean=self.mean, modes=self.modes, trunc=self.trunc, coefs=self.coefs)

    def load(self, path):
        meta, a = load_arrays(path)
        if meta["model"] != self.name:
            raise ValueError(f"file holds a {meta['model']} model")
        for k in ("X", "mean", "modes", "trunc", "coefs"):
            setattr(self, k, a[k])
        self.cv_rmse = np.array(meta["cv_rmse_by_n_modes"])
        self.scale = Scaler(self.X)
        self.gps = [GP(self.scale(self.X), self.coefs[:, k], p["length_scales"], p["nugget"])
                    for k, p in enumerate(meta["gps"])]
        return self


class LoadsGP:
    """Independent GP per load (columns of Y, e.g. CL, CD, CMy)."""
    name = "loadsgp"

    def __init__(self, seed=0):
        self.seed = seed

    def fit(self, X, Y, mesh=None, **kw):
        self.X, self.Y = np.asarray(X, float), np.asarray(Y, float)
        self.scale = Scaler(self.X)
        self.gps = fit_bank(self.scale(self.X), self.Y)
        return self

    def predict(self, Xnew):
        r = [g.predict(self.scale(Xnew)) for g in self.gps]
        return np.stack([a for a, _ in r], 1), np.stack([b for _, b in r], 1)

    def save(self, path):
        save_arrays(path, {"model": self.name, "gps": [g.params() for g in self.gps]}, X=self.X, Y=self.Y)

    def load(self, path):
        meta, a = load_arrays(path)
        self.X, self.Y = a["X"], a["Y"]
        self.scale = Scaler(self.X)
        self.gps = [GP(self.scale(self.X), self.Y[:, k], p["length_scales"], p["nugget"])
                    for k, p in enumerate(meta["gps"])]
        return self

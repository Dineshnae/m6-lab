"""Control models: nearest run, inverse-distance weighting, piecewise-linear and thin-plate-spline interpolation of
whole fields.

Every prediction is a weighted sum of training fields. Inputs are scaled to [0, 1] with the training range.
The standard deviation is the pointwise RMS of the model's own leave-one-out errors on the training runs: it
varies over the surface but not with the condition.
"""
from __future__ import annotations

import json

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import Delaunay, QhullError

from .data import face_geometry, node_geometry


def area_weights(mesh, n):
    """Quadrature weights that sum to 1. mesh: None, or a dict with `weights`, or a surface_mesh.npz dict."""
    if mesh is None:
        w = np.ones(n)
    elif "weights" in mesh:
        w = np.asarray(mesh["weights"], float)
    elif str(mesh["location"]) == "face":
        w = face_geometry(mesh["points"], mesh["faces"])[2]
    else:
        w = node_geometry(mesh["points"], mesh["faces"])[1]
    if w.shape != (n,):
        raise ValueError(f"{len(w)} weights for {n} points")
    return w / w.sum()


class Scaler:
    def __init__(self, X):
        self.lo = X.min(0)
        self.span = np.where(np.ptp(X, axis=0) > 0, np.ptp(X, axis=0), 1.0)

    def __call__(self, X):
        return (np.atleast_2d(np.asarray(X, float)) - self.lo) / self.span


def save_arrays(path, meta, **arrays):
    """path.npz + path.json, no pickle."""
    np.savez(f"{path}.npz", **arrays)
    with open(f"{path}.json", "w", newline="\n") as f:
        json.dump(meta, f, indent=1)


def load_arrays(path):
    with np.load(f"{path}.npz", allow_pickle=False) as z, open(f"{path}.json") as f:
        return json.load(f), {k: z[k] for k in z.files}


class _Interpolator:
    """Subclasses give `_weights(U_fit, U_query) -> (m, n)`, rows summing to 1."""
    name = "?"

    def __init__(self, seed=0):
        self.seed = seed        # unused, all controls are deterministic
        self.par = {}

    def _tune(self, U, gram):
        pass

    def _loo_matrix(self, U):
        n = len(U)
        R = np.eye(n)
        for i in range(n):
            o = np.arange(n) != i
            R[i, o] = -self._weights(U[o], U[[i]])[0]
        return R

    def fit(self, X, Y, mesh=None, **kw):
        self.X, self.Y = np.asarray(X, float), np.asarray(Y, np.float32)
        self.scale = Scaler(self.X)
        U = self.scale(self.X)
        D = self.Y.astype(float)
        D -= D.mean(0)
        self._tune(U, lambda: (D * area_weights(mesh, D.shape[1])) @ D.T)
        self.sd = np.sqrt(((self._loo_matrix(U) @ D) ** 2).mean(0)).astype(np.float32)
        return self

    def predict(self, Xnew):
        W = self._weights(self.scale(self.X), self.scale(Xnew))
        m = W @ self.Y.astype(float)
        return m, np.broadcast_to(self.sd.astype(float), m.shape).copy()

    def save(self, path):
        save_arrays(path, {"model": self.name, "par": self.par}, X=self.X, Y=self.Y, sd=self.sd)

    def load(self, path):
        meta, a = load_arrays(path)
        if meta["model"] != self.name:
            raise ValueError(f"file holds a {meta['model']} model")
        self.par, self.X, self.Y, self.sd = meta["par"], a["X"], a["Y"], a["sd"]
        self.scale = Scaler(self.X)
        return self


class Nearest(_Interpolator):
    name = "nearest"

    def _weights(self, U, Q):
        d = ((Q[:, None] - U[None]) ** 2).sum(-1)
        return np.eye(len(U))[d.argmin(1)]


class IDW(_Interpolator):
    """Weights 1/d^p over the k nearest runs; (k, p) minimise the leave-one-out field error on the training runs."""
    name = "idw"
    K, P = (3, 4, 6, 8, 12), (1, 2, 3, 4, 6)

    def _weights(self, U, Q, k=None, p=None):
        k, p = min(k or self.par["k"], len(U)), p or self.par["p"]
        d = np.sqrt(((Q[:, None] - U[None]) ** 2).sum(-1))
        far = np.argsort(d, axis=1, kind="stable")[:, k:]
        w = np.maximum(d, 1e-9) ** -float(p)
        np.put_along_axis(w, far, 0.0, 1)
        return w / w.sum(1, keepdims=True)

    def _tune(self, U, gram):
        G, best = gram(), np.inf
        for k in self.K:
            for p in self.P:
                self.par = {"k": k, "p": p}
                R = self._loo_matrix(U)
                e = np.einsum("ij,jk,ik->", R, G, R)
                if e < best * (1 - 1e-12):
                    best, keep = e, self.par
        self.par = keep


class Linear(_Interpolator):
    """Barycentric interpolation on the Delaunay triangulation of the scaled conditions.

    A query outside the convex hull is moved to the closest point of the hull (constant extrapolation).
    """
    name = "linear"

    def _weights(self, U, Q):
        W = np.zeros((len(Q), len(U)))
        try:
            tri = Delaunay(U)
        except QhullError:                       # fewer than 3 runs, or all on a line
            return Nearest._weights(self, U, Q)
        s = tri.find_simplex(Q, tol=1e-9)
        T = tri.transform[s]
        b = np.einsum("mij,mj->mi", T[:, :2], Q - T[:, 2])
        b = np.c_[b, 1 - b.sum(1)]
        e = tri.convex_hull                      # hull edges (E, 2)
        a, v = U[e[:, 0]], U[e[:, 1]] - U[e[:, 0]]
        for i in range(len(Q)):
            if s[i] >= 0:
                W[i, tri.simplices[s[i]]] = b[i]
            else:
                t = np.clip(((Q[i] - a) * v).sum(1) / (v * v).sum(1), 0, 1)
                k = ((a + t[:, None] * v - Q[i]) ** 2).sum(1).argmin()
                W[i, e[k]] = 1 - t[k], t[k]
        return W


class TPS(_Interpolator):
    """Thin-plate spline through all runs plus a linear trend, in the scaled conditions. No smoothing, nothing tuned.

    Unlike the other controls it can overshoot the training values, and it extrapolates outside the convex hull.
    """
    name = "tps"

    def _weights(self, U, Q):
        if np.linalg.matrix_rank(np.c_[np.ones(len(U)), U]) < U.shape[1] + 1:      # too few runs, or all on a line
            return Nearest._weights(self, U, Q)
        return RBFInterpolator(U, np.eye(len(U)), kernel="thin_plate_spline", degree=1)(Q)

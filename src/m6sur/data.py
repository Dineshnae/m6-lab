"""Data layer for the surrogate track.

Loads any dataset folder in the format of SPEC 8.3 / 8.4:

    cases.csv          case_id, mach, alpha_deg, split (train|test|tunnel), fold (0..K-1, empty if not train)
    surface_mesh.npz   points (P,3), faces (F,4) or (F,3), location "node" | "face"
    cp.npy             (cases, n) float32, n = P for node data, F for face data
    cf.npy             (cases, n, 3) float32, optional

Row i of cases.csv is row i of cp.npy. Triangles in a quad array repeat the last vertex or hold -1 as fourth entry (as in data/grids).
Rules built in: splits are by simulation; tunnel and test rows never receive a fold.
"""
from __future__ import annotations

import csv
import logging
import os
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.spatial import ConvexHull, Delaunay, QhullError, cKDTree

log = logging.getLogger(__name__)

# SPEC section 5 reference values (metres)
C_ROOT = 0.810491484086
SEMISPAN = 1.1963
S_REF = 1.15315084119231 * C_ROOT**2
C_REF = 0.801672958512342 * C_ROOT
ETA_STATIONS = (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99)


# ---------------------------------------------------------------- mesh geometry
def as_quads(faces):
    """(F,4) array in which a triangle repeats its last vertex. Also accepts (F,3), and -1 as fourth entry."""
    faces = np.asarray(faces)
    if faces.shape[1] == 3:
        return np.c_[faces, faces[:, -1]]
    return np.where(faces < 0, faces[:, [2]], faces)


def triangulate(faces):
    """Triangles (T,3) of a quad or triangle array, and the parent face of each."""
    q = as_quads(faces)
    tri = np.r_[q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    parent = np.tile(np.arange(len(q)), 2)
    ok = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])
    return tri[ok], parent[ok]


def _both_diagonals(faces):
    """All four triangles of each quad (each to be counted with weight 1/2), and their parents.

    Averaging the two diagonals keeps areas and node weights independent of the vertex order, so a mirrored
    mesh gets exactly mirrored weights. For a triangle stored as a quad the result is the plain triangle.
    """
    q = as_quads(faces)
    return (np.r_[q[:, [0, 1, 2]], q[:, [0, 2, 3]], q[:, [0, 1, 3]], q[:, [1, 2, 3]]],
            np.tile(np.arange(len(q)), 4))


def face_geometry(points, faces):
    """Centres, unit normals and areas. Orientation follows the vertex order."""
    tri, parent = _both_diagonals(faces)
    a, b, c = (points[tri[:, k]] for k in range(3))
    v = 0.25 * np.cross(b - a, c - a)
    s = np.linalg.norm(v, axis=1)
    n = len(faces)
    vec = np.stack([np.bincount(parent, v[:, k], n) for k in range(3)], 1)
    area = np.bincount(parent, s, n)
    mid = (a + b + c) / 3.0
    cen = np.stack([np.bincount(parent, s * mid[:, k], n) for k in range(3)], 1)
    cen /= np.maximum(area, 1e-300)[:, None]
    nrm = vec / np.maximum(np.linalg.norm(vec, axis=1), 1e-300)[:, None]
    return cen, nrm, area


def node_geometry(points, faces):
    """Lumped node area vectors (P,3) and areas (P,): one third of each triangle to each corner."""
    tri, _ = _both_diagonals(faces)
    a, b, c = (points[tri[:, k]] for k in range(3))
    v = 0.25 * np.cross(b - a, c - a)
    s = np.linalg.norm(v, axis=1)
    n = len(points)
    vec = np.stack([np.bincount(tri.ravel(), np.repeat(v[:, k] / 3, 3), n) for k in range(3)], 1)
    return vec, np.bincount(tri.ravel(), np.repeat(s / 3, 3), n)


def face_to_node(faces, face_areas, n_points):
    """Sparse (P,F) matrix: area-weighted average of face values at the nodes."""
    q = as_quads(faces)
    f = np.repeat(np.arange(len(q)), 4)
    v = q.ravel()
    keep = np.ones(len(v), bool)
    keep[3::4] = q[:, 3] != q[:, 2]          # do not count a triangle's repeated vertex twice
    w = np.repeat(face_areas, 4)
    m = sparse.csr_matrix((w[keep], (v[keep], f[keep])), (n_points, len(q)))
    s = np.asarray(m.sum(1)).ravel()
    return sparse.diags(1.0 / np.where(s > 0, s, 1.0)) @ m


# ---------------------------------------------------------------- splits and folds
def _unit(X):
    X = np.asarray(X, float)
    lo, span = X.min(0), np.ptp(X, axis=0)
    return (X - lo) / np.where(span > 0, span, 1.0)


def hull_vertices(X):
    """Boolean mask of the convex-hull vertices of the points in the (Mach, alpha) plane."""
    m = np.zeros(len(X), bool)
    m[ConvexHull(_unit(X)).vertices] = True
    return m


def inside_hull(Xq, Xtrain, tol=1e-9):
    """True where a query condition lies in the convex hull of the training conditions."""
    Xq, Xtrain = np.atleast_2d(np.asarray(Xq, float)), np.asarray(Xtrain, float)
    lo, span = Xtrain.min(0), np.ptp(Xtrain, axis=0)
    if len(Xtrain) < 3 or (span == 0).any():
        return np.zeros(len(Xq), bool)
    try:
        return Delaunay((Xtrain - lo) / span).find_simplex((Xq - lo) / span, tol=tol) >= 0
    except QhullError:
        return np.zeros(len(Xq), bool)


def choose_test(X, n_test=12, n_edge=4):
    """Deterministic held-out set: n_edge hull vertices, the rest space-filling in the interior.

    Uses the conditions only, never the fields. Hull vertices are taken by farthest-point order,
    starting from the one farthest from the centroid. The rest minimise the mean squared distance from
    every run to its nearest test run (swap descent from a farthest-point start).
    """
    U = _unit(X)
    if not 0 <= n_edge <= n_test < len(U):
        raise ValueError("need 0 <= n_edge <= n_test < number of runs")
    hv = hull_vertices(X)
    D = ((U[:, None] - U[None]) ** 2).sum(-1)

    def farthest(chosen, pool, k):
        chosen = list(chosen)
        for _ in range(k):
            left = [i for i in pool if i not in chosen]
            if chosen:
                chosen.append(max(left, key=lambda i: (D[i, chosen].min(), -i)))
            else:
                chosen.append(max(left, key=lambda i: (((U[i] - U.mean(0)) ** 2).sum(), -i)))
        return chosen

    edge = farthest([], np.flatnonzero(hv), min(n_edge, int(hv.sum())))
    pool = [int(i) for i in np.flatnonzero(~hv)]
    sel = farthest(edge, pool, n_test - len(edge))
    cost = D[:, sel].min(1).mean()
    improved = True
    while improved:
        improved = False
        for k in range(len(edge), n_test):
            for j in pool:
                if j in sel:
                    continue
                trial = sel[:k] + [j] + sel[k + 1:]
                c = D[:, trial].min(1).mean()
                if c < cost - 1e-12:
                    sel, cost, improved = trial, c, True
    return np.array(sorted(sel))


def make_folds(X, n_folds=10, seed=0):
    """Fold number per run, stratified in the (Mach, alpha) plane.

    Runs are ordered along a snake (Mach strips, alternating alpha direction) and cut into consecutive
    blocks of n_folds neighbours; each block gives its runs to different folds. Sizes differ by at most 1.
    """
    U = _unit(X)
    n = len(U)
    if n < n_folds:
        raise ValueError("fewer runs than folds")
    n_strips = max(1, int(round(np.sqrt(n / n_folds))))
    order = []
    for s, idx in enumerate(np.array_split(np.lexsort((U[:, 1], U[:, 0])), n_strips)):
        idx = idx[np.lexsort((U[idx, 0], U[idx, 1]))]
        order.extend(idx[::-1] if s % 2 else idx)
    rng = np.random.default_rng(seed)
    fold = np.empty(n, int)
    for b in range(0, n, n_folds):
        blk = order[b:b + n_folds]
        fold[blk] = rng.permutation(n_folds)[:len(blk)]
    return fold


# ---------------------------------------------------------------- mirror symmetry
class MirrorMap:
    """Maps a field at +alpha to the field at -alpha of a wing symmetric about z = 0.

    `apply(f)[i]` is the value of f at the reflection of point i. Exact node permutation if the mesh has
    mirrored pairs (kind "permutation"), otherwise local interpolation (kind "interpolation").
    For vector fields use `apply_vector`, which also flips the z component.

    Prefer meshes with mirrored pairs. Interpolation is not exact: where the field changes strongly across one
    cell (leading edge at the tip) Cp errors of several tenths remain (numbers in NOTES.md). Rows whose absolute
    weights sum to more than `max_abs_weight` are extrapolating and take the nearest value instead; this bounds
    the amplification but does not recover what the mesh does not resolve. The kind in use is logged, as a
    warning for interpolation.
    """

    def __init__(self, points, normals=None, tol=1e-6, k=10, max_abs_weight=1.5):
        P = np.asarray(points, float)
        R = P * [1, 1, -1]
        d, i = cKDTree(P).query(R)
        self.max_distance, self.median_distance = float(d.max()), float(np.median(d))
        self.n = len(P)
        self.n_limited = 0
        if d.max() <= tol and len(np.unique(i)) == len(P):
            self.kind, self.index = "permutation", i
            self.matrix = sparse.csr_matrix((np.ones(self.n), (np.arange(self.n), i)), (self.n, self.n))
            log.info("mirror map: exact permutation, %d points, largest distance %.1e m", self.n, self.max_distance)
            return
        if normals is None:
            raise ValueError("a mesh without mirrored pairs needs normals, to keep upper and lower apart")
        self.kind, self.index = "interpolation", None
        N = np.asarray(normals, float)
        RN = N * [1, 1, -1]
        k = min(k, self.n)
        # the normal enters the distance, so thin trailing edges do not mix upper and lower points
        scale = 0.1 * np.ptp(P[:, 0])
        d, j = cKDTree(np.c_[P, scale * N]).query(np.c_[R, scale * RN], k=k)
        # weighted local linear fit in the tangent plane of the target
        t1 = np.cross(RN, np.where(np.abs(RN[:, [1]]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]]))
        t1 /= np.linalg.norm(t1, axis=1)[:, None]
        t2 = np.cross(RN, t1)
        dx = P[j] - R[:, None]
        h = d[:, [-1]] + 1e-12
        w = np.exp(-4.0 * (d / h) ** 2)
        A = np.stack([np.ones_like(d), np.einsum("nkd,nd->nk", dx, t1) / h,
                      np.einsum("nkd,nd->nk", dx, t2) / h], 2)
        G = np.einsum("nki,nk,nkj->nij", A, w, A) + 1e-6 * np.eye(3)
        e0 = np.zeros((self.n, 3, 1))
        e0[:, 0] = 1.0
        c = np.einsum("nki,ni,nk->nk", A, np.linalg.solve(G, e0)[..., 0], w)
        c /= c.sum(1, keepdims=True)
        far = ~(np.abs(c).sum(1) <= max_abs_weight)         # also catches non-finite weights
        c[far] = 0.0
        c[far, 0] = 1.0                                     # query results are sorted: column 0 is the nearest
        self.n_limited = int(far.sum())
        log.warning("mirror map: INTERPOLATION, no exact node pairs (%d points, largest distance %.1e m, %d set to "
                    "the nearest value); measure its error before using mirrored fields for training",
                    self.n, self.max_distance, self.n_limited)
        self.matrix = sparse.csr_matrix((c.ravel(), (np.repeat(np.arange(self.n), k), j.ravel())),
                                        (self.n, self.n))

    def apply(self, F):
        F = np.asarray(F)
        if self.index is not None:
            return F[..., self.index]
        return (self.matrix @ F.T).T.astype(F.dtype)

    def apply_vector(self, V):
        V = np.asarray(V)
        out = V[..., self.index, :] if self.index is not None else np.stack(
            [self.apply(V[..., k]) for k in range(3)], -1)
        return out * np.array([1, 1, -1], V.dtype)

    def round_trip_rmse(self, F, weights=None):
        """RMS of f - mirror(mirror(f)): two interpolation errors, so an upper-side estimate of one."""
        e = (np.asarray(F, float) - self.apply(self.apply(np.asarray(F, float)))) ** 2
        w = np.ones(self.n) if weights is None else weights
        return np.sqrt((e * w).sum(-1) / w.sum())


# ---------------------------------------------------------------- section cut
def section_cut(points, faces, y):
    """Cut the surface edges with the plane y = const.

    Returns v0, v1, w, xyz: a nodal field at the cut is w * f[v0] + (1 - w) * f[v1] (SPEC 8.4 station format).
    Quad diagonals are not used. Points come sorted by x, not by contour.
    """
    q = as_quads(faces)
    e = np.r_[q[:, [0, 1]], q[:, [1, 2]], q[:, [2, 3]], q[:, [3, 0]]]
    e = np.unique(np.sort(e[e[:, 0] != e[:, 1]], axis=1), axis=0)
    ya, yb = points[e[:, 0], 1], points[e[:, 1], 1]
    hit = (ya - y) * (yb - y) <= 0
    hit &= ya != yb
    v0, v1 = e[hit].T
    w = (points[v1, 1] - y) / (points[v1, 1] - points[v0, 1])
    xyz = w[:, None] * points[v0] + (1 - w)[:, None] * points[v1]
    _, first = np.unique(np.round(xyz, 9), axis=0, return_index=True)  # a node on the plane is hit by several edges
    first = first[np.argsort(xyz[first, 0], kind="stable")]
    return v0[first], v1[first], w[first], xyz[first]


# ---------------------------------------------------------------- dataset
class Dataset:
    """One dataset folder. Fields are memory-mapped; nothing large is read until it is indexed."""

    def __init__(self, folder):
        self.folder = Path(folder).expanduser()
        with open(self.folder / "cases.csv", newline="") as f:
            r = csv.DictReader(f)
            self.columns = list(r.fieldnames)
            self.rows = list(r)
        self.case_ids = [r["case_id"] for r in self.rows]
        if len(set(self.case_ids)) != len(self.case_ids):
            raise ValueError("duplicate case_id in cases.csv")
        self.X = np.array([[float(r["mach"]), float(r["alpha_deg"])] for r in self.rows])
        self.Y = np.load(self.folder / "cp.npy", mmap_mode="r")
        p = self.folder / "cf.npy"
        self.cf = np.load(p, mmap_mode="r") if p.exists() else None
        with np.load(self.folder / "surface_mesh.npz") as z:
            self.mesh = {k: z[k] for k in z.files}
        self.location = str(self.mesh["location"])
        P, F = self.mesh["points"], self.mesh["faces"]
        if self.location == "face":
            self.coords, self.normals, self.weights = face_geometry(P, F)
            self.area_vectors = self.normals * self.weights[:, None]
        elif self.location == "node":
            self.area_vectors, self.weights = node_geometry(P, F)
            self.coords = P
            self.normals = self.area_vectors / np.maximum(
                np.linalg.norm(self.area_vectors, axis=1), 1e-300)[:, None]
        else:
            raise ValueError(f"unknown location {self.location!r}")
        want = (len(self.rows), len(self.coords))
        if self.Y.shape != want or (self.cf is not None and self.cf.shape != want + (3,)):
            raise ValueError(f"field shapes do not match cases x points {want}")
        self._mirror = None

    # assignment -------------------------------------------------
    @property
    def split(self):
        return np.array([(r.get("split") or "") for r in self.rows])

    @property
    def fold(self):
        """Fold per case, -1 for cases outside cross-validation."""
        return np.array([int(r["fold"]) if (r.get("fold") or "") != "" else -1 for r in self.rows])

    @property
    def train_index(self):
        return np.flatnonzero(self.split == "train")

    @property
    def test_index(self):
        return np.flatnonzero(self.split == "test")

    @property
    def tunnel_index(self):
        return np.flatnonzero(self.split == "tunnel")

    @property
    def folds(self):
        return sorted(set(self.fold[self.train_index].tolist()) - {-1})

    def cv(self):
        """Yield (fold, fit_index, validation_index), all inside the training split."""
        tr, f = self.train_index, self.fold
        if (f[tr] < 0).any() or not len(tr):
            raise ValueError("no complete fold assignment; run assign_splits first")
        for k in self.folds:
            yield k, tr[f[tr] != k], tr[f[tr] == k]

    def assign_splits(self, n_test=12, n_folds=10, n_edge=4, seed=0, overwrite=False):
        """Choose test runs and folds from the conditions only and store them in cases.csv.

        Rows marked "tunnel" are left alone. Refuses to change an existing assignment unless overwrite=True.
        """
        split = self.split
        if not overwrite and ((split == "test") | (split == "train")).any():
            raise RuntimeError("cases.csv already has a split; pass overwrite=True to replace it")
        idx = np.flatnonzero(split != "tunnel")
        test = idx[choose_test(self.X[idx], n_test, n_edge)] if n_test else np.array([], int)
        train = np.setdiff1d(idx, test)
        fold = make_folds(self.X[train], n_folds, seed)
        hull = hull_vertices(self.X[idx])
        for r in self.rows:
            r["fold"], r["hull_vertex"] = "", ""
        for i, h in zip(idx, hull):
            self.rows[i]["hull_vertex"] = str(int(h))
        for i in test:
            self.rows[i]["split"] = "test"
        for i, k in zip(train, fold):
            self.rows[i]["split"], self.rows[i]["fold"] = "train", str(int(k))
        for c in ("split", "fold", "hull_vertex"):
            if c not in self.columns:
                self.columns.append(c)
        self._write_cases()

    def _write_cases(self):
        tmp = self.folder / "cases.csv.tmp"
        with open(tmp, "w", newline="") as f:
            w = csv.DictWriter(f, self.columns, lineterminator="\n")
            w.writeheader()
            w.writerows(self.rows)
        os.replace(tmp, self.folder / "cases.csv")

    # fields -----------------------------------------------------
    @property
    def mirror(self):
        if self._mirror is None:
            self._mirror = MirrorMap(self.coords, self.normals)
        return self._mirror

    def subsample(self, n, seed=0, gamma=0.5):
        """Random points without replacement, drawn with probability proportional to area**gamma.

        Returns (indices, weights). Weights sum to the total area and make weighted means over the sample
        estimate area means over the surface. gamma 0 = uniform over points, 1 = uniform over area.
        """
        N = len(self.weights)
        if n >= N:
            return np.arange(N), self.weights.copy()
        p = np.maximum(self.weights, 1e-300) ** gamma
        i = np.sort(np.random.default_rng(seed).choice(N, n, replace=False, p=p / p.sum()))
        w = self.weights[i] / p[i]
        return i, w * self.weights.sum() / w.sum()

    def to_nodes(self, F):
        """Field(s) (..., n) at the mesh nodes; face data are averaged with area weights."""
        if self.location == "node":
            return np.asarray(F)
        if not hasattr(self, "_f2n"):
            self._f2n = face_to_node(self.mesh["faces"], self.weights, len(self.mesh["points"]))
        return (self._f2n @ np.asarray(F).T).T

    def section(self, F, eta):
        """Chordwise cut of one field: dict with x_c, z, upper (bool), value. x/c uses the local cut chord."""
        v0, v1, w, xyz = section_cut(self.mesh["points"], self.mesh["faces"], eta * SEMISPAN)
        f = self.to_nodes(F)
        x = xyz[:, 0]
        return {"x_c": (x - x.min()) / np.ptp(x), "z": xyz[:, 2], "upper": xyz[:, 2] >= 0,
                "value": w * f[v0] + (1 - w) * f[v1], "chord": float(np.ptp(x))}

    def loads(self, i):
        """CL, CD, CMy, CDp, CDv of case i, integrated from stored cp and cf with the SPEC reference values.

        Uses only the surface present in the mesh file. A closed surface is assumed for the p_inf term.
        """
        a, A = np.deg2rad(self.X[i, 1]), self.area_vectors
        fp = -np.asarray(self.Y[i], float)[:, None] * A
        fv = np.zeros_like(fp) if self.cf is None else np.asarray(self.cf[i], float) * self.weights[:, None]
        drag = lambda v: (v[:, 0].sum() * np.cos(a) + v[:, 2].sum() * np.sin(a)) / S_REF
        f = fp + fv
        x = self.coords
        return {"CL": (-f[:, 0].sum() * np.sin(a) + f[:, 2].sum() * np.cos(a)) / S_REF, "CD": drag(f),
                "CMy": (x[:, 2] * f[:, 0] - x[:, 0] * f[:, 2]).sum() / (S_REF * C_REF),
                "CDp": drag(fp), "CDv": drag(fv)}

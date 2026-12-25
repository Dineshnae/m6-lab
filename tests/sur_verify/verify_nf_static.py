"""Independent check of what enters the loss, without training: chordwise steepness against an exact gradient, mirrored faces, input features.

    python verify_nf_static.py          (machine 1, one core, under a minute, PYTHONPATH = code under test)
"""
from pathlib import Path

import numpy as np

from m6sur import data as D
from m6sur import nfield as NF

H = Path.home() / "m6"


def own_normals(P, F):
    """Unit normals from the diagonals (quads) or two edges (triangles, fourth entry -1 or repeated)."""
    q = np.where(F < 0, F[:, [2]], F) if F.shape[1] == 4 else np.c_[F, F[:, 2]]
    n = np.cross(P[q[:, 2]] - P[q[:, 0]], P[q[:, 3]] - P[q[:, 1]])
    tri = q[:, 2] == q[:, 3]
    n[tri] = np.cross(P[q[tri, 1]] - P[q[tri, 0]], P[q[tri, 2]] - P[q[tri, 0]])
    return n / np.linalg.norm(n, axis=1)[:, None]


def f(p):
    """Smooth test field and its gradient."""
    x, y, z = p.T
    v = np.sin(5 * x) * (1 + y) + 4 * z
    return v, np.c_[5 * np.cos(5 * x) * (1 + y), np.sin(5 * x), np.full(len(x), 4.0)]


for name, mesh in (("g1 faces", np.load(H / "data/grids/g1/surface.npz")), ("g2 faces", np.load(H / "data/grids/g2/surface.npz")),
                   ("g3 faces", np.load(H / "data/grids/g3/surface.npz")), ("external mesh, nodes", None)):
    if mesh is None:
        ds = D.Dataset(H / "data/ext_immordino")
        g, P, F = NF.Geometry(ds), ds.mesh["points"], ds.mesh["faces"]
        n = g.normals                                             # node normals: area-weighted, taken as given
        x = P
    else:
        P, F = mesh["points"], mesh["faces"]
        g = NF.Geometry({"points": P, "faces": F, "location": "face"})
        n, x = own_normals(P, F), g.coords
        s = np.sign((n * g.normals).sum(1))
        print(f"{name}: {len(F)} faces, own normals against the package {np.abs(n * s[:, None] - g.normals).max():.1e}, all on one side: {len(set(s)) == 1}")
    v, grad = f(x)
    t = np.c_[n[:, 2], np.zeros(len(n)), -n[:, 0]]
    t /= np.maximum(np.linalg.norm(t, axis=1), 1e-12)[:, None]
    y = x[:, 1]
    # planform of the wing from its corner points (NASA TMR sharp-edge M6): leading edge sweep 30 deg, trailing edge 15.8 deg
    c = 0.810491484086 + y * (np.tan(np.radians(15.8)) - np.tan(np.radians(30.0)))
    exact = np.abs((grad * t).sum(1)) * c
    got = g.steepness(v)[0]
    A = g.weights / g.weights.sum()
    in_ = (y < 1.10) & (np.abs(g.features[:, 0]) < 0.9)
    e = np.abs(got - exact) / np.median(exact[in_])
    o = np.argsort(e[in_])
    cum = np.cumsum(A[in_][o]) / A[in_].sum()
    print(f"{name}: chordwise steepness of a smooth field against the exact gradient, x/c 0.05 to 0.95, y < 1.10 m ({A[in_].sum():.2f} of the area): "
          f"error / median value: half of the area below {e[in_][o][np.searchsorted(cum, .5)]:.4f}, 95 % below {e[in_][o][np.searchsorted(cum, .95)]:.4f}")
    r = x * [1, 1, -1]
    i = g.mirror.index
    print(f"{name}: mirror {g.mirror.kind}, point {np.abs(x[i] - r).max():.1e} m, normal {np.abs(g.normals[i] - g.normals * [1, 1, -1]).max():.1e}, area {np.abs(g.weights[i] / g.weights - 1).max():.1e} relative, "
          f"an involution: {np.array_equal(i[i], np.arange(len(i)))}, points mapped to themselves {int((i == np.arange(len(i))).sum())}, features {np.abs(g.features[i] - g.features * [1, 1, -1, 1, 1, -1]).max():.1e}")
    ch = g.planform["te0"] + g.planform["te1"] * y - g.planform["le0"] - g.planform["le1"] * y
    print(f"{name}: fitted chord against the planform: largest relative difference {np.abs(ch / c - 1)[y < 1.15].max():.3f}; features between {g.features.min(0).round(3)} and {g.features.max(0).round(3)}\n")

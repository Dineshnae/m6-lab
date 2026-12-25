import numpy as np


def dense(p, spacing):
    """Points at even distances along a polyline."""
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], max(2, int(np.ceil(s[-1] / spacing)) + 1))
    return np.stack([np.interp(t, s, p[:, d]) for d in range(p.shape[1])], 1)


def root(f, a, b, level=1.0):
    """Points between a and b (n, 3) where f passes `level`; f - level has different signs at a and b."""
    side = f(a) > level
    for _ in range(40):
        m = 0.5 * (a + b)
        same = (f(m) > level) == side
        a, b = np.where(same[:, None], m, a), np.where(same[:, None], b, m)
    return 0.5 * (a + b)


def exact_points(f, lo, hi, n=3000, step=2e-3, seed=4):
    """Points of the surface f = 1 inside a box, found along lines parallel to the axes at random places."""
    rng, out = np.random.default_rng(seed), []
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    for d in range(3):
        t = np.arange(lo[d], hi[d], step)
        p = np.repeat(rng.uniform(lo, hi, (n, 3))[:, None], len(t), 1)
        p[:, :, d] = t
        above = f(p.reshape(-1, 3)).reshape(n, len(t)) > 1
        i, j = np.nonzero(above[:, 1:] != above[:, :-1])
        out.append(root(f, p[i, j], p[i, j + 1]))
    return np.concatenate(out)


def to_exact(f, P, reach=0.06, step=1e-3):
    """Distance of the points P from the surface f = 1 along the gradient of f (nan if it is farther than `reach`)."""
    h = 2e-4
    g = np.stack([f(P + e) - f(P - e) for e in np.eye(3) * h], 1)
    g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-30)
    t = np.arange(-reach, reach + step, step)
    v = f((P[:, None] + t[None, :, None] * g[:, None]).reshape(-1, 3)).reshape(len(P), -1) > 1
    out = np.full(len(P), np.nan)
    for k in range(len(P)):
        i = np.flatnonzero(v[k, 1:] != v[k, :-1])
        if len(i):
            out[k] = np.abs(t[i] + 0.5 * step).min()
    return out


def distance(p, P, T):
    import pyvista as pv
    m = pv.PolyData(P, np.c_[np.full(len(T), 3), T].ravel())
    return np.abs(np.asarray(pv.PolyData(p).compute_implicit_distance(m)["implicit_distance"]))


def wall_distance(p):
    """Distance of points from the wing of synthetic.py (negative inside it), measured on a ten times finer surface."""
    import pyvista as pv
    from synthetic import wing
    n = wing(960, 160, 80)[0]
    g = pv.StructuredGrid(n[..., :1], n[..., 1:2], n[..., 2:]).extract_surface(algorithm="dataset_surface").triangulate()
    d = np.asarray(pv.PolyData(np.r_[p, [[-5.0, 0.6, 0.0]]]).compute_implicit_distance(g)["implicit_distance"])
    return d[:-1] * np.sign(d[-1])


def cell_size(c, p):
    """Median edge length of the grid cell next to each point."""
    from scipy.spatial import cKDTree
    at = np.unravel_index(cKDTree(c.X.reshape(-1, 3)).query(p)[1], c.shape)
    edges = []
    for d in range(3):
        a = np.moveaxis(c.X, d, 0)
        e = np.linalg.norm(np.diff(a, axis=0), axis=-1)
        i = [at[d]] + [at[m] for m in range(3) if m != d]
        edges.append(e[np.minimum(i[0], e.shape[0] - 1), i[1], i[2]])
    return np.median(edges, axis=0)

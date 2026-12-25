"""Sonic surface: the iso-surface of local Mach number 1 round the wing.

Why not a plain contour. The rows of cells are up to 0.14 m apart along the span and a shock is two or three cells
thick. Linear interpolation between two rows whose shocks sit at different cells gives a staircase. Therefore:
  1. The crossings of Mach 1 are taken on the grid lines of the solution, by linear interpolation. These are the data.
     A crossing on a line that runs nearly along the surface is badly defined and gets a low weight.
  2. A distance function is fitted to them in index space and its zero level is the surface: the signed distance from a
     sphere that is fitted to the neighbouring crossings and their normals, with a Gaussian weight of `width` cells
     (algebraic point set surfaces, Guennebaud and Gross 2007). Round the axis of the rounded tip, where index space is
     singular, the same is done in polar coordinates.
  3. The part inside the boundary layer is removed. There the Mach number passes 1 on the way to zero at the wall, in a
     sheet that lies fractions of a millimetre to a few millimetres above the wing. Before step 1 the Mach number inside
     a thin layer is replaced by the value at its edge, so the surface comes down cleanly to the edge of the layer.
     Where the layer is thicker than THICK the flow has separated or is about to. Nothing is replaced there: the surface
     is the real one, which runs along the shear layer above the separated flow, and is cut only below CUT.
  4. The zero level is found on a lattice, long triangles are divided, all corners are put onto the zero level, and the
     result is decimated.
How far the result lies from the data of step 1 is measured and stored (m6flow/checks.py).
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter, median_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .case import closed, cp_critical, pad, pad_points, sample, total_ratio

EDGE = 0.97              # the boundary layer ends where M reaches this share of the value of the flow outside it
SEARCH = 0.15            # m, the edge of the boundary layer is looked for up to this distance from the wall
THICK, CUT = 0.010, 0.008    # m, see step 3
REACH = 2.5              # m, the surface is looked for up to this distance from the wall
HANDOVER = (3.0, 5.5)    # rows from the axis of the rounded tip, see Distance
TIGHT = 0.7              # cells, smallest radius of curvature of the surface
SPARE = 2.0              # the surface is made with up to this many times the triangles that are kept


def isentropic_mach(cp, mach):
    """Mach number that belongs to the local pressure if no total pressure has been lost."""
    p_over = 1.0 + 0.7 * mach**2 * cp                       # p / p_inf
    r = float(total_ratio(mach)) / np.maximum(p_over, 1e-6)
    return np.sqrt(np.maximum(5.0 * (r ** (1 / 3.5) - 1.0), 0.0))


def without_boundary_layer(case, kmax):
    """Mach number with the boundary layer replaced by the value of its edge, and the edge itself.

    Inside the layer the pressure hardly changes towards the wall. The Mach number is replaced there by the value that
    belongs to the local pressure and the total pressure at the edge. This is done where the layer is thinner than THICK.
    Returns (field, index position along k below which the surface is removed (ni, nj), thickness of the layer in m).
    """
    m, cp, h = case.M[:, :, :kmax], case.cp[:, :, :kmax], case.height[:, :, :kmax]
    mi = isentropic_mach(cp, case.cond["mach"])
    r = m / np.maximum(mi, 1e-6)
    top = np.where(h < SEARCH, r, 0.0).max(-1)                                    # below 1 behind a shock
    inside = r < EDGE * top[..., None]
    ke = inside.argmin(-1)                                                        # first cell outside
    ke = np.maximum(ke, 1)
    i, j = np.indices(ke.shape)
    a, b, lev = r[i, j, ke - 1], r[i, j, ke], EDGE * top
    edge = ke - 1 + np.clip((lev - a) / np.where(b == a, 1.0, b - a), 0.0, 1.0)
    # a line in the wake of a separated region may show no clear edge; single outliers are replaced by their neighbours
    edge = median_filter(np.concatenate([edge[-2:], edge, edge[:2]]), size=(3, 3), mode="nearest")[2:-2]
    k = np.arange(kmax)
    at = np.minimum(edge.astype(int), kmax - 2)
    he = h[i, j, at] + (edge - at) * (h[i, j, at + 1] - h[i, j, at])
    e = np.where(he < THICK, np.minimum(np.ceil(edge).astype(int) + 1, kmax - 1), 0)
    scale = r[i, j, e][..., None]
    out = np.where(k < e[..., None], mi * scale, m)
    # index position of the height CUT on every grid line
    n = np.clip((h < CUT).sum(-1), 1, kmax - 1)
    cut = n - 1 + (CUT - h[i, j, n - 1]) / (h[i, j, n] - h[i, j, n - 1])
    return out, np.where(he < THICK, edge, cut), he


def crossings(f, level=1.0):
    """Points on the grid lines where the padded field passes `level`: index positions, axis of the line, side."""
    pts, axes = [], []
    for d in range(3):
        a = np.moveaxis(f, d, 0)
        lo, hi = a[:-1] - level, a[1:] - level
        at = np.argwhere((lo < 0) != (hi < 0))
        t = (lo / np.where(lo == hi, 1.0, lo - hi))[tuple(at.T)]
        q = at.astype(float)
        q[:, 0] += t
        order = [1, 2]
        order.insert(d, 0)
        pts.append(q[:, order])
        axes.append(np.full(len(q), d))
    return np.concatenate(pts), np.concatenate(axes)


def oriented(q, n0, line, radius=1.8):
    """Unit normals (towards lower Mach number) and weights of the crossings.

    `n0` is a first guess of the normals, `line` the direction of the grid line that carries each crossing. The normal
    is that of the plane through the neighbouring crossings of the same sheet. The weight is the fourth power of its
    component along the grid line.
    """
    d, i = cKDTree(q).query(q, k=min(24, len(q)), distance_upper_bound=radius)
    ok = np.isfinite(d)
    i = np.where(ok, i, 0)
    ok &= np.einsum("nd,nkd->nk", n0, n0[i]) > 0.0
    w = np.where(ok, np.exp(-((np.where(ok, d, 0.0) / (0.6 * radius)) ** 2)), 0.0)
    c = np.einsum("nk,nkd->nd", w, q[i]) / w.sum(1)[:, None]
    e = q[i] - c[:, None]
    cov = np.einsum("nk,nka,nkb->nab", w, e, e)
    n = np.linalg.eigh(cov)[1][:, :, 0]
    n *= np.where((n * n0).sum(1) < 0, -1.0, 1.0)[:, None]
    few = ok.sum(1) < 5
    n[few] = n0[few]
    return n, np.maximum(np.abs((n * line).sum(1)) ** 4, 1e-3)


def _unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)


class Spheres:
    """Signed distance from the sphere that fits the neighbouring crossings and their normals best, Gaussian weight.

    The sphere is u0 + u1.y + u4 y.y = 0, with y measured from the point asked for. Its gradient is fitted to the normals,
    then u0 to the positions. Its radius is not allowed below TIGHT cells. Tangent planes in place of spheres bulge where
    the surface is strongly curved, by an amount that changes from row to row.
    The weight also falls to zero at the farthest of the `count` neighbours, so nothing jumps where that set changes.
    """

    def __init__(self, q, n, w, width, count):
        self.q, self.n, self.w, self.h, self.count = q, n, w, width, min(count, len(q))
        self.tree = cKDTree(q)

    def __call__(self, x):
        out, m = np.empty(len(x)), 800000 // self.count
        for a in range(0, len(x), m):
            y = x[a:a + m]
            d, i = self.tree.query(y, k=self.count)
            w = np.exp(-((d / self.h) ** 2) + (d[:, :1] / self.h) ** 2) * self.w[i]
            w *= (1.0 - (d / np.maximum(d[:, -1:], 1e-12)) ** 2) ** 2 + 1e-12
            w /= w.sum(1, keepdims=True)
            p, n = self.q[i] - y[:, None], self.n[i]
            mp, mn = np.einsum("nk,nkd->nd", w, p), np.einsum("nk,nkd->nd", w, n)
            pn, pp = np.einsum("nk,nkd,nkd->n", w, p, n), np.einsum("nk,nkd,nkd->n", w, p, p)
            u4 = 0.5 * (pn - (mp * mn).sum(1)) / np.maximum(pp - (mp * mp).sum(1), 1e-6)
            u4 = np.clip(u4, -0.5 / TIGHT, 0.5 / TIGHT)
            u1 = mn - 2 * u4[:, None] * mp
            u0, g = -(u1 * mp).sum(1) - u4 * pp, (u1 * u1).sum(1)
            out[a:a + m] = 2 * u0 / np.maximum(np.sqrt(g) + np.sqrt(np.maximum(g - 4 * u4 * u0, 0.0)), 0.2)
        return out


class Distance:
    """Signed distance of index positions from the sonic surface, in cells, positive in subsonic flow.

    In index space the axis of the rounded tip is not a line but a whole row of columns, and each column would get a
    surface of its own there. Next to the axis the fit is therefore made in the polar plane (r cos t, r sin t), with
    the distance r from the axis in rows and the angle t from the column, and handed over to the other one between
    HANDOVER rows from the axis.
    """

    def __init__(self, q, axis, F, width):
        self.ni, self.last = F.shape[0] - 1, F.shape[1] - 1
        n, w = oriented(q, _unit(-sample(np.stack(np.gradient(F), -1), q)), np.eye(3)[axis])
        self.w = w                                                      # of the crossings, in the order of q
        p = q
        # neighbours across the symmetry plane (index 0.5 along the span; row 0 is already the image of row 1) ...
        m = (p[:, 1] > 1.01) & (p[:, 1] < 6.5)
        p = np.concatenate([p, p[m] * [1, -1, 1] + [0, 1, 0]])
        n, w = np.concatenate([n, n[m] * [1, -1, 1]]), np.concatenate([w, w[m]])
        # ... and across the cut in the wake
        lo, hi, turn = p[:, 0] < 4, p[:, 0] > self.ni - 4, np.array([float(self.ni), 0.0, 0.0])
        p = np.concatenate([p, p[lo] + turn, p[hi] - turn])
        self.flat = Spheres(p, np.concatenate([n, n[lo], n[hi]]), np.concatenate([w, w[lo], w[hi]]), width, 40)

        self.round = None
        m = q[:, 1] > self.last - HANDOVER[1] - 3.5
        if m.sum() >= 40:
            u, t = self.chart(q[m]), 2 * np.pi * q[m, 0] / self.ni
            line = np.stack([np.stack([-np.sin(t), np.cos(t), 0 * t], 1), np.stack([np.cos(t), np.sin(t), 0 * t], 1),
                             np.tile([0.0, 0.0, 1.0], (len(t), 1))], 1)[np.arange(len(t)), axis[m]]
            g = np.stack([sample(F, self.back(u + e)) - sample(F, self.back(u - e)) for e in 0.5 * np.eye(3)], 1)
            u, line, n0 = _one_per_cube(u, axis[m], line, _unit(-g))
            if len(u) >= 40:
                self.round = Spheres(u, *oriented(u, n0, _unit(line)), width, 100)

    def chart(self, x):
        """Index position -> polar plane. The first ring of cell centres lies half a row from the axis."""
        r = self.last - x[:, 1]
        r, t = np.where(np.abs(r) >= 1, r - 0.5 * np.sign(r), 0.5 * r), 2 * np.pi * x[:, 0] / self.ni
        return np.stack([r * np.cos(t), r * np.sin(t), x[:, 2]], 1)

    def back(self, u):
        r, t = np.hypot(u[:, 0], u[:, 1]), np.arctan2(u[:, 1], u[:, 0]) % (2 * np.pi)
        return np.stack([t * self.ni / (2 * np.pi), self.last - np.where(r >= 0.5, r + 0.5, 2 * r), u[:, 2]], 1)

    def near(self, x, radius):
        return np.isfinite(self.flat.tree.query(x, distance_upper_bound=radius)[0])

    def __call__(self, x):
        x = closed(x, (self.ni + 1, self.last + 1))
        if self.round is None:
            return self.flat(x)
        s = np.clip((x[:, 1] - self.last + HANDOVER[1]) / (HANDOVER[1] - HANDOVER[0]), 0, 1)
        s = s * s * (3 - 2 * s)
        out, a, b = np.zeros(len(x)), s < 1, s > 0
        out[a] = (1 - s[a]) * self.flat(x[a])
        out[b] += s[b] * self.round(self.chart(x[b]))
        return out

    def project(self, x, free, steps=2, h=0.05):
        """Move points onto the zero level (Newton steps). `free` (n, 3) tells which indices of a point may change."""
        x = x.copy()
        for _ in range(steps):
            f = self(x)
            g = np.stack([(self(x + e) - self(x - e)) / (2 * h) for e in np.eye(3) * h], 1) * free
            move = -(f / np.maximum((g * g).sum(1), 0.05))[:, None] * g
            size = np.linalg.norm(move, axis=1, keepdims=True)
            x += move * np.minimum(1.0, 0.3 / np.maximum(size, 1e-12))
        return x


def _one_per_cube(u, axis, line, n0, size=0.5):
    """Mean of the crossings in each cube of `size`, per direction of the grid line and side of the surface."""
    key = np.c_[np.floor(u / size), axis, n0 > 0].astype(int)
    inv = np.unique(key, axis=0, return_inverse=True)[1].reshape(-1)
    m = np.bincount(inv)
    mean = [np.stack([np.bincount(inv, a[:, d]) / m for d in range(3)], 1) for a in (u, line, n0)]
    return mean[0], mean[1], _unit(mean[2])


def levels(case, kmax, fine=0.011):
    """Index positions of the finer lattice on which the distance function is contoured (three increasing lists)."""
    ni, nj = case.shape[:2]
    x = case.X[:, nj // 4, 0]
    step = np.linalg.norm(np.diff(np.concatenate([x, x[:1]]), axis=0), axis=1)
    step[-1] = 0.0
    I = np.concatenate([i + np.arange(max(1, int(np.ceil(s / fine)))) / max(1, int(np.ceil(s / fine)))
                        for i, s in enumerate(step)] + [[ni]])
    y = np.r_[0.0, case.X[ni // 2, :case.j_tip, 0, 1]]
    J = [[0.5]]
    for j in range(len(y) - 1):
        m = max(1, int(np.ceil((y[j + 1] - y[j]) / fine)))
        a, b = (0.5, 1.0) if j == 0 else (j, j + 1.0)
        J.append(a + (b - a) * (np.arange(m) + 1) / m)
    J = np.concatenate(J + [np.arange(case.j_tip + 1, nj + 2)])
    h = np.median(case.height[:, :, :kmax], axis=(0, 1))
    d, z = [0.0, 0.0004, 0.0008], 0.0012
    while z < h[-1]:
        d.append(z)
        z += min(max(0.0006, 0.35 * z), fine)
    return I, J, np.interp(d, h, np.arange(kmax))


def surface(case, width=1.3, fine=0.011, max_triangles=25000, min_area=2e-4):
    """The sonic surface. Returns (points, triangles, cp, report, internals) or None if the flow is subsonic everywhere."""
    import pyvista as pv

    ni, nj, _ = case.shape
    med = np.median(case.height, axis=(0, 1))
    kmax = int(np.searchsorted(med, REACH))
    field, edge, edge_h = without_boundary_layer(case, kmax)
    F, X = pad(field), pad_points(case.X[:, :, :kmax])
    if not (F > 1).any():
        return None
    if (F[:, :, -1] > 1).any():
        raise SystemExit(f"supersonic flow {REACH} m away from the wing: raise REACH in sonic.py")
    q, axis = crossings(F)
    seam = q[:, 0] < ni - 1e-9                                         # the closing column repeats column 0
    q, axis = q[seam], axis[seam]
    dist = Distance(q, axis, F, width)

    # the lower end of the surface as a smooth function of the position on the wing
    e = gaussian_filter(np.concatenate([edge[-4:], edge, edge[:4]]), 0.7, mode="nearest")[4:-4]
    E = np.repeat(pad(e[..., None]), 2, axis=2)
    for attempt in range(6):
        I, J, K = levels(case, kmax, fine)
        grid = np.stack(np.meshgrid(I, J, K, indexing="ij"), -1).reshape(-1, 3)
        band = dist.near(grid, 1.7)
        phi = np.where(sample(F, grid) > 1.0, -3.0, 3.0)
        phi[band] = dist(grid[band])
        im = pv.ImageData(dimensions=(len(I), len(J), len(K)))
        im["phi"] = phi.reshape(len(I), len(J), len(K)).ravel(order="F")
        s = im.contour([0.0], scalars="phi", method="flying_edges")
        v = np.stack([np.interp(s.points[:, d], np.arange(len(a)), a) for d, a in enumerate((I, J, K))], 1)
        v = dist.project(v, _free(v, nj + 1))
        s["outside"] = v[:, 2] - sample(E, np.c_[v[:, :2], np.zeros(len(v))])
        s["index"] = v
        s = s.clip_scalar(scalars="outside", value=0.0, invert=False)
        s.points = sample(X, s["index"], 3)
        s = _finer(s.triangulate(), 1.6 * fine)
        if s.n_cells <= SPARE * max_triangles or attempt == 5:
            break
        fine *= 1.02 * np.sqrt(s.n_cells / (SPARE * max_triangles))
    v = np.asarray(s["index"], float)
    v = dist.project(v, _free(v, nj + 1))
    s["index"], s.points = v, sample(X, v, 3)
    s, dropped = _pieces(_join(s), min_area)
    before = s.n_cells
    if before > max_triangles:
        s = _reduce(s, max_triangles, ni, nj + 1)
    P, T, v = np.asarray(s.points, float), s.faces.reshape(-1, 4)[:, 1:], np.asarray(s["index"], float)
    p0 = sample(pad(case.p0r[:, :, :kmax]), v)
    mach = case.cond["mach"]
    star = cp_critical(mach)
    # at Mach 1 the pressure is 0.528 times the local total pressure
    cp = (star + 2 / (1.4 * mach**2)) * p0 - 2 / (1.4 * mach**2)
    # the corners of a triangle run anticlockwise seen from the subsonic side
    c = P[T]
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    if (n * _towards_subsonic(X, F, corners(v, T, ni, nj + 1).mean(1))).sum() < 0:
        T = T[:, ::-1]
    rep = dict(crossings=int(len(q)), lattice_m=round(float(fine), 5), triangles=int(len(T)),
               triangles_before_decimation=int(before), pieces_dropped_m2=dropped)
    return P, T, cp, rep, dict(q=q, w=dist.w, axis=axis, v=v, edge=edge, edge_h=edge_h, field=F, kmax=kmax)


def _free(v, last):
    """Which of its three indices a point may change when it is moved: those on the symmetry plane and on the tip axis
    stay there."""
    inner, pole = v[:, 1] > 0.5 + 1e-6, v[:, 1] > last - 1e-6
    return np.stack([~pole, inner & ~pole, np.ones(len(v), bool)], 1)


def _finer(s, longest):
    """Triangles with sides longer than `longest` (m) are divided. The rows of cells fan out with the distance from the
    wing, so the lattice, which is made for their distance at the wing, is too coarse far away from it."""
    s = s.subdivide_adaptive(max_edge_len=longest, max_tri_area=1e30)
    return _mesh(np.asarray(s.points, float), s.faces.reshape(-1, 4)[:, 1:], np.asarray(s["index"], float))


def corners(v, T, ni, last):
    """Corners of the triangles in index space (n, 3, 3), in one piece also where they lie across the cut in the wake."""
    c = v[T].copy()
    pole = c[..., 1] > last - 1e-6                                      # on the tip axis the column has no meaning
    ref = np.take_along_axis(c[..., 0], pole.argmin(1)[:, None], 1)
    c[..., 0] = np.where(pole, ref, c[..., 0] - ni * np.round((c[..., 0] - ref) / ni))
    return c


def _towards_subsonic(X, F, v):
    """Unit vectors in space along which the Mach number falls, at index positions."""
    lo, hi = np.array([0.25, 0.75, 0.25]), np.array(F.shape) - 1.25
    v = np.clip(closed(v, F.shape), lo, hi)
    e = np.eye(3) * 0.25
    J = np.stack([(sample(X, v + d) - sample(X, v - d)) / 0.5 for d in e], 2)
    g = np.stack([(sample(F, v + d) - sample(F, v - d)) / 0.5 for d in e], 1)
    return -_unit(np.einsum("nba,nb->na", np.linalg.pinv(J), g))


def _join(s, tol=1e-6):
    """Join points that coincide (along the cut in the wake and on the tip axis), so that the shading has no seam there."""
    P, T = np.asarray(s.points, float), s.faces.reshape(-1, 4)[:, 1:]
    a = cKDTree(P).query_pairs(tol, output_type="ndarray")
    group = connected_components(coo_matrix((np.ones(len(a)), (a[:, 0], a[:, 1])), shape=(len(P), len(P))), directed=False)[1]
    first = np.unique(group, return_index=True)[1]
    T = group[T]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]
    used = np.unique(T)
    new = np.full(len(first), -1)
    new[used] = np.arange(len(used))
    return _mesh(P[first][used], new[T], np.asarray(s["index"])[first][used])


def _mesh(P, T, index):
    import pyvista as pv
    s = pv.PolyData(P, np.c_[np.full(len(T), 3), T].ravel())
    s["index"] = index
    return s


def _reduce(s, target, ni, last):
    """Quadric decimation to `target` triangles, which first removes the slivers next to the tip axis.

    The new points are put back on the surface before it and take their index position from there.
    """
    d = _mesh(s.points, s.faces.reshape(-1, 4)[:, 1:], s["index"])
    d.clear_data()
    d = d.decimate(1 - 0.99 * target / s.n_cells, volume_preservation=True, boundary_constraints=True, boundary_weight=10.0)
    cell, p = s.find_closest_cell(d.points, return_closest_point=True)
    t = s.faces.reshape(-1, 4)[cell, 1:]
    a, b, c = (np.asarray(s.points, float)[t[:, m]] for m in range(3))
    n = np.cross(b - a, c - a)
    area = np.maximum((n * n).sum(1), 1e-300)
    w = np.stack([(np.cross(c - b, p - b) * n).sum(1), (np.cross(a - c, p - c) * n).sum(1)], 1) / area[:, None]
    w = np.clip(np.c_[w, 1 - w.sum(1)], 0, 1)
    w /= w.sum(1, keepdims=True)
    index = corners(np.asarray(s["index"], float), t, ni, last)
    return _mesh(p, _without_flaps(d.faces.reshape(-1, 4)[:, 1:]), (index * w[..., None]).sum(1))


def _without_flaps(T):
    """The decimation can leave a triangle that hangs on an edge which already has its two neighbours: remove it."""
    for _ in range(5):
        e = np.sort(np.stack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]], 1).reshape(-1, 2), 1)
        inv, m = np.unique(e, axis=0, return_inverse=True, return_counts=True)[1:]
        m = m[inv.reshape(-1)].reshape(-1, 3)
        flap = (m > 2).any(1) & ((m == 1).sum(1) == 2)
        if not flap.any():
            break
        T = T[~flap]
    return T


def _pieces(s, min_area):
    """Without the pieces smaller than min_area (m2)."""
    c = s.connectivity()
    rid = np.asarray(c.cell_data["RegionId"])
    area = np.bincount(rid, c.compute_cell_sizes(length=False, volume=False)["Area"])
    small = np.flatnonzero(area < min_area)
    keep = ~np.isin(rid, small)
    out = c.extract_cells(np.flatnonzero(keep)).extract_surface(algorithm="dataset_surface") if len(small) else c
    return out.triangulate(), [round(float(a), 7) for a in area[small]]

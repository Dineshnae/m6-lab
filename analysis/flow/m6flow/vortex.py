"""Tip vortex: streamlines through rings round the vortex core just behind the tip trailing edge.

The rings are placed where the vortex is still resolved. Traced upstream, the lines show where the fluid of the vortex
comes from (lower side, round the tip, upper side); traced downstream they show the roll-up. The colour value is the
local total pressure over that of the free stream: 1 in undisturbed flow, lower in fluid that has been in a boundary
layer. The integration is VTK's (Runge-Kutta 4-5 with error control) on the structured block of cell centres.
"""
from __future__ import annotations

import numpy as np

from .case import C_REF, C_ROOT, SEMISPAN, chord, closed, pad, pad_points, x_le

BEHIND = 0.02            # chords of the tip section: distance of the rings behind the tip trailing edge
CORE = 0.020             # m


def block(case, kmax):
    """The solution round the wing as a VTK grid: cell centres, closed in the wake, at the wall and at both ends."""
    import pyvista as pv

    def close(a, wall, how=pad):
        return how(np.concatenate([wall[:, :, None], a[:, :, :kmax]], 2))

    zero = np.zeros(case.shape[:2])
    X = close(case.X, case.wall, pad_points)
    g = pv.StructuredGrid(X[..., 0], X[..., 1], X[..., 2])
    U = close(case.U, np.zeros(case.shape[:2] + (3,)), lambda a: pad(a, True))
    g["U"] = np.stack([U[..., d].ravel(order="F") for d in range(3)], 1)
    p_wall = case.p0r[:, :, 0] / (1 + 0.2 * case.M[:, :, 0] ** 2) ** 3.5             # no velocity: total = static pressure
    g["p0r"] = close(case.p0r, p_wall).ravel(order="F")
    g["M"] = close(case.M, zero).ravel(order="F")
    return g


def tip_edge():
    """Trailing edge of the tip section."""
    return np.array([float(x_le(SEMISPAN) + chord(SEMISPAN)), SEMISPAN, 0.0])


def core(grid, x, half=0.05):
    """Centre of the vortex in the plane x: centroid of the streamwise vorticity above half of its peak value.

    Returns the centre, the peak vorticity (times c_ref / U_inf) and the lowest total pressure ratio within 20 mm of the
    centre (the wake of the wing beside the vortex is left out).
    The window lies round the tip trailing edge: 2 `half` inboard to `half` outboard, 0.3 `half` below to 2 `half` above.
    That is where the vortex is just behind the tip. Farther downstream it may have left the window, and a larger one also
    holds the wake of the wing, whose vorticity can be the stronger one there. A centre at the edge is therefore an error.
    """
    te = tip_edge()
    near = grid.clip_box((x - 0.05, x + 0.05, te[1] - 2 * half, te[1] + half, -half, 2 * half), invert=False)
    near = near.compute_derivative(scalars="U", vorticity=True)
    s = near.slice(normal=(1, 0, 0), origin=(x, 0, 0))
    a = s.cell_data_to_point_data() if "vorticity" not in s.point_data else s
    w = np.asarray(a["vorticity"])[:, 0] * C_REF
    p = np.asarray(a.points)
    inside = (np.abs(p[:, 1] - te[1] + 0.5 * half) < 1.5 * half) & (p[:, 2] > -0.3 * half)
    w = np.where(inside, w, 0.0)
    m = w > 0.5 * w.max()
    c = np.average(p[m], axis=0, weights=w[m])
    if min(c[1] - te[1] + 2 * half, te[1] + half - c[1], c[2] + 0.3 * half, 2 * half - c[2]) < 0.2 * half:
        raise SystemExit(f"no tip vortex inside the window at x = {x:.3f} m: the centre found, y {c[1]:.3f} z {c[2]:.3f}, lies at "
                         f"its edge (y {te[1] - 2 * half:.3f} to {te[1] + half:.3f}, z {-0.3 * half:.3f} to {2 * half:.3f})")
    near = np.linalg.norm(p - c, axis=1) < CORE
    return c, float(w.max()), float(np.asarray(a["p0r"])[near if near.any() else m].min())


def stream(grid, seeds, upstream, downstream, scale=1.0):
    """Streamlines through the seeds as (points, p0r, time) running downstream, cut at the planes x = upstream, downstream."""
    import pyvista as pv

    out = []
    s = grid.streamlines_from_source(pv.PolyData(np.asarray(seeds, float)), vectors="U", integration_direction="both",
                                     integrator_type=45, initial_step_length=0.2 * scale, step_unit="cl",
                                     min_step_length=0.002 * scale, max_step_length=0.25 * scale, max_steps=20000,
                                     max_length=8.0, max_error=1e-6, terminal_speed=1e-6, compute_vorticity=False,
                                     # the default "point" locator loses the thin cells near the wall and ends the lines there
                                     interpolator_type="cell")
    lines, q = s.lines, 0
    pts, p0r, t = np.asarray(s.points), np.asarray(s["p0r"]), np.asarray(s["IntegrationTime"])
    pieces = {}
    seed = np.asarray(s.cell_data["SeedIds"])
    c = 0
    while q < len(lines):
        i = lines[q + 1:q + 1 + lines[q]]
        pieces.setdefault(int(seed[c]), []).append(i)
        q += lines[q] + 1
        c += 1
    for k in sorted(pieces):
        i = np.concatenate(pieces[k])
        i = i[np.argsort(t[i], kind="stable")]
        i = i[np.r_[True, np.diff(t[i]) > 1e-12]]
        p, v, tt = pts[i], p0r[i], t[i]
        keep = (p[:, 0] >= upstream) & (p[:, 0] <= downstream)
        a, b = int(keep.argmax()), len(keep) - int(keep[::-1].argmax())
        cut = lambda y: np.concatenate([_at(p[:, 0], y, a, upstream, -1), y[a:b], _at(p[:, 0], y, b, downstream, 1)])
        P, V, Tt = np.stack([cut(p[:, d]) for d in range(3)], 1), cut(v), cut(tt)
        out.append((P, V, (Tt - Tt[0]) / C_REF))
    return out


def march(case, kmax, seeds, direction, x_end, step=0.2, max_steps=4000):
    """The same streamlines by an independent method, as a check.

    Runge-Kutta 4 in space. The position in the grid is carried along as an index position (i, j, k) and corrected by
    Newton steps, so no cell has to be searched; the block closes in the wake (i) and over the tip axis (j). Position
    and velocity are linear between cell centres, as in VTK.
    Returns the points where the lines cross the plane x_end and the travel time. A line that reaches the wall ends
    there: its point is nan.
    """
    from scipy.spatial import cKDTree

    zero = np.zeros(case.shape[:2] + (1, 3))
    X = pad_points(np.concatenate([case.wall[:, :, None], case.X[:, :, :kmax]], 2))
    U = pad(np.concatenate([zero, case.U[:, :, :kmax]], 2), True)
    size, corner = np.array(X.shape[:3]), np.indices((2, 2, 2)).reshape(3, -1).T

    def fields(q):
        """Position, velocity and d(position)/d(index)."""
        lo = np.clip(np.floor(q).astype(int), 0, size - 2)
        t = (q - lo)[:, None]
        f = np.where(corner == 1, t, 1 - t)                             # (n, 8, 3)
        at = tuple(np.moveaxis(lo[:, None] + corner, -1, 0))
        x, u, w = X[at], U[at], f.prod(2)
        slope = np.stack([(2 * corner[:, a] - 1) * np.delete(f, a, 2).prod(2) for a in range(3)], 2)
        return np.einsum("nc,ncd->nd", w, x), np.einsum("nc,ncd->nd", w, u), np.einsum("nca,ncd->nda", slope, x)

    def find(p, q):
        """Index positions of the points p, starting from q, and the velocity there: nan where the point is outside the
        block (or already nan because an earlier stage of the step was)."""
        gone = ~np.isfinite(p).all(1)
        for _ in range(25):
            q = closed(q, size)
            x, u, J = fields(q)
            r = np.where(gone[:, None], 0.0, p - x)
            if np.linalg.norm(r, axis=1).max() < 1e-10:
                break
            d = np.einsum("nab,nb->na", np.linalg.pinv(J, rcond=1e-9), r)
            q = q + d * np.minimum(1.0, 0.7 / np.maximum(np.abs(d).max(1, keepdims=True), 1e-12))
            q[:, 1:] = np.clip(q[:, 1:], [0.0, 0.0], [2 * size[1], size[2] - 1.0])
        lost = gone | (np.linalg.norm(r, axis=1) > 1e-7)
        return q, np.where(lost[:, None], np.nan, u), J

    p = np.array(seeds, float)
    ni, last = size[0] - 1, size[1] - 1
    near = cKDTree(X[:ni, 1:last, 1:].reshape(-1, 3)).query(p)[1]
    q = np.stack(np.unravel_index(near, (ni, last - 1, size[2] - 1)), 1) + np.array([0.0, 1.0, 1.0])
    q, u, J = find(p, q)
    out, time = np.full((len(p), 3), np.nan), np.zeros(len(p))
    live = np.isfinite(u[:, 0])
    for _ in range(max_steps):
        n = np.flatnonzero(live)
        if not len(n):
            break
        a, k1 = p[n], u[n]
        rate = np.abs(np.einsum("nab,nb->na", np.linalg.pinv(J[n], rcond=1e-9), k1)).max(1)
        h = direction * np.minimum(step / np.maximum(rate, 1e-9), 0.05)[:, None]
        k2 = find(a + 0.5 * h * k1, q[n])[1]
        k3 = find(a + 0.5 * h * k2, q[n])[1]
        k4 = find(a + h * k3, q[n])[1]
        b = a + h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        cross = (a[:, 0] - x_end) * (b[:, 0] - x_end) <= 0
        f = np.where(cross, (x_end - a[:, 0]) / np.where(b[:, 0] == a[:, 0], 1.0, b[:, 0] - a[:, 0]), 1.0)
        out[n[cross]] = (a + f[:, None] * (b - a))[cross]
        time[n] += f * h[:, 0]
        p[n] = b
        q[n], u[n], J[n] = find(b, q[n])
        live[n[cross | ~np.isfinite(u[n, 0]) | (q[n, 2] <= 1e-3)]] = False
    return out, np.abs(time) / C_REF


def _at(x, y, k, level, side):
    """Value of y where x passes `level` just outside index k (empty if the line ends before)."""
    i, j = (k - 1, k) if side < 0 else (k - 1, k)
    if i < 0 or j >= len(x) or (x[i] - level) * (x[j] - level) > 0:
        return np.empty(0)
    w = (level - x[i]) / (x[j] - x[i])
    return np.array([y[i] + w * (y[j] - y[i])])


def rings(centre, radii=((0.0, 1), (0.003, 6), (0.007, 9), (0.012, 12), (0.020, 12), (0.032, 10))):
    """Seed points on circles round the core, in the plane x = const."""
    out = []
    for n, (r, m) in enumerate(radii):
        a = 2 * np.pi * (np.arange(m) + 0.5 * (n % 2)) / m
        out.append(np.stack([np.zeros(m), r * np.cos(a), r * np.sin(a)], 1))
    return centre + np.concatenate(out)

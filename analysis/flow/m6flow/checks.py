"""Comparisons that show how far the drawn layers are from the solution. The results are stored in the case file.

Every layer is compared with a second method that shares as little as possible with the first one.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from . import friction as fr
from . import vortex
from .sonic import THICK, corners
from .case import SEMISPAN, chord, cp_critical, pad, pad_points, sample, x_over_c


def spread(a, scale=1.0, digits=3):
    a = np.asarray(a, float) * scale
    a = a[np.isfinite(a)]
    if not len(a):
        return None
    return {"n": int(len(a)), "median": round(float(np.median(a)), digits),
            "p95": round(float(np.percentile(a, 95)), digits), "max": round(float(a.max()), digits)}


def to_line(p, q):
    """Distance of each point p from the polyline q."""
    if len(q) < 2:
        return np.linalg.norm(p - q[0], axis=1)
    i = cKDTree(q).query(p, k=min(4, len(q)))[1].reshape(len(p), -1)
    out = np.full(len(p), np.inf)
    for c in i.T:
        for a in (np.maximum(c - 1, 0), np.minimum(c, len(q) - 2)):
            d = q[a + 1] - q[a]
            t = np.clip(((p - q[a]) * d).sum(1) / np.maximum((d * d).sum(1), 1e-300), 0, 1)
            out = np.minimum(out, np.linalg.norm(q[a] + t[:, None] * d - p, axis=1))
    return out


# ---------------------------------------------------------------- sonic surface
def critical_rows(case):
    """Per row of the straight wing, the first and the last place on the upper surface where Cp passes the critical value.

    Returns index positions along the section (row, front, rear), nan where there is none.
    """
    star, half, out = cp_critical(case.cond["mach"]), case.shape[0] // 2, []
    for j in range(case.j_tip):
        f = case.cp[:, j, 0] - star
        i = np.arange(half - 3, case.shape[0] - 1)                       # from the nose to the upper trailing edge
        a, b = f[i], f[i + 1]
        x = i + a / np.where(a == b, 1.0, a - b)
        down, up = x[(a > 0) & (b <= 0)], x[(a <= 0) & (b > 0)]
        out.append((j, down[0] if len(down) else np.nan, up[-1] if len(up) else np.nan))
    return np.array(out)


def foot(T, c):
    """The free edge of the triangles as segments in index space (n, 2, 3): the trace at the edge of the boundary layer."""
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    at, n = np.unique(e, axis=0, return_index=True, return_counts=True)[1:]
    s = np.concatenate([c[:, [0, 1]], c[:, [1, 2]], c[:, [2, 0]]])[at[n == 1]]
    return s[(s[:, :, 1] > 0.5 + 1e-3).any(1)]                          # not the cut in the symmetry plane


def sonic_checks(case, s, raw=True):
    import pyvista as pv

    P, T, cp, _, x = s
    mesh = pv.PolyData(P, np.c_[np.full(len(T), 3), T].ravel())
    last = case.shape[1] + 1
    c = corners(x["v"], T, case.shape[0], last)                         # the triangles in index space
    out, kmax = {}, x["kmax"]
    X = pad_points(case.X[:, :, :kmax])
    E = np.repeat(pad(x["edge"][..., None]), 2, 2)
    edge = lambda q: sample(E, np.c_[q[:, :2], np.zeros(len(q))])

    q = x["q"][(x["w"] > 0.4) & (x["q"][:, 1] > 1)]
    q = q[q[:, 2] > edge(q) + 0.5]
    away = lambda p, m: np.abs(np.asarray(pv.PolyData(p).compute_implicit_distance(m)["implicit_distance"]))
    out["crossings_to_surface_mm"] = spread(away(sample(X, q), mesh), 1e3)
    q = q[q[:, 1] < last - 4]                                           # next to the tip axis columns are no measure
    out["crossings_to_surface_cells"] = spread(away(q, pv.PolyData(c.reshape(-1, 3), np.c_[np.full(len(T), 3), np.arange(3 * len(T)).reshape(-1, 3)].ravel())))

    # where the surface ends at the boundary layer against the line Cp = Cp* on the wall, row by row
    rows, seg = critical_rows(case), foot(T, c)
    front, rear, table = [], [], []
    for j, a, b in rows:
        J = j + 1.0
        m = (seg[:, 0, 1] - J) * (seg[:, 1, 1] - J) <= 0
        g = seg[m]
        t = (J - g[:, 0, 1]) / np.where(g[:, 1, 1] == g[:, 0, 1], 1.0, g[:, 1, 1] - g[:, 0, 1])
        i = g[:, 0, 0] + np.clip(t, 0, 1) * (g[:, 1, 0] - g[:, 0, 0])
        i = i[i > case.shape[0] // 2 - 3]
        if not len(i):
            continue
        n = np.arange(case.shape[0])
        xc = lambda u: float(x_over_c(np.interp(u, n, case.wall[:, int(j), 0]), np.interp(u, n, case.wall[:, int(j), 1])))
        rec = {"eta": round(float(case.wall[case.shape[0] // 2, int(j), 1] / SEMISPAN), 3)}
        for key, ref, box in (("front", a, front), ("rear", b, rear)):
            if not np.isfinite(ref):
                continue
            rec[key] = [round(xc(ref), 4), None]
            # only where the layer is thin: above separated flow the sonic surface does not come down to the wall
            if x["edge_h"][int(round(ref)) % case.shape[0], int(j)] < THICK:
                k = i[np.argmin(np.abs(i - ref))]
                box.append((k - ref, 100 * (xc(k) - xc(ref))))
                rec[key][1] = round(xc(k), 4)
        table.append(rec)
    for key, box in (("front", front), ("rear", rear)):
        a = np.array(box).reshape(-1, 2)
        out[f"foot_to_critical_pressure_{key}_cells"] = spread(np.abs(a[:, 0]))
        out[f"foot_to_critical_pressure_{key}_percent_chord"] = spread(np.abs(a[:, 1]))
        if len(a):
            out[f"foot_to_critical_pressure_{key}_mean_offset_cells"] = round(float(a[:, 0].mean()), 3)
        out[f"rows_with_thick_layer_{key}"] = sum(key in r and r[key][1] is None for r in table)
    out["foot_rows"] = table

    if raw:                                                             # against VTK's own contour of the Mach number
        g = pv.StructuredGrid(X[..., 0], X[..., 1], X[..., 2])
        g["M"] = pad(case.M[:, :, :kmax]).ravel(order="F")
        i, j, k = (np.arange(n) for n in X.shape[:3])
        I = np.stack(np.meshgrid(i, j, k, indexing="ij"), -1).reshape(-1, 3).astype(float)
        g["out"] = (I[:, 2] - edge(I)).reshape(X.shape[:3]).ravel(order="F")
        c = g.contour([1.0], scalars="M")
        p = c.points[(np.asarray(c["out"]) > 1.0) & (c.points[:, 1] > case.X[0, 0, 0, 1])]
        out["vtk_contour_to_surface_mm"] = spread(away(p, mesh), 1e3)
    return out


# ---------------------------------------------------------------- surface flow lines
def friction_checks(case, f, raw, lines, n=60):
    import pyvista as pv

    out = {}
    pick = raw[:: max(1, len(raw) // n)]
    mid = np.array([q[len(q) // 2] for q in pick])
    a, b = fr.trace(f, mid, 1), fr.trace(f, mid, 1, step=0.125)
    d = np.array([to_line(f.point(p), f.point(r)).max() for p, r in zip(a, b)])
    out["half_step_mm"] = spread(d, 1e3, 4)
    out["half_step_lines_above_1_mm"] = [int((d > 1e-3).sum()), len(d)]      # lines that run into a point without shear

    # VTK's stream tracer on the same wall faces, with the shear moved to their corners
    ni, nj = case.shape[:2]
    corner = np.stack(np.meshgrid(np.arange(ni + 1.0), np.arange(nj + 1.0), indexing="ij"), -1).reshape(-1, 2)
    N = f.node.reshape(-1, 3)
    i, j = np.indices((ni, nj)).reshape(2, -1)
    c = i * (nj + 1) + j
    s = pv.PolyData(N, np.c_[np.full(len(c), 4), c, c + nj + 1, c + nj + 2, c + 1].ravel())
    t = f.shear(corner)
    m = f.normal(corner)
    t = t - (t * m).sum(1)[:, None] * m
    s["t"] = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    d, reach = [], []
    for q, p in zip(mid, a):
        P = f.point(p)
        L = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
        if L < 0.02:
            continue
        v = s.streamlines_from_source(pv.PolyData(f.point(q[None])), vectors="t", integration_direction="forward",
                                      surface_streamlines=True, max_length=float(L), step_unit="l", initial_step_length=5e-4,
                                      min_step_length=1e-4, max_step_length=1e-3, integrator_type=4, max_steps=20000,
                                      terminal_speed=1e-9, compute_vorticity=False)
        if v.n_points > 5:
            w = np.asarray(v.points)
            d.append(to_line(w, P).max())
            reach.append(np.linalg.norm(np.diff(w, axis=0), axis=1).sum() / L)
    out["vtk_tracer_mm"] = spread(d, 1e3)
    out["vtk_tracer_length_share"] = round(float(np.median(reach)), 3) if reach else None

    # spacing, direction, clearance: from the lines as they are written to the file
    pts = [_even(l[0], 0.001) for l in lines]
    P, who = np.concatenate(pts), np.repeat(np.arange(len(pts)), [len(p) for p in pts])
    tree = cKDTree(P)
    w = tree.query(P, k=40)
    other = who[w[1]] != who[:, None]
    near = np.where(other, w[0], np.inf).min(1)
    # the two sides of the thin trailing edge are close to each other; only lines on the same side count
    tri = cKDTree(case.wall.reshape(-1, 3)).query(P)[1]
    up = np.sign(_normals(case)[tri][:, 2])
    same = np.where(other & (up[w[1]] == up[:, None]), w[0], np.inf).min(1)
    out["nearest_neighbour_mm"] = {"median": round(1e3 * float(np.median(near[np.isfinite(near)])), 2),
                                   "min_same_side": round(1e3 * float(same.min()), 2)}
    step = np.concatenate([np.diff(p, axis=0) for p in pts])
    size = np.linalg.norm(step, axis=1)
    out["length_running_upstream_percent"] = round(100 * float(size[step[:, 0] < 0].sum() / size.sum()), 2)
    out["total_length_m"] = round(float(size.sum()), 2)
    return out


def _even(p, spacing):
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], max(2, int(np.ceil(s[-1] / spacing)) + 1))
    return np.stack([np.interp(t, s, p[:, d]) for d in range(3)], 1)


def _normals(case):
    n = case.node
    a = np.cross(n[1:, 1:] - n[:-1, :-1], n[:-1, 1:] - n[1:, :-1]).reshape(-1, 3)
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def clearance(lines, points, faces):
    """Smallest signed distance (mm) of the drawn lines from a faceted wing, positive outside it."""
    import pyvista as pv

    tri = faces[:, 3] < 0
    f = np.concatenate([faces[tri][:, :3], faces[~tri][:, [0, 1, 2]], faces[~tri][:, [0, 2, 3]]])
    wing = pv.PolyData(points, np.c_[np.full(len(f), 3), f].ravel()).clean().compute_normals(
        auto_orient_normals=False, consistent_normals=False, split_vertices=False)
    P = np.concatenate([_even(l[0], 0.002) for l in lines])
    d = np.asarray(pv.PolyData(P).compute_implicit_distance(wing)["implicit_distance"])
    if np.median(d) < 0:
        d = -d
    return {"min": round(1e3 * float(d.min()), 3), "p1": round(1e3 * float(np.percentile(d, 1)), 3),
            "median": round(1e3 * float(np.median(d)), 3)}


# ---------------------------------------------------------------- tip vortex
def vortex_checks(case, wake, grid, seeds, ends, kmax):
    out = {}
    full = vortex.stream(grid, seeds, *ends)
    half = vortex.stream(grid, seeds, *ends, scale=0.5)
    for name, x_end, side in (("downstream", ends[1], 1), ("upstream", ends[0], -1)):
        pick = lambda L: np.array([l[0][-1] if side > 0 else l[0][0] for l in L])
        a, b = pick(full), pick(half)
        m, _ = vortex.march(case, kmax, seeds, side, x_end)
        ra, rb, rm = np.abs(a[:, 0] - x_end) < 1e-6, np.abs(b[:, 0] - x_end) < 1e-6, np.isfinite(m[:, 0])
        out[f"{name}_reached"] = [int(ra.sum()), len(full)]
        out[f"{name}_half_step_mm"] = spread(np.linalg.norm(a - b, axis=1)[ra & rb], 1e3)
        out[f"{name}_other_method_mm"] = spread(np.linalg.norm(a - m, axis=1)[ra & rm], 1e3)
        out[f"{name}_other_method_disagrees_on_reach"] = int((ra != rm).sum())
    start = np.array([l[1][0] for l in full if abs(l[0][0, 0] - ends[0]) < 1e-6])
    out["total_pressure_ratio_at_upstream_end"] = [round(float(start.min()), 4), round(float(start.max()), 4)]
    te, ct = vortex.tip_edge(), float(chord(SEMISPAN))
    size = []
    i, last = case.shape[0] - 1, case.j_tip
    for behind in (0.1, 0.5, 1.0):
        x = te + [behind * 0.81, 0, 0.02]
        k = np.unravel_index(cKDTree(case.X.reshape(-1, 3)).query(x)[1], case.shape)
        n = [min(k[d] + 1, case.shape[d] - 1) for d in range(3)]
        o = [n[d] - 1 for d in range(3)]
        d = [np.linalg.norm(case.X[tuple(np.where(np.arange(3) == a, n, o))] - case.X[tuple(o)]) for a in range(3)]
        size.append({"root_chords_behind": behind, "cell_mm": [round(1e3 * float(v), 1) for v in sorted(d)]})
    out["cells_at_the_tip_wake"] = size
    return out


def run(case, sonic, f, raw, lines, wake, grid, seeds, ends, kmax, surfaces=(), say=print):
    out = {}
    if sonic is not None:
        out["sonic"] = sonic_checks(case, sonic)
        say("checks of the sonic surface done")
    out["friction"] = friction_checks(case, f, raw, lines)
    out["friction"]["clearance_mm"] = {name: clearance(lines, p, t) for name, p, t in surfaces}
    say("checks of the surface lines done")
    out["vortex"] = vortex_checks(case, wake, grid, seeds, ends, kmax)
    say("checks of the tip vortex done")
    return out

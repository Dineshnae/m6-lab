"""Numbers for the caption. Each comes with its definition; both are stored in the case file."""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from . import shocks, vortex
from .case import C_ROOT, SEMISPAN, chord, cp_critical, x_le, x_over_c


def face_areas(case):
    """Area vectors of the wing faces, out of the wing, m2."""
    n = case.node
    return 0.5 * np.cross(n[1:, 1:] - n[:-1, :-1], n[:-1, 1:] - n[1:, :-1])


def dense(points, triangles, spacing=0.004):
    """Points on the surface no further apart than about `spacing`."""
    a, b, c = (points[triangles[:, k]] for k in range(3))
    size = np.maximum.reduce([np.linalg.norm(p - q, axis=1) for p, q in ((a, b), (b, c), (c, a))])
    out = [points]
    for m in range(2, int(np.ceil(size.max() / spacing)) + 1):
        t = np.ceil(size / spacing) == m
        for u in range(m + 1):
            for v in range(m + 1 - u):
                out.append(((m - u - v) * a[t] + u * b[t] + v * c[t]) / m)
    return np.concatenate(out)


def numbers(case, sonic, grid, wake):
    """`sonic` is the result of sonic.surface or None, `grid` the block of vortex.block, `wake` the drawn vortex lines."""
    s, d = {}, {}
    mach = case.cond["mach"]
    A = face_areas(case)
    j = slice(0, case.j_tip)                                             # the straight wing
    plan, upper = np.abs(A[:, j, 2]), A[:, j, 2] > 0
    star = cp_critical(mach)
    fast = case.cp[:, j, 0] < star                                       # the pressure does not change across the layer

    def put(key, value, text, digits=3):
        s[key], d[key] = round(float(value), digits), text

    put("cp_critical", star, "Cp at local Mach 1, isentropic relation", 4)
    put("sonic_area_percent", 100 * plan[upper & fast].sum() / plan[upper].sum(),
        "share of the upper surface (plan-view area, y up to 1.1963 m) with Cp below the critical value", 1)
    put("sonic_area_lower_percent", 100 * plan[~upper & fast].sum() / plan[~upper].sum(),
        "the same for the lower surface", 1)
    k = np.unravel_index(np.argmax(case.M), case.shape)
    put("mach_max", case.M[k], "largest local Mach number in any cell")
    x = case.X[k]
    s["mach_max_at"] = {"x_over_c": round(float(x_over_c(x[0], x[1])), 3), "eta": round(float(x[1] / SEMISPAN), 3),
                        "side": "upper" if x[2] > 0 else "lower", "height_mm": round(1e3 * float(case.height[k]), 1)}
    d["mach_max_at"] = "centre of that cell; height is its distance from the wing along the grid line"
    if sonic is not None:
        P, T = sonic[0], sonic[1]
        q = dense(case.wall.reshape(-1, 3), _wall_triangles(case))
        h, near = cKDTree(q).query(P)
        y = np.minimum(q[near][:, 1], SEMISPAN)
        r = h / chord(y)
        m = int(np.argmax(r))
        put("sonic_height_max_chord", r[m], "largest distance of the sonic surface from the wing, in chords of the section "
            "below it")
        put("sonic_height_max_m", h[m], "the same in metres")
        put("sonic_height_max_eta", q[near][m, 1] / SEMISPAN, "spanwise position of that largest distance, y / 1.1963 m")
        put("sonic_eta_max", P[:, 1].max() / SEMISPAN, "outermost point of the sonic surface, y / 1.1963 m; above 1 it "
            "reaches round the tip")
    back = case.tau[:, j, 0] < 0
    put("cf_reversed_percent", 100 * plan[upper & back].sum() / plan[upper].sum(),
        "share of the upper surface (plan-view area, y up to 1.1963 m) where the wall shear points upstream", 2)
    rows = shocks.table(case)
    m = shocks.merging(rows)
    s["shock_merge_eta"], d["shock_merge_eta"] = (round(m[0], 2) if m else None), (
        "upper surface: spanwise position where the front and the rear shock become one, from the wall pressure of each row "
        "of cells (rules in analysis/flow/m6flow/shocks.py); null if there is no clean pair of shocks")
    if m:
        s["shock_merge_eta_half_width"] = round(m[1], 3)
        d["shock_merge_eta_half_width"] = "half the distance of the two rows it lies between"
    s["shocks_x_over_c"] = [[round(e, 3), a and round(a[0], 3), b and round(b[0], 3)] for e, a, b in rows]
    d["shocks_x_over_c"] = "per row of cells: eta, front shock, rear shock (place of the steepest pressure rise, x/c) or null"
    te, ct = vortex.tip_edge(), float(chord(SEMISPAN))
    put("p0_min", min(float(l[1].min()) for l in wake), "lowest value on the drawn vortex lines: total pressure over that of "
        "the free stream; it lies where a line passes through the boundary layer of the tip")
    put("p0_core", vortex.core(grid, te[0] + 0.1 * ct)[2], "lowest total pressure in the vortex core, over that of the free "
        "stream, 0.1 tip chords (46 mm) behind the tip trailing edge")
    end = [v[-1] for p, v, _ in wake if abs(p[-1, 0] - te[0] - C_ROOT) < 1e-6]
    if end:                                                              # not vortex.core: see its comment on the window
        put("p0_core_one_chord", min(end), "lowest total pressure on the drawn vortex lines, which start round the core, one "
            "root chord (0.81 m) behind the tip trailing edge, over that of the free stream; a good part of the recovery is "
            "numerical diffusion, because the cells are large there")
    return s, d


def _wall_triangles(case):
    ni, nj = case.shape[:2]
    i, j = np.indices((ni - 1, nj - 1)).reshape(2, -1)
    a = i * nj + j
    return np.concatenate([np.c_[a, a + nj, a + nj + 1], np.c_[a, a + nj + 1, a + 1]])

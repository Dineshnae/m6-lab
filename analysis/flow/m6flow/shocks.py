"""Shocks on the upper surface, row by row, from the wall pressure of the straight wing.

A shock is a steep, isolated rise of the pressure on the wall that starts in supersonic flow:
  - the slope dCp/d(x/c) has a local maximum that stands out from its surroundings by at least PROMINENCE,
  - over the zone round it, where the slope stays above 40 % of that maximum, the pressure rises by at least RATIO,
  - Cp is below the critical value where the zone starts.
Gentle recompressions and the small kink that every section of this wing shows at x/c = 0.05 do not pass the first test.
  rear shock   the last one of the row
  front shock  the strongest one ahead of it, if there is one at least APART chords further forward
Where the two of a lambda system meet, the front one stops being found: that is the merging position. It lies between two
rows of cells, so it is known to about half their distance. `merging` answers only if the picture is clean.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks

from .case import SEMISPAN, cp_critical, x_over_c

PROMINENCE, RATIO, APART, NEAR = 4.5, 1.12, 0.06, 0.20
INBOARD, OUTBOARD = 0.15, 0.95                   # rows nearer to the wall of symmetry or to the tip are not judged


def shocks(x, cp, mach):
    """(x/c of the steepest place, pressure ratio) of every shock of one row, from the nose to the trailing edge."""
    g, m = np.diff(cp) / np.diff(x), 0.5 * (x[1:] + x[:-1])
    star, p = cp_critical(mach), 1.0 + 0.7 * mach**2 * cp                          # p / p_inf
    peaks, _ = find_peaks(g, prominence=PROMINENCE)
    out = []
    for i in peaks:
        a, b = i, i + 1
        while a > 0 and g[a - 1] > 0.4 * g[i] and a - 1 not in peaks:
            a -= 1
        while b < len(g) and g[b] > 0.4 * g[i] and b not in peaks:
            b += 1
        if cp[a] < star and p[b] / p[a] >= RATIO and m[i] < 0.95:
            d = g[i - 1] - 2 * g[i] + g[i + 1]                          # vertex of the parabola through three slopes
            s = 0.0 if d == 0 else np.clip(0.5 * (g[i - 1] - g[i + 1]) / d, -0.5, 0.5)
            out.append((float(np.interp(i + s, np.arange(len(m)), m)), float(p[b] / p[a])))
    return out


def table(case):
    """One entry per row of the straight wing: eta, front shock and rear shock as (x/c, pressure ratio) or None."""
    half, rows = case.shape[0] // 2, []
    for j in range(case.j_tip):
        w = case.wall[half:, j]
        c = shocks(x_over_c(w[:, 0], w[:, 1]), case.cp[half:, j, 0], case.cond["mach"])
        rear = c[-1] if c else None
        ahead = [k for k in c[:-1] if k[0] < rear[0] - APART] if rear else []
        rows.append((float(w[0, 1] / SEMISPAN), max(ahead, key=lambda k: k[1]) if ahead else None, rear))
    return rows


def merging(rows, least=4):
    """Spanwise position where front and rear shock meet and half the distance of the two rows, or None.

    Clean means: between INBOARD and OUTBOARD every row has a rear shock; the rows with two shocks form one block of at
    least `least` rows that begins at the inboard end; at its end the two are less than NEAR chords apart; and the single
    shock of the next row lies between them. (A rear shock that only fades out, with the front one left at the nose, is
    not a merging.)
    """
    r = [q for q in rows if INBOARD <= q[0] <= OUTBOARD]
    two = np.array([q[1] is not None for q in r])
    n = int(two.sum())
    if n < least or n == len(r) or not two[:n].all() or any(q[2] is None for q in r):
        return None
    front, rear, single = r[n - 1][1][0], r[n - 1][2][0], r[n][2][0]
    if rear - front > NEAR or not front < single < rear:
        return None
    return 0.5 * (r[n - 1][0] + r[n][0]), 0.5 * (r[n][0] - r[n - 1][0])

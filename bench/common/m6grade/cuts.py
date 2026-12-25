# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Span-station cuts of face data on a ring-structured wing surface.

The wing faces of the project's grids are stored ring by ring: n_ring consecutive faces go once around the
section, and the rings follow each other along the span. This holds for the patch order of every grid of the family.
"""
from __future__ import annotations

import numpy as np


def ring_section(centres, values, y, n_ring):
    """x, z and value of each of the n_ring face columns at span position y, linear between face centres."""
    c = np.asarray(centres, float)
    v = np.asarray(values, float)
    if c.ndim != 2 or c.shape[1] != 3 or v.shape != (len(c),) or n_ring < 4 or len(c) % n_ring:
        raise ValueError("need centres (n,3), values (n,) and n a multiple of n_ring")
    c = c.reshape(-1, n_ring, 3)
    v = v.reshape(-1, n_ring)
    if c[0, :, 1].mean() > c[-1, :, 1].mean():
        c, v = c[::-1], v[::-1]                       # root first
    Y = c[:, :, 1]
    hit = (Y[:-1] <= y) & (Y[1:] > y)
    if not hit.any(0).all():
        raise ValueError(f"y = {y} is outside the face centres of the surface")
    j = np.argmax(hit, 0)                             # first crossing from the root: stays off the tip cap
    i = np.arange(n_ring)
    t = (y - Y[j, i]) / (Y[j + 1, i] - Y[j, i])

    def lerp(q):
        return q[j, i] + t * (q[j + 1, i] - q[j, i])

    return lerp(c[:, :, 0]), lerp(c[:, :, 2]), lerp(v)


def station_cut(centres, values, y, n_ring, x_le, chord) -> dict:
    """{'upper': (x_c, value), 'lower': (x_c, value)}, each sorted by x/c. x_le and chord are those of the station."""
    x, z, v = ring_section(centres, values, y, n_ring)
    k = int(np.argmin(x))
    x, z, v = np.roll(x, -k), np.roll(z, -k), np.roll(v, -k)      # leading edge first
    te = int(np.argmax(x))
    a, b = np.arange(0, te + 1), np.arange(te + 1, len(x))
    # A face at the nose or trailing edge is compared with the neighbour at nearly the same x: the higher is upper.
    up_first = z[a].mean() > z[b].mean()
    side = np.zeros(len(x), bool)
    side[a if up_first else b] = True
    for e in (0, te):
        n = min((e - 1) % len(x), (e + 1) % len(x), key=lambda q: abs(x[q] - x[e]))
        side[e] = z[e] > z[n]
    xc = (x - x_le) / chord
    out = {}
    for name, m in (("upper", side), ("lower", ~side)):
        o = np.argsort(xc[m], kind="stable")
        out[name] = (xc[m][o], v[m][o])
    return out

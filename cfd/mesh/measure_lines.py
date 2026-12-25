#!/usr/bin/env python3
"""Measure the grid lines of an hcf_wing .su2 grid (before conversion). Units: root chords.

hcf_wing numbers the wing nodes first and then walks up each wall-normal line, so node
(line i, level k>=1) is nb + i*nre + k-1. This is asserted, not assumed.
"""
import argparse
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402

RE = 14.6e6
DELTA = 0.37 / RE ** 0.2                                   # flat-plate thickness at x = 1
DR_PER_YPLUS = np.sqrt(2.0 / (0.026 / RE ** (1 / 7))) / RE
B = 1.476017976219800
TR = 0.5625159852668158


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("su2")
    ap.add_argument("--expect", help="nr,nc,nre to check the cell count formula")
    ap.add_argument("--json")
    a = ap.parse_args()
    pts, prs, hexa, mk = fm.read_su2(a.su2)
    tri, quad = mk["WING3D"]
    body = np.unique(np.concatenate([tri.ravel(), quad.ravel()]))
    nb = len(body)
    assert (body == np.arange(nb)).all(), "wing nodes are not the first nodes"
    nre = len(pts) // nb - 1
    assert nb * (nre + 1) == len(pts)
    lines = np.empty((nb, nre + 1, 3))
    lines[:, 0] = pts[:nb]
    lines[:, 1:] = pts[nb:].reshape(nb, nre, 3)
    far = np.unique(np.concatenate([m.ravel() for m in mk["FARFIELD"]]))
    assert np.array_equal(np.sort(np.arange(nb) * nre + nb + nre - 1), far), "line ends are not the far-field nodes"

    ds = np.linalg.norm(np.diff(lines, axis=1), axis=2)     # segment lengths
    r = np.linalg.norm(lines - lines[:, :1], axis=2)        # straight distance from the wall node
    g = ds[:, 1:] / ds[:, :-1]

    wing = lines[:, 0]
    root = wing[wing[:, 1] == 0.0]
    n_around = len(root)
    n_wing = len(tri) + len(quad)
    n_span = n_wing // n_around
    assert n_span * n_around == n_wing
    cells = len(prs) + len(hexa)
    res = dict(cells=cells, points=len(pts), prisms=len(prs), hexes=len(hexa), wing_faces=n_wing,
               wing_points=nb, faces_around_section=n_around, faces_along_span_incl_tip=n_span, nre=nre)
    if a.expect:
        nr, nc, ne = map(int, a.expect.split(","))
        assert cells == 6 * nr * (nc + nr) * ne, "cell count differs from the formula"
        assert (n_around, n_span, nre) == (6 * nr, nc + nr, ne)
        res["cell_count_formula_ok"] = True

    # Trailing-edge nodes have the first spacing multiplied by lifting_factor_node_te (2 here, 3 by default).
    med = np.median(ds[:, 0])
    lifted = ds[:, 0] > 1.5 * med
    ok = ~lifted
    res["first_height"] = dict(min=ds[ok, 0].min(), median=med, max=ds[ok, 0].max())
    res["first_node_y_plus_flat_plate"] = med / DR_PER_YPLUS
    res["lines_with_lifted_first_node"] = int(lifted.sum())
    res["lifted_first_height_max"] = ds[lifted, 0].max() if lifted.any() else None
    in_bl = r[:, 2:] < DELTA
    gb = np.where(in_bl, g, np.nan)[ok]
    res["growth_in_bl"] = dict(median=np.nanmedian(gb), p99=np.nanpercentile(gb, 99), max=np.nanmax(gb),
                               min=np.nanmin(gb))
    res["growth_outside_bl"] = dict(median=np.nanmedian(np.where(~in_bl, g, np.nan)[ok]),
                                    max=np.nanmax(np.where(~in_bl, g, np.nan)[ok]))
    res["growth_first_two_cells_lifted_lines"] = float(np.median(g[lifted, 0])) if lifted.any() else None
    res["cells_in_bl_at_x1"] = float(np.median((r[ok, 1:] < DELTA).sum(axis=1)))
    c = np.array([0.5, 0.0, 0.0])
    d = np.linalg.norm(lines[:, -1] - c, axis=1)
    res["farfield_distance"] = dict(min=d.min(), max=d.max())

    # Median profile r(k) of the normal direction, for the similarity check between levels.
    res["profile_s"] = (np.arange(nre + 1) / nre).tolist()
    res["profile_r"] = np.median(r[ok], axis=0).tolist()

    # Root section spacing (upper side, x/c)
    up = root[root[:, 2] >= -1e-14]
    up = up[np.argsort(up[:, 0])]
    seg = np.linalg.norm(np.diff(up, axis=0), axis=1)
    xm = 0.5 * (up[1:, 0] + up[:-1, 0])
    res["section_upper"] = dict(points=len(up), first_at_le=seg[0], last_at_te=seg[-1],
                                near_x25=float(np.interp(0.25, xm, seg)), near_x50=float(np.interp(0.5, xm, seg)),
                                near_x75=float(np.interp(0.75, xm, seg)), max=seg.max(), x=up[:, 0].tolist())
    # Spanwise spacing on the straight wing: distinct y of nodes with y <= b
    y = np.unique(np.round(wing[wing[:, 1] <= B + 1e-9, 1], 9))
    dy = np.diff(y)
    res["span"] = dict(root_dy=dy[0], tip_dy=dy[-1], max_dy=dy.max(), y=y.tolist(), tip_y=wing[:, 1].max())

    for k, v in res.items():
        if k in ("profile_s", "profile_r"):
            continue
        if isinstance(v, dict):
            v = {q: w for q, w in v.items() if q not in ("x", "y")}
            print(f"{k}: " + ", ".join(f"{q}={w:.6g}" for q, w in v.items()))
        else:
            print(f"{k}: {v}")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()

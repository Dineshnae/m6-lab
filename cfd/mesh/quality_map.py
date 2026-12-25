#!/usr/bin/env python3
"""Where are the non-orthogonal faces of an hcf_wing grid?  python quality_map.py grid.su2 [--brief]

Converts in memory-backed scratch, then classes internal faces as `layer` (parallel to the wall, all nodes
on one level k) or `side`, and reports counts above 70 and 80 degrees against distance from the wing.
"""
import contextlib
import io
import pathlib
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402
import su2_to_foam as s2f  # noqa: E402


def cell_centres(pts, faces, own, nei):
    n = own.max() + 1
    c, s = fm.face_geometry(pts, faces)
    est, cnt = np.zeros((n, 3)), np.zeros(n)
    ni = len(nei)
    for q in range(3):
        est[:, q] = np.bincount(own, c[:, q], n) + np.bincount(nei, c[:ni, q], n)
    cnt = np.bincount(own, minlength=n) + np.bincount(nei, minlength=n)
    est /= cnt[:, None]
    vo = np.einsum("ij,ij->i", s, c - est[own])
    vn = np.einsum("ij,ij->i", s[:ni], est[nei] - c[:ni])
    vol = np.bincount(own, vo, n) + np.bincount(nei, vn, n)
    cc = np.zeros((n, 3))
    for q in range(3):
        cc[:, q] = (np.bincount(own, vo * (0.75 * c[:, q] + 0.25 * est[own, q]), n)
                    + np.bincount(nei, vn * (0.75 * c[:ni, q] + 0.25 * est[nei, q]), n)) / vol
    return c, s, cc


def main():
    brief = "--brief" in sys.argv
    with tempfile.TemporaryDirectory() as t:
        with contextlib.redirect_stdout(io.StringIO()):
            s2f.main(sys.argv[1], t)
        pts, faces, own, nei, _ = fm.read_polymesh(pathlib.Path(t) / "constant/polyMesh")
    ni = len(nei)
    c, s, cc = cell_centres(pts, faces, own, nei)
    d = cc[nei] - cc[own[:ni]]
    cos = np.einsum("ij,ij->i", d, s[:ni]) / np.linalg.norm(d, axis=1) / np.linalg.norm(s[:ni], axis=1)
    ang = np.degrees(np.arccos(np.clip(cos, -1, 1)))
    _, _, _, mk = fm.read_su2(sys.argv[1])
    nb = 1 + max(m.max() for m in mk["WING3D"] if m.size)
    nre = len(pts) // nb - 1
    ids = np.arange(len(pts))
    lev = np.where(ids < nb, 0, (ids - nb) % nre + 1)
    line = np.where(ids < nb, ids, (ids - nb) // nre)
    f = faces[:ni].copy()
    f[f[:, 3] < 0, 3] = f[f[:, 3] < 0, 2]
    k = lev[f]
    layer = k.max(1) == k.min(1)
    kk = k.min(1)
    base = pts[line[f]].mean(1) / s2f.C_ROOT
    print(f"max {ang.max():.2f} mean {ang.mean():.2f} | >70: {int((ang>70).sum())} (layer {int((layer&(ang>70)).sum())}, "
          f"side {int((~layer&(ang>70)).sum())}) of {ni} | >80: {int((ang>80).sum())} >85: {int((ang>85).sum())}")
    if brief:
        return
    r = np.linalg.norm(c[:ni] / s2f.C_ROOT - base, axis=1)
    edges = [0, 1e-4, 1e-3, 1e-2, 0.03, 0.1, 0.3, 1, 3, 10, 200]
    print("distance (chords)   layer: n  >70  >80 mean |  side: n  >70  >80 mean")
    for a, b in zip(edges[:-1], edges[1:]):
        row = [f"{a:7g}-{b:<7g}"]
        for cl in (layer, ~layer):
            q = cl & (r >= a) & (r < b)
            row.append(f"{int(q.sum()):8d} {int((ang[q]>70).sum()):7d} {int((ang[q]>80).sum()):6d} "
                       f"{ang[q].mean() if q.any() else 0:5.1f}")
        print("  |  ".join(row))
    # chordwise and spanwise position of the bad faces' wall node, distance < 0.1
    yb = base[:, 1]
    xle = yb * np.tan(np.radians(29.999))
    ch = 1 - (1 - 0.5625159852668158) * np.minimum(yb / 1.4760179762198, 1)
    xc = (base[:, 0] - xle) / ch
    for nm, cl in (("layer", layer), ("side", ~layer)):
        for lo, hi in ((0, 0.01), (0.01, 0.3), (0.3, 10), (10, 200)):
            q = cl & (ang > 70) & (r >= lo) & (r < hi)
            h = np.histogram(xc[q], bins=[-1, 0.02, 0.1, 0.5, 0.9, 0.98, 2])[0]
            v = np.histogram(yb[q], bins=[0, 0.5, 1.0, 1.4, 1.476, 2])[0]
            print(f"{nm:5s} r {lo}-{hi}: >70 by x/c[LE .02 .1 .5 .9 .98 TE] {h.tolist()}  by y[0 .5 1 1.4 1.476 tip] {v.tolist()}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Non-orthogonal faces and chord spacing at the pressure stations, measured on the installed grid.

  station_check.py <grid folder> [--json out.json]        needs m6lab on PYTHONPATH (~/m6/repo/src)

Reads foam/constant/polyMesh and surface.npz, not the .su2 file, so it is independent of quality_map.py.
A face belongs to the wing position nearest to its centre. "Near wall" means within 0.1 c_root.
"""
import argparse
import json
import pathlib
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402
from m6lab import io, post, ref  # noqa: E402
from quality_map import cell_centres  # noqa: E402

C_ROOT = 0.810491484086


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("grid")
    ap.add_argument("--json")
    a = ap.parse_args()
    g = pathlib.Path(a.grid)
    pts, faces, own, nei, _ = fm.read_polymesh(g / "foam/constant/polyMesh")
    ni = len(nei)
    c, s, cc = cell_centres(pts, faces, own, nei)
    d = cc[nei] - cc[own[:ni]]
    cos = np.einsum("ij,ij->i", d, s[:ni]) / np.linalg.norm(d, axis=1) / np.linalg.norm(s[:ni], axis=1)
    ang = np.degrees(np.arccos(np.clip(cos, -1, 1)))
    w = io.read_grid_surface(g / "surface.npz")
    dist, j = cKDTree(w.centres).query(c[:ni], workers=1)
    eta = w.centres[j, 1] / ref.B_SEMI
    near = dist < 0.1 * C_ROOT
    bad = ang > 70
    out = dict(grid=g.name, internal_faces=ni, max_deg=float(ang.max()), mean_deg=float(ang.mean()),
               arccos_of_mean_cosine_deg=float(np.degrees(np.arccos(cos.mean()))),
               over70=int(bad.sum()), over80=int((ang > 80).sum()), over70_share=float(bad.mean()),
               over70_on_tip_cap=float((bad & (eta > 1)).sum() / bad.sum()),
               over70_near_wall=float((bad & near).sum() / bad.sum()), stations={})
    print(f"{g.name}: internal {ni}  max {ang.max():.2f}  mean {ang.mean():.2f} (arccos of mean cosine {out['arccos_of_mean_cosine_deg']:.2f})  >70: {bad.sum()} ({bad.mean():.2%})  "
          f">80: {(ang > 80).sum()}  | of >70: nearest wing point beyond eta 1: {out['over70_on_tip_cap']:.2%}, "
          f"within 0.1 c_root of the wall: {out['over70_near_wall']:.2%}")
    w.cell_data["cp"] = np.zeros(w.n_faces)
    for k, e in ref.STATIONS.items():
        # the spanwise strip of wing faces that the station cuts
        ymin = np.where(w.faces < 0, np.inf, w.points[w.faces, 1]).min(1)
        ymax = np.where(w.faces < 0, -np.inf, w.points[w.faces, 1]).max(1)
        y = e * ref.B_SEMI
        strip = (ymin < y) & (ymax > y)
        q = near & strip[j]
        x = post.cut(w, y).branch("upper")[0]
        dx, xm = np.diff(x), 0.5 * (x[1:] + x[:-1])
        r = dict(eta=e, near_faces=int(q.sum()), over70=int((q & bad).sum()), max_deg=float(ang[q].max()),
                 dx_c={f"{t:g}": float(np.interp(t, xm, dx)) for t in (0.2, 0.35, 0.5, 0.65)})
        out["stations"][str(k)] = r
        print(f"  eta {e:4.2f}: near-wall faces {r['near_faces']:7d}  >70: {r['over70']:6d} "
              f"({r['over70'] / r['near_faces']:6.2%})  max {r['max_deg']:5.1f} deg | upper dx/c at x/c .20 .35 .50 .65: "
              + " ".join(f"{v:.4f}" for v in r["dx_c"].values()))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1) + "\n", newline="\n")


if __name__ == "__main__":
    main()

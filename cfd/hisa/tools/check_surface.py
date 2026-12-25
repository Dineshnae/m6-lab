#!/usr/bin/env python3
"""Developer check of a finished case (numpy + pyvista): re-integrates forces from wing.vtp and lists Cp and Cf along a chord.
   check_surface.py <case> [eta]"""
import glob, json, os, sys
import numpy as np, pyvista as pv
case = sys.argv[1]; eta = float(sys.argv[2]) if len(sys.argv) > 2 else 0.44
c = json.load(open(case + "/conditions.json")); s = json.load(open(case + "/run_summary.json"))
f = max(glob.glob(case + "/postProcessing/wingSurface/*/wing.vtp"), key=lambda q: float(q.split("/")[-2]))
m = pv.read(f)
q, S, cr = c["condition"]["q_inf"], c["reference"]["S_ref"], c["reference"]["c_ref"]
d, l = np.array(c["reference"]["drag_dir"]), np.array(c["reference"]["lift_dir"])
tri = m.compute_normals(cell_normals=True, point_normals=False, consistent_normals=False, auto_orient_normals=False)
n = np.asarray(tri.cell_data["Normals"], float); A = np.asarray(m.compute_cell_sizes()["Area"], float)
x = np.asarray(m.cell_centers().points, float)
p = np.asarray(m.cell_data["p"], float) - c["condition"]["p_inf"]; w = np.asarray(m.cell_data["wallShearStress"], float)
if np.sum(n[:, 2] * x[:, 2] * A) > 0: n = -n                      # patch normals point out of the fluid, into the wing
Fp = (p * A)[:, None] * n; Fv = -w * A[:, None]                  # OpenFOAM wallShearStress is minus the traction on the wall
F = Fp + Fv; M = np.cross(x, F).sum(0)
out = dict(CL=F.sum(0) @ l, CDp=Fp.sum(0) @ d, CDv=Fv.sum(0) @ d)
print("integrated from wing.vtp:", {k: round(v / q / S, 6) for k, v in out.items()}, "CMy", round(M[1] / q / S / cr, 6))
print("function objects        :", {k: round(v, 6) for k, v in s["coefficients_last"].items()})
y = np.abs(x[:, 1]) / 1.1963
rows = np.unique(np.round(y, 5)); k = np.argsort(np.abs(y - eta))[:1]
near = np.abs(y - y[k]) < 0.6 * (np.ptp(y) / 30)
for up in (1, 0):
    j = np.where(near & ((x[:, 2] > 0) == bool(up)))[0]; j = j[np.argsort(x[j, 0])]
    xl = x[j, 0]; xc = (xl - xl.min()) / np.ptp(xl)
    print("upper" if up else "lower", "eta", round(float(y[j].mean()), 3), " x/c, Cp, Cfx*1000, y+")
    for a, i in list(zip(xc, j))[::max(1, len(j) // 18)]:
        print(f"  {a:6.3f} {p[i] / q:8.4f} {-w[i, 0] / q * 1e3:7.3f} {m.cell_data['yPlus'][i]:6.3f}")

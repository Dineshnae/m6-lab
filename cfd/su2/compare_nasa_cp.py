#!/usr/bin/env python3
"""Compare a node-based SU2 surface with NASA's CFL3D section pressures (numpy).

  compare_nasa_cp.py <cases_root>/<case_id> CFL3D_OM6_A3p06_CPCF.dat [levels, default L1,L3,L4]

Cuts the wing at the seven stations, interpolates our Cp to NASA's x/c points and prints the RMS difference in Cp.
Points within 1 % of chord of the edges are left out: the section there is resolved by one or two of our cells.
Code-to-code check only; it says nothing about the tunnel.
"""
import json
import os
import re
import sys

import numpy as np

B = 1.196300000084
case, ref = sys.argv[1:3]
levels = (sys.argv[3] if len(sys.argv) > 3 else "L1,L3,L4").split(",")
d = np.load(os.path.join(case, "surface_nodes.npz"))
P, F, CP = d["points"], d["faces"], d["cp"].astype(float)

zones, cur = {}, None
for ln in open(ref):
    m = re.search(r', (L\d),.*eta=([\d.]+)', ln)
    if m:
        cur = zones.setdefault((m[1], float(m[2])), [])
    elif cur is not None and re.match(r"\s*[-\d]", ln):
        cur.append([float(v) for v in ln.split()])
zones = {k: np.array(v) for k, v in zones.items()}


def cut(y):
    e = set()
    for f in F:
        n = [i for i in f if i >= 0]
        e.update(tuple(sorted((n[k], n[(k + 1) % len(n)]))) for k in range(len(n)))
    e = np.array(sorted(e))
    a, b = P[e[:, 0]], P[e[:, 1]]
    h = (a[:, 1] - y) * (b[:, 1] - y) < 0
    t = ((y - a[h, 1]) / (b[h, 1] - a[h, 1]))
    q = a[h] + t[:, None] * (b[h] - a[h])
    return q[:, 0], q[:, 2], CP[e[h, 0]] + t * (CP[e[h, 1]] - CP[e[h, 0]])


print("case", json.load(open(os.path.join(case, "case.json")))["case_id"], "- RMS of Cp(SU2) - Cp(CFL3D), x/c 0.01 to 0.99")
print("eta   side   " + "  ".join(f"{lv:>6}" for lv in levels) + "   shock x/c: SU2, " + ", ".join(levels))
tot = {lv: [] for lv in levels}
for eta in sorted({k[1] for k in zones}):
    x, z, cp = cut(eta * B)
    xl, ch = x.min(), np.ptp(x)
    for side, s in (("upper", 1), ("lower", -1)):
        k = (s * z >= -1e-9)
        o = np.argsort(x[k])
        xs, cs = (x[k][o] - xl) / ch, cp[k][o]

        def shock(xx, cc):
            g = np.linspace(0.13 if eta > 0.85 else 0.2, 0.9, 1501)   # steepest pressure rise aft of the leading-edge region
            return g[np.argmax(np.gradient(np.interp(g, xx, cc), g))]
        row, sh = [], [shock(xs, cs)]
        for lv in levels:
            r = zones[(lv, eta)]
            m = (s * r[:, 2] > 0)
            xc, rc = r[m, 7], r[m, 3]
            o2 = np.argsort(xc)
            xc, rc = xc[o2], rc[o2]
            g = np.linspace(0.01, 0.99, 197)             # even spacing, so clustered points do not dominate
            e = np.interp(g, xs, cs) - np.interp(g, xc, rc)
            tot[lv].append(e)
            row.append(np.sqrt(np.mean(e**2)))
            sh.append(shock(xc, rc))
        print(f"{eta:.2f}  {side}  " + "  ".join(f"{v:6.3f}" for v in row) + ("   " + ", ".join(f"{v:.3f}" for v in sh) if s > 0 else ""))
print("all          " + "  ".join(f"{np.sqrt(np.mean(np.concatenate(tot[lv])**2)):6.3f}" for lv in levels))

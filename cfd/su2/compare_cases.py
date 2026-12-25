#!/usr/bin/env python3
"""Difference between two SU2 records on the SAME grid, for numerical sensitivities such as the limiter (numpy).

  compare_cases.py <cases_root>/<baseline_id> <cases_root>/<variant_id>

Prints variant minus baseline: loads, area-weighted RMS of the nodal Cp difference, and the shock position at the seven
stations (steepest pressure rise on the upper surface). Refuses records of different grids or conditions.
"""
import json
import os
import sys

import numpy as np

B = 1.196300000084
ETA = (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99)


def load(p):
    return json.load(open(os.path.join(p, "case.json"))), np.load(os.path.join(p, "surface_nodes.npz"))


def edges(F):
    e = set()
    for f in F:
        n = [int(i) for i in f if i >= 0]
        e.update(tuple(sorted((n[k], n[(k + 1) % len(n)]))) for k in range(len(n)))
    return np.array(sorted(e))


def shock(P, E, cp, y):
    a, b = P[E[:, 0]], P[E[:, 1]]
    h = (a[:, 1] - y) * (b[:, 1] - y) < 0
    t = (y - a[h, 1]) / (b[h, 1] - a[h, 1])
    q = a[h] + t[:, None] * (b[h] - a[h])
    c = cp[E[h, 0]] + t * (cp[E[h, 1]] - cp[E[h, 0]])
    x = (q[:, 0] - q[:, 0].min()) / np.ptp(q[:, 0])
    up = q[:, 2] >= -1e-9
    o = np.argsort(x[up])
    g = np.linspace(0.13 if y > 0.85 * B else 0.2, 0.9, 1501)        # same search range as compare_nasa_cp.py
    return g[np.argmax(np.gradient(np.interp(g, x[up][o], c[up][o]), g))]


(ja, a), (jb, b) = (load(p) for p in sys.argv[1:3])
if ja["grid_id"] != jb["grid_id"] or ja["condition"] != jb["condition"] or not np.array_equal(a["node_id"], b["node_id"]):
    sys.exit("the two records differ in grid or condition")
for tag, j in (("baseline", ja), ("variant ", jb)):
    c, v = j["coefficients"], j["convergence"]
    print(f"{tag} {j['case_id']}: {j['numerics']['limiter']}, {v['status']}, {j['run']['iterations']} it, CL {c['CL']:.5f}, CD {c['CD']:.6f}"
          f" (p {c['CDp']}, v {c['CDv']}), CMy {c['CMy']:.5f}; window CL {v['CL_window_range']:.1e}, CD {v['CD_window_range_counts']:.3f} counts, CMy {v['CM_window_range']:.1e}")
ca, cb = ja["coefficients"], jb["coefficients"]
for k in ("CL", "CD", "CDp", "CDv", "CMy"):
    d = cb[k] - ca[k]
    print(f"d{k:<4} {d:+.6f}  {100 * d / abs(ca[k]):+.2f} %" + (f"  {1e4 * d:+.2f} counts" if k[:2] == "CD" else ""))
P, F = a["points"], a["faces"]
f = np.where(F < 0, F[:, [2]], F)
p = P[f]
s = 0.5 * np.linalg.norm(np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1]), axis=1)
dc = b["cp"].astype(float) - a["cp"]
n = (F >= 0).sum(1)
ms = np.where(F < 0, 0.0, dc[f] ** 2).sum(1) / n
print(f"Cp difference over the wing: RMS {np.sqrt((s * ms).sum() / s.sum()):.4f} (area weighted), largest {np.abs(dc).max():.3f}")
E = edges(F)
print("eta   shock x/c baseline, variant, difference")
for eta in ETA:
    u, w = (shock(P, E, d["cp"].astype(float), eta * B) for d in (a, b))
    print(f"{eta:.2f}  {u:.3f}  {w:.3f}  {w - u:+.3f}")

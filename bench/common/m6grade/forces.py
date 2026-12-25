# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Loads from surface fields. The sign conventions are stated in the package docstring (m6grade/__init__.py)."""
from __future__ import annotations

import math

import numpy as np


def loads(centres, area_vectors, p, tau, *, alpha_deg, p_inf, q_inf, s_ref, c_ref, centre=(0.0, 0.0, 0.0)) -> dict:
    """CL, CD, CMy with their pressure (suffix p) and friction (suffix v) parts. tau=None means no friction."""
    x = np.asarray(centres, float) - np.asarray(centre, float)
    A = np.asarray(area_vectors, float)
    p = np.asarray(p, float)
    if x.shape != A.shape or x.ndim != 2 or x.shape[1] != 3 or p.shape != (len(x),):
        raise ValueError("need centres (n,3), area_vectors (n,3) and p (n,)")
    fp = -(p - p_inf)[:, None] * A
    if tau is None:
        fv = np.zeros_like(fp)
    else:
        tau = np.asarray(tau, float)
        if tau.shape != A.shape:
            raise ValueError("tau must be (n,3)")
        fv = tau * np.linalg.norm(A, axis=1)[:, None]
    a = math.radians(alpha_deg)
    ca, sa = math.cos(a), math.sin(a)
    out = {}
    for tag, f in (("p", fp), ("v", fv)):
        Fx, Fz = math.fsum(f[:, 0]), math.fsum(f[:, 2])             # fsum: independent of the row order
        My = math.fsum(x[:, 2] * f[:, 0] - x[:, 0] * f[:, 2])
        out["CL" + tag] = (-Fx * sa + Fz * ca) / (q_inf * s_ref)
        out["CD" + tag] = (Fx * ca + Fz * sa) / (q_inf * s_ref)
        out["CMy" + tag] = My / (q_inf * s_ref * c_ref)
    for k in ("CL", "CD", "CMy"):
        out[k] = out[k + "p"] + out[k + "v"]
    return out

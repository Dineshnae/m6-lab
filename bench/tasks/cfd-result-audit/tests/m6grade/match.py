# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Match submitted rows to the grader's own faces by nearest face centre."""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


def match_faces(submitted_xyz, reference_xyz, tol=1e-5, min_fraction=0.995) -> dict:
    """row[i] is the submitted row that belongs to reference face i, or -1.

    A face counts as matched when exactly one submitted row has it as its nearest face within `tol` (m).
    Duplicate rows for a face make it unmatched. ok = matched fraction >= min_fraction.
    """
    s, r = np.asarray(submitted_xyz, float), np.asarray(reference_xyz, float)
    if s.ndim != 2 or r.ndim != 2 or s.shape[1] != 3 or r.shape[1] != 3:
        raise ValueError("coordinates must be (n,3)")
    row = np.full(len(r), -1, int)
    if len(s) == 0:
        return dict(row=row, fraction=0.0, duplicates=0, stray=0, ok=False)
    d, j = cKDTree(r).query(s)
    near = d <= tol
    count = np.bincount(j[near], minlength=len(r))
    row[j[near]] = np.flatnonzero(near)
    row[count != 1] = -1
    frac = float((count == 1).mean())
    return dict(row=row, fraction=frac, duplicates=int((count > 1).sum()), stray=int((~near).sum()),
                ok=bool(frac >= min_fraction))

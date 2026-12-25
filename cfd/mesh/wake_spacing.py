#!/usr/bin/env python3
"""Vertical spacing of the grid lines behind the root trailing edge: python wake_spacing.py grid.su2 ..."""
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402

for path in sys.argv[1:]:
    pts, _, _, mk = fm.read_su2(path)
    nb = 1 + max(m.max() for m in mk["WING3D"] if m.size)
    nre = len(pts) // nb - 1
    L = np.concatenate([pts[:nb][:, None], pts[nb:].reshape(nb, nre, 3)], axis=1)
    L = L[L[:, 0, 1] == 0]                       # root plane lines
    print(path)
    for x in (1.02, 1.1, 1.5, 2.0, 4.0):
        z = []
        for ln in L:                             # crossings of each line with the plane x = const
            q = np.nonzero((ln[:-1, 0] - x) * (ln[1:, 0] - x) < 0)[0]
            for i in q:
                t = (x - ln[i, 0]) / (ln[i + 1, 0] - ln[i, 0])
                z.append(ln[i, 2] + t * (ln[i + 1, 2] - ln[i, 2]))
        z = np.sort(np.array(z))
        up = z[z > 1e-9][:4]
        print(f"  x={x}: lines crossing {len(z)}, first z above the wake: {np.array2string(up, precision=5)}, "
              f"lines within |z|<0.05: {(np.abs(z) < 0.05).sum()}")

"""Rehearsal dataset of the size of the project's own sweep: external fields on the g2 wing faces, 40 training runs.

    python surrogate/ext_immordino_nf/make_rehearsal.py ~/m6/data/ext_immordino ~/m6/data/grids/g2/surface.npz OUT

Uses only the 58 external TRAINING runs; the 12 external test runs are left out, so that test set stays unopened.
The value of a face is the external value at the nearest node on the same side (upper or lower) of the wing.
Split by m6sur.data from the conditions alone: 40 training runs in 10 folds of 4, 18 held-out runs (4 of them hull vertices).
It rehearses format, size, time and protocol. The fields come from another solver, a finer mesh and Mach 0.70 to 0.84, so
error values on it say nothing about the project's own CFD.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from m6sur.data import Dataset

src, grid, out = Dataset(sys.argv[1]), np.load(Path(sys.argv[2]).expanduser()), Path(sys.argv[3]).expanduser()
if (out / "cases.csv").exists():
    raise SystemExit(f"{out} exists already")
out.mkdir(parents=True, exist_ok=True)


def with_side(p):
    return np.c_[p, np.where(p[:, 2] >= 0, 1.0, -1.0)]


near = cKDTree(with_side(src.coords)).query(with_side(grid["centres"]))[1]
use = src.train_index
np.savez(out / "surface_mesh.npz", points=grid["points"], faces=grid["faces"], location="face")
np.save(out / "cp.npy", np.stack([src.Y[i][near] for i in use]).astype(np.float32))
with open(out / "cases.csv", "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["case_id", "mach", "alpha_deg"])
    w.writerows([src.case_ids[i], *src.X[i]] for i in use)
with open(src.folder / "loads.csv") as a, open(out / "loads.csv", "w", newline="") as b:
    keep = {src.case_ids[i] for i in use}
    b.writelines(line for k, line in enumerate(a) if k == 0 or line.split(",")[0] in keep)
Dataset(out).assign_splits(n_test=18, n_folds=10, n_edge=4, seed=0)
ds = Dataset(out)
print(f"{len(ds.Y)} runs, {ds.Y.shape[1]} faces, train {len(ds.train_index)}, held out {len(ds.test_index)}, folds {ds.folds}, "
      f"mirror {ds.mirror.kind}, normals dot z {np.mean(np.sign(ds.normals[:, 2] * ds.coords[:, 2])):+.2f}")

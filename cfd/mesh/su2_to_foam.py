#!/usr/bin/env python3
"""Convert an hcf_wing .su2 grid (root-chord units) to an OpenFOAM polyMesh in metres.

  python su2_to_foam.py grid.su2 case_dir

The polyMesh is written directly, not through gmshToFoam. Reasons: gmshToFoam's own
prism re-orientation is wrong (docs/research/grids.md section 8), and here every face can
be checked: each must belong to exactly two cells, or to one cell and one marker.
Cells are oriented by signed volume before the faces are built. checkMesh is the
independent check of the result.
"""
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402

C_ROOT = 0.810491484086            # m, SPEC section 5
PATCH = {"WING3D": ("wing", "wall"), "SYMMETRY": ("symmetry", "symmetry"), "FARFIELD": ("farfield", "patch")}
HEX_FACES = np.array([[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]])
PRS_FACES = np.array([[0, 2, 1, -1], [3, 4, 5, -1], [0, 1, 4, 3], [1, 2, 5, 4], [2, 0, 3, 5]])


def cell_faces(cells, table):
    f = cells[:, np.where(table < 0, 0, table)]
    f[:, table < 0] = -1
    return f                        # (ncell, nface, 4), outward if the cell is right-handed


def signed_volumes(points, cells, table):
    f = cell_faces(cells, table)
    n, nf, _ = f.shape
    ref = points[cells].mean(axis=1)
    c, s = fm.face_geometry(points, f.reshape(-1, 4))
    return (np.einsum("ij,ij->i", c - np.repeat(ref, nf, axis=0), s) / 3.0).reshape(n, nf).sum(axis=1)


def orient(points, cells, table, half):
    v = signed_volumes(points, cells, table)
    neg = v < 0
    cells = cells.copy()
    cells[neg] = np.concatenate([cells[neg][:, half:], cells[neg][:, :half]], axis=1)
    v2 = signed_volumes(points, cells, table)
    return cells, int(neg.sum()), v2


def keys(f):
    s = np.sort(f, axis=1) + 1      # -1 (triangle) becomes 0
    return (s[:, 0] << 32) | s[:, 1], (s[:, 2] << 32) | s[:, 3]


def main(su2, case):
    pts, prs, hexa, markers = fm.read_su2(su2)
    if pts[:, 1].max() < 50 or pts[:, 1].min() < -1e-9:
        raise SystemExit(f"tip is not at positive y: y range {pts[:,1].min()} {pts[:,1].max()}")
    sym = np.zeros(len(pts), bool)
    for m in markers["SYMMETRY"]:
        sym[m.ravel()] = True
    if (np.abs(pts[:, 1]) < 1e-6)[~sym].any():        # happens with hc_region_fixed_outer > 0, a generator bug
        raise SystemExit("nodes off the SYMMETRY marker lie on y = 0: collapsed cells")
    if (np.abs(pts[sym, 1]) > 1e-9).any():
        raise SystemExit("SYMMETRY marker nodes away from y = 0")
    near = sym & (pts[:, 1] != 0)
    pts[sym, 1] = 0.0
    print(f"points {len(pts)}, prisms {len(prs)}, hexes {len(hexa)}, snapped to y=0: {int(near.sum())}")
    pts *= C_ROOT

    prs, fp, vp = orient(pts, prs, PRS_FACES, 3)
    hexa, fh, vh = orient(pts, hexa, HEX_FACES, 4)
    print(f"re-oriented prisms {fp}, hexes {fh}; min cell volume {min(vp.min(), vh.min()):.4e} m3, "
          f"total {vp.sum() + vh.sum():.6e} m3")
    if min(vp.min(), vh.min()) <= 0:
        raise SystemExit("non-positive cell volume after orientation")

    n_cells = len(prs) + len(hexa)
    hf = np.concatenate([cell_faces(prs, PRS_FACES).reshape(-1, 4), cell_faces(hexa, HEX_FACES).reshape(-1, 4)])
    hc = np.concatenate([np.repeat(np.arange(len(prs)), 5), len(prs) + np.repeat(np.arange(len(hexa)), 6)])
    names = list(PATCH)
    if sorted(markers) != sorted(names):
        raise SystemExit(f"unexpected markers {list(markers)}")
    bf, bp = [], []
    for ip, tag in enumerate(names):
        tri, quad = markers[tag]
        bf += [np.c_[tri, np.full(len(tri), -1)], quad]
        bp += [np.full(len(tri) + len(quad), ip)]
    bf, bp = np.concatenate(bf), np.concatenate(bp)

    # Join cell faces and marker faces by their node sets. Marker faces get cell id >= n_cells.
    allf = np.concatenate([hf, bf])
    cid = np.concatenate([hc, n_cells + bp])
    del hf, hc
    k1, k2 = keys(allf)
    order = np.lexsort((cid, k2, k1))
    k1, k2 = k1[order], k2[order]
    if len(order) % 2:
        raise SystemExit("odd number of half faces: the grid does not close")
    same = (k1[0::2] == k1[1::2]) & (k2[0::2] == k2[1::2])
    fresh = (k1[1:-1:2] != k1[2::2]) | (k2[1:-1:2] != k2[2::2])
    if not same.all() or not fresh.all():
        raise SystemExit("some faces do not have exactly two sides")
    first, second = order[0::2], order[1::2]
    own, oth = cid[first], cid[second]          # own < oth by the sort
    if own.max() >= n_cells or (own == oth).any():
        raise SystemExit("bad pairing of cells and markers")
    face = allf[first]                          # outward from the owner
    s = np.lexsort((np.where(oth < n_cells, oth, 0), own, np.maximum(oth, n_cells - 1)))
    own, oth, face = own[s], oth[s], face[s]
    n_int = int((oth < n_cells).sum())
    patches = []
    start = n_int
    for ip, tag in enumerate(names):
        n = int((oth == n_cells + ip).sum())
        patches.append((*PATCH[tag], n, start))
        start += n
    print("internal faces", n_int, "patches", patches)

    # A point used by no face would be a leftover: refuse.
    used = np.zeros(len(pts), bool)
    used[face[face >= 0]] = True
    if not used.all():
        raise SystemExit("unused points")
    fm.write_polymesh(pathlib.Path(case) / "constant" / "polyMesh", pts, face, own, oth[:n_int], patches, n_cells)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

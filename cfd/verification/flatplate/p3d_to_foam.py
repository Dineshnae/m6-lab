"""Convert a NASA TMR flat plate PLOT3D grid (2D, formatted) into an OpenFOAM polyMesh, one cell thick.

Usage: python p3d_to_foam.py <grid.p2dfmt[.gz]> <case_dir>
Patches: inflow, outflow, top, symmetry (z = 0, x < 0), plate (z = 0, 0 < x < 2), frontAndBack (empty).
"""
import sys
from pathlib import Path

import numpy as np

import fp_lib as fp


def write_list(path, cls, obj, rows, note=""):
    head = f"FoamFile\n{{\n version 2.0; format ascii; class {cls}; {note} location \"constant/polyMesh\"; object {obj};\n}}\n"
    Path(path).write_text(head + f"{len(rows)}\n(\n" + "\n".join(rows) + "\n)\n", newline="\n")


def main(grid, case):
    x, z = fp.read_p2d(grid)
    ni, nj = x.shape
    nx, nz = ni - 1, nj - 1
    ip = np.arange(ni)[:, None] * nj + np.arange(nj)[None, :]     # point id at y = 0; add npl at y = SPAN
    npl = ni * nj
    cell = np.arange(nx)[:, None] * nz + np.arange(nz)[None, :]
    # quads are ordered so the normal points out of the owner (checked below)
    # faces normal to z between j-1 and j, for each i:  normal +z
    zf = lambda i, j: np.stack([ip[i, j], ip[i + 1, j], ip[i + 1, j] + npl, ip[i, j] + npl], -1)
    # faces normal to x at i:  normal +x
    xf = lambda i, j: np.stack([ip[i, j], ip[i, j] + npl, ip[i, j + 1] + npl, ip[i, j + 1]], -1)[..., ::1]
    I, J = np.meshgrid(np.arange(nx), np.arange(nz), indexing="ij")

    pts = np.zeros((2 * npl, 3))
    pts[:npl, 0] = pts[npl:, 0] = x.ravel()
    pts[:npl, 2] = pts[npl:, 2] = z.ravel()
    pts[npl:, 1] = fp.SPAN

    a = J < nz - 1
    b = I < nx - 1
    fa, oa, na = zf(I[a], J[a] + 1), cell[I[a], J[a]], cell[I[a], J[a] + 1]
    fb, ob, nb = xf(I[b] + 1, J[b]), cell[I[b], J[b]], cell[I[b] + 1, J[b]]
    f, o, n = np.vstack([fa, fb]), np.r_[oa, ob], np.r_[na, nb]
    k = np.lexsort((n, o))
    f, o, n = f[k], o[k], n[k]

    ile = int(np.argmin(np.abs(x[:, 0])))
    assert abs(x[ile, 0]) < 1e-12 and np.allclose(z[:, 0], 0, atol=1e-14)
    ii, jj = np.arange(nx), np.arange(nz)
    flip = lambda q: q[:, ::-1]
    patches = [
        ("inflow", "patch", flip(xf(np.zeros(nz, int), jj)), cell[0, :]),
        ("outflow", "patch", xf(np.full(nz, nx), jj), cell[-1, :]),
        ("top", "patch", zf(ii, np.full(nx, nz)), cell[:, -1]),
        ("symmetry", "symmetry", flip(zf(ii[:ile], np.zeros(ile, int))), cell[:ile, 0]),
        ("plate", "wall", flip(zf(ii[ile:], np.zeros(nx - ile, int))), cell[ile:, 0]),
    ]
    q = np.stack([ip[I, J], ip[I + 1, J], ip[I + 1, J + 1], ip[I, J + 1]], -1).reshape(-1, 4)
    patches.append(("frontAndBack", "empty", np.vstack([q, flip(q) + npl]), np.r_[cell.ravel(), cell.ravel()]))

    # orientation check: face normal points away from the owner centroid
    xc, zc, area = fp.cell_centres(x, z)
    assert area.min() > 0
    cc = np.stack([xc.ravel(), np.full(xc.size, fp.SPAN / 2), zc.ravel()], -1)

    def oriented(faces, owner):
        p = pts[faces]
        nrm = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])
        return np.einsum("ij,ij->i", nrm, p.mean(1) - cc[owner])

    fix = oriented(f, o) < 0
    f[fix] = f[fix][:, ::-1]
    assert (oriented(f, o) > 0).all()
    for i, (nm, t, pf, po) in enumerate(patches):
        s = oriented(pf, po) < 0
        pf = np.where(s[:, None], pf[:, ::-1], pf)
        assert (oriented(pf, po) > 0).all(), nm
        patches[i] = (nm, t, pf, po)

    out = Path(case) / "constant" / "polyMesh"
    out.mkdir(parents=True, exist_ok=True)
    allf = np.vstack([f] + [p[2] for p in patches])
    allo = np.concatenate([o] + [p[3] for p in patches])
    note = f"note \"nPoints:{2*npl} nCells:{nx*nz} nFaces:{len(allf)} nInternalFaces:{len(f)}\";"
    write_list(out / "points", "vectorField", "points", ["(%.17g %.17g %.17g)" % tuple(p) for p in pts])
    write_list(out / "faces", "faceList", "faces", ["4(%d %d %d %d)" % tuple(r) for r in allf])
    write_list(out / "owner", "labelList", "owner", [str(v) for v in allo], note)
    write_list(out / "neighbour", "labelList", "neighbour", [str(v) for v in n], note)
    rows, s = [], len(f)
    for nm, t, pf, _ in patches:
        rows.append(f"{nm} {{ type {t}; nFaces {len(pf)}; startFace {s}; }}")
        s += len(pf)
    write_list(out / "boundary", "polyBoundaryMesh", "boundary", rows)
    np.savez(Path(case) / "grid.npz", x=x, z=z, i_le=ile)
    print(f"{ni}x{nj}: {nx*nz} cells, plate starts at i={ile}, x {x.min():.5f}..{x.max():.5f}, z max {z.max():.5f}, "
          f"first spacing {z[ile:,1].min():.4e}..{z[ile:,1].max():.4e} m, "
          f"max column tilt {np.ptp(x, axis=1).max():.2e} m")


if __name__ == "__main__":
    main(*sys.argv[1:])

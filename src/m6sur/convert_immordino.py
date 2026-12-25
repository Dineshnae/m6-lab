"""Convert the Immordino et al. ONERA M6 dataset (Zenodo 17104981) to the project format and print checks.

    python -m m6sur.convert_immordino ~/m6/data/ext_immordino        (raw files in <folder>/raw)

The source gives no element list. The point order is that of a two-block structured surface, each block stored
as boundary walk then interior rows. The quads built from it are checked against the unit normals that the
source ships in grid_data.dat, which were not used in the reconstruction.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

from .data import Dataset, face_geometry, node_geometry

NS = 300                 # nodes along the span, tip (j = 0) to root (j = 299)
NU, NL = 250, 249        # chordwise nodes: upper block with the leading edge, lower block without


def grid_index():
    """(499, 300) node numbers: rows 0..249 upper LE to TE, rows 250..498 lower first-after-LE to TE."""
    U = np.full((NU, NS), -1)
    L = np.full((NL, NS), -1)
    n = 0

    def take(arr, i, j):
        nonlocal n
        size = np.broadcast(arr[i, j]).size
        arr[i, j] = np.arange(n, n + size)
        n += size

    take(U, 0, np.arange(NS))
    take(U, np.arange(1, NU), NS - 1)
    take(U, NU - 1, np.arange(NS - 2, -1, -1))
    take(U, np.arange(NU - 2, 0, -1), 0)
    for i in range(1, NU - 1):
        take(U, i, np.arange(1, NS - 1))
    take(L, np.arange(NL), NS - 1)
    take(L, NL - 1, np.arange(NS - 2, -1, -1))
    take(L, np.arange(NL - 2, -1, -1), 0)
    for i in range(NL - 1):
        take(L, i, np.arange(1, NS - 1))
    G = np.r_[U, L]
    assert n == G.size and np.array_equal(np.sort(G.ravel()), np.arange(G.size))
    return G


def build_faces(G):
    """Quads with outward normals; region 0 upper, 1 lower, 2 blunt trailing-edge base."""
    def sheet(R):
        return np.stack([R[:-1, :-1], R[:-1, 1:], R[1:, 1:], R[1:, :-1]], -1).reshape(-1, 4)
    up = sheet(G[:NU])
    lo = sheet(np.r_[G[:1], G[NU:]])[:, ::-1]
    base = sheet(np.stack([G[NU - 1], G[-1]]))
    return np.r_[up, lo, base], np.r_[np.zeros(len(up)), np.ones(len(lo)), np.full(len(base), 2)].astype(np.int8)


def main(folder):
    out = Path(folder).expanduser()
    if (out / "cases.csv").exists():
        sys.exit("cases.csv exists: refusing to overwrite a dataset that may hold split assignments")
    D = np.load(out / "raw/dataset.npy", mmap_mode="r")
    P = np.array(D[0, :, :3])
    P[np.abs(P) < 1e-15] = 0.0
    G = grid_index()
    faces, region = build_faces(G)
    cen, nrm, area = face_geometry(P, faces)
    av, na = node_geometry(P, faces)
    np.savez_compressed(out / "surface_mesh.npz", points=P, faces=faces.astype(np.int32), face_centres=cen,
                        face_normals=nrm, face_areas=area, node_areas=na, face_region=region,
                        grid_index=G.astype(np.int32), location=np.array("node"), units=np.array("m"))
    n = len(D)
    cp = np.lib.format.open_memmap(out / "cp.npy", "w+", np.float32, (n, len(P)))
    cf = np.lib.format.open_memmap(out / "cf.npy", "w+", np.float32, (n, len(P), 3))
    X = []
    for i in range(n):
        a = np.array(D[i])
        assert np.isfinite(a).all() and np.array_equal(a[:, :3], D[0, :, :3])
        assert np.ptp(a[:, 7]) == 0 and np.ptp(a[:, 8]) == 0
        cp[i], cf[i] = a[:, 3], a[:, 4:7]
        X.append((a[0, 7], a[0, 8]))
    cp.flush(), cf.flush()
    with open(out / "cases.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case_id", "mach", "alpha_deg", "split", "fold"])
        for i, (m, a) in enumerate(X):
            w.writerow([f"ext_immordino_{i:03d}", f"{m:.6g}", f"{a:.6g}", "", ""])

    ds = Dataset(out)
    with open(out / "loads.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case_id", "CL", "CD", "CMy", "CDp", "CDv"])
        for i, c in enumerate(ds.case_ids):
            w.writerow([c] + [f"{v:.7f}" for v in ds.loads(i).values()])

    # independent checks
    K = np.loadtxt(out / "raw/grid_data.dat", skiprows=1)[:, :3]
    dots = np.sum(K * ds.normals, 1)
    inner = np.ones(len(P), bool)
    inner[np.r_[G[NU - 1], G[-1], G[:, 0], G[:, -1]]] = False
    q = P[faces]
    edges = np.linalg.norm(np.roll(q, -1, 1) - q, axis=2)
    wing = region < 2
    rep = {
        "faces": len(faces), "zero_or_tiny_area_faces": int((area < 1e-14).sum()),
        "max_edge_m": float(edges.max()),
        "normal_dot_min_interior": float(dots[inner].min()), "normal_dot_min_all": float(dots.min()),
        "normal_dot_fraction_below_0.99": float((dots < 0.99).mean()),
        "upper_faces_nz_positive": float((nrm[region == 0, 2] > 0).mean()),
        "lower_faces_nz_negative": float((nrm[region == 1, 2] < 0).mean()),
        "wetted_area_m2": float(area[wing].sum()), "base_area_m2": float(area[~wing].sum()),
        "planform_area_m2": float(np.abs(nrm[wing, 2] * area[wing]).sum() / 2),
        "sum_area_vector_m2": av.sum(0).tolist(),
        "root_chord_m": float(np.ptp(P[G[:, -1], 0])), "tip_chord_m": float(np.ptp(P[G[:, 0], 0])),
        "te_thickness_root_tip_m": [float(P[G[NU - 1, j], 2] - P[G[-1, j], 2]) for j in (-1, 0)],
        "mirror_kind": ds.mirror.kind, "mirror_max_distance_m": ds.mirror.max_distance,
    }
    cp_max = []
    for i in range(n):
        y = np.asarray(ds.Y[i], float)
        m2 = ds.X[i, 0] ** 2
        k = int(y.argmax())
        cp_max.append((y[k], ((1 + 0.2 * m2) ** 3.5 - 1) / (0.7 * m2), P[k, 1]))
    c = np.array(cp_max)
    rep["cp_min_all"] = float(ds.Y[:].min())
    rep["cp_max_minus_isentropic_range"] = [float((c[:, 0] - c[:, 1]).min()), float((c[:, 0] - c[:, 1]).max())]
    rep["cp_max_y_m_range"] = [float(c[:, 2].min()), float(c[:, 2].max())]
    # near-zero-alpha runs: the antisymmetric part should shrink in proportion to alpha
    anti = {}
    for i in np.argsort(ds.X[:, 1])[:6]:
        y = np.asarray(ds.Y[i], float)
        a = (y - ds.mirror.apply(y)) / 2
        r = float(np.sqrt((a**2 * ds.weights).sum() / ds.weights.sum()))
        anti[ds.case_ids[i]] = dict(mach=ds.X[i, 0], alpha=ds.X[i, 1], rms=r, rms_per_deg=r / ds.X[i, 1])
    rep["antisymmetric_cp_rms"] = anti
    (out / "conversion_report.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])

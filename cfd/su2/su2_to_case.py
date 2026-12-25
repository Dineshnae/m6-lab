#!/usr/bin/env python3
"""Convert a finished SU2 case folder to the common record of SPEC section 8.1 (needs numpy and scipy).

  su2_to_case.py <su2_case_dir> <cases_root>      writes <cases_root>/<case_id>/

Files: case.json, history.csv, surface_nodes.npz (what SU2 computed: values at the wall nodes) and surface.npz (node values
averaged onto the wing faces, in the face order of data/grids/<grid_id>/surface.npz, with the same keys as the HiSA record).
NOTES.md says what the averaging and the y+ definition change.
"""
import argparse
import csv
import datetime
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree


def wall_faces(mesh, wall):
    """Faces of the wall marker as node ids, triangles padded with -1."""
    out = []
    with open(mesh) as f:
        for line in f:
            if line.lstrip().startswith("MARKER_TAG") and line.split("=")[1].strip() == wall:
                n = int(next(f).split("=")[1])
                for _ in range(n):
                    c = [int(i) for i in next(f).split()]
                    out.append(c[1:4] + [-1] if c[0] == 5 else c[1:5])
                return np.array(out)
    raise SystemExit(f"marker {wall} not found in {mesh}")


def read_surface(path):
    with open(path) as f:
        head = [h.strip().strip('"').strip() for h in f.readline().split(",")]
    need = ["PointID", "x", "y", "z", "Pressure_Coefficient", "Y_Plus"] + [f"Skin_Friction_Coefficient_{c}" for c in "xyz"]
    miss = [n for n in need if n not in head]
    if miss:
        raise SystemExit(f"{path} lacks {miss}. Was WRT_RESTART_COMPACT= NO set?")
    a = np.loadtxt(path, delimiter=",", skiprows=1, usecols=[head.index(n) for n in need])
    return a[np.argsort(a[:, 0])]


def face_geometry(xyz, faces):
    """Area vectors (from the node order) and the mean of a nodal field over each face."""
    tri = faces[:, 3] < 0
    f = np.where(faces < 0, faces[:, [2]], faces)
    p = xyz[f]
    s = 0.5 * np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])        # valid for quads and for the padded triangles
    w = np.where(tri[:, None], np.array([1, 1, 1, 0]) / 3.0, 0.25)
    return s, p, lambda q: np.einsum("ij,ij...->i...", w, q[f])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("case")
    ap.add_argument("cases_root")
    ap.add_argument("--grid-surface", help="default ~/m6/data/grids/<grid_id>/surface.npz")
    ap.add_argument("--host-type", default="AWS 8-core AMD EPYC 9R45 VM")
    a = ap.parse_args()
    case = os.path.realpath(os.path.expanduser(a.case))
    meta = json.load(open(os.path.join(case, "case_meta.json")))
    run = json.load(open(os.path.join(case, "run_summary.json")))
    if run["status"] == "failed":
        print("note: run status is 'failed'; the record is written so that the failure is listed", file=sys.stderr)
    u, ref, cond = meta["unit_m"], meta["reference"], meta["condition"]

    s = read_surface(os.path.join(case, "surface_flow.csv"))
    ids, xyz = s[:, 0].astype(int), s[:, 1:4] * u
    cp, yp, cf = s[:, 4], s[:, 5], s[:, 6:9]
    faces = wall_faces(os.path.join(case, "grid.su2"), meta["markers"]["wall"])
    pos = np.full(max(ids.max(), faces.max()) + 1, -1)
    pos[ids] = np.arange(len(ids))
    fl = np.where(faces < 0, -1, pos[faces])
    if ((fl < 0) & (faces >= 0)).any():
        raise SystemExit("surface_flow.csv does not hold every wall node of the mesh")

    # Independent check: integrate the exported Cp and Cf over the wing and compare with SU2's own forces.
    area, p, mean = face_geometry(xyz, fl)
    c = p.mean(axis=1)
    mid = 0.5 * (xyz[:, 2].max() + xyz[:, 2].min())
    big = np.abs(area[:, 2]) > 0.5 * np.linalg.norm(area, axis=1)
    if (area[big, 2] * np.sign(c[big, 2] - mid)).sum() < 0:         # make the area vectors point out of the wing
        area = -area
    f = (-mean(cp)[:, None] * area + mean(cf) * np.linalg.norm(area, axis=1)[:, None])
    al = np.radians(cond["alpha_deg"])
    F, My = f.sum(0) / ref["S_m2"], (c[:, 2] * f[:, 0] - c[:, 0] * f[:, 2]).sum() / (ref["S_m2"] * ref["c_ref_m"])
    chk = dict(CL=-F[0] * np.sin(al) + F[2] * np.cos(al), CD=F[0] * np.cos(al) + F[2] * np.sin(al), CMy=My)
    chk = {k: float(v) for k, v in chk.items()}

    w = run["force_window"]
    b = run.get("forces_breakdown_last") or {}
    pick = "mean" if run["status"] == "limit_cycle" else "last"
    coeff = {k: w[k][pick] for k in ("CL", "CD", "CMy")}
    coeff.update(CDp=b.get("CDp"), CDv=b.get("CDv"), basis=f"{pick} of the last {w['iterations']} iterations; CDp and CDv from the last iteration",
                 S_m2=ref["S_m2"], c_ref_m=ref["c_ref_m"], moment_centre_m=ref["moment_centre_m"],
                 integral_of_surface_file=chk)
    start = os.path.join(case, "start_from.txt")
    med = [g["median_s_per_iteration"] for g in run["segments"] if g["median_s_per_iteration"]]
    off = yp
    rec = dict(
        case_id=meta["case_id"], solver="su2", solver_version="8.6.0", grid_id=meta["grid_id"],
        n_cells=meta["mesh_info"]["n_cells"], n_nodes=meta["mesh_info"]["n_nodes"], condition=cond, model=meta["model"],
        numerics=meta["numerics"],
        start=dict(type="warm" if os.path.exists(start) else "cold", **({"from": open(start).read().strip()} if os.path.exists(start) else {"from": None})),
        run=dict(cores=run["cores"], iterations=run["iterations"], wall_time_s=run["wall_time_s"], host_type=a.host_type,
                 median_s_per_iteration=med[-1] if med else None, peak_rss_mb_sum=run["peak_rss_mb_sum"], segments=len(run["segments"])),
        convergence=dict(residual_drop_orders=run["residuals_log10"]["rms_rho"]["drop_from_peak"],
                         residual_drop_orders_nutilda=run["residuals_log10"]["rms_nutilda"]["drop_from_peak"],
                         CL_window_range=w["CL"]["range"], CD_window_range_counts=w["CD_range_counts"], CM_window_range=w["CMy"]["range"],
                         window_iterations=w["iterations"], remaining_change_estimate={k: w[k].get("remaining_estimate") for k in ("CL", "CD", "CMy")},
                         status=run["status"], notes=f"last stop: {run['last_stop_reason']}; residual drop is from the largest residual of the run"),
        coefficients=coeff,
        y_plus=dict(min=float(off.min()), mean=float(off.mean()), max=float(off.max()), location="first node off the wall (node-based solver)"),
        surface_format="surface_nodes.npz: node values (primary); surface.npz: node values averaged to faces",
        provenance=dict(template_hash=meta["template_hash"], repo_snapshot=run["segments"][-1].get("scripts_sha256"), created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")))
    out = os.path.join(os.path.expanduser(a.cases_root), meta["case_id"])
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "case.json"), "w", newline="\n") as fo:
        json.dump(rec, fo, indent=1)
    np.savez_compressed(os.path.join(out, "surface_nodes.npz"), points=xyz, node_id=ids, faces=fl.astype(np.int32),
                        cp=cp.astype(np.float32), cf=cf.astype(np.float32), y_plus=yp.astype(np.float32))
    gs = os.path.expanduser(a.grid_surface or f"~/m6/data/grids/{meta['grid_id']}/surface.npz")
    if os.path.exists(gs):
        g = np.load(gs)
        dist, near = cKDTree(xyz).query(g["points"])
        if dist.max() > 1e-6:
            raise SystemExit(f"{gs} does not match the SU2 wall nodes (largest gap {dist.max():.2e} m)")
        gmean = face_geometry(xyz, np.where(g["faces"] < 0, -1, near[g["faces"]]))[2]
        np.savez_compressed(os.path.join(out, "surface.npz"), cp=gmean(cp).astype(np.float32),
                            cf=gmean(cf).astype(np.float32), y_plus=gmean(yp).astype(np.float32))
    else:
        print(f"note: {gs} not found, no face-based surface.npz written", file=sys.stderr)
    keep = ["iteration", "rms_rho", "rms_rhou", "rms_rhov", "rms_rhow", "rms_rhoe", "rms_nutilda", "CL", "CD", "CMy"]
    with open(os.path.join(case, "history_full.csv")) as fi, open(os.path.join(out, "history.csv"), "w", newline="") as fo:
        wr = csv.DictWriter(fo, keep, extrasaction="ignore", lineterminator="\n")
        wr.writeheader()
        for r in csv.DictReader(fi):
            for k in keep:
                if k != "iteration":
                    r[k] = f"{float(r[k]):.8g}"
            wr.writerow(r)
    print(json.dumps(dict(out=out, coefficients={k: coeff[k] for k in ("CL", "CD", "CDp", "CDv", "CMy")}, integral_of_surface_file=chk, y_plus=rec["y_plus"], status=run["status"]), indent=1))


if __name__ == "__main__":
    main()

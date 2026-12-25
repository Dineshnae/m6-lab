#!/usr/bin/env python3
"""Compare a sheared grid with the unsheared grid of the same level.

  python shear_check.py <sheared_dir> <unsheared_dir> [--json out.json]

Both folders are finished grids (grid.su2, foam/, grid.json, surface.npz, checkMesh.log). K comes from grid.json.
Checked: files, points, planform, sections, cell volumes, wall-normal lines, non-orthogonality. Metres unless stated.
"""
import argparse
import json
import pathlib
import re
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402
from finish_grid import B, S_REF, measured_planform, parse_checkmesh  # noqa: E402
from measure_lines import DELTA  # noqa: E402
from quality_map import cell_centres  # noqa: E402
from su2_to_foam import C_ROOT, HEX_FACES, PRS_FACES, orient  # noqa: E402

ETAS = (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99)


def volumes_exact(pts, faces, own, nei, foam_centre):
    """Cell volumes from the divergence theorem.

    foam_centre=False: every face is the triangle fan about its vertex average. This polyhedron maps to itself
    under a shear, so volumes must agree to round-off. foam_centre=True: OpenFOAM's face centre and area vector,
    which on a warped face is not an affine invariant, so small differences are expected.
    """
    n, ni = own.max() + 1, len(nei)
    cnt = np.bincount(own, minlength=n) + np.bincount(nei, minlength=n)
    c, s = fm.face_geometry(pts, faces)
    est = np.stack([np.bincount(own, c[:, q], n) + np.bincount(nei, c[:ni, q], n) for q in range(3)], 1) / cnt[:, None]
    if foam_centre:
        flux = lambda ref, k: np.einsum("ij,ij->i", s[k], c[k] - ref)  # noqa: E731
    else:
        tri = faces[:, 3] < 0
        f = faces.copy()
        f[tri, 3] = f[tri, 2]
        p = pts[f]
        avg = np.where(tri[:, None], p[:, :3].mean(1), p.mean(1))

        def flux(ref, k):
            tot = 0.0
            for a in range(4):
                u, v = p[k, a], p[k, (a + 1) % 4]
                tot = tot + 0.5 * np.einsum("ij,ij->i", np.cross(u - ref, v - ref), avg[k] - ref)
            return tot
    ki = slice(0, ni)
    v = np.bincount(own, flux(est[own], slice(None)), n) - np.bincount(nei, flux(est[nei], ki), n)
    return v / 3.0


def grid_lines(folder):
    pts, _, _, mk = fm.read_su2(folder / "grid.su2")
    nb = 1 + max(m.max() for m in mk["WING3D"] if m.size)
    nre = len(pts) // nb - 1
    L = np.empty((nb, nre + 1, 3))
    L[:, 0], L[:, 1:] = pts[:nb], pts[nb:].reshape(nb, nre, 3)
    tri, quad = mk["WING3D"]
    f = np.concatenate([np.c_[tri, np.full(len(tri), -1)], quad])
    _, s = fm.face_geometry(pts, f)
    nrm = np.zeros((nb, 3))
    for q in range(4):
        ok = f[:, q] >= 0
        np.add.at(nrm, f[ok, q], s[ok])
    nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    seg = L[:, 1] - L[:, 0]
    sign = np.sign(np.median(np.einsum("ij,ij->i", nrm, seg)))
    return L, nrm * sign


def angle(a, b):
    c = np.einsum("ij,ij->i", a, b) / np.linalg.norm(a, axis=1) / np.linalg.norm(b, axis=1)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def stat(v):
    return dict(min=float(np.min(v)), median=float(np.median(v)), max=float(np.max(v)))


def nonorth(pts, faces, own, nei):
    c, s, cc = cell_centres(pts, faces, own, nei)
    ni = len(nei)
    return angle(cc[nei] - cc[own[:ni]], s[:ni]), c[:ni]


def flagged_tests(path):
    """Numbers of the other flagged checkMesh tests; 0 when a test is not flagged."""
    t = pathlib.Path(path).read_text()

    def num(pattern, typ=int):
        m = re.search(pattern, t)
        return typ(m.group(1)) if m else 0
    return dict(small_determinant_cells=num(r"small determinant \(< 0\.001\) found, number of cells: (\d+)"),
                min_determinant=num(r"Cell determinant \(wellposedness\) : minimum: (\S+)", float),
                low_quality_tet_faces=num(r"Error in face tets: (\d+) faces"),
                low_weight_faces=num(r"small interpolation weight \(< 0\.05\) found, number of faces: (\d+)"),
                min_weight=num(r"Face interpolation weight : minimum: (\S+)", float),
                concave_cells=num(r"Concave cells \(using face planes\) found, number of cells: (\d+)"))


def mean_angles(a):
    """The mean angle, and what checkMesh prints as average: the angle of the mean cosine."""
    return dict(mean_angle_deg=float(a.mean()), angle_of_mean_cosine_deg=float(np.degrees(np.arccos(np.cos(np.radians(a)).mean()))))


def aspect_ratios(pts, faces, own, nei, vol):
    """Per cell: checkMesh's aspect ratio (from sums of |Sx|, |Sy|, |Sz|, so it depends on the axes) and
    longest over shortest edge (does not depend on the axes)."""
    n, ni = own.max() + 1, len(nei)
    s = np.abs(fm.face_geometry(pts, faces)[1])
    sm = np.stack([np.bincount(own, s[:, q], n) + np.bincount(nei, s[:ni, q], n) for q in range(3)], 1)
    of = np.maximum(sm.max(1) / sm.min(1), sm.sum(1) / 6.0 / vol ** (2.0 / 3.0))
    hi, lo = np.zeros(n), np.full(n, np.inf)
    nv = np.where(faces[:, 3] < 0, 3, 4)
    for q in range(4):
        ok = q < nv
        nxt = np.where(q + 1 < nv, q + 1, 0)
        e = np.linalg.norm(pts[faces[np.arange(len(faces)), nxt]] - pts[faces[:, q]], axis=1)
        for c, m in ((own, ok), (nei, ok[:ni])):
            np.maximum.at(hi, c[m], e[:len(c)][m])
            np.minimum.at(lo, c[m], e[:len(c)][m])
    return of, hi / lo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sheared", type=pathlib.Path)
    ap.add_argument("base", type=pathlib.Path)
    ap.add_argument("--json")
    a = ap.parse_args()
    rec = json.loads((a.sheared / "grid.json").read_text())
    k = rec["shear"]["factor"]
    out = dict(grid=rec["grid_id"], base=json.loads((a.base / "grid.json").read_text())["grid_id"], shear=k, cells=rec["cells"])

    # 1. connectivity and points
    pm = [d / "foam/constant/polyMesh" for d in (a.sheared, a.base)]
    out["identical_files"] = {n: (pm[0] / n).read_bytes() == (pm[1] / n).read_bytes()
                              for n in ("faces", "owner", "neighbour", "boundary")}
    ps, faces, own, nei, _ = fm.read_polymesh(pm[0])
    pb = fm.read_polymesh(pm[1])[0]
    out["points"] = dict(y_and_z_identical=bool((ps[:, 1:] == pb[:, 1:]).all()),
                         max_abs_x_error_m=float(np.abs(ps[:, 0] - pb[:, 0] - k * pb[:, 1]).max()),
                         max_abs_x_error_within_2m_m=float(np.abs(ps[:, 0] - pb[:, 0] - k * pb[:, 1])[np.linalg.norm(pb, axis=1) < 2].max()))

    # 2. planform and sections
    ss, sb = (np.load(d / "surface.npz")["points"] for d in (a.sheared, a.base))
    out["planform"], out["planform_base"] = measured_planform(ss), measured_planform(sb)
    out["projected_area_over_S"] = [rec["surface_checks"][q] / S_REF for q in ("projected_area_upper_m2", "projected_area_lower_m2")]
    out["wetted_area_m2"] = {t: float(np.load(d / "surface.npz")["areas"].sum()) for t, d in (("before", a.base), ("after", a.sheared))}
    ys = np.unique(np.round(sb[sb[:, 1] <= B + 1e-9, 1], 9))
    sec, worst = [], 0.0
    for y in ys:
        q, r = ss[np.abs(ss[:, 1] - y) < 1e-8], sb[np.abs(sb[:, 1] - y) < 1e-8]
        assert len(q) == len(r) > 10
        # points of both grids are in the same order; x is taken from each grid's own leading edge
        d = np.abs(np.c_[q[:, 0] - q[:, 0].min() - r[:, 0] + r[:, 0].min(), q[:, 2] - r[:, 2]]).max()
        worst = max(worst, d)
        sec.append((float(y / B), len(q), float(d)))
    pick = [min(sec, key=lambda s: abs(s[0] - e)) for e in (0.0, 0.2, 0.5, 0.8, 1.0)]
    out["sections"] = dict(stations=len(ys), max_difference_m=float(worst), examples_eta_points_diff=pick)
    p = out["planform"]
    out["stations"] = [dict(eta=e, y_m=e * B, x_le_m=p["tip_le_x_m"] * e, x_te_m=p["root_chord_m"] + e * (p["tip_te_x_m"] - p["root_chord_m"]),
                            chord_m=p["root_chord_m"] + e * (p["tip_chord_m"] - p["root_chord_m"])) for e in ETAS]

    for tag, w in (("after", p), ("before", out["planform_base"])):      # reference chord of a trapezoid, from measured chords
        cr, ct, b = w["root_chord_m"], w["tip_chord_m"], w["semispan_m"]
        y_mac = b / 3 * (cr + 2 * ct) / (cr + ct)
        out.setdefault("reference", {})[tag] = dict(
            area_m2=w["planform_area_m2"], mean_aerodynamic_chord_m=2 / 3 * (cr * cr + cr * ct + ct * ct) / (cr + ct),
            y_of_mac_m=y_mac, x_le_at_mac_m=y_mac / b * w["tip_le_x_m"])

    # 3. volumes
    vol = {}
    for tag, fc in (("fan_polyhedron", False), ("openfoam_formula", True)):
        vs, vb = volumes_exact(ps, faces, own, nei, fc), volumes_exact(pb, faces, own, nei, fc)
        d = np.abs(vs / vb - 1)
        vol[tag] = dict(max_rel_diff=float(d.max()), p99_rel_diff=float(np.percentile(d, 99)), median_rel_diff=float(np.median(d)),
                        cells_over_1e_6=int((d > 1e-6).sum()), min_sheared_m3=float(vs.min()), min_base_m3=float(vb.min()),
                        non_positive=int((vs <= 0).sum()), total_rel_diff=float(vs.sum() / vb.sum() - 1))
    out["volumes"] = vol

    # 4. checkMesh side by side, and where faces over 70 degrees are
    cm = {}
    for tag, d in (("before", a.base), ("after", a.sheared)):
        c = parse_checkmesh(d / "checkMesh.log")
        cm[tag] = {q: c[q] for q in ("max_non_orthogonality_deg", "mean_non_orthogonality_deg", "faces_over_70_deg", "max_skewness",
                                     "highly_skew_faces", "max_aspect_ratio", "min_volume_m3", "negative_volumes",
                                     "wrongly_oriented_faces", "checks_failed", "flagged")}
        cm[tag]["share_over_70_percent"] = 100 * c["faces_over_70_deg"] / rec["internal_faces"]
        cm[tag]["other_tests"] = flagged_tests(d / "checkMesh.log")
    out["checkmesh"] = cm
    (ns, cs), (nb_, cb) = nonorth(ps, faces, own, nei), nonorth(pb, faces, own, nei)
    out["non_orthogonality_mean"] = dict(before=mean_angles(nb_), after=mean_angles(ns))
    # tip faces, as in quality_map.py: side faces (nodes on more than one level) by the mean y of their lines at the wall
    nb = 1 + max(m.max() for m in fm.read_su2(a.base / "grid.su2")[3]["WING3D"] if m.size)
    nre, i = len(pb) // nb - 1, np.arange(len(pb))
    f = np.where(faces[:len(nei), 3:] < 0, faces[:len(nei), [0, 1, 2, 2]], faces[:len(nei)])
    lev, line = np.where(i < nb, 0, (i - nb) % nre + 1)[f], np.where(i < nb, i, (i - nb) // nre)[f]
    tip = (lev.max(1) != lev.min(1)) & (pb[line, 1].mean(1) > 1.476 * C_ROOT)
    out["over_70_own_calculation"] = dict(
        before=int((nb_ > 70).sum()), after=int((ns > 70).sum()), new=int(((ns > 70) & (nb_ <= 70)).sum()),
        gone=int(((ns <= 70) & (nb_ > 70)).sum()), after_with_face_centre_beyond_y_b=int(((ns > 70) & (cs[:, 1] > B)).sum()),
        tip_side_faces_y_wall_over_1p476_c_root=[int((tip & (nb_ > 70)).sum()), int((tip & (ns > 70)).sum())],
        largest_increase_deg=float((ns - nb_).max()), over_80=[int((nb_ > 80).sum()), int((ns > 80).sum())])

    asp, cen = {}, cell_centres(pb, faces, own, nei)[2]
    for tag, q in (("before", pb), ("after", ps)):
        of, ed = aspect_ratios(q, faces, own, nei, volumes_exact(q, faces, own, nei, True))
        h = of > 1000
        asp[tag] = dict(checkmesh_formula_max=float(of.max()), checkmesh_formula_cells_over_1000=int(h.sum()),
                        edge_ratio_max=float(ed.max()), edge_ratio_p99=float(np.percentile(ed, 99)), edge_ratio_median=float(np.median(ed)),
                        centre_of_worst_cell_unsheared_m=cen[of.argmax()].tolist(), edge_ratio_of_worst_cell=float(ed[of.argmax()]))
        if h.any():
            asp[tag]["cells_over_1000_y_range_m"] = [float(cen[h, 1].min()), float(cen[h, 1].max())]
            asp[tag]["cells_over_1000_edge_ratio_max"] = float(ed[h].max())
    out["aspect_ratio"] = asp

    # 5. wall-normal lines (root chords from grid.su2)
    (Ls, n_s), (Lb, n_b) = grid_lines(a.sheared), grid_lines(a.base)
    wall = Lb[:, 0]
    y = wall[:, 1] * C_ROOT
    c_loc = p["root_chord_m"] + np.minimum(y / B, 1) * (p["tip_chord_m"] - p["root_chord_m"])
    xc = (wall[:, 0] * C_ROOT - out["planform_base"]["tip_le_x_m"] * y / B) / c_loc
    wing = y <= B + 1e-9
    le = wing & (np.abs(xc) < 1e-6)
    sets = {"leading_edge_nodes": le,
            "upper_xc_0.1_to_0.9": wing & (xc > 0.1) & (xc < 0.9) & (wall[:, 2] > 0),
            "lower_xc_0.1_to_0.9": wing & (xc > 0.1) & (xc < 0.9) & (wall[:, 2] < 0),
            "upper_xc_0.01_to_0.1": wing & (xc > 0.01) & (xc <= 0.1) & (wall[:, 2] > 0),
            "lower_xc_0.01_to_0.1": wing & (xc > 0.01) & (xc <= 0.1) & (wall[:, 2] < 0),
            "whole_wing_y_le_b": wing, "rounded_tip_y_gt_b": ~wing}
    res = {}
    r1 = [np.linalg.norm(L - L[:, :1], axis=2) for L in (Ls, Lb)]
    seg = [np.linalg.norm(np.diff(L, axis=1), axis=2) for L in (Ls, Lb)]
    gr = [s[:, 1:] / s[:, :-1] for s in seg]
    bl = r1[1][:, 2:] < DELTA
    kd = np.argmin(np.abs(np.median(r1[1], axis=0) - DELTA))       # level nearest to the edge of the layer
    e1s, e1b = Ls[:, 1] - Ls[:, 0], Lb[:, 1] - Lb[:, 0]
    h_s, h_b = np.einsum("ij,ij->i", e1s, n_s), np.einsum("ij,ij->i", e1b, n_b)
    eds, edb = Ls[:, kd] - Ls[:, 0], Lb[:, kd] - Lb[:, 0]
    for name, m in sets.items():
        res[name] = dict(
            nodes=int(m.sum()),
            first_node_distance_along_line_um=dict(before=stat(seg[1][m, 0] * C_ROOT * 1e6), after=stat(seg[0][m, 0] * C_ROOT * 1e6)),
            first_node_height_normal_to_wall_um=dict(before=stat(h_b[m] * C_ROOT * 1e6), after=stat(h_s[m] * C_ROOT * 1e6)),
            ratio_along_line=stat(seg[0][m, 0] / seg[1][m, 0]), ratio_normal_to_wall=stat(h_s[m] / h_b[m]),
            growth_median_max=dict(before=[float(np.median(gr[1][m][bl[m]])), float(gr[1][m][bl[m]].max())],
                                   after=[float(np.median(gr[0][m][bl[m]])), float(gr[0][m][bl[m]].max())]),
            growth_max_abs_change=float(np.abs(gr[0][m] - gr[1][m])[bl[m]].max()),
            first_segment_to_wall_normal_deg=dict(before=stat(angle(e1b[m], n_b[m])), after=stat(angle(e1s[m], n_s[m]))),
            line_to_layer_edge_to_wall_normal_deg=dict(before=stat(angle(edb[m], n_b[m])), after=stat(angle(eds[m], n_s[m]))),
            line_turned_by_deg=stat(angle(e1s[m], e1b[m])))
    j = np.flatnonzero(le)[np.argmax(y[le])]                       # leading-edge node of the last station, next to the tip
    out["leading_edge_last_station"] = dict(y_m=float(y[j]), height_ratio=float(h_s[j] / h_b[j]),
                                            first_segment_to_wall_normal_deg=[float(angle(e1b[[j]], n_b[[j]])[0]), float(angle(e1s[[j]], n_s[[j]])[0])])
    out["lines"] = res
    txt = json.dumps(out, indent=1)
    print(txt)
    if a.json:
        pathlib.Path(a.json).write_text(txt + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""From a finished binary polyMesh write surface.npz and grid.json.

  python finish_grid.py --id g2 --case foam --lines lines.json --checkmesh checkMesh.log \
      --nml input.nml --stats stats.json --out export_dir

surface.npz (metres, SPEC axes, face order = order of the faces in patch `wing`):
  points (np,3) f8 | faces (nf,4) i4, -1 in column 4 for a triangle, counter-clockwise seen from the fluid
  centres (nf,3) f8 | normals (nf,3) f8, unit, out of the wing into the fluid | areas (nf,) f8
  point_ids (np,) i4, index of each point in the polyMesh | owner (nf,) i4, wall cell of each face

For a sheared grid add --shear K --wing NAME --input-id LEVEL. grid.json then names the wing, states the shear and
the planform measured on the sheared surface, and lists the generator inputs as "generator_inputs_before_shear",
because their sweep (beta) is that of the M6.
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import foam_mesh as fm  # noqa: E402
from measure_lines import DR_PER_YPLUS  # noqa: E402
from quality_map import cell_centres  # noqa: E402
from su2_to_foam import C_ROOT  # noqa: E402

S_REF = 1.15315084119231 * C_ROOT ** 2
B = 1.476017976219800 * C_ROOT


def parse_checkmesh(path):
    t = pathlib.Path(path).read_text()

    def num(pattern):
        m = re.search(pattern, t)
        return float(m.group(1).rstrip(".")) if m else None

    m = re.search(r"severely non-orthogonal \(> 70 degrees\) faces: (\d+)", t)
    skew = re.search(r"([\d.e+-]+) highly skew faces|(\d+) highly skew faces", t)
    failed = re.search(r"Failed (\d+) mesh checks", t)
    out = dict(
        max_non_orthogonality_deg=num(r"non-orthogonality Max: ([\d.e+-]+)"),
        mean_non_orthogonality_deg=num(r"non-orthogonality Max: [\d.e+-]+ average: ([\d.e+-]+)"),
        faces_over_70_deg=int(m.group(1)) if m else 0,
        max_skewness=num(r"[Mm]ax skewness = ([\d.e+-]+)"),
        highly_skew_faces=int(float(next(g for g in skew.groups() if g))) if skew else 0,
        max_aspect_ratio=num(r"[Mm]ax(?:imum)? aspect ratio(?: =|:) ([\d.e+-]+)") or num(r"aspect ratio: ([\d.e+-]+)"),
        min_volume_m3=num(r"Min volume = ([\d.e+-]+?)\.? "),
        negative_volumes=bool(re.search(r"\*\*\*Zero or negative (cell )?volume", t)),
        wrongly_oriented_faces=bool(re.search(r"\*\*\*Error in face pyramids|incorrectly oriented", t)),
        checks_failed=int(failed.group(1)) if failed else 0,
        flagged=[ln.strip() for ln in t.splitlines() if ln.strip().startswith("*")],
    )
    out["acceptable"] = not out["negative_volumes"] and not out["wrongly_oriented_faces"]
    return out


def measured_planform(spts):
    """Planform of the straight wing (0 <= y <= B) from the surface points: every span station has constant y."""
    p = spts[spts[:, 1] <= B + 1e-9]
    p = p[np.argsort(p[:, 1], kind="stable")]
    groups = np.split(p, np.flatnonzero(np.diff(p[:, 1]) > 1e-7) + 1)
    y = np.array([g[:, 1].mean() for g in groups])
    le, te = np.array([g[:, 0].min() for g in groups]), np.array([g[:, 0].max() for g in groups])
    sweep = lambda x: float(np.degrees(np.arctan((x[-1] - x[0]) / (y[-1] - y[0]))))  # noqa: E731
    bend = lambda x: float(np.abs(x - x[0] - (x[-1] - x[0]) * (y - y[0]) / (y[-1] - y[0])).max())  # noqa: E731
    return dict(basis="measured on the wing surface points of this grid, y <= semispan", span_stations=len(y),
                semispan_m=float(y[-1]), leading_edge_sweep_deg=sweep(le), trailing_edge_sweep_deg=sweep(te),
                root_chord_m=float(te[0] - le[0]), tip_chord_m=float(te[-1] - le[-1]),
                planform_area_m2=float(np.trapezoid(te - le, y)), tip_le_x_m=float(le[-1]), tip_te_x_m=float(te[-1]),
                largest_deviation_from_straight_edges_m=max(bend(le), bend(te)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("id", "case", "lines", "checkmesh", "nml", "stats", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--shear", type=float)
    ap.add_argument("--wing")
    ap.add_argument("--input-id")
    a = ap.parse_args()
    if a.shear is not None and (a.shear == 0 or not a.wing or not a.input_id):
        ap.error("--shear must not be 0 and needs --wing and --input-id")
    mesh = pathlib.Path(a.case) / "constant" / "polyMesh"
    pts, faces, own, nei, patches = fm.read_polymesh(mesh)
    n_cells = int(own.max()) + 1
    for name, typ in (("wing", "wall"), ("symmetry", "symmetry"), ("farfield", "patch")):
        assert patches[name]["type"] == typ, name
    w = patches["wing"]
    sl = slice(w["start"], w["start"] + w["n"])
    f, ow = faces[sl], own[sl]
    # Patch faces point out of the fluid, that is into the wing. Reverse them.
    tri = f[:, 3] < 0
    rev = np.where(tri[:, None], f[:, [0, 2, 1, 3]], f[:, [0, 3, 2, 1]])
    centres, sv = fm.face_geometry(pts, rev)
    areas = np.linalg.norm(sv, axis=1)
    normals = sv / areas[:, None]
    ids, inv = np.unique(rev[rev >= 0], return_inverse=True)
    loc = np.full(rev.shape, -1, dtype=np.int32)
    loc[rev >= 0] = inv
    spts = pts[ids]

    # Checks on the surface
    up, lo = normals[:, 2] > 0, normals[:, 2] < 0
    on_wing = centres[:, 1] <= B
    vec = sv.sum(axis=0)
    # The open root: area enclosed by the root section, from its own outline (shoelace)
    root = spts[spts[:, 1] == 0.0]
    u = root[root[:, 2] >= -1e-12][:, [0, 2]]
    v = root[root[:, 2] <= 1e-12][:, [0, 2]]
    u, v = u[np.argsort(u[:, 0])], v[np.argsort(v[:, 0])]
    root_area = np.trapezoid(u[:, 1], u[:, 0]) - np.trapezoid(v[:, 1], v[:, 0])
    # Do the normals point into the fluid? The wall-cell centre must lie on the side of n.
    d = cell_centres(pts, faces, own, nei)[2][ow] - centres
    y_c = np.einsum("ij,ij->i", d, normals)
    chk = dict(
        projected_area_upper_m2=float(sv[up & on_wing, 2].sum()), projected_area_lower_m2=float(-sv[lo & on_wing, 2].sum()),
        projected_area_upper_incl_tip_m2=float(sv[up, 2].sum()), projected_area_lower_incl_tip_m2=float(-sv[lo, 2].sum()),
        reference_area_m2=S_REF, vector_area_m2=vec.tolist(), root_section_area_m2=float(root_area),
        wetted_area_m2=float(areas.sum()), wall_cells_on_fluid_side=int((y_c > 0).sum()), wing_faces=int(len(areas)),
        wall_distance_of_cell_centre_m=dict(min=float(y_c.min()), median=float(np.median(y_c)), max=float(y_c.max())),
        root_le_x=float(root[:, 0].min()), root_te_x=float(root[:, 0].max()), tip_y=float(spts[:, 1].max()))
    assert (y_c > 0).all(), "normals do not point into the fluid"
    assert abs(vec[0]) < 1e-9 and abs(vec[2]) < 1e-9 and abs(vec[1] - root_area) < 1e-9, (vec, root_area)
    assert abs(chk["projected_area_upper_m2"] / S_REF - 1) < 0.01 and abs(chk["projected_area_lower_m2"] / S_REF - 1) < 0.01

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "surface.npz", points=spts, faces=loc, centres=centres, normals=normals, areas=areas,
                        point_ids=ids.astype(np.int32), owner=ow.astype(np.int32))
    lines = json.loads(pathlib.Path(a.lines).read_text())
    for k in ("profile_s", "profile_r"):
        lines.pop(k)
    dr1 = lines["first_height"]["median"]
    nml = dict(re.findall(r"^\s*(\w+)\s*=\s*([^\s!]+)", pathlib.Path(a.nml).read_text(), re.M))
    rec = dict(
        grid_id=a.id, family="NASA TMR hcf_wing v5p0, igrid_type 5", units="metres unless a key says otherwise",
        c_root_m=C_ROOT, cells=n_cells, points=len(pts), internal_faces=len(nei), wing_faces=w["n"],
        patches=patches, first_cell_height_m=dr1 * C_ROOT, first_node_height_root_chords=dr1,
        y_plus_estimate_nasa_condition=dict(first_node=dr1 / DR_PER_YPLUS, cell_centre=0.5 * dr1 / DR_PER_YPLUS,
                                            basis="flat-plate skin friction 0.026/Re^(1/7), Re 14.6e6, as in the generator"),
        wall_normal_growth=lines["growth_in_bl"], lines_root_chord_units=lines, surface_checks=chk,
        checkmesh=parse_checkmesh(a.checkmesh), generator_inputs=nml,
        sha256=dict(polyMesh_points=hashlib.sha256((mesh / "points").read_bytes()).hexdigest(),
                    polyMesh_faces=hashlib.sha256((mesh / "faces").read_bytes()).hexdigest(),
                    polyMesh_owner=hashlib.sha256((mesh / "owner").read_bytes()).hexdigest()),
        build=json.loads(pathlib.Path(a.stats).read_text()))
    if a.shear is not None:
        rec.pop("generator_inputs")
        head = dict(grid_id=rec.pop("grid_id"), wing=a.wing,
                    shear=dict(factor=a.shear, rule="x' = x + factor * y, y and z unchanged, all points",
                               input_level=a.input_id, note="connectivity is that of the unsheared grid of the input level. "
                               "This is not the ONERA M6 planform."),
                    planform=measured_planform(spts))
        rec = {**head, **rec, "generator_inputs_before_shear": nml}
    (out / "grid.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(chk, indent=1))
    print(json.dumps(rec["checkmesh"], indent=1))
    if not rec["checkmesh"]["acceptable"]:
        raise SystemExit("grid rejected: negative volumes or wrongly oriented faces")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Print the tables of MESH_REPORT.md from <dir>/<id>/grid.json and lines.json.  python family_report.py <dir> [ids, coarse to fine]"""
import json
import pathlib
import sys

import numpy as np

root = pathlib.Path(sys.argv[1])
ids = sys.argv[2:] or ["g1", "g2", "g3", "g4"]
fin = ids[-1]          # finest level, the reference
G = {i: json.loads((root / i / "grid.json").read_text()) for i in ids}
L = {i: json.loads((root / i / "lines.json").read_text()) for i in ids}
nmax = G[fin]["cells"]


def row(name, fn):
    print(f"| {name} | " + " | ".join(fn(i) for i in ids) + " |")


print("| quantity | " + " | ".join(ids) + " |\n|---|" + "---:|" * len(ids))
row("nr_gs / nc / nre", lambda i: " / ".join(G[i]["generator_inputs"][k] for k in ("nr_gs", "nnodes_cylinder_input", "nre")))
row("cells", lambda i: f"{G[i]['cells']:,}")
row("points", lambda i: f"{G[i]['points']:,}")
row(f"h = (N_{fin}/N)^(1/3)", lambda i: f"{(nmax / G[i]['cells']) ** (1 / 3):.4f}")
prev = dict(zip(ids[:-1], ids[1:]))
row("ratio to next finer", lambda i: f"{(G[prev[i]]['cells'] / G[i]['cells']) ** (1 / 3):.4f}" if i in prev else "-")
row("wing faces", lambda i: f"{G[i]['wing_faces']:,}")
row("faces around section / along span with tip", lambda i: f"{L[i]['faces_around_section']} / {L[i]['faces_along_span_incl_tip']}")
row("first-cell height, um", lambda i: f"{G[i]['first_cell_height_m'] * 1e6:.3f}")
row("y+ estimate, first node / cell centre", lambda i: "{first_node:.2f} / {cell_centre:.2f}".format(**G[i]["y_plus_estimate_nasa_condition"]))
row("growth in BL, median", lambda i: f"{L[i]['growth_in_bl']['median']:.4f}")
row("growth in BL, 99th percentile / max", lambda i: f"{L[i]['growth_in_bl']['p99']:.3f} / {L[i]['growth_in_bl']['max']:.3f}")
row("cells within 0.0137 c_root of the wall", lambda i: f"{L[i]['cells_in_bl_at_x1']:.0f}")
row("root spacing at LE / x/c 0.5 / TE, % c_root", lambda i: "{:.2f} / {:.2f} / {:.3f}".format(
    *(100 * L[i]["section_upper"][k] for k in ("first_at_le", "near_x50", "last_at_te"))))
row("span spacing at root / tip, % c_root", lambda i: f"{100 * L[i]['span']['root_dy']:.1f} / {100 * L[i]['span']['tip_dy']:.2f}")
row("far-field distance, c_root", lambda i: f"{L[i]['farfield_distance']['min']:.2f}")
q = lambda i: G[i]["checkmesh"]  # noqa: E731
row("max / checkMesh average non-orthogonality, deg", lambda i: f"{q(i)['max_non_orthogonality_deg']:.2f} / {q(i)['mean_non_orthogonality_deg']:.2f}")
row("faces over 70 deg (share of internal)", lambda i: f"{q(i)['faces_over_70_deg']:,} ({100 * q(i)['faces_over_70_deg'] / G[i]['internal_faces']:.1f} %)")
row("max skewness (faces over 4)", lambda i: f"{q(i)['max_skewness']:.2f} ({q(i)['highly_skew_faces']})")
row("max aspect ratio", lambda i: f"{q(i)['max_aspect_ratio']:.0f}")
row("min cell volume, m3", lambda i: f"{q(i)['min_volume_m3']:.3e}")
row("negative volumes / wrongly oriented faces", lambda i: f"{q(i)['negative_volumes']} / {q(i)['wrongly_oriented_faces']}")
row("checkMesh tests flagged", lambda i: str(q(i)["checks_failed"]))
b = lambda i, k: G[i]["build"][k]  # noqa: E731
row("generator time, s / peak memory, MB", lambda i: f"{b(i, 'generate')['wall_s']} / {b(i, 'generate')['peak_rss_mb']:.0f}")
row("conversion time, s / peak memory, MB", lambda i: f"{b(i, 'convert')['wall_s']} / {b(i, 'convert')['peak_rss_mb']:.0f}")
row("checkMesh time, s / peak memory, MB", lambda i: f"{b(i, 'checkmesh')['wall_s']} / {b(i, 'checkmesh')['peak_rss_mb']:.0f}")
c = lambda i: G[i]["surface_checks"]  # noqa: E731
row("projected area, upper / lower, over S", lambda i: "{:.6f} / {:.6f}".format(
    *(c(i)[k] / c(i)["reference_area_m2"] for k in ("projected_area_upper_m2", "projected_area_lower_m2"))))
row("vector area y minus root section area, m2", lambda i: f"{c(i)['vector_area_m2'][1] - c(i)['root_section_area_m2']:.1e}")
row("root section area, m2", lambda i: f"{c(i)['root_section_area_m2']:.6f}")
row("wetted area, m2", lambda i: f"{c(i)['wetted_area_m2']:.5f}")

print(f"\nSimilarity against {fin}, at parameter values that are nodes on every level:\n")
print("| quantity | " + " | ".join(ids[:-1]) + " |\n|---|" + "---:|" * (len(ids) - 1))
ref = {}


def common(vals, n):
    v = np.asarray(vals)
    step = (len(v) - 1) // n
    assert step * n == len(v) - 1
    return v[::step]


def dev(key, n, rel):
    r4 = common(key(fin), n)
    out = []
    for i in ids[:-1]:
        v = common(key(i), n)
        d = np.abs(v[1:] / r4[1:] - 1) if rel else np.abs(v - r4)
        out.append(f"{d.max():.2e}")
    return " | ".join(out)


print("| wall distance r(k/nre), 12 stations, max relative difference | " + dev(lambda i: L[i]["profile_r"], 12, True) + " |")
print("| root section x/c, 6 stations, max difference | " + dev(lambda i: L[i]["section_upper"]["x"], 6, False) + " |")
print("| span position y, 3 stations, max difference in c_root | " + dev(lambda i: L[i]["span"]["y"], 3, False) + " |")

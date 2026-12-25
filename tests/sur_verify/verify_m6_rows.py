"""Independent check of dataset rows against the raw run folders (own VTP reader, own free stream, own integration, own acceptance rule).

    python verify_m6_rows.py DATASET GRID_NPZ POLYMESH DESIGN_CSV RUNS [RUNS ..]

Uses numpy only, nothing of m6lab or m6sur. Checks every accepted row, prints the five named training runs in detail.
"""
import base64
import csv
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

SHOW = ["hisa_g2_m08402_a0322_swp", "hisa_g2_m06950_a0000_swp", "hisa_g2_m09108_a0593_swp", "hisa_g2_m08010_a0444_swp", "hisa_g2_m09300_a0300_swp"]
TYPES = {"Float32": "<f4", "Float64": "<f8", "Int32": "<i4", "Int64": "<i8"}


def vtp(path):
    text, out = Path(path).read_text(encoding="latin1"), {}
    for m in re.finditer(r"<DataArray type='(\w+)' Name='([^']+)'([^>]*)>\s*([^<]*?)\s*</DataArray>", text):
        raw = base64.b64decode(m[4])
        n = int.from_bytes(raw[:8], "little")
        a = np.frombuffer(raw[8:8 + n], TYPES[m[1]])
        k = re.search(r"NumberOfComponents='(\d+)'", m[3])
        out[m[2]] = a.reshape(-1, int(k[1])) if k and int(k[1]) > 1 else a
    return out


def free_stream(mach, re_, L=0.64607, T=300.0, R=287.05, g=1.4, As=1.4584e-6, Ts=110.33):
    mu, U = As * T**1.5 / (T + Ts), mach * math.sqrt(g * R * T)
    p = re_ * mu / (U * L) * R * T
    return p, 0.5 * g * p * mach**2


def quads(d):
    """(n, 4) corner list, triangles repeat their last corner."""
    o = d["offsets"].astype(int)
    c, s = d["connectivity"].astype(int), np.r_[0, o[:-1]]
    k = o - s
    assert set(k.tolist()) <= {3, 4}
    return np.stack([c[s], c[s + 1], c[s + 2], c[s + np.minimum(3, k - 1)]], 1), k


def geometry(P, Q, k):
    """Vector area (exact for any quad) and corner mean."""
    a, b, c, d = (P[Q[:, i]] for i in range(4))
    A = 0.5 * np.cross(c - a, d - b)
    A[k == 3] = 0.5 * np.cross(b - a, c - a)[k == 3]
    M = np.where((k == 3)[:, None], (a + b + c) / 3, (a + b + c + d) / 4)
    # area centroid from the two triangles, for the moment arm
    t1, t2 = np.cross(b - a, c - a), np.cross(c - a, d - a)
    w1, w2 = np.linalg.norm(t1, axis=1), np.where(k == 3, 0, np.linalg.norm(t2, axis=1))
    G = (((a + b + c) / 3) * w1[:, None] + ((a + c + d) / 3) * w2[:, None]) / (w1 + w2)[:, None]
    return A, M, G


def foam_binary_list(path, dtype, width):
    b = Path(path).read_bytes()
    i = b.index(b"// * * *")
    m = re.compile(rb"\n(\d+)\n?\(").search(b, i)
    n = int(m[1])
    return np.frombuffer(b, dtype, n * width, m.end()).reshape(n, width) if width > 1 else (np.frombuffer(b, dtype, n, m.end()), m.end() + n * np.dtype(dtype).itemsize, b)


def wing_patch(mesh):
    """Corner points of the faces of patch `wing` straight from the polyMesh, in patch order."""
    t = (Path(mesh) / "boundary").read_text(errors="ignore")
    q = t[t.index("wing"):]
    n, s = int(re.search(r"nFaces\s+(\d+)", q)[1]), int(re.search(r"startFace\s+(\d+)", q)[1])
    P = foam_binary_list(Path(mesh) / "points", "<f8", 3)
    off, end, b = foam_binary_list(Path(mesh) / "faces", "<i4", 1)
    m = re.compile(rb"(\d+)\n?\(").search(b, end)
    lab = np.frombuffer(b, "<i4", int(m[1]), m.end())
    o = off[s:s + n + 1]
    return P, [lab[a:c] for a, c in zip(o[:-1], o[1:])]


def coefficient_dat(run):
    """Last row and whole history of the solver's own coefficient files (several starts are joined by iteration)."""
    h = {}
    for f in sorted(Path(run).glob("postProcessing/forceCoeffs/*/coefficient*.dat"), key=lambda p: float(p.parent.name)):
        names = None
        for line in f.read_text().splitlines():
            if line.startswith("# Time"):
                names = line[1:].split()
            elif line and line[0] != "#":
                v = line.split()
                h[int(float(v[0]))] = [float(v[names.index(k)]) for k in ("Cl", "Cd", "CmPitch")]
    it = np.array(sorted(h))
    return it, np.array([h[i] for i in it])


def own_rule(s, alpha):
    """RULES.md section 1 written down again from its text."""
    c, last = s["convergence"], s["coefficients_last"]
    near_zero = alpha < 0.5
    if s["status"] == "failed":
        return False
    if near_zero:
        ranges = c["CL_window_range"] <= 2.7e-4 and c["CM_window_range"] <= 9.5e-4 and c["CD_window_range_counts"] <= 0.5
    else:
        ranges = c["CL_window_range_pct"] <= 0.1 and c["CM_window_range_pct"] <= 0.5 and c["CD_window_range_counts"] <= 0.5 and s["status"] == "converged"
    u = {k: (v or {}).get("U_it") for k, v in c["iterative_uncertainty"].items()}
    lim = {"CL": max(3.6e-4, 1.35e-3 * abs(last["CL"])), "CD": 1.4e-4, "CMy": max(2.4e-4, 1.25e-3 * abs(last["CMy"]))}
    return bool(c["residual_ok"] and ranges and all(u.get(k) is not None and u[k] <= lim[k] for k in lim))


def main(dataset, grid, mesh, design, *roots):
    ds = Path(dataset)
    rows = list(csv.DictReader(open(ds / "cases.csv")))
    loads = {r["case_id"]: r for r in csv.DictReader(open(ds / "loads.csv"))}
    out = {r["case_id"]: r for r in csv.DictReader(open(ds / "excluded.csv"))}
    order = {r["order"]: r for r in csv.DictReader(open(design))}
    CP, CF = np.load(ds / "cp.npy"), np.load(ds / "cf.npy")
    g, sm = np.load(grid), np.load(ds / "surface_mesh.npz")
    assert all(np.array_equal(g[k], sm[k]) for k in ("points", "faces") if k in g.files)
    # patch order: polyMesh -> surface.npz
    P, faces = wing_patch(mesh)
    c0 = np.array([P[f].mean(0) for f in faces])
    F = sm["faces"]
    c1 = np.array([sm["points"][f[f >= 0]].mean(0) for f in F])
    print(f"polyMesh patch wing: {len(faces)} faces; largest distance of the face centres to surface_mesh.npz in the same order {np.abs(c0 - c1).max():.1e} m")
    A0 = np.array([0.5 * sum(np.cross(P[f[i]] - P[f[0]], P[f[i + 1]] - P[f[0]]) for i in range(1, len(f) - 1)) for f in faces])
    # outward of the fluid domain = into the wing; data normals must be opposite
    print("normals in surface_mesh.npz against the polyMesh face vectors: cos in", np.round([np.min((A0 * sm["normals"]).sum(1) / np.linalg.norm(A0, axis=1)), np.max((A0 * sm["normals"]).sum(1) / np.linalg.norm(A0, axis=1))], 6),
          "| areas agree to", f"{np.abs(np.linalg.norm(A0, axis=1) / sm['areas'] - 1).max():.1e}")
    S, cref = 1.15315084119231 * 0.810491484086**2, 0.801672958512342 * 0.810491484086
    worst = dict.fromkeys(("cp", "cf", "centre", "CL", "CD", "CMy", "cond", "pinf", "own-CL", "own-CD", "own-CMy", "CDp"), 0.0)
    n = 0
    for i, r in enumerate(rows):
        run = next(Path(q) / r["case_id"] for q in roots if (Path(q) / r["case_id"] / "run_summary.json").exists())
        cond, summ = json.loads((run / "conditions.json").read_text()), json.loads((run / "run_summary.json").read_text())
        f = max(run.glob("postProcessing/wingSurface/*/wing.vtp"), key=lambda p: float(p.parent.name))
        d = vtp(f)
        X = d["Points"].astype(float)
        Q, k = quads(d)
        A, M, G = geometry(X, Q, k)
        mach, alpha = float(r["mach"]), float(r["alpha_deg"])
        if r["split"] == "train":
            q = order[r["design_order"]]
            assert float(q["mach"]) == mach and float(q["alpha_deg"]) == alpha, r["case_id"]
        name = re.match(r"hisa_g2_m(\d{5})_a(\d{4})_", r["case_id"])
        assert abs(int(name[1]) / 1e4 - mach) < 1e-9 and abs(int(name[2]) / 100 - alpha) < 1e-9
        p, qd = free_stream(mach, 11.72e6 if r["re_million"] == "11.72" else 1e6 * float(r["re_million"]))
        if r["re_million"] == "11.72":
            worst["pinf"] = max(worst["pinf"], abs(p / cond["condition"]["p_inf"] - 1))
        else:
            p, qd = free_stream(mach, cond["condition"]["re"])
        cp = (d["p"].astype(float) - p) / qd
        cf = -d["wallShearStress"].astype(float) / qd
        a = math.radians(alpha)
        # area vectors point out of the wing in the dataset; the sampled surface has its own orientation
        sgn = np.sign((A * sm["normals"]).sum(1))
        assert (sgn == sgn[0]).all()
        N = A * sgn[0]
        fp, fv = -cp[:, None] * N, cf * np.linalg.norm(A, axis=1)[:, None]
        T = fp + fv
        L = {"CL": (-T[:, 0].sum() * math.sin(a) + T[:, 2].sum() * math.cos(a)) / S, "CD": (T[:, 0].sum() * math.cos(a) + T[:, 2].sum() * math.sin(a)) / S,
             "CMy": (G[:, 2] * T[:, 0] - G[:, 0] * T[:, 2]).sum() / (S * cref)}
        CDp = (fp[:, 0].sum() * math.cos(a) + fp[:, 2].sum() * math.sin(a)) / S
        it, h = coefficient_dat(run)
        last = dict(zip(("CL", "CD", "CMy"), h[-1]))
        assert it[-1] == float(f.parent.name) == summ["iterations"] == int(r["iterations"]), r["case_id"]
        e = {"cp": np.abs(cp - CP[i]).max(), "cf": np.abs(cf - CF[i]).max(), "centre": np.abs(M - c1).max(),
             **{x: abs(float(loads[r["case_id"]][x]) - last[x]) for x in last}, **{f"own-{x}": abs(L[x] - last[x]) for x in last},
             "cond": max(abs(cond["condition"]["mach"] - mach), abs(cond["condition"]["alpha_deg"] - alpha)), "CDp": abs(CDp - float(loads[r["case_id"]]["CDp"]))}
        for x, v in e.items():
            worst[x] = max(worst[x], v)
        # window ranges from the raw history against run_summary.json
        w = h[it > it[-1] - 500]
        rg = np.ptp(w, axis=0) * [1, 1e4, 1]
        c = summ["convergence"]
        n += 1
        if r["case_id"] in SHOW:
            print(f"{r['case_id']} ({r['split']} {r['design_order']}, row {i}): max |dCp| {e['cp']:.1e}, |dcf| {e['cf']:.1e}, centres {e['centre']:.1e} m, "
                  f"own loads - solver CL {L['CL'] - last['CL']:+.1e} CD {L['CD'] - last['CD']:+.1e} CMy {L['CMy'] - last['CMy']:+.1e}; "
                  f"loads.csv - solver {max(e['CL'], e['CD'], e['CMy']):.1e}; ranges from history CL {rg[0]:.2e} CD {rg[1]:.3f} counts CMy {rg[2]:.2e}, "
                  f"in summary {c['CL_window_range']:.2e} {c['CD_window_range_counts']:.3f} {c['CM_window_range']:.2e}")
    print(f"{n} rows, largest differences:", {k: float(f"{v:.2e}") for k, v in worst.items()})
    # acceptance: own reading of the rule for every finished run
    bad = 0
    for q in roots:
        for s in sorted(Path(q).glob("hisa_g2_*/run_summary.json")):
            name = s.parent.name
            if name not in {r["case_id"] for r in rows} and name not in out:
                continue
            j = json.loads(s.read_text())
            alpha = json.loads((s.parent / "conditions.json").read_text())["condition"]["alpha_deg"]
            mine, theirs = own_rule(j, alpha), name in {r["case_id"] for r in rows}
            if mine != theirs:
                bad += 1
                print("ACCEPTANCE DIFFERS", name, "mine", mine, "builder", theirs, j["status"], out.get(name, {}).get("reason"))
    print("acceptance verdicts that differ from my reading of RULES.md:", bad)
    print("left out:", [(k, v["status"], v["reason"]) for k, v in out.items() if v["status"] != "pending"], "| pending:", sum(v["status"] == "pending" for v in out.values()))


if __name__ == "__main__":
    main(*sys.argv[1:])

"""Independent check of the browser export, part C (Python). Completes part A, which stopped inside its thinning check.

    python verify_export_c.py STAGE APP_DATA WORK DATASET OUT
    STAGE  contract   every field of mesh.json and model.json: type, shape, bytes, byte order, value against a reference
           stations   analytic x/c at the stations; station Cp of the rendering mesh against the full surface
           parity     50 + 10 new conditions, 3,000 inside/nearest probes, reference.json; writes the files for part D
           numbers    quantisation, thinning and cross-validation numbers quoted by the builder; loads from the mesh

Own decoder, own plane cut, own kernel. m6sur is imported only in `parity`, where the Python model is the reference.
Only fields of training runs are read. Each stage runs on one core in under a minute.
"""
import base64
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull, cKDTree

STAGE = sys.argv[1]
A, W, D, O = (Path(p).expanduser() for p in sys.argv[2:6])
O.mkdir(parents=True, exist_ok=True)
SPAN_B, ETA = 1.1963, (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99)
SIZE = {"float32": 4, "float64": 8, "int16": 2, "uint16": 2, "uint32": 4}
bad, t_start = [], time.time()


def check(name, ok, info=""):
    print(("ok   " if ok else "FAIL ") + name, info, flush=True)
    if not ok:
        bad.append(name)


def read_json(p):
    """Strict: a repeated key or a NaN/Infinity token is an error."""
    def pairs(kv):
        if len({k for k, _ in kv}) != len(kv):
            bad.append(f"repeated key in {p.name}")
        return dict(kv)

    def token(c):
        bad.append(f"{c} in {p.name}")
        return math.nan
    return json.loads(p.read_text(), object_pairs_hook=pairs, parse_constant=token)


def dec(a, order="<"):
    v = np.frombuffer(base64.b64decode(a["b64"], validate=True), f'{order}{a["dtype"][0]}{SIZE[a["dtype"]]}')
    return v.reshape(a["shape"]).astype(float) * np.asarray(a.get("scale", 1.0), float) + np.asarray(a.get("offset", 0.0), float)


def array(name, a, dtype, shape, ref=None, tol=None, valid=None):
    """Form of a typed array, and its values read little-endian (must match) and big-endian (must not)."""
    raw = base64.b64decode(a["b64"], validate=True)
    n = int(np.prod(shape))
    form = (set(a) <= {"dtype", "shape", "b64", "scale", "offset"} and {"dtype", "shape", "b64"} <= set(a) and a["dtype"] == dtype
            and a["shape"] == [int(s) for s in shape] and len(raw) == n * SIZE[dtype]
            and (("scale" not in a and "offset" not in a) or dtype.startswith(("int", "uint"))))
    le = dec(a)
    with np.errstate(all="ignore"):
        be = dec(a, ">")
        if valid is None:
            d = np.abs(le - ref)
            good, info = d.max() <= tol, f"max|v - ref| {d.max():.1e} (tol {tol:.0e})"
            wrong = np.mean(np.abs(be - ref) <= tol)
        else:
            good, info = valid(le) == 1.0, f"share valid {valid(le):.4f}"
            wrong = valid(be)
    extra = "".join(f", {k} {'x' + str(len(a[k])) if isinstance(a[k], list) else a[k]}" for k in ("scale", "offset") if k in a)
    check(f"{name}: {dtype} {a['shape']}{extra}, {len(raw)} B", form and bool(good) and wrong < 0.5, f"{info}; read big-endian: {wrong:.4f} right")
    return le


# --------------------------------------------------------------------------- data, read without m6sur
Z = np.load(D / "surface_mesh.npz")
P, F = Z["points"].astype(float), Z["faces"]
NODE = str(Z["location"]) == "node"
rows = list(csv.DictReader(open(D / "cases.csv")))
ids = [r["case_id"] for r in rows]
XA = np.array([[float(r["mach"]), float(r["alpha_deg"])] for r in rows])
tr = np.array([i for i, r in enumerate(rows) if r["split"] == "train"])
X = XA[tr]
Ymm = np.load(D / "cp.npy", mmap_mode="r")
lo, sp = X.min(0), np.ptp(X, axis=0)
mj, mo = read_json(A / "mesh.json"), read_json(A / "model.json")
V, T = mj["n_vertices"], mj["n_triangles"]
pos = dec(mj["positions"])
dist, near = cKDTree(P).query(pos)
fit = np.load(W / "podgp.npz")
K = fit["modes"].shape[0]
if NODE:
    area = Z["node_areas"].astype(float)

    def at_vertices(f):
        return np.asarray(f, float)[..., near]
else:                                                     # area average of the faces around a vertex, written from scratch
    q = np.where(F < 0, F[:, [2]], F)
    p0, p1, p2, p3 = (P[q[:, k]] for k in range(4))
    tri_area = lambda a, b, c: 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    area = 0.5 * (tri_area(p0, p1, p2) + tri_area(p0, p2, p3) + tri_area(p0, p1, p3) + tri_area(p1, p2, p3))   # mean over both diagonals, as data.py
    who, what = [], []
    for k in range(4):
        use = np.ones(len(q), bool) if k < 3 else q[:, 3] != q[:, 2]
        who.append(q[use, k]); what.append(np.flatnonzero(use))
    who, what = np.concatenate(who), np.concatenate(what)
    total = np.bincount(who, area[what], len(P))

    def at_vertices(f):
        f = np.asarray(f, float)
        g = np.stack([np.bincount(who, area[what] * r[what], len(P)) / total for r in f.reshape(-1, f.shape[-1])])
        return g[:, near].reshape(*f.shape[:-1], len(near))
aw = area / area.sum()


def matern(U1, U2, ls):
    r = np.sqrt((((U1[:, None] - U2[None]) / ls) ** 2).sum(-1))
    return (1 + math.sqrt(5) * r + 5 / 3 * r**2) * np.exp(-math.sqrt(5) * r)


def edges_of(F):
    q = np.where(F < 0, F[:, [2]], F)
    e = np.concatenate([q[:, [k, (k + 1) % 4]] for k in range(4)])
    e = np.sort(e[e[:, 0] != e[:, 1]], axis=1)
    return np.unique(e, axis=0)


def cut(E, y):
    """Crossings of the edges E of the full surface with the plane y: node pair, weight of the first, position."""
    s = P[:, 1] - y
    hit = (s[E[:, 0]] <= 0) != (s[E[:, 1]] <= 0)
    a, b = E[hit].T
    t = s[b] / (s[b] - s[a])
    return a, b, t, t[:, None] * P[a] + (1 - t)[:, None] * P[b]


def sides(xyz):
    return {"upper": xyz[:, 2] > -1e-12, "lower": xyz[:, 2] < 1e-12}


# --------------------------------------------------------------------------- stages
def contract():
    print("== mesh.json")
    want = {"version", "units", "n_vertices", "n_triangles", "bbox", "positions", "normals", "indices", "stations"}
    check("mesh.json keys are exactly those of SPEC 8.4", set(mj) == want, sorted(set(mj) ^ want))
    check("version, units, counts", isinstance(mj["version"], int) and mj["units"] == "m" and isinstance(V, int) and isinstance(T, int), (mj["version"], mj["units"], V, T))
    check("bbox = [min, max] of the vertices", np.allclose(mj["bbox"], [P[near].min(0), P[near].max(0)], atol=1e-12), mj["bbox"])
    array("positions", mj["positions"], "float32", (V, 3), P[near], 1e-7)
    check("vertices are distinct dataset points", dist.max() < 1e-7 and len(np.unique(near)) == V, f"max distance {dist.max():.1e} m")
    tri = dec(mj["indices"]).astype(int)
    if "grid_index" in Z:                                 # neighbours on the structured surface, ring closed at the trailing edge
        gi = Z["grid_index"]; row = np.empty(len(P), int); col = np.empty(len(P), int); row[gi], col[gi] = np.indices(gi.shape)
        ring = np.where(row > 249, 249 - row, row)[near]; kept = np.unique(col[near]); line = np.searchsorted(kept, col[near])

        def valid(t):
            t = t.astype(int); inr = ((t >= 0) & (t < V)).all(1); u = np.where(inr[:, None], t, 0)
            dr, dl = np.ptp(ring[u], axis=1), np.ptp(line[u], axis=1)
            return float(np.mean(inr & ((dr <= 1) | (np.sort(ring[u], 1)[:, 0] == -249) & (np.sort(ring[u], 1)[:, 2] == 249)) & (dl <= 1)))
    else:
        FE = {tuple(e) for e in edges_of(F).tolist()}

        def valid(t):                                     # at least two sides of each triangle are edges of dataset faces
            t = t.astype(int); inr = ((t >= 0) & (t < V)).all(1); u = near[np.where(inr[:, None], t, 0)]
            n = np.array([sum(tuple(sorted((int(r[k]), int(r[k - 1])))) in FE for k in range(3)) for r in u])
            return float(np.mean(inr & (n >= 2)))
    array("indices", mj["indices"], "uint16" if V <= 65536 else "uint32", (T, 3), valid=valid)
    d = np.concatenate([tri[:, [k, (k + 1) % 3]] for k in range(3)]); key = d[:, 0] * V + d[:, 1]; rev = d[:, 1] * V + d[:, 0]
    rim = d[~np.isin(key, rev)]; ry = P[near][rim.ravel(), 1]
    check("closed surface, consistent winding: every directed edge once, open only at root and tip",
          len(np.unique(key)) == len(key) and ((ry < 1e-9) | (ry > 1.19)).all() , f"{len(rim)} rim edges, y in {sorted(set(np.round(ry, 4).tolist()))[:4]}; V - E + F = {V - (len(d) + len(rim)) // 2 + T}")
    a, b, c = P[near][tri].transpose(1, 0, 2); cr = np.cross(b - a, c - a) / 2
    vol = (cr[:, 2] * (a + b + c)[:, 2] / 3).sum(); sa = np.linalg.norm(cr, axis=1).sum()
    check("winding points into the fluid (enclosed volume positive), area", vol > 0 and abs(sa / area.sum() - 1) < 1e-3, f"volume {vol:.6f} m3, area {sa:.6f} m2, dataset {area.sum():.6f} m2")
    N = np.stack([np.bincount(tri.ravel(), np.repeat(cr[:, k], 3), V) for k in range(3)], 1); N /= np.linalg.norm(N, axis=1)[:, None]
    n = dec(mj["normals"]); cosn = (n * N).sum(1) / np.linalg.norm(n, axis=1)
    array("normals", mj["normals"], "int16", (V, 3), valid=lambda v: float(np.mean((abs(np.linalg.norm(v, axis=1) - 1) < 1e-4) & ((v * N).sum(1) > 0.5))))
    print("     angle to own area-weighted normals, deg: median %.3f, 99 %% %.2f, max %.1f" % tuple(np.degrees(np.arccos(np.clip(np.quantile(cosn, [0.5, 0.01, 0]), -1, 1)))))
    for v in np.flatnonzero(cosn < 0.5)[:4]:
        t_ = np.flatnonzero((tri == v).any(1)); u_ = cr[t_] / np.linalg.norm(cr[t_], axis=1)[:, None]
        print("     normal off by more than 60 deg: vertex", P[near][v].round(5).tolist(), "exported", n[v].round(3).tolist(), "own", N[v].round(3).tolist(), "dot with its triangles", (u_ @ n[v]).round(3).tolist())
    check("seven stations in order", [s["eta"] for s in mj["stations"]] == list(ETA))
    E = edges_of(F); worst = {}
    for s in mj["stations"]:
        check(f'station {s["eta"]}: keys', set(s) == {"eta", "y", "x_le", "chord", "upper", "lower"} and all(set(s[k]) == {"x_c", "v0", "v1", "w"} for k in ("upper", "lower")))
        ea, eb, et, xyz = cut(E, s["y"]); xl, ch = xyz[:, 0].min(), np.ptp(xyz[:, 0])
        check("  y = eta b, x_le and chord as on the full surface", abs(s["y"] - s["eta"] * SPAN_B) < 1e-12 and abs(s["x_le"] - xl) < 1e-9 and abs(s["chord"] - ch) < 1e-9, f'x_le {s["x_le"]:.6f}, chord {s["chord"]:.6f} m')
        for k, on in sides(xyz).items():
            q = s[k]; m = q["x_c"]["shape"][0]; tree = cKDTree(xyz[on])
            v0, v1 = dec(q["v0"]).astype(int), dec(q["v1"]).astype(int); w = dec(q["w"]); r = w[:, None] * P[near][v0] + (1 - w)[:, None] * P[near][v1]
            dd = tree.query(r)[0]; back = cKDTree(r).query(xyz[on])[0]
            pair = {tuple(sorted(p)) for p in np.stack([near[v0], near[v1]], 1).tolist()}; full = {tuple(sorted(p)) for p in np.stack([ea, eb], 1)[on].tolist()}
            array(f"  {k} x_c", q["x_c"], "float32", (m,), (r[:, 0] - xl) / ch, 1e-6)
            for v in ("v0", "v1"):
                array(f"  {k} {v}", q[v], "uint32", (m,), valid=lambda u: float(np.mean((u >= 0) & (u < V))))
            array(f"  {k} w", q["w"], "float32", (m,), (P[near][v1, 1] - s["y"]) / (P[near][v1, 1] - P[near][v0, 1]), 2e-7)
            check(f"  {k}: same cut as the full surface, sorted, right side", dd.max() < 1e-7 and back.max() < 1e-7 and pair <= full and (np.diff(dec(q["x_c"])) >= 0).all()
                  and ((r[:, 2] if k == "upper" else -r[:, 2]) > -1e-7).all(), f"{m} points, {int(on.sum())} crossings on the full surface, distance {max(dd.max(), back.max()):.1e} m")
    print("== model.json")
    print("     keys:", " ".join(sorted(mo)))
    parts = {"mean field": "mean", "POD modes": "modes", "GP parameters": "gp", "loads models": "loads", "calibration factors": "calibration", "training-case list": "train", "envelope": "envelope", "cross-validation summary": "cv"}
    check("contents listed in SPEC 8.4 are present", all(v in mo and mo[v] for v in parts.values()), sorted(set(parts.values()) - set(mo)))
    N_ = len(tr); L_ = N_ * (N_ + 1) // 2; tri_ = np.tril_indices(N_)
    check("counts", (mo["n_vertices"], mo["n_modes"], mo["n_train"], len(mo["train"])) == (V, K, N_, N_), (V, K, N_))
    check("training-case list", [(t["case_id"], t["mach"], t["alpha_deg"]) for t in mo["train"]] == [(ids[i], *XA[i]) for i in tr])
    check("input scaling", mo["input_lo"] == lo.tolist() and mo["input_span"] == sp.tolist(), (mo["input_lo"], mo["input_span"]))
    Y0 = np.asarray(Ymm[tr], float)
    array("mean", mo["mean"], "float32", (V,), at_vertices(Y0.mean(0)), 1e-6)
    ph = at_vertices(fit["modes"]).T
    array("modes", mo["modes"], "int16", (V, K), ph, float(np.max(mo["modes"]["scale"])) * 0.5000001)
    sc = np.array(mo["modes"]["scale"]); raw = np.abs(np.rint(dec({**mo["modes"], "scale": 1.0}))).max(0)
    check("modes: one scale per column, full int16 range used", sc.shape == (K,) and (raw == 32767).all(), f"scale {sc.min():.2e} to {sc.max():.2e}")
    array("trunc", mo["trunc"], "float32", (V,), np.sqrt(at_vertices(fit["trunc"] ** 2)), 1e-6)
    U = (X - lo) / sp; g = mo["gp"]
    array("gp.train_x", g["train_x"], "float64", (N_, 2), U, 1e-15)
    co = fit["coefs"]; own = (Y0 - Y0.mean(0)) * aw @ fit["modes"].T; check("modal coefficients are the projections of the training fields", np.abs(own - co).max() < 1e-6, f"{np.abs(own - co).max():.1e}")
    par = json.load(open(W / "podgp.json"))["gps"]
    LD = {r["case_id"]: r for r in csv.DictReader(open(D / "loads.csv"))}
    L = np.array([[float(LD[ids[i]][c]) for c in ("CL", "CD", "CMy")] for i in tr])
    par2 = json.load(open(W / "loadsgp.json"))["gps"]
    for name, bank, targets, stored, scale in (("gp", g, co, par, np.ones(K)), ("loads", mo["loads"], L, par2, L.std(0))):
        n_ = targets.shape[1]
        al, ck, s2, m0 = [], [], [], []
        for k in range(n_):
            R = matern(U, U, np.array(bank["length_scales"][k])) + bank["nugget"][k] * np.eye(N_)
            y = targets[:, k]; m0.append(y.mean()); al.append(np.linalg.solve(R, y - y.mean())); ck.append(np.linalg.cholesky(R)[tri_]); s2.append((y - y.mean()) @ al[-1] / N_)
        al = np.array(al)
        array(f"{name}.alpha (recomputed)", bank["alpha"], "float64", (n_, N_), al, float(1e-5 * np.abs(al).max()))
        array(f"{name}.chol (recomputed, packed lower triangle by rows)", bank["chol"], "float64", (n_, L_), np.array(ck), 1e-7)
        check(f"{name}: length_scales, nugget as fitted; signal_variance, mean recomputed", bank["length_scales"] == [p["length_scales"] for p in stored] and bank["nugget"] == [p["nugget"] for p in stored]
              and np.allclose(bank["signal_variance"], s2, rtol=1e-6) and np.allclose(bank["mean"], m0, rtol=1e-9, atol=1e-12), f"largest relative s2 difference {np.abs(np.array(bank['signal_variance']) / s2 - 1).max():.1e}")
    check("loads.names, sd_factor", mo["loads"]["names"] == ["CL", "CD", "CMy"] and len(mo["loads"]["sd_factor"]) == 3, mo["loads"]["sd_factor"])
    hull = np.array(mo["envelope"]["polygon"]); e = np.roll(hull, -1, 0) - hull
    cross = [((e[:, 0] * (x[1] - hull[:, 1]) - e[:, 1] * (x[0] - hull[:, 0])) >= -1e-12).all() for x in X]
    turn = e[:, 0] * np.roll(e, -1, 0)[:, 1] - e[:, 1] * np.roll(e, -1, 0)[:, 0]
    check("envelope: convex, counter-clockwise, corners are training runs, holds all training runs", (turn > 0).all() and all((np.abs(X - h).max(1) < 1e-12).any() for h in hull) and all(cross), f"{len(hull)} corners")
    print("     calibration:", {k: v for k, v in mo["calibration"].items() if k not in ("statement", "sd")}, "| cv keys:", " ".join(mo["cv"]))
    print("== labels"); print("     dataset:", mo["dataset"]); print("     notes:", mo["notes"]); print("     kind:", mo["kind"], "| created", mo["created_utc"], "| source", mo["source"])


def stations():
    vx, gi = P[near], Z["grid_index"]
    print("== planform lines fitted to the edge rows of the full surface")

    def line(i):
        y, x = P[gi[i], 1], P[gi[i], 0]; c = np.polyfit(y, x, 1); return c, np.abs(np.polyval(c, y) - x).max()
    (le, rle), (tu, rtu), (tl, rtl) = line(0), line(249), line(498)
    print(f"     leading edge x = {le[1]:.7f} + {le[0]:.7f} y (largest residual {rle:.1e} m), trailing edge x = {tu[1]:.7f} + {tu[0]:.7f} y (upper {rtu:.1e}, lower {rtl:.1e} m)")
    xle, xte = (lambda y: np.polyval(le, y)), (lambda y: np.polyval(tu, y))
    f = (vx[:, 0] - xle(vx[:, 1])) / (xte(vx[:, 1]) - xle(vx[:, 1]))        # analytic x/c of every vertex, local chord
    top = 0
    for s in mj["stations"]:
        y = s["y"]; row = [abs(s["x_le"] - xle(y)), abs(s["chord"] - (xte(y) - xle(y)))]
        glob = (vx[:, 0] - s["x_le"]) / s["chord"]
        for k in ("upper", "lower"):
            q = {n: dec(s[k][n]) for n in ("x_c", "v0", "v1", "w")}; a, b = q["v0"].astype(int), q["v1"].astype(int)
            e = np.abs(q["w"] * f[a] + (1 - q["w"]) * f[b] - q["x_c"]); g = np.abs(q["w"] * glob[a] + (1 - q["w"]) * glob[b] - q["x_c"])
            swapped = np.abs((1 - q["w"]) * f[a] + q["w"] * f[b] - q["x_c"]).max(); j = e.argmax(); top = max(top, e.max())
            row += [e.max(), g.max(), swapped]
            print(f'     eta {s["eta"]:.2f} {k}: |w f0 + (1-w) f1 - x_c| max {e.max():.1e} at x_c {q["x_c"][j]:.4f}, rms {np.sqrt((e**2).mean()):.1e}; field on the station chord {g.max():.1e}; with v0 and v1 exchanged {swapped:.1e}')
        print(f'       x_le and chord against the planform lines: {row[0]:.1e}, {row[1]:.1e} m')
    check("analytic x/c comes out as x_c at every station point (1e-3)", top < 1e-3, f"largest {top:.1e}")
    print("== station Cp: rendering mesh against own cut of the full surface")
    E = edges_of(F); cuts = [cut(E, s["y"]) for s in mj["stations"]]
    st = [[(k, {n: dec(s[k][n]) for n in ("x_c", "v0", "v1", "w")}) for k in ("upper", "lower")] for s in mj["stations"]]
    pick = {"highest Mach": X[:, 0].argmax(), "highest alpha": X[:, 1].argmax(), "lowest alpha": X[:, 1].argmin(), "lowest Cp": int(np.argmin([np.asarray(Ymm[i]).min() for i in tr])),
            "nearest to test 2308": (((X - [0.8395, 3.06]) / sp) ** 2).sum(1).argmin()}
    used, extra = [], iter(np.argsort(((X - X.mean(0)) / sp) @ [1, 1])[::-1])
    for n, k in pick.items():
        while k in used:
            k = next(extra)
        used.append(int(k))
    res, truth = {}, []
    for k in range(len(tr)):
        full = np.asarray(Ymm[tr[k]], float); fv = full[near]; e1, e2, cur = [], [], []
        for (a, b, t, xyz), side, s in zip(cuts, st, mj["stations"]):
            v = t * full[a] + (1 - t) * full[b]; xc = (xyz[:, 0] - xyz[:, 0].min()) / np.ptp(xyz[:, 0]); on = sides(xyz); one = {}
            for name, q in side:
                m = np.flatnonzero(on[name]); m = m[np.argsort(xc[m], kind="stable")]; r = q["w"] * fv[q["v0"].astype(int)] + (1 - q["w"]) * fv[q["v1"].astype(int)]
                e1.append(r - np.interp(q["x_c"], xc[m], v[m])); e2.append(np.interp(xc[m], q["x_c"], r) - v[m])
                one[name] = {"x": xc[m].tolist(), "cp": v[m].tolist()}
            cur.append(one)
        e1, e2 = np.concatenate(e1), np.concatenate(e2); res[k] = (np.abs(e1).max(), np.sqrt((e1**2).mean()), np.abs(e2).max())
        if k in used:
            truth.append({"case_id": ids[tr[k]], "mach": X[k, 0], "alpha": X[k, 1], "stations": cur})
    for n, k in zip(pick, used):
        print(f"     {ids[tr[k]]} (M {X[k, 0]}, alpha {X[k, 1]}; {n}): max |dCp| {res[k][0]:.1e}, rms {res[k][1]:.1e}; at the points of the full cut {res[k][2]:.1e}")
    print(f"     all {len(tr)} training runs: max |dCp| {max(r[0] for r in res.values()):.1e}, {max(r[2] for r in res.values()):.1e}")
    check("station Cp of the rendering mesh = full surface, five runs (1e-5)", max(max(res[k][0], res[k][2]) for k in used) < 1e-5)
    json.dump(truth, open(O / "truth.json", "w"))
    gap = [abs(np.sort(np.unique(np.round(P[gi[0], 1], 9))) - s["y"]).min() for s in mj["stations"]]
    print("     distance from each station to the nearest grid line at the leading edge, mm:", [round(1e3 * g, 2) for g in gap])


def parity():
    from m6sur import conformal
    from m6sur.data import Dataset, inside_hull
    from m6sur.podgp import PODGP, LoadsGP
    g, L = PODGP().load(W / "podgp"), LoadsGP().load(W / "loadsgp")
    z = np.load(W / "oof.npz"); Y = np.asarray(Ymm[tr], float); wts = Dataset(D).weights
    cal = conformal.calibrate(Y, z["mean"][tr], z["sd"][tr], wts)
    LD = {r["case_id"]: r for r in csv.DictReader(open(D / "loads.csv"))}
    LT = np.array([[float(LD[ids[i]][c]) for c in ("CL", "CD", "CMy")] for i in tr]); ls = LT.std(0)
    lf = np.array([conformal.conformal_quantile(v, 0.6827) for v in (np.abs(z["load_mean"][tr] - LT) / z["load_sd"][tr]).T])
    check("sd factors of model.json = conformal.calibrate on the out-of-fold fields", abs(cal["sd_factor"] / mo["calibration"]["sd_factor"] - 1) < 1e-12 and np.allclose(lf, mo["loads"]["sd_factor"], rtol=1e-12), (cal["sd_factor"], lf.tolist()))

    def python_model(q):
        """Cp and calibrated sd at the vertices, loads, from the stored fit: nothing is taken from model.json."""
        if NODE:
            m, s = g.predict(q); m, s = m[:, near], s[:, near]
        else:
            m = at_vertices(g.predict(q)[0]); a, s_ = g.predict_coefs(q); s = np.sqrt(s_**2 @ at_vertices(g.modes) ** 2 + at_vertices(g.trunc**2))
        lm, l_s = L.predict(q)
        return m, cal["sd_factor"] * np.sqrt(s**2 + cal["floor"] ** 2), lm * ls, l_s * ls * lf
    rng = np.random.default_rng(987654321)
    I, Q = [], []
    while len(I) < 50 or len(Q) < 10:
        x = lo - 0.2 * sp + 1.4 * sp * rng.random(2)
        (I if inside_hull(x, X)[0] else Q).append(x)
    q = np.array(I[:50] + Q[:10]); m, s, lm, l_s = python_model(q)
    m.astype("<f8").tofile(O / "c_cp.bin"); s.astype("<f8").tofile(O / "c_sd.bin")

    def nearest(x):
        return ids[tr[(((X - x) / sp) ** 2).sum(1).argmin()]]
    U = (X - lo) / sp; hv = ConvexHull(U).vertices; h = U[hv]; mid = (h + np.roll(h, -1, 0)) / 2; d = np.roll(h, -1, 0) - h; out = np.stack([d[:, 1], -d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]
    rim = np.concatenate([mid + o * out for o in (-1e-3, -1e-6, -1e-8, 1e-8, 1e-6, 1e-3)])
    probe = np.concatenate([lo - 0.3 * sp + 1.6 * sp * rng.random((3000, 2)), X, lo + sp * rim])
    pi = inside_hull(probe, X)
    e = np.roll(h, -1, 0) - h; own = np.array([bool(((e[:, 0] * (u[1] - h[:, 1]) - e[:, 1] * (u[0] - h[:, 0])) >= -1e-12).all()) for u in (probe - lo) / sp])
    print("     inside flag, data.py against own half-plane test:", int((pi != own).sum()), "of", len(probe), "differ;", int(pi.sum()), "inside")
    json.dump({"V": V, "x": q.tolist(), "n_in": 50, "inside": inside_hull(q, X).tolist(), "nearest": [nearest(x) for x in q], "loads": lm.tolist(), "loads_sd": l_s.tolist(),
               "probe": probe.tolist(), "probe_inside": pi.tolist(), "probe_nearest": [nearest(x) for x in probe], "corners": X[hv].tolist()}, open(O / "c_cond.json", "w"))
    print(f"     conditions: 50 inside, M {q[:50, 0].min():.3f} to {q[:50, 0].max():.3f}, alpha {q[:50, 1].min():.2f} to {q[:50, 1].max():.2f}; 10 outside, M {q[50:, 0].min():.3f} to {q[50:, 0].max():.3f}, alpha {q[50:, 1].min():.2f} to {q[50:, 1].max():.2f}")
    ref = read_json(A / "reference.json"); c = ref["cases"]; x = np.array([[r["mach"], r["alpha_deg"]] for r in c]); m, s, lm, l_s = python_model(x)
    a, b = np.array([dec(r["cp"]) for r in c]), np.array([dec(r["sd"]) for r in c])
    fl = all(r[k]["dtype"] == "float32" and r[k]["shape"] == [V] for r in c for k in ("cp", "sd"))
    # the sd of the loads has about 1e-8 of rounding noise: nugget 1e-8, so 1 + g - explained cancels to that level
    dl = max(abs(r["loads"][n][t] / v[i][k] - 1) for i, r in enumerate(c) for k, n in enumerate(("CL", "CD", "CMy")) for t, v in (("mean", lm), ("sd", l_s)))
    check("reference.json is the Python model", len(c) >= 5 and fl and np.abs(a - m).max() < 1e-6 and np.abs(b / s - 1).max() < 1e-6 and dl < 1e-6 and [r["inside"] for r in c] == inside_hull(x, X).tolist()
          and [r["nearest"] for r in c] == [nearest(v) for v in x], f"{len(c)} conditions, |dCp| {np.abs(a - m).max():.1e}, sd {np.abs(b / s - 1).max():.1e} relative, loads {dl:.1e} relative")


def numbers():
    ph = at_vertices(fit["modes"]).T; q = dec(mo["modes"]); tk = np.sqrt(at_vertices(fit["trunc"] ** 2)); fl = mo["calibration"]["floor"]
    par = json.load(open(W / "podgp.json"))["gps"]; co = fit["coefs"]; U = (X - lo) / sp
    g = np.linspace(0, 1, 21); G = np.r_[lo + sp * np.stack(np.meshgrid(g, g), -1).reshape(-1, 2), X]; UG = (G - lo) / sp
    a, s2 = np.empty((len(G), K)), np.empty((len(G), K))
    for k, p in enumerate(par):
        R = matern(U, U, np.array(p["length_scales"])) + p["nugget"] * np.eye(len(U)); y = co[:, k] - co[:, k].mean(); al = np.linalg.solve(R, y); kq = matern(UG, U, np.array(p["length_scales"]))
        a[:, k] = co[:, k].mean() + kq @ al; s2[:, k] = (y @ al / len(U)) * np.maximum(1 + p["nugget"] - np.einsum("ij,ji->i", kq, np.linalg.solve(R, kq.T)), 0)
    d = r = 0.0
    for i in range(0, len(G), 50):
        d = max(d, np.abs(a[i:i + 50] @ (q - ph).T).max()); base = s2[i:i + 50] @ (ph**2).T + tk**2 + fl**2
        r = max(r, np.abs(np.sqrt((s2[i:i + 50] @ (q**2).T + tk**2 + fl**2) / base) - 1).max())
    print(f"== int16 modes, {len(G)} conditions as in the builder's grid: max |dCp| {d:.4e} (claimed 4.02e-5), sd {r:.4e} relative (claimed 2.25e-4)")
    check("quantisation loss as claimed and below 1e-4", abs(d - 4.0238e-5) < 2e-8 and abs(r - 2.2514e-4) < 2e-7 and d < 1e-4)
    z = np.load(W / "oof.npz"); Y = np.asarray(Ymm[tr], float); M, S = z["mean"][tr].astype(float), z["sd"][tr].astype(float)
    e = Y - M; mse = (e**2) @ aw; mae = np.abs(e) @ aw; edge = z["edge"][tr]; cv = mo["cv"]
    ybar = (Y @ aw).mean(); r2 = 1 - mse.mean() / (((Y - ybar) ** 2) @ aw).mean()
    LD = {r_["case_id"]: r_ for r_ in csv.DictReader(open(D / "loads.csv"))}; LT = np.array([[float(LD[ids[i]][c]) for c in ("CL", "CD", "CMy")] for i in tr])
    own = {"cp_rmse": np.sqrt(mse.mean()), "cp_mae": mae.mean(), "cp_worst_run_rmse": np.sqrt(mse.max()), "cp_rmse_interior": np.sqrt(mse[~edge].mean()), "cp_rmse_edge": np.sqrt(mse[edge].mean()), "r2": r2}
    for k, v in own.items():
        check(f"cv.{k}", abs(v / cv[k] - 1) < 1e-4, f"{v:.6f}, model.json {cv[k]:.6f}")
    lm = np.abs(z["load_mean"][tr] - LT).mean(0); check("cv.loads_mae", np.allclose(lm, [cv["loads_mae"][c] for c in ("CL", "CD", "CMy")], rtol=1e-6), lm.tolist())
    sd = mo["calibration"]["sd_factor"] * np.sqrt(S**2 + fl**2); raw = np.sqrt(S**2 + fl**2); zz = np.abs(e) / sd
    pool = lambda v: float(np.sqrt((v**2 @ aw).mean()))
    print("== what the shown s.d. means, 58 out-of-fold runs, area weighted")
    print(f"     RMS error {pool(e):.5f}; RMS of the shown s.d. {pool(sd):.5f}; RMS of error / shown s.d. {pool(zz):.2f}; the same before the factor {pool(np.abs(e) / raw):.2f}")
    for k in (1, 2, 3):
        c = 1 - (zz > k) @ aw; print(f"     inside +-{k} shown s.d. (factor from all runs): {c.mean():.4f}, worst run {c.min():.4f}; +-{k} s.d. before the factor: {(1 - (np.abs(e) / raw > k) @ aw).mean():.4f}")
    zl = np.abs(z["load_mean"][tr] - LT) / (z["load_sd"][tr] * np.array(mo["loads"]["sd_factor"])); print("     loads: RMS of error / shown s.d.", np.sqrt((zl**2).mean(0)).round(2).tolist(), "inside +-2:", (zl <= 2).mean(0).round(3).tolist())
    p = mo["calibration"]["pointwise"]; print("     factors in shown s.d.:", {k: round(v / mo["calibration"]["sd_factor"], 3) for k, v in p.items()}, "whole field", {k: v and round(v / mo["calibration"]["sd_factor"], 1) for k, v in mo["calibration"]["whole_field"].items()})
    if not NODE:
        return
    gi = Z["grid_index"]; row, col = np.empty(len(P), int), np.empty(len(P), int); row[gi], col[gi] = np.indices(gi.shape); kept = np.unique(col[near]); yy = P[gi, 1]; w = aw[gi]
    ia = np.clip(np.searchsorted(kept, np.arange(gi.shape[1]), "right") - 1, 0, len(kept) - 2); ca, cb = kept[ia], kept[ia + 1]; t = (yy - yy[:, ca]) / (yy[:, cb] - yy[:, ca])
    ms, top, where, frac = [], 0, None, 0
    for k in range(len(tr)):
        fg = Y[k][gi]; er = np.abs((1 - t) * fg[:, ca] + t * fg[:, cb] - fg); ms.append((w * er**2).sum()); frac = max(frac, (w * (er > 0.02)).sum())
        if er.max() > top:
            i, j = np.unravel_index(er.argmax(), er.shape); top, where = er.max(), (ids[tr[k]], int(i), int(j), round(P[gi[i, j], 1] / SPAN_B, 4), round(P[gi[i, j], 0], 4))
    print(f"== Cp between kept lines, {len(tr)} runs, {len(kept)} of {gi.shape[1]} lines: rms {np.sqrt(np.mean(ms)):.5f} (claimed 0.0013), worst run {np.sqrt(np.max(ms)):.5f} (0.0032), max {top:.3f} (0.40) at {where}, largest area share above 0.02 {frac:.4%} (0.57 %)")
    check("thinning numbers as claimed", abs(np.sqrt(np.mean(ms)) - 0.0013126) < 1e-5 and abs(np.sqrt(np.max(ms)) - 0.0031935) < 1e-5 and abs(top - 0.39562) < 1e-3)
    tri = dec(mj["indices"]).astype(int); a_, b_, c_ = P[near][tri].transpose(1, 0, 2); nA = np.cross(b_ - a_, c_ - a_) / 2; Sref, cref = 1.15315084119231 * 0.810491484086**2, 0.801672958512342 * 0.810491484086
    mid = (a_ + b_ + c_) / 3; dl = []
    for k in range(len(tr)):
        f = -Y[k][near][tri].mean(1)[:, None] * nA; al = math.radians(X[k, 1]); cl = (f[:, 2].sum() * math.cos(al) - f[:, 0].sum() * math.sin(al)) / Sref; cm = (mid[:, 2] * f[:, 0] - mid[:, 0] * f[:, 2]).sum() / (Sref * cref); dl.append((cl - LT[k, 0], cm - LT[k, 2]))
    dl = np.abs(dl).max(0); print(f"== CFD Cp of the 58 runs integrated on the rendering mesh against loads.csv: largest |dCL| {dl[0]:.5f}, |dCMy| {dl[1]:.5f} (pressure only; loads.csv holds friction too)")
    check("mesh, normals and Cp give the stored CL and CMy", dl[0] < 0.002 and dl[1] < 0.003)
    lc = {r_["case_id"]: r_ for r_ in csv.DictReader(open(A / "cases.csv"))}
    check("cases.csv: loads as in loads.csv, errors for training runs only", all(abs(float(lc[i][c]) - float(LD[i][c])) < 1e-9 for i in ids for c in ("CL", "CD", "CMy")) and all((lc[r_["case_id"]]["surrogate_cv_rmse"] != "") == (r_["split"] == "train") for r_ in rows))
    tc = list(csv.DictReader(open(A / "tunnel.csv"))); src = {}
    for name in ("2308", "2565"):
        sec = None
        for ln in open(W.parents[1] / "tunnel" / f"case_{name}.dat"):
            v = ln.split()
            if len(v) == 5 and v[0][0].isdigit():
                src.setdefault((name, int(float(v[0]))), []).append((float(v[2]), float(v[3]), float(v[4])))
    n = 0
    for (name, sec), v in src.items():
        r_ = [t_ for t_ in tc if t_["test"] == name and int(t_["section"]) == sec]
        n += len(r_) == len(v) and all(abs(float(t_["x_c"]) - x) < 1e-6 and abs(float(t_["cp"]) - c) < 1e-9 and (t_["surface"] == "upper") == (zc > 0 or x < 1e-3) and float(t_["eta"]) == ETA[sec - 1] for t_, (x, zc, c) in zip(r_, v))
    check("tunnel.csv = NASA TMR files, x/c, side, station", n == 14 and len(tc) == sum(map(len, src.values())), f"{n} of 14 sections identical, {len(tc)} taps")


{"contract": contract, "stations": stations, "parity": parity, "numbers": numbers}[STAGE]()
print(f"SUMMARY {STAGE}: {len(bad)} failed {bad} ({time.time() - t_start:.0f} s)")

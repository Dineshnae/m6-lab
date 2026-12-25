"""Independent check of the browser export, part A (Python): contract, stations, thinning, quantisation, calibration;
writes 60 conditions with the Python prediction for part B (Node).   python verify_export_a.py APP_DATA WORK DATASET OUT"""
import base64, csv, json, sys
from pathlib import Path
import numpy as np
from scipy.linalg import cho_factor, cho_solve, cholesky, solve_triangular
from scipy.spatial import ConvexHull, cKDTree
from m6sur.podgp import PODGP, LoadsGP
from m6sur.data import Dataset
A, W, D, O = (Path(p).expanduser() for p in sys.argv[1:5]); O.mkdir(parents=True, exist_ok=True)
SZ = {"float32": ("<f4", 4), "float64": ("<f8", 8), "int16": ("<i2", 2), "uint16": ("<u2", 2), "uint32": ("<u4", 4), "int32": ("<i4", 4)}
bad = []
def ok(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name, info); cond or bad.append(name)
def dec(a, name, shape, kinds):
    b = base64.b64decode(a["b64"], validate=True); t, s = SZ[a["dtype"]]
    good = a["dtype"] in kinds and list(shape) == a["shape"] and len(b) == s * int(np.prod(shape)) and set(a) <= {"dtype", "shape", "b64", "scale", "offset"}
    v = np.frombuffer(b, t).reshape(a["shape"]).astype(float)
    if "scale" in a or "offset" in a: good &= a["dtype"].startswith(("int", "uint")); v = v * np.asarray(a.get("scale", 1)) + np.asarray(a.get("offset", 0))
    ok("array " + name, bool(good and np.isfinite(v).all()), f'{a["dtype"]} {a["shape"]}'); return v
def strict(p): return json.loads(p.read_text(), parse_constant=lambda c: bad.append(f"{p.name} {c}"))
m, j, ref = strict(A/"model.json"), strict(A/"mesh.json"), strict(A/"reference.json")
ds = Dataset(D); tr = ds.train_index; X = ds.X[tr]; P = np.asarray(ds.mesh["points"], float); node = ds.location == "node"
print("== 1 mesh.json"); V, T = j["n_vertices"], j["n_triangles"]
ok("top-level keys", {"version", "units", "n_vertices", "n_triangles", "bbox", "positions", "normals", "indices", "stations"} == set(j), sorted(j)); ok("units", j["units"] == "m")
pos = dec(j["positions"], "positions", (V, 3), ["float32"]); nor = dec(j["normals"], "normals", (V, 3), ["float32", "int16"]); idx = dec(j["indices"], "indices", (T, 3), ["uint16", "uint32", "int32"]).astype(int)
ok("indices in range, all vertices used", idx.min() == 0 and idx.max() == V - 1 and len(np.unique(idx)) == V)
ok("bbox", np.allclose(j["bbox"], [pos.min(0), pos.max(0)], atol=1e-6), j["bbox"])
d, near = cKDTree(P).query(pos); ok("vertices are dataset points, one to one", d.max() < 1e-7 and len(set(near)) == V, f"max {d.max():.1e} m")
ok("normals unit", abs(np.linalg.norm(nor, axis=1) - 1).max() < 1e-4)
a, b, c = pos[idx].transpose(1, 0, 2); cr = np.cross(b - a, c - a); ar = np.linalg.norm(cr, axis=1); big = ar > 1e-12
dot = (cr[:, None] * nor[idx]).sum(-1)[big] / ar[big][:, None]
ok("winding agrees with normals", (dot.mean(1) > 0).mean() > .999, f"share {(dot.mean(1) > 0).mean():.5f}, min {dot.min():.3f}, degenerate {int((~big).sum())}")
s = np.abs(pos[:, 2]) > .005; ok("normals point into the fluid (sign nz = sign z)", (np.sign(nor[s, 2]) == np.sign(pos[s, 2])).mean() > .99, f"{(np.sign(nor[s, 2]) == np.sign(pos[s, 2])).mean():.4f}")
print("area rendered/planform-check", ar.sum() / 2, "dataset area", ds.weights.sum())
ok("seven stations", len(j["stations"]) == 7 and [q["eta"] for q in j["stations"]] == [.2, .44, .65, .8, .9, .96, .99])
print("== 4 station weights")
# leading and trailing edge x at any y from the full point set: linear edges between root and station range
def edges(y):
    sl = np.abs(P[:, 1] - y) < .02; return sl
st = []; wl = wg = 0
rows = {}
for q in j["stations"]:
    ok(f'station {q["eta"]} keys, y', {"eta", "y", "x_le", "chord", "upper", "lower"} == set(q) and abs(q["y"] - q["eta"] * 1.1963) < 1e-9)
    for side in ("upper", "lower"):
        k = q[side]; n = k["x_c"]["shape"][0]; ok(f'  {side} keys', set(k) == {"x_c", "v0", "v1", "w"})
        x = dec(k["x_c"], side + " x_c", (n,), ["float32"]); v0 = dec(k["v0"], side + " v0", (n,), ["uint32"]).astype(int); v1 = dec(k["v1"], side + " v1", (n,), ["uint32"]).astype(int); w = dec(k["w"], side + " w", (n,), ["float32"])
        z = w[:, None] * pos[v0] + (1 - w)[:, None] * pos[v1]; f = (pos[:, 0] - q["x_le"]) / q["chord"]
        e = np.abs(w * f[v0] + (1 - w) * f[v1] - x).max(); wg = max(wg, e)
        ok("  x_c, w in [0,1], y on plane, side", x.min() >= -1e-6 and x.max() <= 1 + 1e-6 and w.min() >= 0 and w.max() <= 1 and abs(z[:, 1] - q["y"]).max() < 2e-7 and ((z[:, 2] if side == "upper" else -z[:, 2]) > -2e-7).all(), f"n {n}, x_c {x.min():.4f}..{x.max():.4f}, sorted {bool((np.diff(x) >= 0).all())}, global-line |f - x_c| {e:.1e}")
        st.append((q, side, x, v0, v1, w, z)); rows[q["eta"], side] = n
ok("field x/c of the station line gives x_c", wg < 1e-6, f"max {wg:.1e}")
if node and "grid_index" in ds.mesh:   # local x/c: chord of the vertex' own spanwise line
    gi = np.asarray(ds.mesh["grid_index"]); full = np.empty(len(P)); xx = P[gi, 0]; full[gi] = (xx - xx.min(0)) / np.ptp(xx, axis=0); f = full[near]
    e = [np.abs(w * f[v0] + (1 - w) * f[v1] - x).max() for _, _, x, v0, v1, w, _ in st]; ok("local x/c gives x_c", max(e) < 1e-3, f"max {max(e):.1e}")
print("== 1 model.json"); need = {"mean", "modes", "gp", "loads", "calibration", "train", "envelope", "cv"}; ok("contract content", need <= set(m), sorted(m)); K = m["n_modes"]; n = m["n_train"]
ok("vertex and run counts", m["n_vertices"] == V and n == len(tr) == len(m["train"]) and [t["case_id"] for t in m["train"]] == [ds.case_ids[i] for i in tr])
mean = dec(m["mean"], "mean", (V,), ["float32"]); modes = dec(m["modes"], "modes", (V, K), ["float32", "int16"]); trunc = dec(m["trunc"], "trunc", (V,), ["float32"])
dec(m["gp"]["train_x"], "gp.train_x", (n, 2), ["float64"]); dec(m["gp"]["alpha"], "gp.alpha", (K, n), ["float64"]); dec(m["gp"]["chol"], "gp.chol", (K, n * (n + 1) // 2), ["float64"]); dec(m["loads"]["alpha"], "loads.alpha", (3, n), ["float64"]); dec(m["loads"]["chol"], "loads.chol", (3, n * (n + 1) // 2), ["float64"])
ok("inputs", [(i["name"], i["min"], i["max"]) for i in m["inputs"]] == [("mach", X[:, 0].min(), X[:, 0].max()), ("alpha", X[:, 1].min(), X[:, 1].max())], m["inputs"])
hull = X[ConvexHull((X - X.min(0)) / np.ptp(X, 0)).vertices]; ok("envelope is hull of training runs", set(map(tuple, hull)) == set(map(tuple, m["envelope"]["polygon"])), len(hull))
print("== reference/tunnel/cases"); ok("reference >= 5 conditions", len(ref["cases"]) >= 5, len(ref["cases"]))
for i, r in enumerate(ref["cases"]): dec(r["cp"], f"ref {i} cp", (V,), ["float32"]); dec(r["sd"], f"ref {i} sd", (V,), ["float32"])
tc = list(csv.DictReader(open(A/"tunnel.csv"))); ok("tunnel columns", list(tc[0]) == "test,mach,alpha_deg,section,eta,x_c,surface,cp,flag".split(","), (len(tc), sorted({r["flag"] for r in tc})))
cc = list(csv.DictReader(open(A/"cases.csv"))); ok("cases one row per case", [r["case_id"] for r in cc] == ds.case_ids); print("status values", {r["status"] for r in cc}, "test rows with loads", sum(r["split"] == "test" and r["CL"] != "" for r in cc))
if not node: print("SUMMARY bad:", bad); sys.exit()
print("== 5 fields against the stored fit, calibration from scratch")
g = PODGP().load(W/"podgp"); L = LoadsGP().load(W/"loadsgp"); Y = np.asarray(ds.Y[tr], float)
ok("mean = mean of training fields", abs(mean - Y.mean(0)[near]).max() < 1e-6, f"{abs(mean - Y.mean(0)[near]).max():.1e}")
aw = ds.weights / ds.weights.sum(); ok("modes orthonormal, in span of training data", abs((g.modes * aw) @ g.modes.T - np.eye(K)).max() < 1e-8)
C = (Y - Y.mean(0)); co = (C * aw) @ g.modes.T; ok("coefs = projection", abs(co - g.coefs).max() < 1e-6, f"{abs(co - g.coefs).max():.1e}")
print("modes: max quantisation error", abs(modes - g.modes[:, near].T).max(), "limit scale/2", np.max(m["modes"]["scale"]) / 2)
re = PODGP().fit(X, Y, dict(ds.mesh, weights=ds.weights)); print("refit from scratch: K", re.n_modes, "vs", K, "; hyper-parameter max rel diff", max(abs(np.r_[p.ls, p.g] / np.r_[q.ls, q.g] - 1).max() for p, q in zip(re.gps, g.gps)))
z = np.load(W/"oof.npz"); fl = m["calibration"]["floor"]; Z = np.abs(Y - z["mean"][tr]) / np.sqrt(np.square(z["sd"][tr].astype(float)) + fl**2); N = len(tr)
srt = np.argsort(-Z, axis=None); zs, run, wa = Z.ravel()[srt], srt // Z.shape[1], aw[srt % Z.shape[1]]
def fac(level, leave=None):   # smallest factor with (sum of missed area + 1)/(n + 1) <= 1 - level
    k = np.ones(len(zs), bool) if leave is None else run != leave; nn = N - (leave is not None); cs = np.cumsum(wa[k]); return zs[k][np.searchsorted(cs, (1 - level) * (nn + 1) - 1, side="right")]
f1 = fac(.6827); ok("sd_factor", abs(f1 / m["calibration"]["sd_factor"] - 1) < 1e-6, (f1, m["calibration"]["sd_factor"])); print("90 %, 95 % in sd", fac(.9) / f1, fac(.95) / f1)
lo = [fac(.6827, i) for i in range(N)]
for k in (1, 2): q = [1 - (Z[i] > k * lo[i]) @ aw for i in range(N)]; print(f"held-out coverage +-{k} sd mean {np.mean(q):.4f} worst {np.min(q):.4f}")
rm = np.sqrt(((Y - z["mean"][tr])**2) @ aw); print("cv rmse pooled", np.sqrt((rm**2).mean())); q = [float(r["surrogate_cv_rmse"]) for r in cc if r["split"] == "train"]; ok("cases.csv cv rmse", abs(np.array(q) - rm).max() < 1e-5)
k0, fit, val = next(ds.cv()); h = PODGP().fit(ds.X[fit], np.asarray(ds.Y[fit]), dict(ds.mesh, weights=ds.weights)).predict(ds.X[val]); print("fold", k0, "recomputed oof diff", abs(h[0] - z["mean"][val]).max())
print("== 2 own Python prediction at 50 inside + 10 outside")
lw, sp = X.min(0), np.ptp(X, axis=0); U = (X - lw) / sp; HU = (hull - lw) / sp; rng = np.random.default_rng(20261223)
def inside(u): e = np.roll(HU, -1, 0) - HU; r = u - HU; return bool(((e[:, 0] * r[:, 1] - e[:, 1] * r[:, 0]) >= 0).all())
I, Q = [], []
while len(I) < 50: u = rng.random(2); inside(u) and I.append(u)
while len(Q) < 10: u = rng.random(2) * 1.4 - .2; inside(u) or Q.append(u)
q = lw + np.array(I + Q) * sp; uu = (q - lw) / sp
def gp(U, y, ls, nug, Uq):
    k = lambda A_, B_: (lambda r: (1 + 5**.5 * r + 5 / 3 * r**2) * np.exp(-5**.5 * r))(np.sqrt((((A_[:, None] - B_[None]) / ls)**2).sum(-1)))
    R = k(U, U) + nug * np.eye(len(U)); y0 = y.mean(); al = np.linalg.solve(R, y - y0); s2 = (y - y0) @ al / len(U); kq = k(Uq, U); return y0 + kq @ al, s2 * np.maximum(1 + nug - np.einsum("ij,ji->i", kq, np.linalg.solve(R, kq.T)), 0)
r = [gp(U, co[:, i], p.ls, p.g, uu) for i, p in enumerate(g.gps)]; al, v = np.stack([a for a, _ in r], 1), np.stack([b for _, b in r], 1)
M1 = Y.mean(0)[near] + al @ g.modes[:, near]; S1 = f1 * np.sqrt(v @ g.modes[:, near]**2 + g.trunc[near]**2 + fl**2)
M2, s = g.predict(q); M2 = M2[:, near]; S2 = f1 * np.sqrt(s[:, near]**2 + fl**2); print("own GP against package: dCp", abs(M1 - M2).max(), "rel sd", abs(S1 / S2 - 1).max())
LD = np.array([[float(r_[c]) for c in ("CL", "CD", "CMy")] for r_ in csv.DictReader(open(D/"loads.csv"))])[tr]; sc = LD.std(0)
el = np.abs(z["load_mean"][tr] - LD) / z["load_sd"][tr]; lf = np.sort(el, 0)[int(np.ceil((N + 1) * .6827)) - 1]; ok("loads sd factor", abs(lf / m["loads"]["sd_factor"] - 1).max() < 1e-9, lf)
r = [gp(U, LD[:, i] / sc[i], p.ls, p.g, uu) for i, p in enumerate(L.gps)]; lm = np.stack([a for a, _ in r], 1) * sc; ls = np.sqrt(np.stack([b for _, b in r], 1)) * sc * lf
np.asarray(M2, "<f8").tofile(O/"cp.bin"); np.asarray(S2, "<f8").tofile(O/"sd.bin")
json.dump({"V": V, "x": q.tolist(), "inside": [True] * 50 + [False] * 10, "nearest": [ds.case_ids[tr[((U - a)**2).sum(1).argmin()]] for a in uu], "lm": lm.tolist(), "ls": ls.tolist()}, open(O/"cond.json", "w"))
# quantisation over the builder-style grid, own draw
G = np.r_[lw + sp * np.stack(np.meshgrid(np.linspace(0, 1, 21), np.linspace(0, 1, 21)), -1).reshape(-1, 2), X, q]; a_, s_ = g.predict_coefs(G); ph = g.modes[:, near].T; dc = ds_ = 0
for i in range(0, len(G), 25): dc = max(dc, abs(a_[i:i + 25] @ (ph - modes).T).max()); b0 = np.sqrt(s_[i:i + 25]**2 @ (ph**2).T + g.trunc[near]**2 + fl**2); b1 = np.sqrt(s_[i:i + 25]**2 @ (modes**2).T + g.trunc[near]**2 + fl**2); ds_ = max(ds_, abs(b1 / b0 - 1).max())
print("int16 loss over", len(G), "conditions: dCp", dc, "rel sd", ds_)
print("== 3 thinning, five training runs, own cut of the full grid")
five = sorted({int(tr[k]) for k in (X[:, 0].argmax(), X[:, 1].argmax(), (U.sum(1)).argmax(), X[:, 1].argmin(), ((U - .5)**2).sum(1).argmin())} | set(tr[[10, 25, 40]].tolist()))[:5]; print([(ds.case_ids[i], *ds.X[i]) for i in five])
yy = P[gi, 1]; fld = {i: np.asarray(ds.Y[i], float) for i in five}
def cut(f, y):   # full mesh: linear along each spanwise grid row
    o = [];
    for r_ in range(gi.shape[0]):
        k = np.flatnonzero((yy[r_, :-1] - y) * (yy[r_, 1:] - y) <= 0)[0]; t = (y - yy[r_, k]) / (yy[r_, k + 1] - yy[r_, k]); i0, i1 = gi[r_, k], gi[r_, k + 1]; o.append([(1 - t) * P[i0] + t * P[i1], (1 - t) * f[i0] + t * f[i1]])
    return np.array([a for a, _ in o]), np.array([b for _, b in o])
w3 = 0
for i in five:
    e = []
    for qq, side, x, v0, v1, w, zz in st:
        XY, cf = cut(fld[i], qq["y"]); dd, kk = cKDTree(XY).query(zz); fv = fld[i][near]; e.append(abs(w * fv[v0] + (1 - w) * fv[v1] - cf[kk]).max()); assert dd.max() < 2e-6 and (len(set(kk)) >= (gi.shape[0]) // 2), (dd.max(), len(set(kk)))
    w3 = max(w3, max(e)); 
    row, col = np.empty(len(P), int), np.empty(len(P), int); row[gi], col[gi] = np.indices(gi.shape); kc = np.unique(col[near]); y_ = yy; er = 0; loc = None; sq = 0
    for r_ in range(gi.shape[0]): t_ = np.interp(-yy[r_], -yy[r_, kc], fld[i][gi[r_, kc]]) if yy[r_, 0] > yy[r_, -1] else np.interp(yy[r_], yy[r_, kc], fld[i][gi[r_, kc]]); dq = abs(t_ - fld[i][gi[r_]]); sq += (aw[gi[r_]] * dq**2).sum(); (dq.max() > er) and (er := dq.max(), loc := P[gi[r_, dq.argmax()]])
    print(ds.case_ids[i], f"station max {max(e):.1e}; between lines rms {sq**.5:.5f} max {er:.3f} at eta {loc[1] / 1.1963:.3f} x {loc[0]:.4f}")
ok("station Cp of thinned mesh = full surface", w3 < 1e-5, f"{w3:.1e}")
print("== 8 labels:", m["dataset"], "|", m["notes"]); print("SUMMARY bad:", bad)

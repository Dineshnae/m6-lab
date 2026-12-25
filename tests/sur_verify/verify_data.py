"""Independent checks of ext_immordino. Does not import m6sur except in the split section."""
import csv, hashlib, os, shutil, sys, zipfile
import numpy as np
from pathlib import Path
from scipy.spatial import cKDTree, Delaunay, ConvexHull
H = Path.home() / "m6"
S = H / "data/ext_immordino"
W = H / "runs/verify_sur_data"
np.set_printoptions(precision=5, suppress=True, linewidth=160)

print("== 1 source integrity")
zf = H / "data/zenodo_immordino/ONERA_M6.zip"
print("zip md5", hashlib.md5(open(zf, "rb").read()).hexdigest())
import zlib
with zipfile.ZipFile(zf) as z:
    for n in z.infolist():
        f = S / "raw" / Path(n.filename).name
        if f.is_file():
            c = 0
            with open(f, "rb") as fh:
                while b := fh.read(1 << 24): c = zlib.crc32(b, c)
            print(n.filename, "crc equal to zip member:", c == n.CRC)
        else: print("not in raw:", n.filename, n.file_size)
        if "read" in n.filename.lower() or n.filename.endswith(".txt"): print(z.read(n).decode(errors="replace")[:3000])

print("== 2 values")
D = np.load(S / "raw/dataset.npy", mmap_mode="r")
cp = np.load(S / "cp.npy"); cf = np.load(S / "cf.npy")
m = dict(np.load(S / "surface_mesh.npz"))
P, F, reg = m["points"], m["faces"], m["face_region"]
rows = list(csv.DictReader(open(S / "cases.csv")))
X = np.array([[float(r["mach"]), float(r["alpha_deg"])] for r in rows])
print("raw", D.shape, D.dtype, "cp", cp.shape, "cf", cf.shape, "pts", P.dtype, P.shape, "faces", F.shape)
e = np.zeros(5)
for i in range(70):
    a = np.array(D[i])
    e = np.maximum(e, [abs(a[:, 3] - cp[i]).max(), abs(a[:, 4:7] - cf[i]).max(), abs(a[:, :3] - P).max(),
                       abs(a[:, 7] - X[i, 0]).max(), abs(a[:, 8] - X[i, 1]).max()])
print("max abs diff over all 70 runs: cp cf xyz mach alpha =", ["%.2e" % v for v in e])
print("ids in order", all(r["case_id"] == f"ext_immordino_{i:03d}" for i, r in enumerate(rows)),
      "finite", np.isfinite(cp).all() and np.isfinite(cf).all(), "distinct conditions", len(np.unique(X, axis=0)),
      "max pairwise-identical cp rows", len(np.unique(cp[:, ::97], axis=0)))
print("distinct points", len(np.unique(np.round(P, 10), axis=0)))

print("== 3 surface.csv against run 037")
hdr = [h.strip('" \n') for h in open(S / "raw/surface.csv").readline().split(",")]
use = ["PointID", "x", "y", "z", "Pressure", "Temperature", "Pressure_Coefficient", "Laminar_Viscosity",
       "Skin_Friction_Coefficient_x", "Skin_Friction_Coefficient_y", "Skin_Friction_Coefficient_z", "Y_Plus"]
T = np.loadtxt(S / "raw/surface.csv", delimiter=",", skiprows=1, usecols=[hdr.index(u) for u in use])
print("rows", T.shape, "PointID sequential", np.array_equal(T[:, 0], np.arange(len(T))))
d = [abs(np.asarray(D[i, ::53, 3]) - T[::53, 6]).max() for i in range(70)]
o = np.argsort(d); print("best-matching runs", o[:2], np.array(d)[o[:2]])
a = np.array(D[37])
print("037: xyz %.1e cp %.1e cf %.1e" % (abs(a[:, :3] - T[:, 1:4]).max(), abs(a[:, 3] - T[:, 6]).max(), abs(a[:, 4:7] - T[:, 8:11]).max()))
s, c0 = np.polyfit(T[:, 6], T[:, 4], 1); M = np.sqrt(s / c0 / 0.7)
print("1/(gamma M^2) =", 1/1.4/M**2, "so SU2 scaling is U_inf = 1"); print("p_inf %.6f Mach from p-Cp slope %.6f" % (c0, M))
best = None
for Sc in (110.33, 110.4, 111.0):
    from scipy.optimize import least_squares
    mu = lambda q: q[0] * 1e-8 * T[:, 5] ** 1.5 * (1 + Sc / (q[1] * 100)) / (T[:, 5] + Sc / (q[1] * 100))
    r = least_squares(lambda q: (mu(q) - T[:, 7]) * 1e8, [5.5, 2.9])
    print("  Suth %.2f T_inf %.3f mu_inf %.5e Re/m %.5e Re(0.64607) %.4e Re(root 0.8059) %.4e" % (
        Sc, r.x[1] * 100, r.x[0] * 1e-8, 1 / (r.x[0] * 1e-8), 1 / (r.x[0] * 1e-8) * .64607, 1 / (r.x[0] * 1e-8) * .8059))
print("y+ range", T[:, 11].min(), T[:, 11].max())

print("== 4 axes")
print("bbox", P.min(0), P.max(0))
for y0 in (0, 1.1963):
    k = abs(P[:, 1] - y0) < 1e-6; q = P[k]
    print("y", y0, "n", k.sum(), "x", q[:, 0].min(), q[:, 0].max(), "z", q[:, 2].min(), q[:, 2].max(), "t/c", np.ptp(q[:, 2]) / np.ptp(q[:, 0]))
le = P[m["grid_index"][0]]; te = P[m["grid_index"][249]]
print("LE sweep", np.degrees(np.arctan2(le[0, 0] - le[-1, 0], le[0, 1] - le[-1, 1])), "TE sweep", np.degrees(np.arctan2(te[0, 0] - te[-1, 0], te[0, 1] - te[-1, 1])),
      "root is j=299:", le[-1, 1], "LE z max", abs(le[:, 2]).max())
MAC = 2/3*0.8059*(1+.5625+.5625**2)/(1.5625); print("taper .5625 MAC", MAC)

print("== 5 connectivity")
def tris(F): return np.r_[F[:, [0, 1, 2]], F[:, [0, 2, 3]]]
print("repeated vertex in a face", int(sum((F[:, i] == F[:, j]).sum() for i in range(4) for j in range(i))),
      "duplicate faces", len(F) - len(np.unique(np.sort(F, 1), axis=0)), "nodes used", len(np.unique(F)))
E = np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]].astype(np.int64)
key = E[:, 0] * len(P) + E[:, 1]
print("directed edge used twice (inconsistent orientation)", len(key) - len(np.unique(key)))
und = np.sort(E, 1); uu, cnt = np.unique(und, axis=0, return_counts=True)
print("edge share counts", dict(zip(*np.unique(cnt, return_counts=True))))
b = uu[cnt == 1]; by = P[b, 1]
r = np.isclose(by, 0, atol=1e-9).all(1); t = np.isclose(by, 1.1963, atol=1e-6).all(1)
print("boundary edges: root", r.sum(), "tip", t.sum(), "other", (~r & ~t).sum())
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
n = len(P); g = lambda ed: sp.coo_matrix((np.ones(len(ed)), ed.T), (n, n))
print("mesh components", connected_components(g(uu), False)[0], "boundary loops", connected_components(g(b), False)[0] - (n - len(np.unique(b))))
Q = P[F]; ed = np.roll(Q, -1, 1) - Q; cr = np.cross(ed, np.roll(ed, -1, 1))
nv = np.cross(Q[:, 2] - Q[:, 0], Q[:, 3] - Q[:, 1]); ar = np.linalg.norm(nv, axis=1) / 2; nh = nv / (2 * ar[:, None])
dd = np.einsum("fkc,fc->fk", cr, nh); L = np.linalg.norm(ed, axis=2)
print("non-convex or folded quads", int((dd <= 0).any(1).sum()), "area min/max", ar.min(), ar.max(), "min edge", L.min(), "max edge", L.max())
for k, nm in enumerate(("upper", "lower", "base")):
    q = nh[reg == k]; print(nm, len(q), "nz range", q[:, 2].min(), q[:, 2].max(), "nx mean", q[:, 0].mean())
warp = abs(np.einsum("fc,fc->f", Q[:, 1] - Q[:, 0], nh)); print("max warp/longest edge", (warp / L.max(1)).max())
cen = P.mean(0); vol = np.einsum("fc,fc->f", P[tris(F)][:, 0], np.cross(P[tris(F)][:, 1], P[tris(F)][:, 2])).sum() / 6
print("signed volume, caps at y=0 (no contribution) and tip omitted", vol)
K = np.loadtxt(S / "raw/grid_data.dat", skiprows=1); print("grid_data", K.shape, "norm range", np.linalg.norm(K[:, :3], axis=1).min(), np.linalg.norm(K[:, :3], axis=1).max())
T3 = tris(F); v = np.cross(P[T3[:, 1]] - P[T3[:, 0]], P[T3[:, 2]] - P[T3[:, 0]])
N = np.zeros_like(P); [np.add.at(N, T3[:, k], v) for k in range(3)]; N /= np.linalg.norm(N, axis=1)[:, None]
dot = (N * K[:, :3]).sum(1); edge = np.zeros(n, bool); G = m["grid_index"]; edge[np.r_[G[:, 0], G[:, -1], G[249], G[-1]]] = True
print("shipped normal dot: interior min", dot[~edge].min(), "border min", dot[edge].min(), "sign (outward if >0)", (dot > 0).mean())
bad = dot < .99; print("nodes below .99", bad.sum(), "by border TEu TEl root tip", bad[G[249]].sum(), bad[G[-1]].sum(), bad[G[:, -1]].sum(), bad[G[:, 0]].sum())
# node neighbours without connectivity: nearest neighbour must be a mesh neighbour
dn, jn = cKDTree(P).query(P, k=2); adj = set(map(tuple, uu.tolist())); nn = np.sort(np.c_[np.arange(n), jn[:, 1]], 1)
print("nearest node is an edge neighbour, fraction", np.mean([tuple(x) in adj for x in nn.tolist()]))
print("Cp jump along edges, run 004: max", abs(np.diff(cp[4][uu], axis=1)).max(), "median", np.median(abs(np.diff(cp[4][uu], axis=1))))

print("== 6 area")
wing = reg < 2; A = ar[wing].sum()
sys.path.insert(0, str(H / "repo/src"))
from m6sur.data import Dataset, choose_test, make_folds
ds = Dataset(S)
print("builder node weights sum", ds.weights.sum(), "stored node_areas", m["node_areas"].sum(), "face sum", m["face_areas"].sum(), "min weight", ds.weights.min())
print("mine: wing", A, "base", ar[~wing].sum())
# independent 1: section perimeters from points only, times spanwise arc with local section scaling
tot = 0; per = []
ys = np.linspace(0, 1.1963, 61)
frac = lambda p: (p[:, 1], (p[:, 0] - p[:, 1] * np.tan(np.radians(30))) / (0.8059 - (0.8059 - .45333) * p[:, 1] / 1.1963))
for up in (1, -1):
    k = (P[:, 2] * up >= -1e-12) ; p = P[k]; y_, x_ = frac(p)
    # sort-free Delaunay in stretched chart, no use of storage order
    tr = Delaunay(np.c_[np.sqrt(np.clip(x_, 0, None)) * 2, y_]).simplices
    q = p[tr]; ta = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) / 2
    ch = np.c_[np.sqrt(np.clip(x_, 0, None)) * 2, y_][tr]; el = np.linalg.norm(ch - np.roll(ch, 1, 1), axis=2).max(1)
    print("  Delaunay area", "upper" if up > 0 else "lower", ta.sum()); tot += ta.sum()
print("independent Delaunay wetted", tot, "ratio mesh/independent", A / tot)
root = P[abs(P[:, 1]) < 1e-9]; u = root[root[:, 2] >= 0]; u = u[np.argsort(u[:, 0])]
pr = np.linalg.norm(np.diff(u[:, [0, 2]], axis=0), axis=1).sum() / np.ptp(u[:, 0])
print("analytic trapezoid 2*S*perimeter factor", 2 * .5 * (.8059 + .8059*.5625) * 1.1963 * pr, "factor", pr, "2S", 2*.7532)
hd = m["node_areas"]; hh = K[:, 3] / hd; print("shipped cell volume / node weight (half first-cell height) 1,50,99 pct, non-border", np.percentile(hh[~edge], [1, 50, 99]))

print("== 7 mirror")
R = P * [1, 1, -1]; dm, im = cKDTree(P).query(R)
idx = ds.mirror.index
print("max pair distance", dm.max(), "equals builder", np.array_equal(idx, im), "involution", np.array_equal(idx[idx], np.arange(n)), "fixed points", (idx == np.arange(n)).sum(),
      "fixed all LE z=0", np.all(P[idx == np.arange(n), 2] == 0), "field twice identity", np.array_equal(ds.mirror.apply(ds.mirror.apply(cp[4])), cp[4]))
w = ds.weights; rms = lambda e: np.sqrt((e**2 * w).sum() / w.sum())
print("weights symmetric", abs(w[idx] - w).max())
for i in np.argsort(X[:, 1])[[0, 1, 2, 3, -1]]:
    y = cp[i].astype(float); v = ds.mirror.apply_vector(cf[i]).astype(float)
    print(f"  {i:03d} M {X[i,0]} a {X[i,1]}: rms(cp-mirror) {rms(y-y[idx]):.5f} per deg {rms(y-y[idx])/X[i,1]:.4f} rms cp {rms(y):.4f} max {abs(y-y[idx]).max():.3f}; cf vec {np.sqrt((((v-cf[i])**2).sum(1)*w).sum()/w.sum()):.2e} wrong z sign {np.sqrt((((v*[1,1,-1]-cf[i])**2).sum(1)*w).sum()/w.sum()):.2e}")
# physical test: mirrored 019 (alpha -0.039) and field linear extrapolation from pairs close in Mach
z = cp[19].astype(float); wv = (z - z[idx]) * np.sign(P[:, 2]); print("  sign: mean (upper-lower) dCp 019", (wv * w).sum() / w.sum(), " 046", (((cp[46] - cp[46][idx]) * np.sign(P[:, 2])) * w).sum() / w.sum(), "(negative = suction on z>0)")

print("== 8 splits")
sp_ = np.array([r["split"] for r in rows]); fo = np.array([r["fold"] for r in rows])
te_, tr_ = np.flatnonzero(sp_ == "test"), np.flatnonzero(sp_ == "train")
print("test", te_, "n train", len(tr_), "fold sizes", np.bincount(fo[tr_].astype(int)), "test fold empty", (fo[te_] == "").all())
print("recomputed from X only: test equal", np.array_equal(choose_test(X, 12, 4), te_), "folds equal", np.array_equal(make_folds(X[tr_], 10, 0), fo[tr_].astype(int)))
u = W / "splitcopy"; shutil.rmtree(u, ignore_errors=True); u.mkdir()
os.symlink(S / "surface_mesh.npz", u / "surface_mesh.npz"); np.save(u / "cp.npy", np.random.default_rng(0).normal(size=cp.shape).astype(np.float32))
with open(u / "cases.csv", "w") as f:
    f.write("case_id,mach,alpha_deg,split,fold\n"); [f.write(f"{r['case_id']},{r['mach']},{r['alpha_deg']},,\n") for r in rows]
Dataset(u).assign_splits(); print("cases.csv reproduced byte for byte with random noise as Cp", (u / "cases.csv").read_bytes() == (S / "cases.csv").read_bytes())
shutil.rmtree(u)
cv = list(ds.cv()); print("cv: overlap", any(set(f) & set(v) or (set(f) | set(v)) & set(te_) for _, f, v in cv), "each train once", sorted(np.concatenate([v for *_, v in cv])) == sorted(tr_))
U = (X - X.min(0)) / np.ptp(X, 0); hull = ConvexHull(U).vertices; print("hull", np.sort(hull), "flag equal", np.array_equal(np.sort(hull), np.flatnonzero([r["hull_vertex"] == "1" for r in rows])))
print("outside training hull", te_[Delaunay(U[tr_]).find_simplex(U[te_], tol=1e-9) < 0], "val outside", sum((Delaunay(U[f]).find_simplex(U[v], tol=1e-9) < 0).sum() for _, f, v in cv))
dd = cKDTree(U[tr_]).query(U[te_]); print("test nearest training run", [(int(i), int(tr_[j]), round(float(d), 3)) for i, j, d in zip(te_, dd[1], dd[0])])

print("== 9 Cp and loads")
g_ = 1.4; M2 = X[:, 0] ** 2
c0_ = ((1 + .2 * M2) ** 3.5 - 1) / (.7 * M2); vac = -1 / (.7 * M2); mx, mn = cp.max(1), cp.min(1)
print("cp range", cp.min(), cp.max(), "deficit", (c0_ - mx).min(), (c0_ - mx).max(), "all above vacuum", (mn > vac).all(), "cp max at y=0", (P[cp.argmax(1), 1] == 0).all(), "at LE index", np.unique(np.argwhere(np.isin(G, cp.argmax(1)))[:, 0]))
print("run 039 Cp along LE from root", cp[39][G[0, ::-1]][[0, 1, 2, 5, 10, 20, 50, 100, 200]], "y", P[G[0, ::-1]][[0, 1, 2, 5, 10, 20, 50], 1])
AV = np.zeros_like(P); [np.add.at(AV, T3[:, k], v / 6) for k in range(3)] if False else None
v = np.cross(P[T3[:, 1]] - P[T3[:, 0]], P[T3[:, 2]] - P[T3[:, 0]]) / 2
def load(i):
    p = -(cp[i][T3].mean(1)[:, None] * v); f = p + cf[i][T3].mean(1) * np.linalg.norm(v, axis=1)[:, None]; al = np.radians(X[i, 1])
    mid = P[T3].mean(1); q = .757501
    return np.array([(-f[:, 0].sum() * np.sin(al) + f[:, 2].sum() * np.cos(al)) / q, (f[:, 0].sum() * np.cos(al) + f[:, 2].sum() * np.sin(al)) / q, (mid[:, 2] * f[:, 0] - mid[:, 0] * f[:, 2]).sum() / q / .649749])
Lm = np.array([load(i) for i in range(70)]); Lb = np.genfromtxt(S / "loads.csv", delimiter=",", skip_header=1, usecols=(1, 2, 3, 4, 5))
print("loads: max |mine - builder| CL CD CMy", abs(Lm - Lb[:, :3]).max(0), "CDv range", Lb[:, 4].min(), Lb[:, 4].max(), "CD range", Lb[:, 1].min(), Lb[:, 1].max())
B = np.c_[X[:, 1], X[:, 1] * M2, X[:, 1] * M2**2, X[:, 1]**2, X[:, 1]**3, X[:, 1]**2 * M2, X[:, 1]*M2**3]
H_ = B @ np.linalg.pinv(B); r = (Lb[:, 0] - H_ @ Lb[:, 0]) / (1 - np.diag(H_)); o = np.argsort(-abs(r))
print("CL leave-one-out residual rms %.5f max %.5f" % (r.std(), abs(r).max()), "worst runs", o[:4], r[o[:4]], "CL/deg range", (Lb[:, 0] / X[:, 1]).min(), (Lb[:, 0] / X[:, 1]).max())
# label check: swap test - does each run's label fit better than any other's
beta = np.linalg.lstsq(B, Lb[:, 0], rcond=None)[0]; print("alpha implied by CL vs label, max diff deg", max(abs(np.interp(Lb[i, 0], (lambda a: (np.c_[a, a*M2[i], a*M2[i]**2, a**2, a**3, a**2*M2[i], a*M2[i]**3] @ beta))(np.linspace(0, 5.5, 2001)), np.linspace(0, 5.5, 2001)) - X[i, 1]) for i in range(70)))
# Mach label from field: footprint
Z = (cp[:, ::50] - cp[:, ::50].mean(0)); 
from sklearn.gaussian_process import GaussianProcessRegressor as GP
from sklearn.gaussian_process.kernels import RBF, WhiteKernel as WK
Us, ss, _ = np.linalg.svd(Z, full_matrices=False); A_ = Us[:, :8] * ss[:8]; res = []
for i in range(70):
    k = np.arange(70) != i; Kf = lambda a, b_: np.exp(-((a[:, None] - b_[None]) ** 2 / np.array([.6, .6]) ** 2).sum(-1) / 2)
    al = np.linalg.solve(Kf(U[k], U[k]) + 1e-6 * np.eye(69), A_[k]); res.append(np.sqrt(((Kf(U[[i]], U[k]) @ al - A_[i]) ** 2).mean()))
res = np.array(res) / A_.std(); print("GP leave-one-out field error / field sd: median %.3f" % np.median(res), "worst", [(int(i), round(float(res[i]), 3), X[i].tolist()) for i in np.argsort(-res)[:6]])

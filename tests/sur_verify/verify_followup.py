import sys, numpy as np
from pathlib import Path
H = Path.home() / "m6"; S = H / "data/ext_immordino"; sys.path.insert(0, str(H / "repo/src"))
from m6sur.data import Dataset, MirrorMap
np.set_printoptions(precision=5, suppress=True, linewidth=170)
ds = Dataset(S); P = ds.coords; G = ds.mesh["grid_index"]; K = np.loadtxt(S / "raw/grid_data.dat", skiprows=1); w = ds.weights
A = K[:, 3]; r = A / w; b = np.zeros(len(P), bool); b[np.r_[G[:, 0], G[:, -1], G[249], G[-1]]] = True
print("shipped col 4 / node area: interior min max", r[~b].min(), r[~b].max(), "sum shipped", A.sum(), "ours", w.sum())
for n, k in (("TE upper", G[249, 1:-1]), ("TE lower", G[-1, 1:-1]), ("root", G[1:249, -1]), ("tip", G[1:249, 0])): print("  ratio", n, r[k].min(), np.median(r[k]), r[k].max())
nn = np.linalg.norm(K[:, :3], axis=1); d = (K[:, :3] * ds.normals).sum(1); print("dot after normalising shipped normals: interior min", (d / nn)[~b].min(), "raw", d[~b].min(), "nodes with |n|<0.999", (nn < .999).sum(), "their y", np.unique(P[nn < .999, 1])[:5])
print("Reynolds 037:", .64607 / 5.51254e-8, .8059 / 5.51254e-8)
# stagnation deficit at the root
for i in (19, 37, 39, 46):
    M2 = ds.X[i, 0]**2; c0 = ((1 + .2 * M2)**3.5 - 1) / (.7 * M2); ring = np.r_[G[250:254, -1][::-1], G[:5, -1]]
    print("run", i, "isentropic", round(c0, 4), "root ring Cp lower..LE..upper", ds.Y[i][ring], "x", P[ring, 0])
print("LE spacing chordwise root", np.linalg.norm(P[G[1, -1]] - P[G[0, -1]]), "spanwise at root", np.linalg.norm(P[G[0, -2]] - P[G[0, -1]]))
# locate interpolating mirror errors
i = np.sort(np.random.default_rng(0).choice(len(P), 90000, replace=False)); m = MirrorMap(P[i], ds.normals[i]); y = ds.Y[4].astype(float)
e = abs(m.apply(y[i]) - ds.mirror.apply(y)[i]); ij = np.full(len(P), -1); jj = ij.copy(); a_, b_ = np.indices(G.shape); ij[G] = a_; jj[G] = b_
o = np.argsort(-e)[:12]; print("errors >0.1:", (e > .1).sum(), " >0.3:", (e > .3).sum(), "weight coefficient abs-sum max", abs(m.matrix).sum(1).max())
for q in o: print("  err %.3f i %d j %d xyz" % (e[q], ij[i[q]], jj[i[q]]), P[i[q]])
te = np.isin(ij[i], [249, 498]); print("of errors >0.1: at TE nodes", (te & (e > .1)).sum(), "root/tip", (np.isin(jj[i], [0, 299]) & (e > .1)).sum(), "within 3 rows of LE", ((np.isin(ij[i], [0, 1, 2, 3, 250, 251, 252])) & (e > .1)).sum())

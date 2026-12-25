"""Independent checks C: what the shock detector counts. Split of the shock score at x/c 0.10, smooth suction-peak recovery, own section cut."""
import numpy as np
from pathlib import Path
from scipy.interpolate import RBFInterpolator
from m6sur import metrics as M
from m6sur.data import Dataset
H = Path.home()/"m6"; R = H/"runs/sur_models/ext_immordino"; ds = Dataset(H/"data/ext_immordino"); st = M.Stations(ds); tr = ds.train_index
print("== C1 smooth suction-peak recovery without a shock: Cp = -A exp(-(x-.02)/L) - .3")
x = (1 - np.cos(np.linspace(0, np.pi, 300)))/2
for A in (.6, 1.):
    for L in (.05, .1, .2):
        c = np.where(x < .02, -.3 - A*(x/.02), -.3 - A*np.exp(-(x - .02)/L)); print(A, L, [(round(q["x_c"], 3), round(q["slope"], 1), round(q["rise"], 2)) for q in M.detect_shocks(x, c, .8)])
print("== C2 reference shocks by position (inside 0.05-0.95)")
ref = {i: st.shocks(ds.Y[i], ds.X[i, 0]) for i in tr}
q = [(s["x_c"], s["slope"], s["rise"], ds.X[i, 0], ds.X[i, 1]) for i in tr for r in ref[i] for s in r if .05 <= s["x_c"] <= .95]; q = np.array(q)
for a, b in ((.05, .1), (.1, .95)):
    z = q[(q[:, 0] >= a) & (q[:, 0] < b)]; print(a, b, "n", len(z), "slope quartiles", np.percentile(z[:, 1], [25, 50, 75]).round(1), "rise", np.percentile(z[:, 2], [25, 50, 75]).round(2), "Mach<0.75 share %.2f" % (z[:, 3] < .75).mean())
print("== C3 score split by position of the reference shock, project pairing")
P = {n: {} for n in ("nearest", "idw", "linear", "podgp", "tps")}
for k, fit, val in ds.cv():
    for n in list(P)[:4]:
        o = np.load(R/n/f"oof_f{k}.npz"); P[n].update({c: m for c, m in zip(o["case"], o["mean"])})
    lo, sp = ds.X[fit].min(0), np.ptp(ds.X[fit], 0); p = RBFInterpolator((ds.X[fit] - lo)/sp, np.eye(len(fit)), kernel="thin_plate_spline", degree=1)((ds.X[val] - lo)/sp)@np.asarray(ds.Y[fit], float); P["tps"].update(dict(zip(val, p)))
from scipy.optimize import linear_sum_assignment
for n, pr in P.items():
    t = {0: [0, 0, 0., 0], 1: [0, 0, 0., 0]}
    for i in tr:
        for r, p in zip(ref[i], st.shocks(pr[i], ds.X[i, 0])):
            a = np.array([s["x_c"] for s in r if .05 <= s["x_c"] <= .95]); b = np.array([s["x_c"] for s in p]); used = set(); hit = {}
            if len(a) and len(b):
                d = abs(a[:, None] - b[None]); 
                for u, v in zip(*linear_sum_assignment(np.where(d <= .1, d, 10.))):
                    if d[u, v] <= .1: hit[u] = d[u, v]; used.add(v)
            for u, s in enumerate(a): g = t[int(s >= .1)]; g[0] += 1; g[1] += u not in hit; g[2] += hit.get(u, .1)
            for v, s in enumerate(b): t[int(s >= .1)][3] += v not in used and .05 <= s <= .95
    print(n, *["%s: ref %d missed %d false %d score %.2f" % (l, g[0], g[1], g[3], 100*g[2]/g[0]) for l, g in zip(("x/c<0.10", "x/c>=0.10"), t.values())], sep=" | ")
print("== C4 own section cut, run 030 eta 0.8: triangle edges against plane")
P_, F = ds.mesh["points"], ds.mesh["faces"]; y = .8*1.1963; Q = F if F.shape[1] == 3 else np.where(F < 0, F[:, [2]], F); E = np.unique(np.sort(np.concatenate([Q[:, [i, (i + 1) % Q.shape[1]]] for i in range(Q.shape[1])]), 1), axis=0); E = E[E[:, 0] != E[:, 1]]
ya, yb = P_[E].transpose(1, 0, 2)[:, :, 1]; h = (ya - y)*(yb - y) < 0; s = ((y - ya)/(yb - ya))[h]; e = E[h]; pt = P_[e[:, 0]] + s[:, None]*(P_[e[:, 1]] - P_[e[:, 0]]); f = np.asarray(ds.Y[30], float); v = f[e[:, 0]] + s*(f[e[:, 1]] - f[e[:, 0]]); xc = (pt[:, 0] - pt[:, 0].min())/np.ptp(pt[:, 0]); u = pt[:, 2] >= 0
o = np.argsort(xc[u]); print("points", u.sum(), "max |dCp| to project cut %.1e" % abs(np.interp(st.x_c[3], xc[u][o], v[u][o]) - st.sections(f)[3])[1:-1].max(), "steepest at x/c %.3f" % xc[u][o][np.argmax(np.where((xc[u][o] > .1) & (xc[u][o] < .9), np.gradient(v[u][o], xc[u][o]), -9))])

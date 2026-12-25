"""Independent checks A: GP maths, metrics on synthetic profiles, recomputed cross-validation metrics. Own code unless stated."""
import json, warnings
import numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import norm
from scipy.interpolate import LinearNDInterpolator, RBFInterpolator
from scipy.optimize import minimize
from sklearn.gaussian_process import GaussianProcessRegressor as SK
from sklearn.gaussian_process.kernels import Matern, WhiteKernel, ConstantKernel as Ck
from m6sur import gp as G, metrics as M, podgp as PG
from m6sur.data import make_folds
warnings.filterwarnings("ignore")
H = Path.home()/"m6"; S = H/"data/ext_immordino"; R = H/"runs/sur_models/ext_immordino"
rng = np.random.default_rng(7)

print("== A1 GP against scikit-learn and brute force")
X = rng.random((25, 2)); y = np.sin(5*X[:, 0])*X[:, 1] + 0.05*rng.normal(size=25) + 3; Q = rng.random((40, 2))*1.4 - 0.2
g = G.fit_gp(X, y)
k = Ck(g.s2)*Matern(g.ls, nu=2.5) + WhiteKernel(g.s2*g.g)
s = SK(k, alpha=0, optimizer=None).fit(X, y - y.mean()); m, sd = s.predict(Q, return_std=True); mm, ss = g.predict(Q)
print("same hyperparameters: max |dmean| %.1e max |dsd| %.1e, nll ours %.6f sk %.6f" % (abs(m + y.mean() - mm).max(), abs(sd - ss).max(), g.nll, -s.log_marginal_likelihood_value_))
f = SK(Ck(1, (1e-4, 1e5))*Matern([1, 1], (.05, 30), nu=2.5) + WhiteKernel(.01, (1e-10, 1e2)), alpha=0, n_restarts_optimizer=15, random_state=0).fit(X, y - y.mean())
print("free fit: nll ours %.5f sk %.5f; ls" % (g.nll, -f.log_marginal_likelihood_value_), g.ls, f.kernel_.k1.k2.length_scale, "noise sd ours %.4f (true .05)" % np.sqrt(g.s2*g.g))
lm, ls = g.loo(); bm, bs = [], []
for i in range(25):
    o = np.arange(25) != i
    K = lambda A, B: g.s2*Matern(g.ls, nu=2.5)(A, B)
    C = K(X[o], X[o]) + g.s2*g.g*np.eye(24); c = K(X[[i]], X[o])[0]
    bm.append(g.mean + c@np.linalg.solve(C, y[o] - g.mean)); bs.append(np.sqrt(g.s2*(1 + g.g) - c@np.linalg.solve(C, c)))
print("LOO brute force: max dmean %.1e dsd %.1e" % (abs(lm - bm).max(), abs(ls - bs).max()))

print("== A2 shock detector on synthetic profiles")
def prof(n, steps, slope=0.0, base=-1.2, wid=0.006, noise=0):
    x = (1 - np.cos(np.linspace(0, np.pi, n)))/2
    c = base + slope*x
    for p, r in steps: c = c + r/2*(1 + np.tanh((x - p)/wid))
    return x, c + noise*rng.normal(size=n)
pos = lambda d: [round(q["x_c"], 4) for q in d]
err = []
for n in (80, 200, 400):
    e = []
    for p in rng.uniform(.1, .9, 200):
        d = M.detect_shocks(*prof(n, [(p, .6)]), .8); assert len(d) == 1, (n, p, pos(d)); e.append(d[0]["x_c"] - p)
    print(n, "pts one shock: max err %.4f mean %.5f" % (np.abs(e).max(), np.mean(e)))
print("two .25/.60:", pos(M.detect_shocks(*prof(200, [(.25, .4), (.6, .5)]), .8)), " close .40/.46:", pos(M.detect_shocks(*prof(300, [(.40, .4), (.46, .4)]), .8)), " .40/.43:", pos(M.detect_shocks(*prof(300, [(.40, .4), (.43, .4)]), .8)))
print("none: flat", M.detect_shocks(*prof(200, []), .8), "smooth recovery slope 1.3", M.detect_shocks(*prof(200, [], 1.3), .8), "subcritical step", M.detect_shocks(*prof(200, [(.5, .5)], base=-.2), .8), "small .05 step", M.detect_shocks(*prof(200, [(.5, .05)]), .8), "expansion", M.detect_shocks(*prof(200, [(.5, -.5)], base=-.6), .8))
print("noise 0.01, no shock, 200 profiles: with a shock reported", sum(bool(M.detect_shocks(*prof(200, [], 1., noise=.01), .8)) for _ in range(200)))
no = M.compare_shocks([], []); print("no shock both:", {k: no[k] for k in ("n_ref", "n_missed", "n_false", "main_err")})
D = lambda *p: [dict(x_c=a, slope=5, rise=.3, spacing=.005) for a in p]
for a, b in ((D(.5), D()), (D(), D(.5)), (D(.3, .6), D(.62)), (D(.049), D(.051)), (D(.051), D(.049)), (D(.5), D(.61))):
    q = M.compare_shocks(a, b); print([z["x_c"] for z in a], [z["x_c"] for z in b], {k: round(q[k], 4) for k in ("n_ref", "n_missed", "n_false", "score_sum")})

print("== A3 own metrics from the stored out-of-fold fields")
c = pd.read_csv(S/"cases.csv"); X = c[["mach", "alpha_deg"]].to_numpy(); fold = c.fold.to_numpy(); tr = np.flatnonzero(c.split == "train")
Yall = np.load(S/"cp.npy", mmap_mode="r"); Y = np.full(Yall.shape, np.nan); Y[tr] = Yall[tr]       # test rows never read
z = np.load(S/"surface_mesh.npz"); P, F = z["points"], z["faces"]
T = [F[:, :3]] + ([F[F[:, 3] >= 0][:, [0, 2, 3]]] if F.shape[1] == 4 else []); T = np.concatenate(T)
A = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)/2
w = np.bincount(T.ravel(), np.repeat(A/3, 3), len(P)); w /= w.sum()
mod = {}
for name in ("nearest", "idw", "linear", "podgp"):
    m = np.full(Y.shape, np.nan, np.float32); sd = m.copy()
    for f in range(10):
        o = np.load(R/name/f"oof_f{f}.npz"); assert set(o["case"]) == set(np.flatnonzero((fold == f) & (c.split == "train"))); m[o["case"]] = o["mean"]; sd[o["case"]] = o["sd"]
    mod[name] = m, sd
    E = m[tr] - Y[tr]; mse = E**2@w; Z = np.abs(E)/sd[tr]; gm = (Y[tr]@w).mean()
    mf = np.array([((Y[i] - Y[tr][fold[tr] != fold[i]].mean(0))**2)@w for i in tr])
    t = E/sd[tr]; cr = (sd[tr]*(t*(2*norm.cdf(t) - 1) + 2*norm.pdf(t) - 1/np.sqrt(np.pi)))@w
    print(name, "rmse %.6f mae %.6f worst %.5f %s r2 %.5f r2mf %.5f" % (mse.mean()**.5, (np.abs(E)@w).mean(), mse.max()**.5, c.case_id[tr[mse.argmax()]], 1 - mse.mean()/(((Y[tr] - gm)**2)@w).mean(), 1 - mse.mean()/mf.mean()),
          "cov", [round(float(((Z <= norm.ppf(.5 + q/2))@w).mean()), 4) for q in (.5, .8, .9, .95)], "whole", [int((Z.max(1) <= norm.ppf(.5 + q/2)).sum()) for q in (.5, .8, .9, .95)], "crps %.5f w90 %.5f" % (cr.mean(), 2*norm.ppf(.95)*(sd[tr]@w).mean()))
    mod[name] += (mse,)
a, b = mod["podgp"][2], mod["linear"][2]; j = rng.integers(0, 58, (20000, 58)); d = np.sqrt(a[j].mean(1)) - np.sqrt(b[j].mean(1))
print("own bootstrap podgp-linear rmse %.5f [%.5f, %.5f], better in %d; dropping linear's worst 1/2/3 runs:" % (a.mean()**.5 - b.mean()**.5, *np.quantile(d, [.025, .975]), (a < b).sum()), [round(float(a[np.argsort(-b)[n:]].mean()**.5 - b[np.argsort(-b)[n:]].mean()**.5), 5) for n in (1, 2, 3)])
f3 = np.flatnonzero(fold[tr] == 3); print("fold 3 rmse podgp %.6f r2 per run" % a[f3].mean()**.5, [round(float(1 - a[i]/(((Y[tr[i]] - Y[tr[i]]@w)**2)@w)), 5) for i in f3])

print("== A4 controls against own interpolation; stronger or variant controls on the same folds")
def closest(U, q):                                     # projection on the hull by a convex QP over weights
    r = minimize(lambda v: ((v@U - q)**2).sum()*1e2, np.full(len(U), 1/len(U)), jac=lambda v: 2e2*U@(v@U - q), bounds=[(0, 1)]*len(U), constraints={"type": "eq", "fun": lambda v: v.sum() - 1, "jac": lambda v: np.ones(len(U))}, method="SLSQP", options={"maxiter": 500, "ftol": 1e-14}); return r.x@U
dl, dh, var, nin = 0, 0, {}, 0
for f in range(10):
    o, v = tr[fold[tr] != f], tr[fold[tr] == f]; lo, sp = X[o].min(0), np.ptp(X[o], 0); U, q = (X[o] - lo)/sp, (X[v] - lo)/sp
    L = LinearNDInterpolator(U, np.eye(len(o)))(q); inn = np.isfinite(L[:, 0]); nin += inn.sum()
    dl = max(dl, np.abs(L[inn]@Y[o] - mod["linear"][0][v[inn]]).max())
    for i in np.flatnonzero(~inn):
        pc = closest(U, q[i]); ce = U.mean(0); L[i] = LinearNDInterpolator(U, np.eye(len(o)))(pc + 1e-6*(ce - pc))[0]; dh = max(dh, np.sqrt(((L[i]@Y[o] - mod["linear"][0][v[i]])**2)@w))
    for ker in ("thin_plate_spline", "cubic", "linear"):
        p = RBFInterpolator(U, np.eye(len(o)), kernel=ker, degree=1)(q)@Y[o]; var.setdefault("rbf " + ker, []).append(((p - Y[v])**2)@w)
    for r in (.33, .5, 2, 3):                            # other relative scaling of Mach for linear, interior only
        s_ = np.array([r, 1]); p = LinearNDInterpolator(U*s_, np.eye(len(o)))(q*s_); p = np.where(np.isfinite(p), p, L); var.setdefault(f"linear Mach scale x{r}", []).append(((p@Y[o] - Y[v])**2)@w)
print("linear: %d interior runs, max |dCp| to scipy %.1e; hull projection rms diff %.1e" % (nin, dl, dh))
for k_, v_ in var.items(): v_ = np.concatenate(v_); print("  ", k_, "rmse %.5f worst %.4f" % (v_.mean()**.5, v_.max()**.5))

print("== A5 own POD-GP: SVD + scikit-learn GP, own inner folds for K, every outer fold")
def sk(U, y, q, r=1):
    s = y.std(); return SK(Ck(1, (1e-3, 1e5))*Matern([1, 1], (.05, 30), nu=2.5) + WhiteKernel(1e-3, (1e-9, 1e2)), alpha=0, n_restarts_optimizer=r, random_state=0).fit(U, (y - y.mean())/s).predict(q, return_std=True), y.mean(), s
def pod(o, v, K):
    mu = Y[o].mean(0); u, s, vt = np.linalg.svd((Y[o] - mu)*np.sqrt(w), full_matrices=False); lo, sp = X[o].min(0), np.ptp(X[o], 0)
    a, sg = [], []
    for i in range(K):
        (m, e), m0, s0 = sk((X[o] - lo)/sp, u[:, i]*s[i], (X[v] - lo)/sp); a.append(m*s0 + m0); sg.append(e*s0)
    B = vt[:K]/np.sqrt(np.maximum(w, 1e-300)); b = ((Y[v] - mu)*w)@B.T
    return mu, B, np.array(a).T, np.array(sg).T, b, (((Y[v] - mu)**2)@w)
from sklearn.model_selection import KFold
import time; t0 = time.time(); mine, gap, Ks = np.full(70, np.nan), 0, []
for f in range(10):
    if time.time() - t0 > 300: print("time limit at fold", f); break
    o, v = tr[fold[tr] != f], tr[fold[tr] == f]
    if f < 4:                                          # own mode choice in 4 folds
        e2 = np.zeros(15)
        for i, j in KFold(5, shuffle=True, random_state=1).split(o):
            _, _, a_, _, b_, t_ = pod(o[i], o[j], 14); e2 += np.r_[t_.sum(), (t_[:, None] - np.cumsum(b_**2, 1) + np.cumsum((a_ - b_)**2, 1)).sum(0)]
        r = np.sqrt(e2/len(o)); K = int(np.flatnonzero(r <= r.min()*1.01)[0]); Ks.append(K)
    else: K = json.loads((R/f"podgp/cv_f{f}_nall_s0.json").read_text())["info"]["n_modes"]
    mu, B, a_, sg, b_, t_ = pod(o, v, K); p = mu + a_@B; mine[v] = ((p - Y[v])**2)@w
    print("fold", f, "K", K, "mine %.5f builder %.5f" % (mine[v].mean()**.5, mod["podgp"][2][np.isin(tr, v)].mean()**.5), flush=True)
q = np.isfinite(mine[tr]); print("all folds done: mine %.5f builder %.5f" % (mine[tr][q].mean()**.5, a[q].mean()**.5))

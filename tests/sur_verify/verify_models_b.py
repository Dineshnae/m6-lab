"""Independent checks B: leakage by corruption, nesting, GP bounds, truncation term, shock border effect, own shock count."""
import json, shutil
import numpy as np, pandas as pd
from pathlib import Path
from m6sur import evaluate as EV, metrics as M, podgp as PG, gp as G
from m6sur.data import make_folds, Dataset
H = Path.home()/"m6"; S = H/"data/ext_immordino"; R = H/"runs/sur_models/ext_immordino"; W = H/"runs/verify_sur_models"; (W/"tmp").mkdir(exist_ok=True)
b = EV.Bench(S, W/"tmp"); ds = b.ds; cv = list(ds.cv()); tr = ds.train_index
print("== B1 folds:", "disjoint, cover train once, no test:", all(not set(f) & set(v) and not (set(f) | set(v)) & set(ds.test_index) for _, f, v in cv), sorted(np.concatenate([v for *_, v in cv])) == sorted(tr))
print("== B2 corruption: held-out rows of the fold random, test rows NaN; predictions must equal the stored ones")
D = W/"corrupt"; D.mkdir(exist_ok=True)
for f in ("cases.csv", "loads.csv", "surface_mesh.npz"): shutil.copy(S/f, D/f)
for k in (3, 7):
    _, fit, val = cv[k]; Y = np.load(S/"cp.npy"); Y[ds.test_index] = np.nan; Y[val] = np.random.default_rng(1).normal(size=Y[val].shape); np.save(D/"cp.npy", Y)
    L = pd.read_csv(S/"loads.csv").set_index("case_id"); 
    L.loc[[ds.case_ids[i] for i in list(val) + list(ds.test_index)], ["CL", "CD", "CMy"]] = 99.; L.reset_index().to_csv(D/"loads.csv", index=False)
    shutil.copy(S/"cf.npy", D/"cf.npy") if not (D/"cf.npy").exists() else None
    bb = EV.Bench(D, W/"tmp")
    for n, sp in EV.REGISTRY.items():
        u = bb.run_unit(sp, "cv", k, fit, val, None, 0, W/"tmp/o.npz"); o, q = np.load(W/"tmp/o.npz"), np.load(R/n/f"oof_f{k}.npz")
        st = json.loads((R/n/f"cv_f{k}_nall_s0.json").read_text()); ld = lambda z: np.array([r["pred"] for r in z["loads"] if r["kind"] == "direct"])
        print(k, n, "max |dmean| %.1e |dsd| %.1e direct loads %.1e" % (abs(o["mean"] - q["mean"]).max(), abs(o["sd"] - q["sd"]).max(), abs(ld(u) - ld(st)).max()))
print("== B3 nesting")
ok = True
for sd in range(3):
    for _, fit, val in cv:
        s = [set(b.subset(fit, n, sd)) for n in (15, 30, 45, None)]; ok &= s[0] < s[1] < s[2] < s[3] and [len(x) for x in s[:3]] == [15, 30, 45] and not s[3] & set(val)
print("nested, right size, no held-out run:", ok, "| overlap of size-15 subsets between seeds:", [len(set(b.subset(cv[0][1], 15, i)) & set(b.subset(cv[0][1], 15, j))) for i, j in ((0, 1), (0, 2), (1, 2))], "| fold 0 vs 1, seed 0:", len(set(b.subset(cv[0][1], 15, 0)) & set(b.subset(cv[1][1], 15, 0))))
print("== B4 hyperparameters at a bound, 10 outer folds, and variance split")
w = ds.weights/ds.weights.sum(); tot = hi = lo = gh = gl = 0; dtr = 0; z2 = []
for k, fit, val in cv:
    Y = np.asarray(ds.Y[fit], float); m = PG.PODGP(seed=0).fit(ds.X[fit], Y, b.mesh)
    ls = np.array([g.ls for g in m.gps]); g_ = np.array([g.g for g in m.gps]); tot += len(g_); hi += (ls > 29.9).sum(); lo += (ls < .0501).sum(); gh += (g_ > 99).sum(); gl += (g_ < 1.01e-8).sum()
    if k == 3: print("fold 3 ls", ls.round(2).tolist(), "nugget", ["%.1e" % v for v in g_])
    a, s = m.predict_coefs(ds.X[val]); t = ((np.asarray(ds.Y[val], float) - m.mean)*w)@m.modes.T; z2.append(((a - t)/s)**2)
    if k in (3, 7):                                      # truncation by direct projection in full space, own code
        K = m.n_modes; e = np.zeros(Y.shape); fo = make_folds(ds.X[fit], 10, 0)
        for f in range(10):
            i, j = fo != f, fo == f; mu = Y[i].mean(0); u, sv, vt = np.linalg.svd((Y[i] - mu)*np.sqrt(w), full_matrices=False); B = vt[:K]/np.sqrt(w); d = Y[j] - mu; e[j] = d - ((d*w)@B.T)@B
        t_ = np.sqrt((e**2).mean(0)); pr = np.asarray(ds.Y[val], float) - m.mean; pr = pr - ((pr*w)@m.modes.T)@m.modes
        print("fold", k, "K", K, "trunc max diff %.1e, area rms predicted %.5f, actual on held-out %.5f; orthonormal %.1e; mean var share trunc %.2f" % (abs(t_ - m.trunc).max(), np.sqrt(t_**2@w), np.sqrt((pr**2@w).mean()), abs((m.modes*w)@m.modes.T - np.eye(K)).max(), (m.trunc**2@w)/((m.predict(ds.X[val])[1]**2)@w).mean()))
print("GPs", tot, "length scale at upper bound", hi, "lower", lo, "of", 2*tot, "| nugget upper", gh, "lower", gl, "| z^2 mean of coefficients %.2f" % np.concatenate([z.ravel() for z in z2]).mean())
print("== B5 shocks: border effect on the counts, and own totals")
P, F, U = ds.mesh["points"], ds.mesh["faces"], {}
ref = {i: b.st.shocks(ds.Y[i], ds.X[i, 0]) for i in tr}
for n in EV.REGISTRY:
    tm = tf = near = 0; sc = 0.; nref = 0; worst = []
    for k in range(10):
        o = np.load(R/n/f"oof_f{k}.npz")
        for c, m in zip(o["case"], o["mean"]):
            for e, (r, p) in enumerate(zip(ref[c], b.st.shocks(m, ds.X[c, 0]))):
                A = [q["x_c"] for q in r if .05 <= q["x_c"] <= .95]; out = [q["x_c"] for q in r if not .05 <= q["x_c"] <= .95]; B = [q["x_c"] for q in p]
                pr = sorted((abs(x - y), i, j) for i, x in enumerate(A) for j, y in enumerate(B) if abs(x - y) <= .1); ui, uj = set(), set()
                for d_, i, j in pr:                          # greedy, not the optimal assignment
                    if i not in ui and j not in uj: ui.add(i); uj.add(j); sc += d_
                fr = [y for j, y in enumerate(B) if j not in uj and .05 <= y <= .95]
                nref += len(A); tm += len(A) - len(ui); tf += len(fr); near += sum(any(abs(y - x) <= .1 for x in out) for y in fr)
    print(n, "ref", nref, "missed", tm, "false", tf, "score %.3f" % (100*(sc + .1*tm)/nref), "| false ones that match a CFD shock just outside 0.05-0.95:", near)
allref = [q["x_c"] for r in ref.values() for s in r for q in s]
print("CFD shocks", len(allref), "outside window", sum(not .05 <= x <= .95 for x in allref), "below x/c 0.10:", sum(.05 <= x < .10 for x in allref))
print("== B6 thin-plate-spline interpolation of whole fields (no tuning) as an extra control, same folds, project metrics")
from scipy.interpolate import RBFInterpolator
T, rows = {}, []
for k, fit, val in cv:
    lo, sp = ds.X[fit].min(0), np.ptp(ds.X[fit], 0); p = RBFInterpolator((ds.X[fit] - lo)/sp, np.eye(len(fit)), kernel="thin_plate_spline", degree=1)((ds.X[val] - lo)/sp)@np.asarray(ds.Y[fit], float)
    for i, c in enumerate(val):
        T[c] = (((p[i] - ds.Y[c])**2)@w, np.abs(p[i] - ds.Y[c])@w); rows += [dict(case=c, **M.compare_shocks(r, q)) for r, q in zip(ref[c], b.st.shocks(p[i], ds.X[c, 0]))]
s = M.shock_summary(rows); print("TPS rmse %.5f mae %.5f" % (np.mean([T[c][0] for c in tr])**.5, np.mean([T[c][1] for c in tr])), {q: s[q] for q in ("n_ref", "n_missed", "n_false", "shock_score_pct", "paired_mae_pct")})
runs = pd.read_csv(H/"repo/surrogate/ext_immordino/runs.csv"); t = np.array([T[c][0] for c in tr]); j = np.random.default_rng(3).integers(0, 58, (20000, 58))
e = pd.DataFrame(rows).groupby("case")[["score_sum", "n_ref"]].sum().loc[tr]; sec = pd.read_csv(H/"repo/surrogate/ext_immordino/sections.csv")
for n in ("podgp", "linear"):
    a = runs[runs.model == n].set_index("case").mse.loc[tr].to_numpy(); d = np.sqrt(a[j].mean(1)) - np.sqrt(t[j].mean(1)); q = sec[sec.model == n].groupby("case").score_sum.sum().loc[tr].to_numpy(); N = e.n_ref.to_numpy(); ds_ = 100*(q[j] - e.score_sum.to_numpy()[j]).sum(1)/N[j].sum(1)
    print(n, "minus TPS: rmse %.5f [%.5f, %.5f], better in %d of 58; shock score %.3f [%.3f, %.3f]" % (a.mean()**.5 - t.mean()**.5, *np.quantile(d, [.025, .975]), (a < t).sum(), 100*(q.sum() - e.score_sum.sum())/N.sum(), *np.quantile(ds_, [.025, .975])))
print("== B7 worst podgp sections, all regions"); print(sec[sec.model == "podgp"].nlargest(5, "section_rmse")[["case_id", "region", "eta", "section_rmse", "n_ref", "n_missed", "n_false"]].to_string(index=False))

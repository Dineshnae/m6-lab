"""Figures of evaluate.py. Blue is always POD-GP, orange the neural field, aqua linear interpolation, magenta
the thin-plate spline, greys the two simpler controls; dash and marker repeat the identity. Error maps use one hue, light to dark."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from . import metrics as M  # noqa: E402

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
RC = {"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
      "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
      "axes.spines.right": False, "axes.axisbelow": True, "savefig.dpi": 150, "legend.frameon": False,
      "axes.titlesize": 9, "axes.titlelocation": "left"}
STYLE = {"podgp": ("#257de0", "-", "o", "POD + GP"), "linear": ("#00b894", "--", "s", "Linear interpolation"),
         "tps": ("#c2307f", (0, (6, 1.5, 1, 1.5)), "P", "Thin-plate spline"),
         "idw": ("#5f5f5f", "-.", "^", "Inverse distance"), "nearest": ("#a3a3a3", ":", "v", "Nearest run")}
OTHER = ("#f47230", (0, (5, 1)), "D")
BLUES = LinearSegmentedColormap.from_list("b", ["#dcebfb", "#257de0", "#0a2c55"])


def style(m):
    return STYLE.get(m, OTHER + (m,))


def _save(fig, p):
    fig.savefig(p, bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)


def learning_curve(tab, path, n_all):
    d = tab["learning_curve"]
    d = d[d.region == "all"]
    cols = [("rmse", "Cp RMSE"), ("shock_score_pct", "Shock score, % chord\n(missed shock = 10)"),
            ("n_false", "False shocks, count")]
    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.5), layout="constrained")
    for a, (c, lab) in zip(ax, cols):
        for m, g in d.groupby("model", sort=False):
            col, ls, mk, name = style(m)
            x = np.array([n_all if v == "all" else float(v) for v in g.n_fit])
            y = g[c].to_numpy(float)
            u = np.unique(x)
            mean = np.array([y[x == v].mean() for v in u])
            lo, hi = np.array([y[x == v].min() for v in u]), np.array([y[x == v].max() for v in u])
            a.errorbar(u, mean, [mean - lo, hi - mean], color=col, ls=ls, marker=mk, ms=5, lw=1.8, elinewidth=1, label=name)
        a.set(xlabel="Fitting runs", title=lab, ylim=(0, None), xticks=[15, 30, 45, round(n_all)] if n_all > 48 else u)
    fig.legend(*ax[0].get_legend_handles_labels(), loc="outside lower center", ncols=6, fontsize=8)
    fig.suptitle("Learning curve on the same held-out folds. Bars: range over three random subsets", x=0.01, ha="left", fontsize=10)
    _save(fig, path)


def reliability(tab, path, stage="cv"):
    d = tab["reliability"]
    d = d[(d.region == "all") & (d.stage == stage)]
    fig, a = plt.subplots(figsize=(4.4, 4.2), layout="constrained")
    a.plot([0, 1], [0, 1], color=AXIS, lw=1)
    for m, g in d.groupby("model", sort=False):
        col, ls, mk, name = style(m)
        a.plot(g.nominal, g.empirical, color=col, ls=ls, marker=mk, ms=5, lw=1.8, label=name)
    a.set(xlabel="Nominal level of the Gaussian band", ylabel="Share of surface area inside", xlim=(0, 1), ylim=(0, 1), aspect="equal",
          title=f"Pointwise coverage before recalibration ({stage})\nabove the diagonal: band too wide")
    a.legend(fontsize=8, loc="lower right")
    _save(fig, path)


def modes(tab, path):
    d = tab["modes"]
    fig, a = plt.subplots(figsize=(5.2, 3.4), layout="constrained")
    for m, g in d.groupby("model", sort=False):
        a.plot(g.n_modes, g.loo_rmse, color="#257de0", lw=1.8, label="Leave-one-out error")
        a.plot(g.n_modes, g.cv_rmse, color="#00b894", lw=1.8, ls="--", label="10-fold error (used to choose)")
        a.plot(g.n_modes, g.projection_rmse_in_sample.where(g.projection_rmse_in_sample > 1e-5), color="#5f5f5f", lw=1.4, ls=":",
               label="Truncation of the training fields")
    a.set(xlabel="Number of modes", title="POD + GP: Cp RMSE against number of modes", yscale="log", ylim=(2e-3, None))
    a.legend(fontsize=8)
    _save(fig, path)


def error_map(tab, path):
    r = tab["runs"]
    r = r[r.stage == "cv"]
    ms = list(dict.fromkeys(r.model))
    fig, ax = plt.subplots(1, len(ms), figsize=(3.1 * len(ms) + 0.6, 3.1), layout="constrained", sharey=True, squeeze=False)
    for a, m in zip(ax[0], ms):
        for reg, mk in (("interior", "o"), ("edge", "s")):
            g = r[(r.model == m) & (r.region == reg)]
            sc = a.scatter(g.mach, g.alpha_deg, c=g.rmse, cmap=BLUES, vmin=0, vmax=r.rmse.max(), marker=mk, s=42,
                           edgecolor="white", lw=0.6, label=reg)
        a.set(xlabel="Mach", title=style(m)[3])
    ax[0, 0].set_ylabel("Angle of attack, deg")
    h, lab = ax[0, 0].get_legend_handles_labels()
    fig.legend(h, lab, loc="outside lower center", ncols=2, fontsize=8)
    fig.colorbar(sc, ax=ax[0, -1], label="Cp RMSE of the held-out run")
    _save(fig, path)


def worst_section(b, tab, path, model="podgp"):
    """The interior station cut with the largest Cp RMSE of `model` in cross-validation, all models drawn."""
    s_all = tab["sections"]
    s = s_all[(s_all.model == model) & (s_all.stage == "cv") & (s_all.region == "interior")]
    w = s.loc[s.section_rmse.idxmax()]
    k = b.st.etas.index(w.eta)
    x = b.st.x_c[k]
    fig, a = plt.subplots(figsize=(7.2, 4.2), layout="constrained")
    sh = {}
    for m in [q for q in ("nearest", "linear", "tps", "podgp") if q in set(s_all.model)]:
        with np.load(b.oof_path(m, w.fold)) as z:
            i = int(np.flatnonzero(z["case"] == w.case)[0])
            c = b.st.S[k] @ z["mean"][i].astype(float)
            if m == model:
                sd = b.st.S[k] @ z["sd"][i].astype(float)
                a.fill_between(x, c - 1.645 * sd, c + 1.645 * sd, color="#257de0", alpha=0.16, lw=0, label="POD + GP, nominal 90 % band")
        col, ls, _, name = style(m)
        a.plot(x, c, color=col, ls=ls, lw=1.8, label=name)
        sh[name] = M.detect_shocks(x, c, w.mach)
    ref = b.st.S[k] @ np.asarray(b.ds.Y[int(w.case)], float)
    a.plot(x, ref, color=INK, lw=1.4, label="CFD (held out)")
    sh["CFD"] = M.detect_shocks(x, ref, w.mach)
    a.axhline(M.cp_critical(w.mach), color=AXIS, lw=1)
    a.text(0.99, M.cp_critical(w.mach), "critical Cp", ha="right", va="bottom", fontsize=8, color=INK2)
    a.invert_yaxis()
    pos = "; ".join(f"{n} {', '.join(format(q['x_c'], '.2f') for q in sorted(v, key=lambda q: q['x_c'])) or 'none'}" for n, v in sh.items())
    a.set(xlabel=f"x/c (detected shocks: {pos})", ylabel="Cp, upper surface", title=f"Worst interior section of {style(model)[3]} in cross-validation: {w.case_id}, "
          f"M {w.mach:g}, alpha {w.alpha_deg:g} deg, eta {w.eta:g}\nsection RMSE {w.section_rmse:.3f}")
    a.xaxis.label.set_size(8)
    a.legend(fontsize=8)
    _save(fig, path)


def figures(b, res, tab, out):
    plt.rcParams.update(RC)
    st = set(tab["runs"].stage)
    if "cv" in st:
        n_all = float(tab["fits"].query("stage == 'cv'").n_fit_actual.mean())
        if "curve" in set(tab["fits"].stage):
            learning_curve(tab, out / "fig_learning_curve.png", n_all)
        reliability(tab, out / "fig_reliability.png")
        error_map(tab, out / "fig_error_map.png")
        if "podgp" in res:
            worst_section(b, tab, out / "fig_worst_section.png")
    if "modes" in tab:
        modes(tab, out / "fig_modes.png")
    if "test" in st:
        reliability(tab, out / "fig_reliability_test.png", "test")

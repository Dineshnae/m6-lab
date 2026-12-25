"""Figures of a pipeline run, drawn from results.json, the csv tables and stored fields. Colours and markers are those of
m6sur.evalplots: a model keeps its colour, dash and marker in every figure. A dry run is marked in every figure.
The hidden set appears in no figure (RULES.md section 7); its aggregate scores are in the tables."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import regimes as flow  # noqa: E402
from m6sur import conformal  # noqa: E402
from m6sur.data import Dataset  # noqa: E402
from m6sur.evalplots import BLUES, INK, INK2, RC, STYLE  # noqa: E402

LOOK = {**STYLE, "nfield": ("#f47230", (0, (5, 1)), "D", "Neural field")}
SETS = {"cv": ("Cross-validation", "o", INK), "tunnel": ("Tunnel conditions", "D", "white")}
STATIONS = {1: 0.20, 2: 0.44, 3: 0.65, 4: 0.80, 5: 0.90, 6: 0.96, 7: 0.99}


def save(p, fig, name, title, note=""):
    mark = "" if p.real else "DRY RUN, not a result.  "
    fig.suptitle(mark + title + (f"\n{note}" if note else ""), x=0.01, ha="left", fontsize=10)
    fig.savefig(p.out / "figures" / f"{name}.png", bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)


def sets_of(r):
    """{set: {model: numbers}} for the public sets that have been scored."""
    return {"cv": r["cv"]["models"], **{k: v["models"] for k, v in (r.get("test") or {}).items() if k in SETS}}


def dots(ax, y, values, off):
    """One marker per set on a row, slightly apart so that equal values stay visible."""
    for (k, v), d in zip(values.items(), off):
        if v is not None:
            _, mk, face = SETS[k]
            ax.plot(v, y + d, mk, ms=7, mfc=face, mec=INK, mew=1.2, clip_on=False, zorder=3)


def set_legend(fig, names, ncols=3):
    h = [plt.Line2D([], [], ls="", marker=SETS[k][1], ms=7, mfc=SETS[k][2], mec=INK, mew=1.2, label=SETS[k][0]) for k in names]
    fig.legend(handles=h, loc="outside lower center", ncols=ncols, fontsize=8)


def models(p, r):
    s = sets_of(r)
    names = [m for m in ("nearest", "idw", "linear", "tps", "podgp", "nfield") if m in s["cv"]]
    cols = [("Cp RMSE, whole wing", lambda v: v["field"]["all"]["rmse"]), ("Shock-position error, % chord\n(missed shock = 10)", lambda v: v["field"]["all"]["shock_score_pct"]),
            ("CL, mean absolute error", lambda v: v["loads"]["all"]["CL"]["mae"]), ("CD, mean absolute error, counts", lambda v: 1e4 * v["loads"]["all"]["CD"]["mae"])]
    fig, ax = plt.subplots(1, 4, figsize=(11, 0.42 * len(names) + 1.7), sharey=True, layout="constrained")
    for a, (title, get) in zip(ax, cols):
        for y, m in enumerate(names):
            dots(a, y, {k: get(v[m]) for k, v in s.items()}, (-0.1, 0.1))
        a.set(title=title, xlim=(0, None), yticks=range(len(names)), yticklabels=[LOOK[m][3] + (" (selected)" if m == r["selection"]["selected"] else "") for m in names], ylim=(-0.6, len(names) - 0.4))
        a.grid(axis="y", visible=False)
    set_legend(fig, s)
    save(p, fig, "models", "Errors of all models on the same runs (lower is better)", "The neural field uses the load model of POD + GP." if "nfield" in names else "")


def learning_curve(p, r, key):
    c = r["curve"].get(key)
    if not c:
        return
    x_of = lambda d: d["n_fit"] if d["n_fit"] != "all" else d["n_fit_largest"]
    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.5), layout="constrained")
    for a, (k, title, f) in zip(ax, (("rmse", "Cp RMSE", 1), ("shock_score_pct", "Shock-position error, % chord (missed shock = 10)", 1), ("mae_CD", "CD, mean absolute error, counts", 1e4))):
        for m, rows in c.items():
            if k == "mae_CD" and m == "nfield":
                continue
            col, ls, mk, name = LOOK[m]
            a.plot([x_of(d) for d in rows], [np.nan if d.get(k) is None else f * d[k] for d in rows], color=col, ls=ls, marker=mk, ms=5.5, lw=1.8, label=name)
        a.set(title=title, xlabel="Training runs (first points of the design)", ylim=(0, None), xticks=sorted({x_of(d) for d in next(iter(c.values()))}))
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="outside lower center", ncols=6, fontsize=8)
    what = {"cv": "the held-out folds", "tunnel": "the tunnel-condition runs"}[key]
    save(p, fig, f"learning_curve_{key}", f"Learning curve on {what}")


def regions(p, r):
    s, m = sets_of(r), r["selection"]["selected"]
    get = lambda v: {"whole wing": v["rmse"], **v["regions"], "within 0.05 chord of a shock*": v["rmse_near_shocks"], "away from shocks*": v["rmse_away_from_shocks"]}
    rows = list(get(s["cv"][m]["field"]["all"]))
    fig, a = plt.subplots(figsize=(6.6, 0.3 * len(rows) + 1.6), layout="constrained")
    for y, k in enumerate(rows[::-1]):
        dots(a, y, {n: get(v[m]["field"]["all"])[k] for n, v in s.items()}, (-0.11, 0.11))
    a.set(yticks=range(len(rows)), yticklabels=rows[::-1], xlim=(0, None), xlabel="Cp RMSE", ylim=(-0.6, len(rows) - 0.4))
    a.grid(axis="y", visible=False)
    set_legend(fig, s)
    save(p, fig, "regions", f"Error by region, selected model: {LOOK[m][3]}", "Area-weighted. * upper surface at the seven stations")


def stations(p, r):
    s = sets_of(r)
    fig, ax = plt.subplots(1, len(s), figsize=(4.6 * len(s) + 0.6, 3.4), sharey=True, layout="constrained", squeeze=False)
    for a, (k, v) in zip(ax[0], s.items()):
        for m, q in v.items():
            if m in ("idw", "nearest"):
                continue
            col, ls, mk, name = LOOK[m]
            a.plot(range(len(q["stations"])), [np.nan if d["shock_score_pct"] is None else d["shock_score_pct"] for d in q["stations"]], color=col, ls=ls, marker=mk, ms=5.5, lw=1.8, label=name)
        a.set(title=SETS[k][0], xticks=range(7), xticklabels=[f"{e:.2f}" for e in STATIONS.values()], xlabel="Span station, y / semispan", ylim=(0, None))
    ax[0][0].set_ylabel("% chord (missed shock = 10)")
    fig.legend(*ax[0][0].get_legend_handles_labels(), loc="outside lower center", ncols=4, fontsize=8)
    save(p, fig, "shock_by_station", "Shock-position error by span station", "Stations 0.96 and 0.99 lie where the tip grid affects the CFD itself.")


def coverage(p, r):
    """Share of the wing area inside the 90 % band, one point per run."""
    m, w = p.selected, p.ds.weights / p.ds.weights.sum()
    cal = p.cal[m]
    share = lambda Y, mean, sd: 100 * ((conformal.standardized(Y, mean, sd, cal["floor"]) <= cal["pointwise"]["0.9"]) @ w)
    pts = {"cv": (p.X[:, 0], share(p.Y, *p.oof[m]))}
    if "tunnel" in (r.get("test") or {}):
        ds = Dataset(p.dataset)
        with np.load(p.work / "tunnel_fields.npz") as z:
            pts["tunnel"] = (ds.X[z["index"], 0], share(np.asarray(ds.Y[z["index"]]), z["mean"], z["sd"]))
    fig, a = plt.subplots(figsize=(6.6, 4.0), layout="constrained")
    a.axhline(90, color=INK2, lw=1.2, dashes=(5, 3), zorder=1)
    a.annotate("claimed: 90 % on average", (0.01, 90), xycoords=("axes fraction", "data"), xytext=(0, -11), textcoords="offset points", fontsize=8, color=INK2)
    for k, (x, y) in pts.items():
        a.plot(x, y, SETS[k][1], ms=7, mfc=SETS[k][2], mec=INK, mew=1.2)
    a.set(xlabel="Mach number", ylabel="Wing area inside the band, %", ylim=(min(80, min(y.min() for _, y in pts.values()) - 3), 101))
    set_legend(fig, pts)
    note = "Cross-validation runs were used to set the width."
    if "tunnel" in pts:
        q = r["test"]["tunnel"]["models"][m]["coverage"]["all"]["whole_field"]["0.9"]
        note += f" Mean at tunnel conditions {pts['tunnel'][1].mean():.1f} %.\nWhole wing inside the 90 % whole-field band: {q['hits']} of {q['n']} tunnel-condition runs."
    save(p, fig, "coverage", f"The 90 % band, one point per run, {LOOK[m][3]}", note)


def error_map(p, r):
    m = r["selection"]["selected"]
    t = pd.read_csv(p.out / "tables/cv_runs.csv")
    t = t[t.model == m]
    f = p.out / "tables/tunnel_runs.csv"
    u = pd.read_csv(f) if "tunnel" in (r.get("test") or {}) and f.exists() else t[:0]
    u = u[u.model == m]
    fig, a = plt.subplots(figsize=(6.6, 4.4), layout="constrained")
    H = np.array(r["envelope"]["polygon"] + r["envelope"]["polygon"][:1])
    a.plot(H[:, 0], H[:, 1], color=INK2, lw=1)
    top = max(t.rmse.max(), u.rmse.max() if len(u) else 0)
    for d, mk, size in ((t, "o", 64), (u, "D", 58)):
        im = a.scatter(d.mach, d.alpha_deg, c=d.rmse, cmap=BLUES, vmin=0, vmax=top, marker=mk, s=size, edgecolors="white", linewidths=1.2, zorder=3)
    left = pd.read_csv(p.dataset / "excluded.csv")
    left = left[left.status != "pending"]
    if len(left):
        a.plot(left.mach, left.alpha_deg, "x", color=INK, ms=7, mew=1.5)
    h = [plt.Line2D([], [], ls="", marker=mk, ms=7, color="#257de0", label=n) for mk, n in (("o", "Training run, predicted out of fold"), ("D", "Tunnel-condition run"))[:1 + bool(len(u))]]
    h += [plt.Line2D([], [], ls="", marker="x", ms=7, mew=1.5, color=INK, label="Left out")] if len(left) else []
    fig.legend(handles=h, loc="outside lower center", ncols=3, fontsize=8)
    fig.colorbar(im, ax=a, label="Cp RMSE of the run", shrink=0.9)
    a.set(xlabel="Mach number", ylabel="Angle of attack, deg")
    worst = [(where, d.loc[d.rmse.idxmax()]) for d, where in ((t, "training run"), (u, "tunnel-condition run")) if len(d)]
    for _, w in worst:
        a.plot(w.mach, w.alpha_deg, "o", ms=15, mfc="none", mec=INK, mew=1.2, zorder=4)
    save(p, fig, "error_map", f"Error over the envelope, selected model: {LOOK[m][3]}", "Line: convex hull of the training runs\nRings: worst " + " and worst ".join(f"{n} ({w.rmse:.3f})" for n, w in worst))


def regimes(p, r):
    """Left: where in the envelope the flow separates behind the leading edge. Right: what that does to the error near the nose."""
    m, q = r["selection"]["selected"], flow.table(p)
    flow.write(q, p.out / "tables/regimes.csv")
    s = flow.summary(q)
    if not s:
        return
    groups = [([d for d in q if d["separated"]], "D", LOOK["nfield"][0], "Separated behind the leading edge"), ([d for d in q if not d["separated"]], "o", LOOK["podgp"][0], "Not separated there")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.6, 4.0), layout="constrained")
    H = np.array(r["envelope"]["polygon"] + r["envelope"]["polygon"][:1])
    a.plot(H[:, 0], H[:, 1], color=INK2, lw=1)
    for d, mk, col, name in groups:
        a.plot([k["mach"] for k in d], [k["alpha_deg"] for k in d], ls="", marker=mk, ms=8, mfc=col, mec="white", mew=1, label=name, zorder=3)
        b.plot([100 * k["reversed_share"] for k in d], [k["rmse_nose"] for k in d], ls="", marker=mk, ms=8, mfc=col, mec="white", mew=1, zorder=3)
    a.set(title="The training runs", xlabel="Mach number", ylabel="Angle of attack, deg")
    b.axvline(s["limit_pct"], color=INK2, lw=1, ls=":")
    b.set(title="Error near the nose, each run predicted without it", xlabel=f"Reversed flow, % of the area between {s['patch_pct']} % chord", ylabel=f"Cp RMSE in front of {s['nose_pct']} % chord", ylim=(0, None))
    for k in sorted((k for k in q if k["separated"]), key=lambda k: -k["rmse_nose"])[:3]:
        b.annotate(f"Mach {k['mach']:.3f}, {k['alpha_deg']:.1f}°", (100 * k["reversed_share"], k["rmse_nose"]), xytext=(8, 5), textcoords="offset points", fontsize=8, color=INK2)
    b.set_xlim(None, b.get_xlim()[1] * 1.25)
    b.set_ylim(0, b.get_ylim()[1] * 1.06)
    fig.legend(loc="outside lower center", ncols=2, fontsize=8)
    save(p, fig, "regimes", f"Where the flow separates, the error near the nose grows: {LOOK[m][3]}", f"Upper surface between {s['span']} of the semispan. Dotted line: a run counts as separated from {s['limit_pct']:.0f} % on")


def loads(p, r):
    m = r["selection"]["selected"]
    t = pd.read_csv(p.out / "tables/cv_loads.csv")
    f = p.out / "tables/tunnel_loads.csv"
    parts = {"cv": t, **({"tunnel": pd.read_csv(f)} if "tunnel" in (r.get("test") or {}) and f.exists() else {})}
    alpha = {q["case_id"]: float(q["alpha_deg"]) for q in Dataset(p.dataset).rows}
    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.2), layout="constrained")
    for a, (n, title, k) in zip(ax, (("CL", "CL", 1), ("CD", "CD, counts", 1e4), ("CMy", "CMy", 1))):
        a.axhline(0, color=INK2, lw=1)
        for s, d in parts.items():
            d = d[(d.model == m) & (d.kind == "direct") & (d.load == n)]
            a.plot([alpha[c] for c in d.case_id], k * d.error, ls="", marker=SETS[s][1], ms=6, mfc=SETS[s][2], mec=INK, mew=1.1)
        a.set(title=f"{title}: surrogate minus CFD", xlabel="Angle of attack, deg")
    set_legend(fig, parts)
    save(p, fig, "loads", "Errors of the predicted loads, one point per run")


def sections(p, ds, i, mean, sd, name, title, taps=None):
    """Cp along the chord at the seven stations: CFD, surrogate with its 90 % band, measured values."""
    m = p.selected
    col, _, _, label = LOOK[m]
    half = p.cal[m]["pointwise"]["0.9"] * conformal.scale(sd, p.cal[m]["floor"])
    fig, ax = plt.subplots(2, 4, figsize=(11.5, 5.6), layout="constrained")
    for a, eta, k in zip(ax.flat, STATIONS.values(), STATIONS):
        c, q, h = (ds.section(F, eta) for F in (np.asarray(ds.Y[i]), mean, half))
        for up in (True, False):
            g = np.flatnonzero(c["upper"] == up)
            g = g[np.argsort(c["x_c"][g])]
            x = c["x_c"][g]
            a.fill_between(x, q["value"][g] - h["value"][g], q["value"][g] + h["value"][g], color=col, alpha=0.18, lw=0, label="90 % band of the surrogate" if up else None)
            a.plot(x, c["value"][g], color=INK, lw=1.3, label="CFD, grid g2" if up else None)
            a.plot(x, q["value"][g], color=col, lw=1.8, dashes=(5, 1.5), label=label if up else None)
        if taps is not None:
            t = taps[taps.section == k]
            a.plot(t.x_c_sharp, t.cp, "o", ms=3.8, mfc="white", mec=INK2, mew=0.9, label="Tunnel, AR-138", zorder=4)
        a.set_title(f"Station {k}, y / semispan {eta:.2f}")
        a.invert_yaxis()
    for a in ax[:, 0]:
        a.set_ylabel("Cp")
    for a in ax.flat[3:7]:
        a.set_xlabel("x / chord")
    ax.flat[7].axis("off")
    ax.flat[7].legend(*ax.flat[0].get_legend_handles_labels(), loc="center left", fontsize=9)
    save(p, fig, name, title)


def draw(p):
    r = p.result
    with plt.rc_context(RC):
        models(p, r)
        for k in ("cv", "tunnel"):
            learning_curve(p, r, k)
        regions(p, r)
        stations(p, r)
        coverage(p, r)
        error_map(p, r)
        regimes(p, r)
        loads(p, r)
        m = p.selected
        rm = [np.sqrt(((p.oof[m][0][i] - p.Y[i]) ** 2) @ (p.ds.weights / p.ds.weights.sum())) for i in range(len(p.X))]
        i = int(np.argmax(rm))
        sections(p, p.ds, i, p.oof[m][0][i], p.oof[m][1][i], "worst_training_run",
                 f"Worst training run, predicted out of fold: Mach {p.X[i, 0]:.4f}, alpha {p.X[i, 1]:.2f} deg, Cp RMSE {rm[i]:.4f}")
        if "tunnel" not in (r.get("test") or {}):
            return
        ds, taps = Dataset(p.dataset), pd.read_csv(p.out / "tables/tunnel_taps.csv")
        with np.load(p.work / "tunnel_fields.npz") as z:
            index, mean, sd = z["index"], z["mean"], z["sd"]
        per = {q["case_id"]: q["rmse"] for q in r["test"]["tunnel"]["runs"]}
        order = sorted(range(len(index)), key=lambda k: -per[ds.case_ids[index[k]]])
        test = lambda k: int(ds.rows[index[k]]["test"])
        for k, name, what in [(order[0], "worst_tunnel_test", "Worst tunnel test"), *((k, "test_2308", "Reference case") for k in order if test(k) == 2308)]:
            j = index[k]
            sections(p, ds, j, mean[k], sd[k], name, f"{what}: test {test(k)}, Mach {ds.X[j, 0]:.4f}, alpha {ds.X[j, 1]:.2f} deg, surrogate minus CFD Cp RMSE {per[ds.case_ids[j]]:.4f}"
                     + ("" if p.real else "\nStand-in run: the taps belong to another condition"),
                     taps[taps.test == test(k)])

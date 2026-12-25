"""Collect the finished cases into results.json and draw the figures.

Usage: python summarise.py <ref dir: data/raw/ref_tmr_flatplate> <out json> <figure dir> <case_dir> [<case_dir> ...]
Cases must have been processed with post.py. Give them from coarse to fine.
"unconverged=<case_dir>" and "check=<case_dir>" list a run in results.json without using it for figures or the verdict.
"""
import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import fp_lib as fp

INK, INK2, GRID = "#191919", "#666666", "#e4e4e4"
COL = {"HiSA": "#257de0", "CFL3D": "#f47230", "FUN3D": "#00b894"}
MARK = {"HiSA": "o", "CFL3D": "s", "FUN3D": "^"}


def zones(path):
    """Tecplot ASCII point data: {zone title: array}."""
    out, name = {}, None
    for ln in Path(path).read_text().splitlines():
        m = re.search(r'zone.*t\s*=\s*"([^"]*)"', ln, re.I)
        if m:
            name = " ".join(m.group(1).split())
            out[name] = []
        elif name and re.match(r"\s*[-+.\d]", ln):
            out[name].append([float(v) for v in ln.split()])
    return {k: np.array(v) for k, v in out.items()}


def three_grid(f1, f2, f3, r=2.0):
    """Celik et al. 2008 with constant r. f1 is the finest."""
    e21, e32 = f2 - f1, f3 - f2
    d = dict(e21=e21, e32=e32, monotone=bool(e21 * e32 > 0))
    if e21 != 0 and e32 / e21 > 1:
        p = np.log(e32 / e21) / np.log(r)
        d.update(observed_order=float(p), extrapolated=float(f1 + (f1 - f2) / (r**p - 1)),
                 gci_fine_percent=float(125 * abs(e21 / f1) / (r**p - 1)))
    return {k: (float(v) if not isinstance(v, bool) else v) for k, v in d.items()}


def style(ax):
    ax.grid(True, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelcolor=INK)


def main(ref, out, figs, *cases):
    ref, figs = Path(ref) / "sa", Path(figs)
    figs.mkdir(parents=True, exist_ok=True)
    extra = [c.split("=", 1) for c in cases if "=" in c]
    cases = [c for c in cases if "=" not in c]
    P = [json.loads((Path(c) / "post.json").read_text()) for c in cases]
    S = [json.loads((Path(c) / "case_settings.json").read_text()) for c in cases]
    Z = [np.load(Path(c) / "post.npz") for c in cases]
    cfr, cdr = zones(ref / "cf_convergence.dat"), zones(ref / "drag_convergence.dat")
    pick = lambda z, n: float(z[np.argmin(abs(z[:, 0] - n)), 3])
    rows = []
    for p, s in zip(P, S):
        n = p["cells"]
        r = dict(p, settings=s["tokens"], template_sha256=s["template_sha256"], init=s["init"], h=n**-0.5)
        r["nasa_same_grid"] = {c: dict(cf=pick(cfr[c], n), CD=pick(cdr[c], n)) for c in cfr}
        r["diff_percent_same_grid"] = {c: dict(cf=100 * (p["cf_wss"] / v["cf"] - 1), CD=100 * (p["CD"] / v["CD"] - 1))
                                       for c, v in r["nasa_same_grid"].items()}
        r["diff_percent_nasa_finest"] = {c: dict(cf=100 * (p["cf_wss"] / pick(cfr[c], 208896) - 1),
                                                 CD=100 * (p["CD"] / pick(cdr[c], 208896) - 1)) for c in cfr}
        rows.append(r)
    f = rows[-1]
    worst = max(abs(f["diff_percent_same_grid"][c]["cf"]) for c in cfr)
    worst_f = max(abs(f["diff_percent_nasa_finest"][c]["cf"]) for c in cfr)
    res = dict(
        case="NASA TMR 2D zero pressure gradient flat plate, SA", conditions=fp.conditions(), x_station=fp.X_REF,
        reference_files=["sa/cf_convergence.dat", "sa/drag_convergence.dat", "sa/flatplate_u+y+.dat", "sa/mut_0.97.dat", "sa/cf_plate.dat"],
        nasa_finest={c: dict(cf=pick(cfr[c], 208896), CD=pick(cdr[c], 208896)) for c in cfr},
        target_V1=dict(statement="Cf at x = 0.97 within 2 % of the NASA reference on the finest grid run", grid=f["grid"],
                       largest_difference_percent_same_grid=worst, largest_difference_percent_nasa_finest_grid=worst_f,
                       met=bool(max(worst, worst_f) <= 2.0)),
        runs=rows)
    load = lambda c: dict(json.loads((Path(c) / "post.json").read_text()), settings=json.loads((Path(c) / "case_settings.json").read_text())["tokens"])
    res["unconverged_runs_not_used"] = [load(c) for k, c in extra if k == "unconverged"]
    res["setting_checks"] = [load(c) for k, c in extra if k == "check"]
    if len(rows) >= 3:
        res["three_finest_grids"] = {k: three_grid(*[r[k] for r in rows[:-4:-1]]) for k in ("cf_wss", "CD")}
        res["three_finest_grids_nasa"] = {c: dict(cf=three_grid(*cfr[c][:3, 3]), CD=three_grid(*cdr[c][:3, 3])) for c in cfr}

    # profile numbers against CFL3D's finest grid
    up = zones(ref / "flatplate_u+y+.dat")
    kp = next(k for k in up if "0.97" in k)
    yr, ur = 10 ** up[kp][:, 0], up[kp][:, 1]
    z = Z[-1]
    m = (z["yplus"] > yr[0]) & (z["yplus"] < 2000)
    d = z["uplus"][m] / np.interp(np.log(z["yplus"][m]), np.log(yr), ur) - 1
    lg = (z["yplus"] > 50) & (z["yplus"] < 500)
    loglaw = np.log(z["yplus"]) / 0.41 + 5.0
    mr = zones(ref / "mut_0.97.dat")
    res["profile"] = dict(grid=f["grid"], u_plus_vs_cfl3d_finest_max_percent=float(100 * np.max(abs(d))),
                          u_plus_minus_loglaw_50_500=dict(min=float((z["uplus"] - loglaw)[lg].min()), max=float((z["uplus"] - loglaw)[lg].max())),
                          max_mut_over_mu_inf=dict(HiSA=float(z["mut"].max()), **{k: float(v[:, 2].max()) for k, v in mr.items()}))
    Path(out).write_text(json.dumps(res, indent=1) + "\n", newline="\n")

    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans", "text.color": INK, "axes.labelcolor": INK, "axes.titlesize": 10.5})
    # 1. grid convergence
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 4.1))
    h = [1e3 * r["h"] for r in rows]
    for ax, zr, key, t in ((axs[0], cfr, "cf_wss", "Skin friction coefficient at x = 0.97 m"), (axs[1], cdr, "CD", "Plate drag coefficient")):
        ax.plot(h, [1e3 * r[key] for r in rows], "-o", color=COL["HiSA"], lw=2, ms=7, mec="white", label="HiSA, this work", zorder=4)
        for c in cfr:
            ax.plot(1e3 * zr[c][:, 0] ** -0.5, 1e3 * zr[c][:, 3], "-" + MARK[c], color=COL[c], lw=2, ms=7, mec="white", label=f"{c}, NASA")
        ax.set(title=t, xlabel="h = N$^{-1/2}$  [10$^{-3}$], finer grids to the left", ylabel=("C$_f$" if key == "cf_wss" else "C$_D$") + "  [10$^{-3}$]")
        ax.set_xlim(0, 37)
        style(ax)
    axs[0].legend(frameon=False, loc="best")
    fig.suptitle("NASA flat plate, SA model: approach to the grid limit", x=0.01, ha="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(figs / "verif_flatplate_convergence.png", dpi=180)

    # 2. profile in wall units, eddy viscosity
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 4.3), width_ratios=[1.35, 1])
    ax = axs[0]
    ax.semilogx(yr, ur, color=COL["CFL3D"], lw=4.5, alpha=0.55, label="CFL3D, NASA, 545x385")
    ax.semilogx(z["yplus"], z["uplus"], color=COL["HiSA"], lw=1.8, label=f"HiSA, {f['grid']}")
    yy = np.array([12.0, 3000.0])
    ax.semilogx(yy, np.log(yy) / 0.41 + 5, "--", color=INK2, lw=1.2, label="log law, ln(y$^+$)/0.41 + 5.0")
    yv = np.logspace(-1, np.log10(15), 50)
    ax.semilogx(yv, yv, ":", color=INK2, lw=1.4, label="u$^+$ = y$^+$")
    ax.set(xlim=(0.1, 2e4), ylim=(0, 30), xlabel="y$^+$", ylabel="u$^+$", title="Velocity profile at x = 0.97 m")
    ax.legend(frameon=False, loc="upper left")
    style(ax)
    ax = axs[1]
    for k, v in mr.items():
        if k in COL:
            ax.plot(v[:, 2], 1e3 * v[:, 1], color=COL[k], lw=4.5 if k == "CFL3D" else 1.8, alpha=0.55 if k == "CFL3D" else 1, ls="-" if k == "CFL3D" else "--", label=f"{k}, NASA, 545x385")
    ax.plot(z["mut"], 1e3 * z["z"], color=COL["HiSA"], lw=1.8, label=f"HiSA, {f['grid']}")
    ax.set(ylim=(0, 25), xlabel="eddy viscosity / free-stream viscosity", ylabel="distance from plate  [mm]", title="Eddy viscosity at x = 0.97 m")
    ax.set_xlim(left=0)
    ax.legend(frameon=False, loc="upper right", fontsize=8.5)
    style(ax)
    fig.tight_layout()
    fig.savefig(figs / "verif_flatplate_profile.png", dpi=180)

    # 3. skin friction along the plate
    cp = zones(ref / "cf_plate.dat")
    fig, ax = plt.subplots(figsize=(7.2, 4.1))
    for k in ("CFL3D", "FUN3D"):
        kk = next(q for q in cp if k in q)
        ax.plot(cp[kk][:, 0], 1e3 * cp[kk][:, 1], color=COL[k], lw=4.5 if k == "CFL3D" else 1.8, alpha=0.55 if k == "CFL3D" else 1, ls="-" if k == "CFL3D" else "--", label=f"{k}, NASA, 545x385")
    ax.plot(z["x"], 1e3 * z["cf"], color=COL["HiSA"], lw=1.8, label=f"HiSA, {f['grid']}")
    ax.axvline(fp.X_REF, color=INK2, lw=1, ls=":")
    ax.text(fp.X_REF + 0.015, 5.6, "x = 0.97", color=INK2)
    ax.set(xlim=(0, 2), ylim=(2, 6), xlabel="x from the leading edge  [m]", ylabel="C$_f$  [10$^{-3}$]", title="Skin friction along the plate")
    ax.legend(frameon=False)
    style(ax)
    fig.tight_layout()
    fig.savefig(figs / "verif_flatplate_cf.png", dpi=180)
    print(json.dumps({k: v for k, v in res.items() if k != "runs"}, indent=1))
    for r in rows:
        print(r["grid"], "%.4e %.4e" % (r["cf_wss"], r["CD"]), r["diff_percent_same_grid"], r["residual_drop_orders"], r["CD_rel_change_last_1000"])


if __name__ == "__main__":
    main(*sys.argv[1:])

"""Figures. Colour marks the source, line style and marker fill mark the surface.

Solid line / filled circle = upper, dashed line / open square = lower, in every Cp figure.
Palette: blue, orange, aqua in fixed order (checked for colour-vision deficiency), greys for text.
"""
from __future__ import annotations

import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from . import ref  # noqa: E402

SERIES = ("#257de0", "#f47230", "#00b894")
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
STYLE = {"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
         "ytick.color": INK2, "text.color": INK, "axes.grid": True, "grid.color": GRID,
         "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
         "axes.axisbelow": True, "figure.facecolor": "white", "savefig.dpi": 160,
         "legend.frameon": False}


def _save(fig, path):
    if path:
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
    return fig


def cp_stations(curves, taps=None, mach=None, title="", path=None, cp_err=ref.DCP_EXP, note=""):
    """Cp at the seven stations, -Cp upward.

    curves: list of (label, table) with columns section, x_c (sharp chord), surface, cp; at most three
    are coloured series. A label starting with 'NASA' is drawn in grey. taps: one test from exp.*.
    """
    with plt.rc_context(STYLE):
        fig, axs = plt.subplots(2, 4, figsize=(13, 6.6), sharex=True, sharey=True)
        axs = axs.ravel()
        handles, n = [], 0
        for label, tab in curves:
            nasa = label.startswith("NASA")
            col = "#8a8a8a" if nasa else SERIES[n]
            n += not nasa
            lw = 1.2 if nasa else 1.8
            handles.append(Line2D([], [], color=col, lw=lw, label=label))
            for k, ax in zip(ref.STATIONS, axs):
                for sf, ls in (("upper", "-"), ("lower", (0, (4, 2)))):
                    d = tab[(tab.section == k) & (tab.surface == sf)].sort_values("x_c")
                    ax.plot(d.x_c, d.cp, color=col, lw=lw, ls=ls, zorder=2 if nasa else 3)
        handles += [Line2D([], [], color=INK2, lw=1.5, label="upper surface (solid)"),
                    Line2D([], [], color=INK2, lw=1.5, ls=(0, (4, 2)), label="lower surface (dashed)")]
        if taps is not None:
            mk = dict(ls="none", color=INK, ms=4, elinewidth=0.8, zorder=4)
            for k, ax in zip(ref.STATIONS, axs):
                for sf, m, fc in (("upper", "o", INK), ("lower", "s", "white")):
                    d = taps[(taps.section == k) & (taps.surface == sf)]
                    ax.errorbar(d.x_c_sharp, d.cp, yerr=cp_err, marker=m, mfc=fc, **mk)
                d = taps[(taps.section == k) & (taps.flag == "suspect_tap")]
                ax.plot(d.x_c_sharp, d.cp, ls="none", marker="o", ms=10, mfc="none", mec=INK2, zorder=5)
            t = int(taps.test.iloc[0])
            handles += [Line2D([], [], color=INK, marker="o", ls="none", ms=5, label=f"test {t}, upper"),
                        Line2D([], [], color=INK, marker="s", mfc="white", ls="none", ms=5,
                               label=f"test {t}, lower"),
                        Line2D([], [], color=INK2, marker="o", mfc="none", ls="none", ms=10,
                               label="flagged tap")]
        for (k, eta), ax in zip(ref.STATIONS.items(), axs):
            ax.set_title(f"Station {k}, y/b = {eta:.2f}", fontsize=9, loc="left")
            if mach:
                ax.axhline(ref.cp_critical(mach), color=INK2, lw=0.8, ls=":")
        if mach:
            handles.append(Line2D([], [], color=INK2, lw=0.8, ls=":", label="critical Cp"))
        axs[0].invert_yaxis()
        axs[0].set_xlim(-0.02, 1.02)
        for ax in axs[[0, 4]]:
            ax.set_ylabel("Cp (negative upward)")
        for ax in axs[3:7]:
            ax.set_xlabel("x/c (local sharp-edge chord)")
            ax.tick_params(labelbottom=True)
        axs[7].axis("off")
        axs[7].legend(handles=handles, loc="center left", labelcolor=INK)
        if note:
            fig.text(0.01, -0.01, textwrap.fill(note, 170), fontsize=8, color=INK2, va="top")
        if title:
            fig.suptitle(title, x=0.01, ha="left", fontsize=11)
        fig.tight_layout()
        return _save(fig, path)


def history(df, path=None, title="", window=0.2):
    """Residuals, and each coefficient in its own panel (one axis each). Final window shaded."""
    res = [c for c in df if c.startswith(("res_", "rms"))]
    coef = [c for c in ("CL", "CD", "CMy") if c in df]
    n = bool(res) + len(coef)
    if n == 0:
        raise ValueError("history has neither residuals nor coefficients")
    with plt.rc_context(STYLE):
        fig, axs = plt.subplots(n, 1, figsize=(8, 2.1 * n + 0.6), sharex=True, squeeze=False)
        axs = list(axs[:, 0])
        it = df.iteration.to_numpy(float)
        if res:
            ax = axs.pop(0)
            # one hue, different dashes: residual names matter less than their common trend
            dashes = ["-", "--", ":", "-.", (0, (6, 1, 1, 1)), (0, (1, 3)), (0, (8, 3))]
            for i, c in enumerate(res):
                y = df[c].to_numpy(float)
                y = 10.0**y if c.startswith("rms") else y
                ax.semilogy(it, y, ls=dashes[i % len(dashes)], color=SERIES[0], lw=1.1, label=c)
            ax.set_ylabel("residual")
            ax.legend(fontsize=7, ncol=4, loc="upper right")
        for ax, c in zip(axs, coef):
            ax.plot(it, df[c], color=SERIES[0], lw=1.4)
            ax.set_ylabel(c)
            y = df[c].to_numpy(float)
            tail = y[len(y) // 3:]
            pad = 0.1 * np.ptp(tail) + 1e-6 * abs(tail[-1]) + 1e-12
            ax.set_ylim(tail.min() - pad, tail.max() + pad)      # start-up transient is cut off
            ax.axvspan(it[-max(10, int(round(window * len(y))))], it[-1], color=GRID, zorder=0, lw=0)
        (axs or [ax])[-1].set_xlabel("iteration (shaded: window used for the iterative uncertainty)")
        if title:
            fig.suptitle(title, x=0.01, ha="left", fontsize=11)
        fig.tight_layout()
        return _save(fig, path)


def grid_convergence(n_cells, values, labels=None, path=None, title="", eh=None, reference=None,
                     ylabel=""):
    """One coefficient against N^(-2/3) (drag-workshop style). Finest grid first.

    eh: result of vv.eca_hoekstra, adds the fit, its limit and U on the finest grid.
    reference: (label, low, high) band, for example NASA's finest-grid range.
    """
    from . import vv

    N, y = np.asarray(n_cells, float), np.asarray(values, float)
    X = N ** (-2 / 3)
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.4, 4.2))
        scale = 1e4
        x0 = np.linspace(0, X.max() * 1.05, 200)
        if reference:
            ax.axhspan(reference[1], reference[2], color="#c9c9c9", lw=0, label=reference[0])
        dpw = vv.dpw_extrapolate(y, N)
        ax.plot(x0 * scale, dpw["line"] + dpw["slope"] * x0, color=INK2, lw=1.2, ls="--",
                label="straight line in N^(-2/3), all grids")
        if eh is not None and eh.get("exps"):
            hh = np.sqrt(x0 / X[0])
            fit = eh["f0"] + sum(c * hh**e for c, e in zip(eh["coeffs"], eh["exps"]))
            name = f"p = {eh['p']:.2f}" if eh["est"] == "RE" else f"no usable p, terms h^{eh['est']}"
            if eh["est"] == "RE" and not eh["reliable_order"]:
                name += ", order not reliable"
            ax.plot(x0 * scale, fit, color=SERIES[1], lw=1.6, label=f"Eca-Hoekstra fit ({name})")
            ax.errorbar([X[0] * scale], [y[0]], yerr=[eh["U"][0]], color=SERIES[0], capsize=4, lw=1.4,
                        label=f"U on finest grid (Fs {eh['Fs']:g})")
        ax.plot(X * scale, y, "o", color=SERIES[0], ms=8, mec="white", mew=1.5, zorder=5, label="computed")
        for i, (a, b) in enumerate(zip(X, y)):
            t = labels[i] if labels else f"{N[i] / 1e6:.2f} M"
            ax.annotate(t, (a * scale, b), textcoords="offset points", xytext=(8, 6), color=INK, fontsize=8)
        ax.set_xlim(0, None)
        ax.set_xlabel("N^(-2/3) x 10^4  (finer grids to the left)")
        ax.set_ylabel(ylabel)
        ax.legend(fontsize=8)
        if title:
            ax.set_title(textwrap.fill(title, 80), loc="left", fontsize=10)
        fig.tight_layout()
        return _save(fig, path)

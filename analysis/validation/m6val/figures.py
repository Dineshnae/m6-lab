"""Figures of the validation report: SVG for print and the web, PNG for quick viewing.

Rules (dataviz skill): one message per figure; colour marks the source and nothing else (blue: HiSA on G3 or the only
series, orange: HiSA on G2, aqua: SU2; NASA's codes and every reference line are grey); at most three hues per panel;
tunnel data in ink; text in ink, never in a series colour; one y-axis; a legend whenever there are two series.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from m6lab import post, ref  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

from .rules import ANCHOR_TEST, EXPECTED_POOR, LIM, SWEEP_GRID  # noqa: E402
from .scenarios import QUESTION, SHOWN  # noqa: E402
from .trailing import at_least  # noqa: E402
from .validate import AT_ANCHOR, HALF, SECOND, curve_at_taps  # noqa: E402
from .verify import NASA  # noqa: E402

AT_NASA = f"Mach {NASA['mach']:g}"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, AXIS, REF, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#8a8a8a", "#ffffff"
SEQ = LinearSegmentedColormap.from_list("blue", ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"])
STYLE = {"font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
         "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK, "axes.grid": True,
         "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
         "figure.facecolor": SURFACE, "savefig.facecolor": SURFACE, "legend.frameon": False, "axes.linewidth": 0.8, "xtick.major.width": 0.6,
         "ytick.major.width": 0.6, "svg.fonttype": "path"}


class Skip(Exception):
    """A figure whose data does not exist yet; the message is printed in its place in the report."""


def draw_all(J, mem, folder, rel="figures", dev=None):
    """Draws every figure it can. Returns the entries for validation.json."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for name, title, fn in FIGURES:
        entry = dict(name=name, title=title, png=f"{rel}/{name}.png", svg=f"{rel}/{name}.svg")
        with plt.rc_context(STYLE):
            try:
                fig, note, data = fn(J, mem)
            except Skip as e:
                for ext in ("png", "svg"):                       # an old figure must not outlive its data
                    (folder / f"{name}.{ext}").unlink(missing_ok=True)
                entry.update(skipped=str(e), png=None, svg=None)
                out.append(entry)
                continue
            if dev:                                              # below everything else, so that it never covers a label
                b = fig.get_tightbbox(fig.canvas.get_renderer())
                w, hgt = fig.get_size_inches()
                fig.text(b.x1 / w, (b.y0 - 0.06) / hgt, f"DEVELOPMENT DATA: {dev}", ha="right", va="top", color=INK2, fontsize=6)
            fig.savefig(folder / f"{name}.png", dpi=200, bbox_inches="tight", pad_inches=0.06)
            fig.savefig(folder / f"{name}.svg", bbox_inches="tight", pad_inches=0.06)
            plt.close(fig)
        entry.update(note=note, data=data)
        out.append(entry)
    return out


def _title(ax, text, **kw):
    ax.set_title(text, loc="left", fontsize=8, color=INK, pad=kw.pop("pad", 4), **kw)


# ---------------------------------------------------------------- Cp at the seven stations
def _no_taps(J):
    return Skip(J["anchor"].get("no_verdict") or f"no tunnel data for test {ANCHOR_TEST}")


def cp_stations(J, mem):
    taps = mem["taps"]
    if taps is None:
        raise _no_taps(J)
    inp = mem["inp"]
    series = []
    for g, col, lw in (("g3", BLUE, 1.5), ("g2", ORANGE, 1.1)):
        c = (mem["anchor"]["grids"].get(g) or {}).get("_case")
        if c is not None and c.sections is not None:
            series.append((_name(f"HiSA, {g.upper()}", c), col, lw, c.sections, c.id))
    su2 = _su2_g3(J, mem)
    if su2 is not None and su2.sections is not None:
        series.append((f"SU2, G3\n(NASA case, {AT_NASA})", AQUA, 1.1, su2.sections, su2.id))
    if not series:
        raise Skip("no run of test 2308 on G3 or G2")
    nasa = inp.nasa_curves.get(("CFL3D", "L1"))
    fig, axs = plt.subplots(2, 4, figsize=(7.3, 4.5), sharex=True, sharey=True)
    axs = axs.ravel()
    lo, hi = np.inf, -np.inf
    for k, ax in zip(ref.STATIONS, axs):
        if nasa is not None:
            for sf in ("upper", "lower"):
                d = nasa[(nasa.section == k) & (nasa.surface == sf)].sort_values("x_c")
                ax.plot(d.x_c, d.cp, color=REF, lw=0.9, ls=(0, (4, 2)), zorder=2)
        for name, col, lw, s, _ in series:
            for sf in ("upper", "lower"):
                d = s[(s.section == k) & (s.surface == sf)].sort_values("x_c")
                ax.plot(d.x_c, d.cp, color=col, lw=lw, zorder=3)
                lo, hi = min(lo, d.cp.min()), max(hi, d.cp.max())
        t = taps[taps.section == k]
        for sf, c in (("upper", INK), ("lower", REF)):
            q = t[(t.surface == sf) & (t.flag != "suspect_tap")]
            ax.add_collection(LineCollection([[(x, y - ref.DCP_EXP), (x, y + ref.DCP_EXP)] for x, y in zip(q.x_c_sharp, q.cp)],
                                             colors=c, linewidths=2.6, zorder=4, capstyle="butt"))
        q = t[t.flag == "suspect_tap"]
        ax.plot(q.x_c_sharp, q.cp, ls="none", marker="x", ms=4, mew=0.9, color=INK2, zorder=5)
        lo, hi = min(lo, t.cp.min()), max(hi, t.cp.max())
        _title(ax, f"η = {ref.STATIONS[k]:.2f}")
    lo, hi = np.floor((lo - 0.05) * 5) / 5, np.ceil((hi + 0.05) * 5) / 5
    axs[0].set_ylim(hi, lo)
    axs[0].set_xlim(-0.02, 1.02)
    axs[0].set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0", "0.25", "0.5", "0.75", "1"])
    for ax in axs[4:7]:
        ax.set_xlabel("x/c")
    axs[3].set_xlabel("x/c")
    axs[3].xaxis.set_tick_params(labelbottom=True)
    for ax in (axs[0], axs[4]):
        ax.set_ylabel("Cp (axis inverted)")
    ax = axs[7]
    ax.axis("off")
    h = [Line2D([], [], color=c, lw=lw, label=n) for n, c, lw, _, _ in series]
    if nasa is not None:
        h.append(Line2D([], [], color=REF, lw=0.9, ls=(0, (4, 2)), label=f"NASA CFL3D, finest grid\n({AT_NASA})"))
    h += [Line2D([], [], ls="none", marker="|", ms=5, mew=2.6, color=INK, label=f"tunnel ± {ref.DCP_EXP:.2f}, upper surface"),
          Line2D([], [], ls="none", marker="|", ms=5, mew=2.6, color=REF, label=f"tunnel ± {ref.DCP_EXP:.2f}, lower surface"),
          Line2D([], [], ls="none", marker="x", ms=4, mew=0.9, color=INK2, label="tunnel, tap flagged as suspect")]
    ax.legend(handles=h, loc="upper left", bbox_to_anchor=(-0.05, 1.02), handlelength=1.8, labelspacing=0.6)
    fig.tight_layout(w_pad=0.6, h_pad=0.8)
    return fig, f"The height of a tunnel mark is the stated accuracy of ±{ref.DCP_EXP:.2f} in Cp. x/c is on the chord of the simulated wing.", [s[4] for s in series]


# ---------------------------------------------------------------- grid convergence
NASA_MARK = {"CFL3D": "o", "FUN3D-FV": "s", "FUN3D-FE": "D", "USM3D prism/hex": "^", "USM3D tetrahedra": "v"}


def grid_convergence(J, mem):
    st = J["grid_study"] or {}
    rows = [r for r in st.get("available", []) if r["cells"]]
    if len(rows) < 2:
        raise Skip("fewer than two runs at the NASA case")
    main = st.get("main") if st.get("kind") else None
    su2 = [r for r in (J["second_solver"] or {}).get("grids", []) if r["counted"]]
    sizes = {c["case_id"]: c["cells"] for c in J["cases"]}
    X = lambda n: np.asarray(n, float) ** (-2 / 3) * 1e4
    fig, axs = plt.subplots(1, 3, figsize=(7.3, 3.0))
    xmax = 1.08 * X(min(r["cells"] for r in rows))
    for ax, q, name in zip(axs, ("CL", "CD", "CMy"), ("Lift coefficient CL", "Drag coefficient CD", "Pitching moment CMy")):
        for code, g in _by(J["nasa_forces"], "code"):
            g = [r for r in g if X(r["n"]) <= xmax]
            if g:
                ax.plot(X([r["n"] for r in g]), [r[q] for r in g], color=REF, lw=0.8, marker=NASA_MARK.get(code, "o"), ms=3.5, mfc=SURFACE,
                        mec=REF, mew=0.8, zorder=2)
        for r in su2:
            v = r.get(q)
            if v and v["su2"] is not None:
                ax.plot(X(sizes.get(r["su2"], np.nan)), v["su2"], ls="none", marker="s", ms=5.5, color=AQUA, mec=SURFACE, mew=0.8, zorder=4)
        ok = [r for r in rows if r["counted"] and r[q] is not None]
        ax.plot(X([r["cells"] for r in ok]), [r[q] for r in ok], color=BLUE, lw=1.4, zorder=3)
        for r in rows:
            if r[q] is None:
                continue
            x = X(r["cells"])
            ax.plot(x, r[q], ls="none", marker="o", ms=5.5, color=BLUE if r["counted"] else SURFACE, mec=SURFACE if r["counted"] else BLUE,
                    mew=0.9, zorder=5)
            ax.axvline(x, color=AXIS, lw=0.6, ls=(0, (1, 2)), zorder=1)
            ax.annotate(r["grid"].upper() + ("" if r["counted"] else "*"), (x, 1.0), xycoords=("data", "axes fraction"), xytext=(0, 2),
                        textcoords="offset points", ha="center", va="bottom", fontsize=6.5, color=INK)
        co = main and not main.get("rejected") and main["coefficients"].get(q)
        if co and co.get("extrapolated") is not None and co["U95"][0] is not None:
            ax.errorbar([0], [co["extrapolated"]], yerr=[co["U95"][0]], color=BLUE, lw=1.4, capsize=3, marker="_", ms=6, zorder=6)
        ax.set_xlim(-0.03 * xmax, xmax)
        ax.margins(y=0.12)
        ax.set_xlabel(r"$N^{-2/3} \times 10^4$  (finer to the left)")
        _title(ax, name, pad=13)
        ax.ticklabel_format(axis="y", useOffset=False)
    h = [Line2D([], [], color=BLUE, lw=1.4, marker="o", ms=5, mec=SURFACE, label="HiSA, this project")]
    if any(not r["counted"] for r in rows):
        h.append(Line2D([], [], ls="none", marker="o", ms=5, mfc=SURFACE, mec=BLUE, label="* does not count, not used"))
    if main and not main.get("rejected"):
        h.append(Line2D([], [], ls="none", marker="|", ms=9, mew=1.4, color=BLUE, label="estimate at zero cell size ± U95"))
    if su2:
        h.append(Line2D([], [], ls="none", marker="s", ms=5, color=AQUA, mec=SURFACE, label="SU2, same grids"))
    for code in sorted({r["code"] for r in J["nasa_forces"]}):
        h.append(Line2D([], [], color=REF, lw=0.8, marker=NASA_MARK.get(code, "o"), ms=3.5, mfc=SURFACE, mec=REF, label=f"NASA {code}"))
    fig.tight_layout(rect=(0, 0.13, 1, 1), w_pad=1.0)
    fig.legend(handles=h, loc="lower center", ncol=min(5, len(h)), bbox_to_anchor=(0.5, 0), handlelength=1.8, columnspacing=1.4)
    note = "N is the number of cells (for FUN3D the number of nodes). A straight line towards the left axis would mean second order."
    return fig, note, [r["case_id"] for r in rows]


def _by(rows, key):
    out = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out.items()


# ---------------------------------------------------------------- shock position along the span
def shock_span(J, mem):
    """One column of marks per source and station. No line joins the stations: the steepest rise can change branch."""
    taps = mem["taps"]
    if taps is None:
        raise _no_taps(J)

    def read(cp):                                            # at the tap positions, exactly as A3 is computed
        t = post.shock_table_taps(taps, cp, float(taps.mach.iloc[0]))
        return {int(r["section"]): r for r in t[t.surface == "upper"].to_dict("records")}

    tun = read(taps.cp.to_numpy(float))
    src, used = [("tunnel, test 2308", INK, tun)], []
    for g, col in (("g3", BLUE), ("g2", ORANGE)):
        c = (mem["anchor"]["grids"].get(g) or {}).get("_case")
        if c is not None and c.tap_cp(taps) is not None:
            src.append((_name(f"HiSA, {g.upper()}", c), col, read(c.tap_cp(taps))))
            used.append(c.id)
    su2 = _su2_g3(J, mem)
    if su2 is not None and su2.tap_cp(taps) is not None:
        src.append((f"SU2, G3 (NASA case, {AT_NASA})", AQUA, read(su2.tap_cp(taps))))
        used.append(su2.id)
    if not used:
        raise Skip("no run of test 2308 and no SU2 run on G3 that counts")
    nasa = mem["inp"].nasa_curves.get(("CFL3D", "L1"))
    sim = None if nasa is None else curve_at_taps(nasa, taps)
    if sim is not None:
        src.append((f"NASA CFL3D, finest grid ({AT_NASA})", REF, read(sim)))
    fig, ax = plt.subplots(figsize=(6.2, 3.5))
    off = np.linspace(-0.3, 0.3, len(src))
    for k in LIM["A3_stations"]:
        if tun[k]["is_shock"]:
            ax.add_patch(Rectangle((k - 0.42, tun[k]["x_c"] - LIM["A3_shock"]), 0.84, 2 * LIM["A3_shock"], color="#ececec", lw=0, zorder=1))
    for (name, col, s), dx in zip(src, off):
        for k in ref.STATIONS:
            r = s.get(k)
            if not r or not r["is_shock"]:
                continue
            if col == INK:
                ax.errorbar(k + dx, r["x_c"], yerr=r["half_width"], color=INK, elinewidth=1.0, capsize=0, zorder=3)
            ax.plot(k + dx, r["x_c"], ls="none", marker="o", ms=5.5, color=col, mec=SURFACE, mew=0.6, zorder=4)
            if (r.get("second_ratio") or 0) >= SECOND:
                ax.plot(k + dx, r["second_x_c"], ls="none", marker="o", ms=4.6, mfc=SURFACE, mec=col, mew=1.1, zorder=4)
    for x in np.arange(1.5, 7, 1):
        ax.axvline(x, color=GRID, lw=0.8, zorder=0)
    ax.grid(axis="x", visible=False)
    ax.set_xlim(0.5, 7.5)
    ax.set_ylim(0, None)
    ax.set_xticks(list(ref.STATIONS), [f"{k}\nη = {v:.2f}" for k, v in ref.STATIONS.items()])
    ax.tick_params(axis="x", length=0)
    ax.set_xlabel("station (η is the distance from the root over the semispan)")
    ax.set_ylabel("steepest compression, x/c, upper surface")
    h = [Line2D([], [], ls="none", marker="o", ms=5.5, color=c, mec=SURFACE, label=n) for n, c, _ in src]
    h += [Line2D([], [], ls="none", marker="o", ms=4.6, mfc=SURFACE, mec=INK2, mew=1.1, label=f"hollow: second compression, at least {SECOND:g} as steep"),
          Patch(color="#ececec", label=f"± {LIM['A3_shock']:.2f} chord around the measured one (limit of A3)")]
    fig.tight_layout(rect=(0, 0.16, 1, 1))
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.52, 0), ncol=2, columnspacing=1.6)
    two = [str(k) for k, r in tun.items() if r["is_shock"] and (r["second_ratio"] or 0) >= SECOND]
    note = "All curves are read at the tap positions, as for A3. Bars on the tunnel marks: ± half the tap spacing."
    if two:
        where = f"station {two[0]}" if len(two) == 1 else f"stations {', '.join(two[:-1])} and {two[-1]}"
        note += f" At {where} the readings have two compressions of similar steepness in the range that the rule searches, so two curves can differ in which one is steeper."
    return fig, note, used


def _name(text, case):
    """Name of a run in a legend; a run that does not count says so."""
    return text if case.counted else f"{text}\n({case.words}, does not count)"


def _su2_g3(J, mem):
    r = next((r for r in (J["second_solver"] or {}).get("grids", []) if r["grid"] == "g3" and r["counted"]), None)
    return None if r is None else next((c for c in mem["inp"].cases if c.id == r["su2"]), None)


# ---------------------------------------------------------------- error over Mach and alpha
def error_map(J, mem):
    T = J["tests"]
    done = [t for t in T if t.get("rms") is not None]
    if not done:
        raise Skip("no tunnel test has a run on G2 that counts")
    fig, ax = plt.subplots(figsize=(6.2, 4.3))
    top = max(7.2, max(t["alpha_deg"] for t in T) + 1.1)
    m0, m1 = 0.68, 0.955
    a0, p0 = EXPECTED_POOR["alpha_min"], EXPECTED_POOR["mach_min"] - 0.02          # the field begins left of the lowest group of tests
    ax.add_patch(Rectangle((p0, a0), m1 - p0, top - a0, color="#f1f1f1", lw=0, zorder=0))
    ax.text(p0 + 0.003, top - 0.08, "marked in advance as likely to be\npoor for steady RANS", va="top", ha="left", fontsize=6.5, color=INK2, linespacing=1.15)
    vmax = max(0.10, np.ceil(max(t["rms"] for t in done) / 0.02) * 0.02)
    xs = _dodge([t["mach"] for t in T], [t["alpha_deg"] for t in T])
    for x, t in zip(xs, T):
        y = t["alpha_deg"]
        if t.get("rms") is None:
            ax.plot(x, y, marker="o", ms=17, mfc=SURFACE, mec=AXIS, mew=0.9, zorder=3)
            i = t.get("information")
            ax.text(x, y, f"{i['rms']:.3f}".lstrip("0") if i else "×" if t["status"] == "failed" else "–", ha="center", va="center", fontsize=6.2, color=INK2, zorder=4)
            continue
        f = min(1.0, t["rms"] / vmax)
        ax.plot(x, y, marker="o", ms=17, mfc=SEQ(f), mec=SURFACE, mew=1.2, zorder=3)
        ax.text(x, y, f"{t['rms']:.3f}".lstrip("0"), ha="center", va="center", fontsize=6.2, color=SURFACE if f > 0.55 else INK, zorder=4)
    sm = plt.cm.ScalarMappable(cmap=SEQ, norm=plt.Normalize(0, vmax))
    cb = fig.colorbar(sm, ax=ax, fraction=0.035, pad=0.02)
    cb.set_label("RMS of Cp(HiSA G2) − Cp(tunnel), all taps")
    cb.outline.set_visible(False)
    ax.set_xlim(m0, m1)
    ax.set_ylim(-0.7, top)
    ax.set_xlabel("Mach number of the test")
    ax.set_ylabel("angle of attack α, degrees")
    h = [Line2D([], [], ls="none", marker="o", ms=8, mfc=SEQ(0.5), mec=SURFACE, label="RMS of the test (printed in the circle)"),
         Line2D([], [], ls="none", marker="o", ms=8, mfc=SURFACE, mec=AXIS, label="no run (–), "
                + ("failed run (×), " if any(t["status"] == "failed" for t in T) else "") + "or a run that does not count (value in grey)")]
    ax.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=2, columnspacing=1.4)
    n = len(done)
    return fig, f"Tests with a run that counts: {n} of {len(T)}. Tests at nearly the same condition are drawn side by side.", [t["case_id"] for t in done]


def _dodge(x, y, dx=0.0105, near_x=0.02, near_y=0.6):
    """Shift circles that would overlap apart in x (data units of Mach)."""
    x = [float(v) for v in x]
    out = list(x)
    for i in range(len(x)):
        for j in range(i):
            if abs(x[i] - x[j]) < near_x and abs(y[i] - y[j]) < near_y:
                lo, hi = (i, j) if x[i] <= x[j] else (j, i)
                mid = 0.5 * (x[i] + x[j])
                out[lo], out[hi] = mid - dx, mid + dx
    return out


# ---------------------------------------------------------------- simulated against measured
def parity(J, mem):
    d = mem["tests_taps"]
    if d is not None:
        d = d[~d.expected_poor]
    if d is None or d.empty:
        raise Skip("no test outside the group marked in advance has a run on G2 that counts")
    fig, ax = plt.subplots(figsize=(4.6, 4.6))
    lo = np.floor(min(d.cp_tunnel.min(), d.cp_g2.min()) * 5) / 5
    hi = np.ceil(max(d.cp_tunnel.max(), d.cp_g2.max()) * 5) / 5
    band = 2 * float(d.u_val.median())
    line = np.array([lo, hi])
    ax.fill_between(line, line - band, line + band, color="#e3e3e3", lw=0, zorder=1)
    ax.plot(line, line, color=INK2, lw=0.9, ls=(0, (4, 2)), zorder=2)
    flag = d.flag == "suspect_tap"
    out, sh, fl = d[~d.shock_region & ~flag], d[d.shock_region & ~flag], d[flag]
    many = len(d) > 1500                                     # thousands of taps: smaller and lighter marks keep the density visible
    ax.plot(out.cp_tunnel, out.cp_g2, ls="none", marker="o", ms=1.7 if many else 2.6, mew=0, color=BLUE, alpha=0.22 if many else 0.45, zorder=3)
    ax.plot(sh.cp_tunnel, sh.cp_g2, ls="none", marker="x", ms=2.1 if many else 2.8, mew=0.45 if many else 0.6, color=INK, alpha=0.4 if many else 0.55, zorder=4)
    ax.plot(fl.cp_tunnel, fl.cp_g2, ls="none", marker="s", ms=2.6 if many else 3.4, mfc=SURFACE, mec=INK, mew=0.6, zorder=5)
    for s in (-1, 1):                                        # the edges of the band stay visible on top of the marks
        ax.plot(line, line + s * band, color=INK2, lw=0.5, zorder=6)
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_aspect("equal")
    ax.set_xlabel("measured Cp")
    ax.set_ylabel("simulated Cp, HiSA on G2")
    inside = float((np.abs(d.E) <= 2 * d.u_val).mean())
    h = [Line2D([], [], ls="none", marker="o", ms=4, color=BLUE, label=f"taps away from a measured shock ({len(out):,d})"),
         Line2D([], [], ls="none", marker="x", ms=4, mew=0.8, color=INK, label=f"taps within {HALF:g} chord of a measured shock ({len(sh):,d})"),
         Line2D([], [], ls="none", marker="s", ms=4, mfc=SURFACE, mec=INK, mew=0.7, label=f"taps flagged as suspect ({len(fl):,d})"),
         Line2D([], [], color=INK2, lw=0.9, ls=(0, (4, 2)), label="simulated = measured"),
         Patch(fc="#e3e3e3", ec=INK2, lw=0.5, label=f"± 2 u_val, median ({band:.3f})")]
    ax.legend(handles=h, loc="upper left", fontsize=6.5)
    n = d.test.nunique()
    return fig, (f"Tests: {n}, taps: {len(d):,d}. {100 * inside:.0f} % of the taps lie within ± 2 of their own u_val. u_val holds "
                 + ("the grid uncertainty and " if any(t.get("u_num_included") for t in J["tests"]) else "no grid uncertainty yet, only ")
                 + f"the reading of ±{ref.DCP_EXP:.2f} as a 95 % value."), sorted({t["case_id"] for t in J["tests"] if t.get("counted") and not t["expected_poor"]})


# ---------------------------------------------------------------- pressure near the trailing edge
def trailing_edge(J, mem):
    d = J["trailing"]
    if not d or not any(g["onset_tunnel"] is not None or g["onset_simulated"] is not None for g in d["groups"]):
        raise Skip("the pressure near the trailing edge falls below that of the free stream in no run that counts")
    fig, axes = plt.subplots(1, len(d["groups"]), figsize=(7.2, 2.3), sharex=True, sharey=True, squeeze=False)
    lo, hi = min(min(r["tunnel"], r["simulated"]) for r in d["rows"]) - 0.05, max(max(r["tunnel"], r["simulated"]) for r in d["rows"]) + 0.09
    for ax, g in zip(axes[0], d["groups"]):
        q = sorted((r for r in d["rows"] if r["nominal_mach"] == g["nominal_mach"]), key=lambda r: r["alpha_deg"])
        x = [r["alpha_deg"] for r in q]
        ax.axhline(d["limit"], color=REF, lw=0.9, zorder=1)
        ax.plot(x, [r["simulated"] for r in q], color=ORANGE, lw=1.5, marker="o", ms=4, mec=SURFACE, mew=0.6, zorder=3)
        ax.plot(x, [r["tunnel"] for r in q], color=INK, lw=0.8, marker="o", ms=4, mfc=SURFACE, mec=INK, mew=0.9, zorder=4)
        a, b = g["onset_tunnel"], g["onset_simulated"]
        if b is not None:
            y, end = lo + 0.028, a if a is not None else g["alpha_top"] + 0.35
            ax.annotate("", (end, y), (b, y), arrowprops=dict(arrowstyle="|-|" if a is not None else "-|>", color=INK2, lw=0.8, mutation_scale=2.5 if a is not None else 6, shrinkA=0, shrinkB=0))
            for v, c in ((a, INK), (b, ORANGE)):
                if v is not None:
                    ax.plot([v, v], [y, d["limit"]], color=c, lw=0.7, ls=(0, (2, 2)), zorder=2)
            ax.text((b + end) / 2, y + 0.012, f"{g['early']:.1f}°" if a is not None else f"> {at_least(g['alpha_top'] - b)}°", ha="center", va="bottom", fontsize=7, color=INK,
                    bbox=dict(fc=SURFACE, ec="none", pad=0.6), zorder=5)
        _title(ax, f"Mach {g['nominal_mach']:.2f}")
        ax.set_xlabel("angle of attack, degrees")
    axes[0][0].set_xlim(-0.3, max(g["alpha_top"] for g in d["groups"]) + 0.5)
    axes[0][0].set_ylim(lo, hi)
    axes[0][0].set_ylabel("mean Cp near the trailing edge")
    axes[0][0].text(-0.15, d["limit"] - 0.012, "free stream", va="top", fontsize=6.5, color=INK2)
    fig.legend(handles=[Line2D([], [], color=INK, lw=0.8, marker="o", ms=4, mfc=SURFACE, mec=INK, mew=0.9, label="wind tunnel"),
                        Line2D([], [], color=ORANGE, lw=1.5, marker="o", ms=4, mec=SURFACE, mew=0.6, label="simulation, HiSA on G2")], loc="upper left", bbox_to_anchor=(0.06, 1.09), ncol=2)
    fig.subplots_adjust(wspace=0.08)
    s = d["sections"]
    return fig, (f"Mean over stations {s[0]} to {s[-1]} of the upper taps from {d['from_x_c']:g} of the chord on. The span in each panel: how much earlier, in degrees, the simulated pressure falls below that of the free stream. "
                 "Drawn after the runs were known."), sorted(r["case_id"] for r in d["rows"])


# ---------------------------------------------------------------- histories
def histories(J, mem):
    inp = mem["inp"]
    nasa, tun = dict(mach=NASA["mach"], alpha=NASA["alpha_deg"], tag="nasa"), dict(AT_ANCHOR, tag="tun")
    want = [("G4, NASA case", "hisa", "g4", nasa), ("G3, NASA case", "hisa", "g3", nasa), ("G2, NASA case", "hisa", "g2", nasa),
            (f"G3, test {ANCHOR_TEST}", "hisa", "g3", tun), (f"G2, test {ANCHOR_TEST}", "hisa", "g2", tun), ("SU2, G3, NASA case", "su2", "g3", nasa),
            ("G1, NASA case", "hisa", "g1", nasa)]
    pick = []
    for label, sol, g, at in want:
        c = inp.one(solver=sol, grid=g, **at)
        if c is not None and c.history is not None and len(c.history) >= 50:
            pick.append((label, c))
    if not pick:
        raise Skip("no main case has a history yet")
    pick = pick[:6]
    fig, axs = plt.subplots(3, len(pick), figsize=(max(3.0, 1.28 * len(pick) + 0.6), 4.4), squeeze=False, sharex="col", sharey="row")
    for j, (label, c) in enumerate(pick):
        h = c.history
        it = h.iteration.to_numpy(float) / 1e3
        res = _residual(c)
        n = len(h)
        w0 = it[-max(10, int(round(0.2 * n)))]
        for i in range(3):
            axs[i, j].axvspan(w0, it[-1], color="#f1f1f1", lw=0, zorder=0)
        if res is not None:
            axs[0, j].plot(it, res, color=BLUE, lw=0.9)
        for i, (q, scale) in enumerate((("CL", None), ("CD", 1e4)), 1):
            if q in h:
                v = h[q].to_numpy(float)
                m = np.nanmean(v[it >= w0])
                axs[i, j].plot(it, 100 * (v / m - 1) if scale is None else scale * (v - m), color=BLUE, lw=0.9)
        _title(axs[0, j], f"{label}\n{c.words}{'' if c.counted or c.status != 'converged' else ', not used'}")
        axs[2, j].set_xlabel("iterations / 1000")
    axs[0, 0].set_ylabel("residual, log10\n(0: uniform start)")
    axs[1, 0].set_ylabel("CL, % from the\nwindow mean")
    axs[2, 0].set_ylabel("CD, counts from the\nwindow mean")
    axs[1, 0].set_ylim(-1.5, 1.5)
    axs[2, 0].set_ylim(-15, 15)
    fig.tight_layout(w_pad=0.5, h_pad=0.6)
    return fig, ("Grey: the last fifth of the iterations, used for the mean. Curves leave the plot in the start-up phase. A run that starts from another "
                 "solution begins with a low residual."), [c.id for _, c in pick]


def _residual(c):
    """log10 of the residual norm below the reference of a start from uniform flow, as cfd/hisa/monitor.py counts the drop.

    The norm is over the five flow equations (SU2 records: density only). The record holds the drop at the end, so the curve
    is placed to end there; this is also right for a run that starts from another solution."""
    h = c.history
    five = ["res_rho", "res_rhoUx", "res_rhoUy", "res_rhoUz", "res_rhoE"]
    if all(q in h for q in five):
        v = 0.5 * np.log10(np.maximum((h[five].to_numpy(float) ** 2).sum(axis=1), 1e-300))
    else:
        q = next((q for q in ("res_rho", "rms_rho", "rms[Rho]") if q in h), None)
        if q is None:
            return None
        v = h[q].to_numpy(float)
        v = v if q.startswith("rms") else np.log10(np.maximum(v, 1e-300))
    drop = c.conv.get("residual_drop_orders")
    if drop is None:
        return v - np.nanmax(v[:100])
    w = min(int((c.conv.get("criteria") or {}).get("window") or 500), len(v))
    return v - np.nanmean(v[-max(10, w // 10):]) - drop


# ---------------------------------------------------------------- flat plate
def flat_plate(J, mem):
    d = J["flat_plate"]
    if not d or not d.get("runs"):
        raise Skip("the flat-plate verification has no result file yet")
    runs = sorted(d["runs"], key=lambda r: r["cells"])
    fig, ax = plt.subplots(figsize=(5.0, 3.3))
    x = [r["h"] if r.get("h") else r["cells"] ** -0.5 for r in runs]
    x = np.asarray(x) / min(x)
    fin = list((d.get("nasa_finest") or {}).values())
    ref_ = np.mean(fin) if fin else None
    if ref_ is not None:
        tol = LIM["V1_percent"] / 100
        ax.axhspan(1e3 * min(fin) * (1 - tol), 1e3 * max(fin) * (1 + tol), color="#ececec", lw=0, zorder=0)
        ax.axhline(1e3 * ref_, color=INK2, lw=0.9, ls=(0, (4, 2)), zorder=1)
    for code, m in (("CFL3D", "o"), ("FUN3D", "s")):
        y = [r["cf_nasa_same_grid"].get(code) for r in runs]
        if any(v is not None for v in y):
            ax.plot(x, [np.nan if v is None else 1e3 * v for v in y], color=REF, lw=0.9, marker=m, ms=4, mfc=SURFACE, mec=REF, zorder=2)
    ax.plot(x, [1e3 * r["cf"] for r in runs], color=BLUE, lw=1.5, marker="o", ms=5.5, mec=SURFACE, mew=0.9, zorder=3)
    for xi, r in zip(x, runs):
        ax.annotate(r["grid"], (xi, 1e3 * r["cf"]), xytext=(0, -13), textcoords="offset points", ha="center", fontsize=6.5, color=INK,
                    bbox=dict(fc="#ececec", ec="none", pad=0.8), zorder=2.5)
    ax.set_xlim(0, 1.08 * max(x))
    ax.set_xlabel("cell size relative to the finest grid (finer to the left)")
    ax.set_ylabel(f"skin friction Cf × 10³ at x = {LIM['V1_x']:g}")
    h = [Line2D([], [], color=BLUE, lw=1.5, marker="o", ms=5, mec=SURFACE, label="HiSA, this project"),
         Line2D([], [], color=REF, lw=0.9, marker="o", ms=4, mfc=SURFACE, label="NASA CFL3D, same grids"),
         Line2D([], [], color=REF, lw=0.9, marker="s", ms=4, mfc=SURFACE, label="NASA FUN3D, same grids"),
         Line2D([], [], color=INK2, lw=0.9, ls=(0, (4, 2)), label="mean of their finest values"), Patch(color="#ececec", label=f"± {LIM['V1_percent']:g} % around the NASA values (target V1)")]
    ax.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3)
    note = f"Station x = {d['x_station']:.3f} of the plate." if d.get("x_station") else ""
    left = [r["grid"] for r in d.get("not_used", [])]
    if left:
        note += f" Not shown because it is not finished: grid {', '.join(left)}."
    return fig, note.strip(), []


def boundary_layer(J, mem):
    """Eddy viscosity in the wall layer and skin friction over the first tenth of the chord, upper side, one station."""
    d = mem["layer"]
    runs = {(r["solver"], r["grid"]): r for r in d["_runs"] if r["nasa_case"] and r["cut"] is not None}
    src = [(("hisa", "g3"), "HiSA, G3", BLUE, "-"), (("hisa", "g4"), "HiSA, G4", BLUE, (0, (4, 2))), (("su2", "g3"), "SU2, G3", AQUA, "-")]
    src = [(runs[k], n, c, s) for k, n, c, s in src if k in runs]
    if not src:
        raise Skip("no run of the NASA case on G3 or G4 with a wing surface and an entry in evidence/boundary_layer.json")
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 3.1))
    for r, name, col, ls in src:
        a.plot(r["x"], r["ratio"], color=col, ls=ls, lw=1.5, label=name)
        b.plot(r["cut"][0], 1000 * r["cut"][1], color=col, ls=ls, lw=1.5, label=name)
    a.axhline(1, color=REF, lw=0.9)
    a.text(0.0995, 1.12, "eddy = laminar viscosity", ha="right", va="bottom", color=INK2, fontsize=6.5)
    nasa = [q for q in d["_nasa"] if q["level"] == "L1"]
    for q, ls in zip(nasa, ("-", (0, (1.5, 1.5)))):
        b.plot(q["cut"][0], 1000 * q["cut"][1], color=REF, ls=ls, lw=1.3, label=f"NASA {q['code']}, finest grid", zorder=1)
    a.set_yscale("log")
    a.set_ylabel("eddy viscosity over laminar viscosity")
    b.set_ylabel("1000 Cf")
    b.set_ylim(0, None)
    for ax in (a, b):
        ax.set_xlim(0, 0.1)
        ax.set_xlabel("x/c")
    _title(a, "Largest eddy viscosity in the wall layer")
    _title(b, "Skin friction")
    h, n = b.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(h, n, loc="lower center", ncol=len(n), columnspacing=1.6)
    return fig, f"The free stream has a ratio of {d['free_stream']:.2f}. NASA's files hold the skin friction, not the eddy viscosity.", [r["case_id"] for r, *_ in src]


def scenario_cp(J, mem):
    """Pressure at three stations for the test whose failure the scenario runs are about."""
    s, inp = mem["scenarios"], mem["inp"]
    runs = [r for r in s["runs"] if r["test"] == QUESTION and "_case" in r and r["kind"] != "grid"]
    if not runs:
        raise Skip(f"no scenario run of test {QUESTION} has ended")
    look = dict(gauss=(BLUE, "-", "HiSA, Gauss linear"), frozen=(ORANGE, (0, (4, 2)), "HiSA, frozen settings, attached start"), su2=(AQUA, "-", "SU2"), sst=(AQUA, (0, (4, 2)), "SU2 with the SST model"), other=(REF, "-", "HiSA, other settings"))
    src = [(b["_case"], ORANGE, "-", "HiSA, frozen settings (this report)") for b in s["base"] if b["test"] == QUESTION]
    src += [(r["_case"], *look[r["kind"]][:2], look[r["kind"]][2] + ("" if r["settled"] else " (not settled)")) for r in runs]
    taps = None if inp.no_verdict(QUESTION) else inp.test_taps(QUESTION)
    fig, axes = plt.subplots(1, len(SHOWN), figsize=(7.2, 3.3), sharey=True)
    for ax, k in zip(axes, SHOWN):
        for c, col, ls, name in src:
            q = c.sections[c.sections.section == k]
            for sf in ("upper", "lower"):
                p = q[q.surface == sf].sort_values("x_c")
                ax.plot(p.x_c, p.cp, color=col, ls=ls, lw=1.3, label=name if sf == "upper" else None)
        if taps is not None:
            t = taps[taps.section == k]
            ax.plot(t.x_c_sharp, t.cp, ls="none", marker="o", ms=3.2, mfc=SURFACE, mec=INK, mew=0.9, label=f"tunnel, test {QUESTION}", zorder=5)
        ax.set_xlim(0, 1)
        ax.set_xlabel("x/c")
        _title(ax, f"η = {ref.STATIONS[k]:.2f}")
    axes[0].invert_yaxis()
    axes[0].set_ylabel("Cp (negative upwards)")
    h, n = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.14, 1, 1))
    fig.legend(h, n, loc="lower center", ncol=3, columnspacing=1.6)
    return fig, "Every run is on G2.", [c.id for c, *_ in src]


def refinement_cp(J, mem):
    """Pressure on every grid of a study against the tunnel test next to it: the study whose error shrinks most, and the one whose error grows most."""
    inp, by = mem["inp"], {c.id: c for c in mem["inp"].cases}
    change = lambda q: q["grids"][-1]["rms"] - next(r["rms"] for r in q["grids"] if r["grid"] == SWEEP_GRID)
    todo = sorted((q for q in J["refinement"] if any(r["grid"] == SWEEP_GRID for r in q["grids"])), key=change)
    if len(todo) < 2 or not change(todo[0]) < 0 < change(todo[-1]):
        raise Skip("no pair of grid studies of which one comes closer to the tunnel and one moves away")
    rows, shown = [next((q for q in todo if q["test"] == ANCHOR_TEST), todo[0]), todo[-1]], (4, 5, 6)
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 5.8), sharex=True, sharey=True)
    for line, q in zip(axes, rows):
        taps = inp.test_taps(q["test"])
        for ax, k in zip(line, shown):
            for i, r in enumerate(q["grids"]):
                s = by[r["case_id"]].sections
                s = s[s.section == k]
                for sf in ("upper", "lower"):
                    p = s[s.surface == sf].sort_values("x_c")
                    ax.plot(p.x_c, p.cp, color=SEQ(0.22 + 0.26 * i), lw=1.0 + 0.15 * i, label=f"{r['grid'].upper()}, {r['cells']:,} cells" if sf == "upper" else None)
            t = taps[taps.section == k]
            ax.plot(t.x_c_sharp, t.cp, ls="none", marker="o", ms=3.0, mfc=SURFACE, mec=INK, mew=0.9, label="wind tunnel", zorder=9)
            ax.set_xlim(0, 1)
            _title(ax, f"η = {ref.STATIONS[k]:.2f}")
        line[0].set_ylabel("Cp (negative upwards)")
        line[0].annotate(f"Mach {q['mach']:g}, {q['alpha_deg']:g}°, test {q['test']}.  RMS error of Cp:  " + ",  ".join(f"{r['grid'].upper()} {r['rms']:.3f}" for r in q["grids"]),
                         (0, 1), xytext=(0, 19), xycoords="axes fraction", textcoords="offset points", fontsize=8, fontweight="bold", color=INK)
    for ax in axes[-1]:
        ax.set_xlabel("x/c")
    axes[0, 0].invert_yaxis()
    h, n = max((line[0].get_legend_handles_labels() for line in axes), key=lambda q: len(q[1]))
    fig.tight_layout(rect=(0, 0.05, 1, 0.96), h_pad=3.6)
    fig.legend(h, n, loc="lower center", ncol=len(n), columnspacing=1.6)
    return fig, "The darker the line, the finer the grid.", [r["case_id"] for q in rows for r in q["grids"]]


FIGURES = [("cp_stations", "Pressure at the seven stations, test 2308", cp_stations),
           ("shock_span", "Shock position along the span, test 2308", shock_span),
           ("grid_convergence", "Forces and moment against grid size at the NASA case", grid_convergence),
           ("error_map", "Error of every tunnel test over Mach number and angle of attack", error_map),
           ("parity", "Simulated against measured pressure, tests outside the expected-poor group", parity),
           ("trailing_edge", "Pressure near the trailing edge of the outer wing over the angle of attack", trailing_edge),
           ("histories", "Residual and force histories of the main cases", histories),
           ("boundary_layer", "Eddy viscosity and skin friction near the nose", boundary_layer),
           ("scenario_cp", f"Scenario runs of test {QUESTION}: pressure at three stations", scenario_cp),
           ("refinement_cp", "Pressure on ever finer grids against the tunnel, at two conditions", refinement_cp),
           ("flat_plate", "Skin friction on the flat plate", flat_plate)]

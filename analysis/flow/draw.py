#!/usr/bin/env python3
"""Pictures of the packed flow files next to the wing, to check them by eye.

    python analysis/flow/draw.py <folder with the files> <case_id> --out <folder>

Reads only <case_id>.json, <case_id>.bin and the wing surface of the grid, so it shows what the page receives.
Writes flow_<case_id>_sonic.png, _lines.png, _vortex.png and, if the case was extracted with --checks, _check.png.
"""
import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                                                                             # noqa: E402
import numpy as np                                                                                          # noqa: E402
import pyvista as pv                                                                                        # noqa: E402
from matplotlib.cm import ScalarMappable                                                                    # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, Normalize                                            # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m6flow import pack                                                                                     # noqa: E402

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
WING, PETROL = "#dcdad5", "#0a7787"
# one hue, light to dark: the ramp of the validation report from its third step on, because lighter lines vanish on the wing
DARK = LinearSegmentedColormap.from_list("blue", ["#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e", "#0a2a57"])
STYLE = {"font.size": 8, "text.color": INK, "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK2,
         "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
         "axes.spines.right": False, "axes.axisbelow": True, "legend.frameon": False, "savefig.facecolor": "#ffffff"}
UP, SPAN, X = (0, 0, 1), (0, 1, 0), (-1, 0, 0)


def wing_mesh(path):
    with np.load(path) as z:
        p, f = z["points"], z["faces"]
    tri = f[:, 3] < 0
    return pv.PolyData(p, np.r_[np.c_[np.full((~tri).sum(), 4), f[~tri]].ravel(), np.c_[np.full(tri.sum(), 3), f[tri, :3]].ravel()])


def polylines(layer):
    o = layer["offsets"].astype(int)
    cells = np.concatenate([np.r_[b - a, np.arange(a, b)] for a, b in zip(o[:-1], o[1:])])
    m = pv.PolyData(layer["position"].astype(float), lines=cells)
    m["s"] = layer["scalar"].astype(float)
    return m


def fitted(towards, points, size, angle=26.0):
    """Perspective camera in the direction `towards` (from the wing to the eye) that just shows all `points`."""
    f = -np.asarray(towards, float) / np.linalg.norm(towards)
    r = np.cross(f, UP)
    r /= np.linalg.norm(r)
    axes, ty = (r, np.cross(r, f)), np.tan(np.radians(angle / 2))
    z, at, back = points @ f, [], []
    for e, t in zip(axes, (ty * size[0] / size[1], ty)):
        lo, hi = (points @ e - t * z).max(), (points @ e + t * z).min()
        at.append(0.5 * (lo + hi))
        back.append(0.5 * (hi - lo) / t)
    eye = at[0] * axes[0] + at[1] * axes[1] + (min(back) - 0.02) * f
    return [tuple(eye), tuple(eye + f), UP], angle


def picture(wing, add, camera, size, zoom=None, scale=2):
    """One view as an image. `camera` is (position, focal point, view up) or the result of `fitted`; with `zoom` the
    projection is parallel and `zoom` is half the height of the picture in metres."""
    pl = pv.Plotter(off_screen=True, window_size=[scale * size[0], scale * size[1]], lighting="three lights")
    pl.set_background("white")
    pl.add_mesh(wing, color=WING, smooth_shading=True, split_sharp_edges=True, specular=0.0)
    add(pl)
    if len(camera) == 2:
        camera, pl.camera.view_angle = camera
    pl.camera_position = camera
    pl.reset_camera_clipping_range()
    if zoom:
        pl.enable_parallel_projection()
        pl.camera.parallel_scale = zoom
    pl.enable_anti_aliasing("ssaa")
    a = pl.screenshot(return_img=True)
    pl.close()
    return a


def trim(a, pad=20):
    """Without the empty border."""
    y, x = np.where((a < 250).any(-1))
    return a[max(y.min() - pad, 0):y.max() + pad, max(x.min() - pad, 0):x.max() + pad]


def sheet(path, title, note, views, size, bar=None):
    """Views on one page. Each is (heading, image, (left, top, width, height)) in inches below the title."""
    with plt.rc_context(STYLE):
        w, h = size[0], size[1] + 0.95
        fig = plt.figure(figsize=(w, h))
        for name, a, (x, y, dx, dy) in views:
            ax = fig.add_axes([x / w, 1 - (0.42 + y + dy) / h, dx / w, dy / h])
            ax.imshow(a)
            ax.set_anchor("NW")
            ax.set_axis_off()
            fig.text(x / w, 1 - (0.40 + y) / h, name, va="bottom", fontsize=8, color=INK)
        fig.text(0.06 / w, 1 - 0.05 / h, title, va="top", fontsize=9.5, weight="bold")
        fig.text(0.06 / w, 0.06 / h, note, va="bottom", fontsize=7, color=INK2)
        if bar:
            cmap, lim, label, ext = bar
            c = fig.add_axes([1 - 2.9 / w, 0.33 / h, 2.7 / w, 0.09 / h])
            cb = fig.colorbar(ScalarMappable(Normalize(*lim), cmap), cax=c, orientation="horizontal", extend=ext)
            cb.outline.set_visible(False)
            cb.ax.tick_params(labelsize=7, length=2)
            fig.text(1 - 2.98 / w, 0.375 / h, label, ha="right", va="center", fontsize=7.5)
        fig.savefig(path, dpi=200)
        plt.close(fig)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder")
    a.add_argument("case_id")
    a.add_argument("--out", required=True)
    a.add_argument("--grids", default="~/m6/data/grids")
    a = a.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    doc, data = pack.read(a.folder, a.case_id)
    wing = wing_mesh(Path(a.grids).expanduser() / doc["grid"] / "surface.npz")
    what = f"Mach {doc['mach']:.4g}, {doc['alpha_deg']:.3g}°, HiSA (SA) on grid {doc['grid']}, {doc['n_cells']:,} cells"
    name = lambda s: out / f"flow_{a.case_id}_{s}.png"
    s = doc["stats"]

    if "sonic" in data and len(data["sonic"]["index"]):
        d = data["sonic"]
        m = pv.PolyData(d["position"].astype(float), np.c_[np.full(len(d["index"]), 3), d["index"].astype(int)].ravel())
        m = m.compute_normals(split_vertices=False, consistent_normals=False, auto_orient_normals=False)

        def clear(pl):
            pl.enable_depth_peeling(8)
            pl.add_mesh(m, color=PETROL, opacity=0.45, smooth_shading=True)

        solid = lambda pl: pl.add_mesh(m, color=PETROL, smooth_shading=True)
        everything = np.concatenate([wing.points, m.points])
        tip = wing.points[wing.points[:, 1] > 0.88]
        views, high = [], 0.0
        for k, (head, towards, points, add, size) in enumerate((
                ("Upper side, from behind", (2.5, -0.62, 1.65), everything, solid, (1000, 760)),
                ("Tip, from behind", (0.95, 0.93, 0.54), tip + [0.0, 0.03, 0.06], clear, (1000, 560)),
                ("Lower side, from the front", (-2.1, 1.1, -1.72), everything, clear, (1000, 760)))):
            im = picture(wing, add, fitted(towards, points, size), size)
            im = im if k == 1 else trim(im)
            views.append((head, im, (0.06 + 3.4 * k, 0, 3.28, 2.5)))
            high = max(high, min(2.5, 3.28 * im.shape[0] / im.shape[1]))
        thick = max((doc.get("checks", {}).get("sonic", {}).get(f"rows_with_thick_layer_{k}", 0) for k in ("front", "rear")))
        sheet(name("sonic"), f"Sonic surface (local Mach number 1). {what}",
              f"{len(d['index']):,} triangles. Drawn outside the boundary layer: the gap to the wing is the layer"
              + (", or the separated flow behind the shock." if thick else "."), views, (10.2, high - 0.15))

    d = data["friction"]
    m = polylines(d)
    lim = (0.0, 0.005)
    lines = lambda w: (lambda pl: pl.add_mesh(m, scalars="s", cmap=DARK, clim=lim, line_width=w, show_scalar_bar=False))
    views = [("Upper side, flow from top to bottom",
              picture(wing, lines(3.0), [(0.573, 0.61, 5), (0.573, 0.61, 0), X], (1000, 960), 0.605), (0.06, 0, 3.75, 3.6)),
             ("Lower side, seen from below",
              picture(wing, lines(3.0), [(0.573, 0.61, -5), (0.573, 0.61, 0), X], (1000, 960), 0.605), (3.95, 0, 3.75, 3.6)),
             ("Upper side near the tip",
              picture(wing, lines(4.5), [(0.90, 1.075, 5), (0.90, 1.075, 0), X], (620, 960), 0.265), (7.85, 0, 2.33, 3.6))]
    sheet(name("lines"), f"Surface flow lines (wall shear stress). {what}",
          f"{len(d['offsets']) - 1} lines, {1e3 * doc['settings']['friction_spacing_m']:.1f} mm apart, drawn "
          f"{1e3 * doc['settings']['friction_lift_m']:.1f} mm above the wing.", views, (10.25, 3.62),
          (DARK, lim, "friction coefficient", "max"))

    d = data["vortex"]
    v = polylines(d)
    lim, cmap = (0.6, 1.0), DARK.reversed()
    tubes = lambda w: (lambda pl: pl.add_mesh(v, scalars="s", cmap=cmap, clim=lim, line_width=w, show_scalar_bar=False))
    views = [("From above, flow from left to right",
              picture(wing, tubes(3.0), [(1.245, 1.13, 5), (1.245, 1.13, 0), SPAN], (1500, 330), 0.165), (0.06, 0, 6.4, 1.41)),
             ("From outboard, flow from right to left",
              picture(wing, tubes(3.0), [(1.245, 6, 0.02), (1.245, 1.13, 0.02), UP], (1500, 330), 0.165), (0.06, 1.75, 6.4, 1.41)),
             ("From behind and outboard",
              picture(wing, tubes(4.0), [(1.95, 1.75, 0.40), (1.06, 1.15, 0.02), UP], (1000, 860)), (6.65, 0, 3.7, 3.18))]
    sheet(name("vortex"), f"Tip vortex (streamlines). {what}",
          f"{len(d['offsets']) - 1} streamlines through rings round the vortex core "
          f"{1e3 * (doc['settings']['vortex_seed_plane_x_m'] - 1.14664):.0f} mm behind the tip trailing edge.",
          views, (10.4, 3.2), (cmap, lim, "total pressure / free-stream total pressure", "min"))

    rows = doc.get("checks", {}).get("sonic", {}).get("foot_rows")
    if rows:
        with plt.rc_context(STYLE):
            fig, ax = plt.subplots(figsize=(5.4, 3.6))
            for key, mark in (("front", "o"), ("rear", "o")):
                r = np.array([[q["eta"], *q[key]] if key in q else [q["eta"], None, None] for q in rows], float).reshape(-1, 3)
                ax.plot(r[:, 0], r[:, 1], "-", color=INK, lw=1.6, label="wall pressure equals Cp*" if key == "rear" else None)
                ax.plot(r[:, 0], r[:, 2], mark, ms=5, mfc=PETROL, mec="white", mew=0.8, ls="none",
                        label="edge of the sonic surface" if key == "rear" else None)
            t = np.array([[np.nan if v is None else v for v in q] for q in s["shocks_x_over_c"]], float)
            ax.plot(t[:, 0], t[:, 1], "^", ms=4.5, mfc="white", mec=INK2, mew=1.1, ls="none", label="front shock")
            ax.plot(t[:, 0], t[:, 2], "s", ms=4, mfc="white", mec=INK2, mew=1.1, ls="none", label="rear or single shock")
            ax.set(xlim=(0, 1), ylim=(1.0, 0.0), xlabel="spanwise position y / 1.1963 m", ylabel="x / local chord, upper side")
            ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncol=2, fontsize=7.5, columnspacing=1.6)
            ax.set_title(f"Sonic surface against the wall pressure. Mach {doc['mach']:.4g}, {doc['alpha_deg']:.3g}°, grid "
                         f"{doc['grid']}", loc="left", fontsize=8.5, pad=34)
            thick = [q["eta"] for q in rows if "rear" in q and q["rear"][1] is None]
            if thick:
                ax.text(0.0, -0.17, f"No point for the rear edge in {len(thick)} of {len(rows)} rows: the layer is thicker than "
                        "10 mm, the surface does not reach the wall.", transform=ax.transAxes, fontsize=7, color=INK2)
            fig.savefig(name("check"), dpi=200, bbox_inches="tight", pad_inches=0.06)
            plt.close(fig)
    print("pictures:", ", ".join(sorted(p.name for p in out.glob(f"flow_{a.case_id}_*.png"))))


if __name__ == "__main__":
    main()

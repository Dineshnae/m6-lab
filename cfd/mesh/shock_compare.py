#!/usr/bin/env python3
"""Upper-surface shock position at the seven stations for several HiSA cases, side by side.

  shock_compare.py name=<case folder or wing.vtp>[@case folder] ... [--json out.json]     PYTHONPATH=~/m6/repo/src

The first case is the reference for the differences. Position is m6lab.post.shock_position (steepest compression over a
0.02 c window), searched over x/c 0.15 to 0.95 to leave out the recompression behind the leading-edge suction
peak. Where the grid spacing exceeds the window, the middle of the steepest interval is used. "+-" is half the larger of
window and spacing. "x_lev" is where Cp crosses one fixed level (the middle of the rise in the first case); it is not tied
to grid points. "slope" is dCp/d(x/c) there. With a bare .vtp give the case folder after @ (for the free stream).
"""
import argparse
import glob
import json
import pathlib

import numpy as np

from m6lab import io, post, ref


def load(arg):
    p, _, case = arg.partition("@")
    case = pathlib.Path(case or p)
    if not p.endswith(".vtp"):
        p = max(glob.glob(f"{p}/postProcessing/wingSurface/*/wing.vtp"), key=lambda q: float(q.split("/")[-2]))
    c = json.loads((case / "conditions.json").read_text())["condition"]
    fs = ref.freestream(c["mach"], c["alpha_deg"], c["re"], c["re_length_m"], c["T_inf"])
    return fs, post.cut_stations(io.read_openfoam_surface(p, fs))


def crossing(x, cp, level, near):
    """x/c where Cp rises through `level`, linear between points, nearest to `near`; nan if it never does."""
    i = np.flatnonzero((cp[:-1] < level) & (cp[1:] >= level))
    if not len(i):
        return float("nan")
    q = x[i] + (level - cp[i]) / (cp[i + 1] - cp[i]) * (x[i + 1] - x[i])
    return float(q[np.argmin(np.abs(q - near))])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+", metavar="name=path")
    ap.add_argument("--json")
    a = ap.parse_args()
    res, curves = {}, {}
    for s in a.cases:
        name, path = s.split("=", 1)
        fs, sec = load(path)
        res[name] = {}
        for k, q in sec.items():
            x, cp = q.branch("upper")
            r = post.shock_position(x, cp, fs.mach, x_range=(0.15, 0.95))
            n = int(np.searchsorted(x, r["x_c"]))
            if x[n] - x[n - 1] > post.SHOCK_WINDOW:      # slope is constant inside one interval: take its middle
                r["x_c"] = float(0.5 * (x[n] + x[n - 1]))
            res[name][str(k)] = r
            curves[name, k] = {sf: q.branch(sf) for sf in ("upper", "lower")}
    names = list(res)
    for k in ref.STATIONS:                       # one Cp level per station: middle of the rise in the first case
        x, cp = curves[names[0], k]["upper"]
        x0 = res[names[0]][str(k)]["x_c"]
        level = float(np.interp([x0 - 0.02, x0 + 0.02], x, cp).mean())
        for n in names:
            res[n][str(k)].update(level=level, x_level=crossing(*curves[n, k]["upper"], level, x0))
    grid = np.linspace(0.02, 0.98, 193)
    print("eta   " + "".join(f"| {n[:20]:>20s}: x/c  +-  slope  x_lev " for n in names))
    for k, e in ref.STATIONS.items():
        row = f"{e:4.2f}  "
        for n in names:
            r = res[n][str(k)]
            row += f"| {r['x_c']:21.4f} {r['half_width']:.3f} {r['dcp_dx']:6.2f}{' ' if r['is_shock'] else '*'} {r['x_level']:.4f}"
        for n in names[1:]:
            dc = [np.interp(grid, *curves[n, k][sf]) - np.interp(grid, *curves[names[0], k][sf])
                  for sf in ("upper", "lower")]
            res[n][str(k)]["rms_dcp_vs_first"] = float(np.sqrt(np.mean(np.square(dc))))
            row += f" || {n}-{names[0]}: dx {res[n][str(k)]['x_c'] - res[names[0]][str(k)]['x_c']:+.4f}" \
                   f" dx_lev {res[n][str(k)]['x_level'] - res[names[0]][str(k)]['x_level']:+.4f}" \
                   f" rms dCp {res[n][str(k)]['rms_dcp_vs_first']:.4f}"
        print(row)
    print("* steepest compression does not meet the shock test (supercritical ahead, jump of at least 0.1)")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(res, indent=1) + "\n", newline="\n")


if __name__ == "__main__":
    main()

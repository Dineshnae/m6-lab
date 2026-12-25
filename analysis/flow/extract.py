#!/usr/bin/env python3
"""Turn a finished HiSA case folder into the flow files of the web page (app/REPORT_SCHEMA.md, "app/data/flow/").

    python analysis/flow/extract.py ~/m6/runs/campaign/<case_id> --out <folder> [--note "text"] [--checks]

Writes <case_id>.bin and <case_id>.json. The case folder is only read. index.json is made by make_all.sh.
--checks also runs the comparisons of analysis/flow/m6flow/checks.py and stores them in the case file.
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m6flow import case as mc, contract, friction, pack, sonic, stats, vortex                                          # noqa: E402

TOL = 1e-4                                       # m, straight pieces of a line stay this close to the integrated line


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("case")
    a.add_argument("--out", required=True)
    a.add_argument("--note", default="")
    a.add_argument("--checks", action="store_true")
    a.add_argument("--grids", default="~/m6/data/grids", help="folder with <grid>/surface.npz, used by --checks")
    a = a.parse_args(argv)
    t0 = time.time()

    def say(text):
        print(f"{time.time() - t0:6.1f} s  {text}", flush=True)

    c = mc.load(a.case)
    say(f"{c.case_id}: {c.n_cells} cells, iteration {c.iteration}, {c.status}")
    kmax = int(np.searchsorted(np.median(c.height, axis=(0, 1)), 4.0))
    grid = vortex.block(c, kmax)

    s = sonic.surface(c)
    say("sonic surface: " + (f"{len(s[1])} triangles" if s else "none, the flow is subsonic everywhere"))

    f = friction.WallField(c)
    raw, sep = friction.place(f)
    lines = []
    for q in raw:
        p, cf, tt, _ = friction.finish(f, q)
        k = friction.thin(p, (cf, tt), TOL, (1e-4, 0.02))
        lines.append((p[k], cf[k], tt[k]))
    say(f"surface lines: {len(lines)}, {sum(len(l[0]) for l in lines)} points, spacing {1e3 * sep:.1f} mm")

    te, ct = vortex.tip_edge(), float(mc.chord(mc.SEMISPAN))
    centre, _, _ = vortex.core(grid, te[0] + vortex.BEHIND * ct)
    seeds = vortex.rings(centre)
    ends = (te[0] - 1.35 * ct, te[0] + mc.C_ROOT)
    wake = []
    for p, v, tt in vortex.stream(grid, seeds, *ends):
        k = friction.thin(p, (v, tt), TOL, (2e-3, 0.02))
        wake.append((p[k], v[k], tt[k]))
    say(f"tip vortex: {len(wake)} lines, {sum(len(l[0]) for l in wake)} points")

    numbers, meaning = stats.numbers(c, s, grid, wake)
    say("numbers: " + ", ".join(f"{k} {v}" for k, v in numbers.items() if not isinstance(v, dict)))
    note = a.note or (f"CFD solution (HiSA, SA model) on grid {c.grid} with {c.n_cells:,} cells, not a surrogate prediction. "
                      "The sonic surface is drawn outside the boundary layer.")
    numbers["note"] = note

    out, layers = pack.Bin(), {}
    if s:
        layers["sonic"] = pack.mesh_layer(out, "Sonic surface", s[0], s[1], s[2], "cp")
    layers["friction"] = pack.line_layer(out, "Surface flow lines", lines, "cf", 1e-6)
    layers["vortex"] = pack.line_layer(out, "Tip vortex", wake, "total pressure ratio", 1e-4)
    meta = {"schema": 1, "case_id": c.case_id, "mach": c.cond["mach"], "alpha_deg": c.cond["alpha_deg"], "grid": c.grid,
            "solver": "HiSA", "turbulence_model": "SA", "n_cells": c.n_cells, "iteration": int(float(c.iteration)),
            "bin": f"{c.case_id}.bin", "layers": layers, "stats": numbers, "definitions": meaning,
            "settings": {"friction_spacing_m": round(sep, 5), "friction_lift_m": friction.LIFT,
                         "friction_time_speed": f"{friction.SPEED:g} friction velocities",
                         "line_tolerance_m": TOL, "vortex_seed_plane_x_m": round(float(centre[0]), 5),
                         "vortex_ends_x_m": [round(float(x), 5) for x in ends],
                         "sonic_lattice_m": s[3]["lattice_m"] if s else None},
            "reader_checks": c.checks}
    if a.checks:
        from m6flow import checks
        surfaces = []
        for g in dict.fromkeys(("g2", c.grid)):                         # g2 is the mesh of the page
            path = Path(a.grids).expanduser() / g / "surface.npz"
            if path.exists():
                with np.load(path) as z:
                    surfaces.append((g, z["points"], z["faces"]))
        meta["checks"] = checks.run(c, s, f, raw, lines, wake, grid, seeds, ends, kmax, surfaces, say)
    j, b = pack.write(a.out, meta, out)
    size = j.stat().st_size + b.stat().st_size
    say(f"{b} and {j.name}: {size / 1e6:.2f} MB")
    if size > contract.MAX_BYTES:
        raise SystemExit("the files are larger than the contract allows")


if __name__ == "__main__":
    main()

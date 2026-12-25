#!/usr/bin/env python3
"""Check the flow files of the page against the contract and print what was measured on them.

    python3 analysis/flow/check.py              check app/data/flow/ and print the tables
    python3 analysis/flow/check.py --readme     the same, and write the tables into analysis/flow/README.md
    python3 analysis/flow/check.py <folder>     another folder

Plain Python 3 is enough. On the laptop, from the project folder: wsl.exe -e python3 analysis/flow/check.py
Ends with code 1 if a file breaks the contract.
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from m6flow.contract import check, strict_json  # noqa: E402

START, END = "<!-- written by check.py, do not edit -->", "<!-- end of the part written by check.py -->"


def number(v, digits=3):
    if v is None:
        return "none"
    text = f"{v:.{digits}f}"
    return f"below {10.0 ** -digits:.{digits}f}" if v and not float(text) else text


def three(s, digits=3):
    """median / 95th percentile / maximum"""
    return "none" if not s else " / ".join(number(s[k], digits) for k in ("median", "p95", "max"))


def table(head, rows):
    return "\n".join(["| " + " | ".join(r) + " |" for r in [head, ["---"] * len(head)] + rows])


def report(folder):
    index = strict_json(folder / "index.json")
    docs = [strict_json(folder / e["file"]) for e in index["cases"]]
    names = [f"M {d['mach']:g}, {d['alpha_deg']:g}°, {d['grid']}" for d in docs]

    def rows(entries):
        out = []
        for title, get in entries:
            cells = []
            for d in docs:
                try:
                    cells.append(get(d))
                except (KeyError, TypeError):
                    cells.append("none")
            out.append([title] + cells)
        return out

    size = lambda d: ((folder / d["bin"]).stat().st_size + (folder / f"{d['case_id']}.json").stat().st_size) / 1e6
    lines = lambda d, k: d["layers"][k]["offsets"]["count"] - 1
    S, C = (lambda d: d["stats"]), (lambda d: d["checks"])
    cases = rows([
        ("case", lambda d: f"`{d['case_id']}`"),
        ("label on the page", lambda d: index["cases"][docs.index(d)]["label"]),
        ("cells of the grid, iterations", lambda d: f"{d['n_cells']:,}, {d['iteration']:,}"),
        ("both files, MB", lambda d: f"{size(d):.2f}"),
        ("triangles of the sonic surface", lambda d: f"{d['layers']['sonic']['index']['count'] // 3:,}"),
        ("surface lines, vortex lines", lambda d: f"{lines(d, 'friction')}, {lines(d, 'vortex')}"),
        ("`sonic_area_percent`, upper side", lambda d: number(S(d)["sonic_area_percent"], 1)),
        ("`sonic_area_lower_percent`", lambda d: number(S(d)["sonic_area_lower_percent"], 1)),
        ("`mach_max`", lambda d: number(S(d)["mach_max"], 2)),
        ("`sonic_height_max_chord` (`_m`)", lambda d: f"{number(S(d)['sonic_height_max_chord'], 2)} ({number(S(d)['sonic_height_max_m'], 2)} m)"),
        ("`sonic_eta_max`", lambda d: number(S(d)["sonic_eta_max"], 2)),
        ("`cf_reversed_percent`", lambda d: number(S(d)["cf_reversed_percent"], 1)),
        ("`shock_merge_eta`", lambda d: number(S(d)["shock_merge_eta"], 2)),
        ("`p0_core`, `p0_core_one_chord`", lambda d: f"{number(S(d)['p0_core'], 2)}, {number(S(d)['p0_core_one_chord'], 2)}"),
        ("sides of the cells 0.08 and 0.81 m behind the tip, mm", lambda d: "; ".join(
            " x ".join(f"{a:.0f}" for a in C(d)["vortex"]["cells_at_the_tip_wake"][k]["cell_mm"]) for k in (0, 2))),
    ])
    s, f, v = (lambda d: C(d)["sonic"]), (lambda d: C(d)["friction"]), (lambda d: C(d)["vortex"])
    both = lambda get: (lambda d: f"{get(d, 'downstream')}; {get(d, 'upstream')}")
    checks = rows([
        ("**Sonic surface**: Mach-1 crossings to surface, cells", lambda d: three(s(d)["crossings_to_surface_cells"], 2)),
        ("the same, mm", lambda d: three(s(d)["crossings_to_surface_mm"], 1)),
        ("front edge to the line Cp = Cp*, cells", lambda d: three(s(d)["foot_to_critical_pressure_front_cells"], 2)),
        ("rear edge to the line Cp = Cp*, cells", lambda d: three(s(d)["foot_to_critical_pressure_rear_cells"], 2)),
        ("rows without a rear edge (layer above 10 mm)", lambda d: str(s(d)["rows_with_thick_layer_rear"])),
        ("contour of VTK to surface, mm", lambda d: three(s(d)["vtk_contour_to_surface_mm"], 1)),
        ("**Surface lines**: step halved, mm", lambda d: three(f(d)["half_step_mm"], 3)),
        ("stream tracer of VTK, mm", lambda d: three(f(d)["vtk_tracer_mm"], 1)),
        ("smallest distance of two lines on one side, mm", lambda d: number(f(d)["nearest_neighbour_mm"]["min_same_side"], 1)),
        ("smallest height above the drawn wing, mm", lambda d: number(min(c["min"] for c in f(d)["clearance_mm"].values()), 2)),
        ("length that runs upstream, %", lambda d: number(f(d)["length_running_upstream_percent"], 1)),
        ("**Tip vortex**: step halved, down; upstream, mm", both(lambda d, k: three(v(d)[f"{k}_half_step_mm"], 2))),
        ("own integration, down; upstream, mm", both(lambda d, k: three(v(d)[f"{k}_other_method_mm"], 2))),
        ("lines that reach the end, down; upstream", both(lambda d, k: "{} of {}".format(*v(d)[f"{k}_reached"]))),
        ("**Reader**: angle of shear and first-cell velocity, largest, °", lambda d: number(_angle(d["reader_checks"]["cos_shear_to_first_cell_velocity"]["min"]), 1)),
    ])
    return (f"{table([''] + names, cases)}\n\nChecks. Three numbers are median / 95th percentile / maximum.\n\n"
            f"{table([''] + names, checks)}")


def _angle(cosine):
    return math.degrees(math.acos(min(1.0, cosine)))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    folder = Path(args[0]) if args else HERE.parents[1] / "app/data/flow"
    bad = check(folder)
    text = report(folder) if not bad else ""
    print(text or "\n".join(bad))
    if text and "--readme" in sys.argv:
        path = HERE / "README.md"
        old = path.read_text(encoding="utf-8")
        a, b = old.index(START) + len(START), old.index(END)
        path.write_text(old[:a] + "\n" + text + "\n" + old[b:], encoding="utf-8", newline="\n")
        print(f"\nwritten into {path.name}")
    print(f"\n{folder}: " + ("the contract is kept" if not bad else f"{len(bad)} violation(s)"))
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()

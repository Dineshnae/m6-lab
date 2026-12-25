"""Tables of the report. Each function takes validation.json (as a dictionary) and returns (headers, rows).

Rows hold numbers, not text: the CSV files keep full precision and the report rounds with the formats of `md`.
"""
from __future__ import annotations

import csv
import math
import re

from m6lab import ref

from . import rules
from .trailing import at_least
from .verify import STEADY, near_zero


def fmt(v, spec=None):
    """Text of a table cell. None is written as 'n/a' (no value); an empty string stays empty (does not apply)."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "n/a"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, str):
        return re.sub(r"(?<![\w.\-/])-(?=\d)", "\N{MINUS SIGN}", v)          # a sign, not the hyphen of a name or a range
    if spec:
        return format(v, spec).replace("-", "\N{MINUS SIGN}") if isinstance(v, (int, float)) else str(v)
    return str(v)


def md(headers, rows, specs=(), row_specs=None):
    """Markdown table. `specs`: a format per column (None: as is). `row_specs`: for each row one format, or a list with
    one format per column, that wins if set.
    Columns of numbers are aligned right, columns with text left."""
    specs = list(specs) + [None] * (len(headers) - len(specs))
    row_specs = list(row_specs) if row_specs else [None] * len(rows)
    number = [i > 0 and all(isinstance(r[i], (int, float)) and not isinstance(r[i], bool) for r in rows if r[i] not in (None, ""))
              and any(r[i] not in (None, "") for r in rows) for i in range(len(headers))]
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---:" if n else ":---" for n in number) + "|"]
    for r, q in zip(rows, row_specs):
        q = q if isinstance(q, list) else [None] + [q] * len(headers)
        out.append("| " + " | ".join(fmt(v, w or s).replace("|", "\\|").replace("\n", " ") for v, s, w in zip(r, specs, q)) + " |")
    return "\n".join(out)


def write_csv(path, headers, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(headers)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


STATUS_MARK = {"met": "**met**", "missed": "**missed**", "not evaluated": "not evaluated", "reported": "reported (no pass mark)",
               "partly evaluated": "partly evaluated"}


def result_text(t):
    """The value of a target as text."""
    v = t["value"]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return fmt({"V1": f"{v:+.2f} %", "A1": f"{v:.4f}", "A2": f"{v:.4f}", "A3": f"{v:.3f} chord"}.get(t["id"], str(v)))
    return "n/a" if v is None else fmt(v)


def targets(J, text=False):
    h = ["target", "quantity", "limit fixed in advance", "result", "status", "reason or note"]
    rows = [[t["id"], t["what"], t["target"], result_text(t), STATUS_MARK[t["status"]] if text else t["status"],
             "; ".join(x for x in (t["reason"], t["note"]) if x)] for t in J["targets"]]
    return h, rows


def targets_report(J):
    h, rows = targets(J, text=True)
    return ["target", "quantity", "limit", "result", "status", "reason or note"], rows


def grid_study_all(J):
    return grid_study(J, "all_grids")


def cases_report(J):
    """The case table with the columns a reader needs; every column is in tables/cases.csv."""
    h = ["case", "used", "status", "note", "CL", "range of CL, %", "CD", "range of CD, counts", "CMy", "iterations", "wall time, h"]
    rows = []
    for c in J["cases"]:                                    # CL, CD and CMy of a limit cycle are means over the window (inputs.Case.coeff)
        rel_ = None if c["CL_window_range"] is None or not c["CL"] or near_zero("CL", c["CL"]) else 100 * c["CL_window_range"] / abs(c["CL"])
        note = "; ".join(x for x in (c["reason"], "mean of the last window" if c["status"] == "limit_cycle" and c.get("window_mean") else None) if x)
        rows.append([c["case_id"], c["counted"], c["status"].replace("_", " "), note, c["CL"], rel_, c["CD"],
                     None if c["CD_window_range"] is None else 1e4 * c["CD_window_range"], c["CMy"], c["iterations"],
                     None if c["wall_time_s"] is None else c["wall_time_s"] / 3600])
    return h, rows, [None, None, None, None, ".5f", ".3f", ".6f", ".2f", ".5f", ".0f", ".2f"]


def failed_runs(J):
    """Every run that broke down or was interrupted, also if it was repeated later. Such a run leaves no record in the case folder."""
    h = ["case", "how it ended", "iterations", "wall time, h", "end, UTC", "note of the run script", "afterwards"]
    num = lambda v: None if v in (None, "") else float(v)
    rows = [[r["case_id"], r["status"], num(r["iterations"]), None if num(r["wall_time_s"]) is None else num(r["wall_time_s"]) / 3600, r["finished_utc"], r["notes"] or "", r["afterwards"]]
            for r in J["failed_runs"]]
    return h, rows, [None, None, ".0f", ".2f", None, None, None]


def missing_runs(J, n=12):
    """Planned public cases without a record, grouped by the reason. A long list of cases is cut; tables/cases_not_run.csv has all of them."""
    by = {}
    for r in J["cases_not_run"]:
        by.setdefault(r["reason"], []).append(r["case_id"])
    return ["reason", "cases", "case ids"], [[k, len(v), ", ".join(v[:n]) + (f" and {len(v) - n} more" if len(v) > n else "")]
                                              for k, v in sorted(by.items(), key=lambda x: -len(x[1]))]


def cases_not_run(J):
    return ["case", "reason"], [[r["case_id"], r["reason"]] for r in J["cases_not_run"]]


def before_plan(J):
    """Runs of this wing from the shipped examples of the solvers, with their end against the time at which the hash of the plan was recorded."""
    def when(r):
        s = r["seconds_after_plan"]
        return f"{-s / 60:.0f} min before" if s <= 0 else f"{s:.0f} s after" if s < 120 else f"{s / 60:.0f} min after"
    h = ["run", "Mach", "alpha, deg", "cells", "iterations", "end, UTC", "end, against the recorded hash of the plan", "CL", "CD"]
    rows = [[r["what"], r["mach"], r["alpha_deg"], r["cells"], r["iterations"], r["end_utc"].replace("T", " ").replace("Z", ""), when(r),
             r["CL"] if r["CL"] is not None else "not computed", r["CD"] if r["CD"] is not None else "not computed"] for r in J["before_plan"]]
    return h, rows, [None, ".4f", ".2f", ",d", ".0f", None, None, ".4f", ".5f"]


def grid_properties(J):
    h = ["grid", "cells", "faces around section x along span", "first cell height, µm", "estimated y+ at the cell centre", "growth from the wall",
         "largest non-orthogonality, deg", f"faces over {J['values']['mesh.threshold']['value']:g} deg, % of internal faces"]
    rows = [[g["grid"].upper(), g["cells"], f"{g['faces_around_section']} x {g['faces_along_span']}" if g["faces_around_section"] else None,
             g["first_cell_height_um"], g["y_plus_estimate"], g["growth"], g["max_non_orthogonality_deg"], g["share_over_70_deg_percent"]]
            for g in J["grids"]]
    return h, rows, [None, ",d", None, ".2f", ".2f", ".2f", ".1f", ".1f"]


def _test_note(t):
    from .validate import info_text
    return "; ".join(x for x in (t.get("reason"), t.get("note"), info_text(t["information"]) if t.get("information") else None) if x)


def tests_report(J):
    """The tests that have a run, with fewer columns; every column and every test is in tables/tests.csv."""
    h = ["test", "Mach", "alpha, deg", "Reynolds number of the run, difference in %", "marked in advance", "taps", "RMS", "RMS, rule of A2", "bias", "MAE", "taps within 2 u_val, %",
         "median of u_val", "RMS of E / u_val", "mean area between curves", "worst section", "note"]
    rows = []
    for t in J["tests"]:
        if not t.get("case_id"):
            continue
        rows.append([t["test"], t["mach"], t["alpha_deg"], (t.get("condition_difference") or {}).get("re_percent"), "yes" if t["expected_poor"] else "", t.get("n"), t.get("rms"),
                     t.get("rms_excluding"), t.get("bias"), t.get("mae"), None if t.get("f95") is None else 100 * t["f95"], t.get("u_val_median"), t.get("rms_norm"), t.get("area_mean"),
                     t.get("worst_section"), _test_note(t)])
    return h, rows, [None, ".4f", ".2f", "+.2f", None, "d", ".4f", ".4f", "+.4f", ".4f", ".0f", ".4f", ".2f", ".4f", None, None]


def tests_sections(J):
    """The metrics of every section of every test with a counted run on G2."""
    h = ["test", "Mach", "alpha, deg", "marked in advance", "section", "eta", "taps", "RMS", "bias", "MAE", "taps within 2 u_val, %", "RMS of E / u_val", "area between curves", "R, rho 0", "R, rho 0.9",
         "shock in the data", "shock error", "shock error, same compression"]
    rows = []
    for t in J["tests"]:
        for k, s in (t.get("sections") or {}).items():
            rows.append([t["test"], t["mach"], t["alpha_deg"], "yes" if t["expected_poor"] else "", int(k), ref.STATIONS[int(k)], s["n"], s["rms"], s["bias"], s["mae"], 100 * s["f95"], s["rms_norm"], s["area"],
                         s["R"]["rho=0"], s["R"]["rho=0.9"], s["shock_in_data"], s["shock_error"] if s["shock_in_data"] else None, s["shock_error_same_branch"] if s["shock_in_data"] else None])
    return h, rows, [None, ".4f", ".2f", None, None, ".2f", "d", ".4f", "+.4f", ".4f", ".0f", ".2f", ".4f", ".1f", ".1f", None, "+.3f", "+.3f"]


def tests_missing(J):
    """The tests without a run on G2."""
    h = ["test", "Mach", "alpha, deg", "marked in advance", "reason"]
    return h, [[t["test"], t["mach"], t["alpha_deg"], "yes" if t["expected_poor"] else "", t.get("reason")] for t in J["tests"] if not t.get("case_id")], \
        [None, ".4f", ".2f", None, None]


def cases(J):
    h = ["case", "counts", "counts by", "status", "why it does not count, or note", "used for", "grid", "cells", "Mach", "alpha, deg", "iterations", "wall time, h",
         "cores", "start", "CFL limit", "residual below a uniform start at the first iteration, orders", "the same at the end, orders", "CL", "CL range", "CD", "CD range, counts", "CMy", "CMy range",
         "y+ mean", "y+ max"]
    rows = []
    for c in J["cases"]:
        note = "; ".join(x for x in (c["reason"], c.get("results_note")) if x)
        flat = " (flat)" if c.get("residual_flat") else ""
        rows.append([c["case_id"], c["counted"], c["accepted_by"], c["status"], note, ", ".join(c["used_for"]), c["grid"], c["cells"], c["mach"], c["alpha_deg"],
                     c["iterations"], None if c["wall_time_s"] is None else c["wall_time_s"] / 3600, c["cores"], " from ".join(x for x in ((c["start"] or {}).get("type"), (c["start"] or {}).get("source")) if x), c["cfl_limit"],
                     c["residual_start_orders"], None if c["residual_drop_orders"] is None else f"{c['residual_drop_orders']:.1f}{flat}", c["CL"], c["CL_window_range"], c["CD"],
                     None if c["CD_window_range"] is None else 1e4 * c["CD_window_range"], c["CMy"], c["CMy_window_range"], c["y_plus_mean"], c["y_plus_max"]])
    return h, rows, [None, None, None, None, None, None, None, "d", ".4f", ".2f", ".0f", ".2f", ".0f", None, None, ".1f", None, ".5f", ".1e", ".5f", ".2f", ".4f", ".1e", ".2f", ".2f"]


def grids(J):
    h = ["grid", "run at the NASA case", "status", "cells", "first cell centre y+, mean", "first cell centre y+, max", "CL", "CD", "CDp", "CDv", "CMy"]
    rows = [[r["grid"].upper(), r["case_id"], r["status"].replace("_", " ") + ("" if r["counted"] else " (does not count)"), r["cells"], r["y_plus_mean"],
             r["y_plus_max"], r["CL"], r["CD"], r["CDp"], r["CDv"], r["CMy"]] for r in (J["grid_study"] or {}).get("available", [])]
    return h, rows, [None, None, None, ",d", ".2f", ".2f", ".5f", ".6f", ".6f", ".6f", ".5f"]


def grid_study(J, which="main"):
    s = (J["grid_study"] or {}).get(which)
    h = ["quantity", "values, finest grid first", "estimate at zero cell size", "U95 finest grid", "U95 finest grid, %", "rule and safety factor", "order",
         "Celik order, finest three grids", "Celik GCI, %"]
    rows = []
    if s and not s.get("rejected"):
        from .ladder import order_text, rule_text
        for q in rules.COEFFS:
            r = s["coefficients"].get(q)
            if not r:
                continue
            d = 5 if q in ("CL", "CMy") else 6
            c = r.get("celik") or {}
            rows.append([q, ", ".join(f"{v:.{d}f}" for v in r["values"]), None if r.get("extrapolated") is None else f"{r['extrapolated']:.{d}f}",
                         None if r["U95"][0] is None else f"{r['U95'][0]:.{d}f}", r["U95_percent"][0], rule_text(r), order_text(r),
                         f"{c['p']:.2f}" if c.get("valid") else (c.get("status") or "n/a"), None if not c.get("valid") or c.get("gci") is None else 100 * c["gci"]])
    return h, rows, [None, None, None, None, ".2f", None, None, None, ".2f"]


def shock_study(J, which="main"):
    from .ladder import rule_text
    s = (J["grid_study"] or {}).get(which)
    h = ["station", "eta", "x/c, finest grid first", "U95 finest grid", "U95 of G3", "U95 of G2", "rule and safety factor, or reason", "other compression steepest on"]
    rows = []
    if s and not s.get("rejected"):
        for k, r in s["shocks"].items():
            k = int(k)
            g = s["grids"]
            u = r.get("U95")
            pick = lambda name: u[g.index(name)] if u and name in g else None
            rows.append([k, J["definitions"]["stations"][str(k)] if str(k) in J["definitions"]["stations"] else J["definitions"]["stations"][k],
                         ", ".join(f"{v:.3f}" for v in r["x_c"]), u[0] if u else None, pick("g3"), pick("g2"), rule_text(r) or r.get("reason"),
                         ", ".join(f"{n.upper()} (x/c {x:.3f})" for n, x in zip(g, r["steepest_x_c"]) if n in r["other_compression_on"])])
    return h, rows, [None, ".2f", None, ".3f", ".3f", ".3f", None, None]


def tap_study(J, which="main"):
    s = (J["grid_study"] or {}).get(which)
    h = ["grid", "RMS over the taps of U95(Cp)", "median", "largest", "taps with an order that may be claimed"]
    rows = []
    if s and not s.get("rejected") and s.get("taps"):
        t = s["taps"]
        for g in s["grids"]:
            rows.append([g.upper(), t["U95_rms"][g], t["U95_median"][g], t["U95_max"][g], f"{t['n_reliable_order']} of {t['n']}"])
    return h, rows, [None, ".4f", ".4f", ".3f", None]


def v3(J):
    d = J["code_to_code"] or {}
    h = ["source", "grid size", "CL", "CD", "pressure part of CD, counts", "friction part of CD, counts", "CMy"]
    rows = []
    counts = lambda r: [None if r.get(q) is None else 1e4 * r[q] for q in ("CDp", "CDv")]
    if d.get("CL") is not None:
        c = next((c for c in J["cases"] if c["case_id"] == d["case_id"]), {})
        rows.append(["HiSA, G3", c.get("cells"), d["CL"], d["CD"], *counts(c), c.get("CMy")])
    elif d.get("information"):
        i = d["information"]
        c = next(c for c in J["cases"] if c["case_id"] == i["case_id"])
        rows.append([f"HiSA, G3 ({i['status']}, for information)", c["cells"], i["CL"], i["CD"], *counts(c), c["CMy"]])
    for r in (d.get("nasa_level") or {}).get("n", []):
        rows.append([f"NASA, {r['code']}", f"{r['n']:,d} {r['count']}", r["CL"], r["CD"], *counts(r), r["CMy"]])
    lim = d.get("limits") or {}
    if lim:
        rows.append(["limits of V3", "", f"{lim['CL'][0]} to {lim['CL'][1]}", f"{lim['CD'][0]} to {lim['CD'][1]}", "", "", ""])
    for r in rows:
        if isinstance(r[1], int):
            r[1] = f"{r[1]:,d} cells"
    return h, rows, [None, None, ".5f", ".6f", ".1f", ".1f", ".5f"]


def scheme_spread(J):
    """HiSA with another limiter and another flux against the frozen schemes on the same grid, NASA case."""
    h = ["grid", "changed scheme", "end of the run", "iterations", "CL, change in %", "CD, change in counts", "CD, change in %", "pressure part, counts", "friction part, counts"]
    rows = [[r["grid"].upper(), r["scheme"], r["status"], r["iterations"], r["CL_percent"], r["CD_counts"], r["CD_percent"], r["CDp_counts"], r["CDv_counts"]]
            for r in (J.get("scheme_spread") or {}).get("rows", [])]
    return h, rows, [None, None, None, ".0f", "+.2f", "+.1f", "+.1f", "+.1f", "+.1f"]


def solutions(J):
    """RMS over the taps of the difference between two solutions, and between each solution and the tunnel."""
    d = J.get("solutions") or {}
    names = d.get("names") or []
    h = ["solution", "tunnel, test 2308"] + names[:-1]
    rows = [[r["name"], r["rms_tunnel"]] + [r["distance"][n] if names.index(n) < i else "" for n in names[:-1]] for i, r in enumerate(d.get("rows") or [])]
    return h, rows, [None] + [".4f"] * (len(h) - 1)


def boundary_layer(J):
    """Where the eddy viscosity in the wall layer passes the laminar viscosity, and the skin friction near the nose."""
    d = J.get("boundary_layer") or {}
    k, eta = d.get("stations") or [], f"{d['eta']:.2f}" if d.get("eta") else ""
    b = [f"{100 * lo:.0f} to {100 * hi:.0f} %" for lo, hi in d.get("bands") or []]
    h = ["solution", "condition"] + [f"turbulent from x/c, upper side, {ref.STATIONS[i]:.2f}" for i in k] + [f"the same, lower side, {eta}"] + \
        [f"1000 Cf, upper side, {eta}, {q} of the chord" for q in b]
    f = lambda v: [None] * len(b) if v is None else [1000 * x for x in v]
    on = lambda v: "not before mid-chord" if v is None else v
    rows = [[f"{dict(hisa='HiSA', su2='SU2').get(r['solver'], r['solver'])}, {r['grid'].upper()}", r["condition"], *(on(_at(r["upper"], i)) for i in k), on(next(iter(r["lower"].values()))),
             *f(r["friction"])] for r in d.get("rows") or []]
    rows += [[f"NASA {q['code']}, {dict(L1='finest grid', L3='about one million cells').get(q['level'], q['level'])}", "NASA case", *[""] * (len(k) + 1), *f(q["friction"])] for q in d.get("nasa") or []]
    return h, rows, [None, None] + [".4f"] * (len(k) + 1) + [".1f"] * len(b)


def _at(d, k):
    """An entry of a map over stations: the keys are numbers in memory and text after a way through the JSON file."""
    return d.get(k, d.get(str(k)))


# ---------------------------------------------------------------- scenario runs
def _scenario_rows(J, change=False):
    """(first two cells, run) for every scenario run that has ended, test by test, with the run of this report first."""
    s = J.get("scenarios") or {}
    out, seen = [], []
    for r in s.get("runs") or []:
        if r["test"] not in seen:
            seen.append(r["test"])
    for t in seen:
        ended = [r for r in s["runs"] if r["test"] == t and "settled" in r]
        rows = ([] if change else [b for b in s["base"] if b["test"] == t] if ended else []) + ended
        out += [([t, r["what"]], r) for r in rows]
    return out


def scenario_state(J):
    """Start, end and the flow behind the nose."""
    h = ["test", "set-up", "start of the run", "end of the run", "settings and start as planned", "reversed flow behind the nose, % of the area", *(f"it begins at x/c, {ref.STATIONS[k]:.2f}" for k in (3, 4, 5)),
         "turbulent from x/c, 0.65"]
    begin = lambda r, k: None if not r.get("flow") else (_at(r["flow"]["stations"], k) or ["none"])[0]
    rows = [[*a, r.get("start"), r["status"] + ("" if r["settled"] or r["status"].startswith("not ") else ", not settled"), r.get("as_planned", ""), None if not r.get("flow") else 100 * r["flow"]["share"], *(begin(r, k) for k in (3, 4, 5)),
             r.get("turbulent_from")] for a, r in _scenario_rows(J)]
    return h, rows, [None] * 5 + [".1f"] + [".3f"] * 3 + [".4f"]


def scenario_tunnel(J):
    """RMS of E at the taps, in total and per section."""
    h = ["test", "set-up", "all taps", *(f"section {k}" for k in ref.STATIONS)]
    rows = [[*a, *([None] * 8 if not r.get("tunnel") else [r["tunnel"]["rms"], *(_at(r["tunnel"]["sections"], k) for k in ref.STATIONS)])] for a, r in _scenario_rows(J)]
    return h, rows, [None, None] + [".3f"] * 8


def scenario_change(J):
    """RMS of the change of Cp against the run of this report, in total and per section."""
    h = ["test", "set-up", "all taps", *(f"section {k}" for k in ref.STATIONS)]
    rows = [[*a, *([None] * 8 if not r.get("change") else [r["change"]["rms"], *(_at(r["change"]["sections"], k) for k in ref.STATIONS)])] for a, r in _scenario_rows(J, change=True)]
    return h, rows, [None, None] + [".3f"] * 8


def scenario_loads(J):
    """Lift, both parts of the drag and the skin friction near the nose."""
    b = [f"{100 * lo:.0f} to {100 * hi:.0f} %" for lo, hi in (J.get("boundary_layer") or {}).get("bands") or []]
    h = ["test", "set-up", "CL", "CD, counts", "pressure part, counts", "friction part, counts", *(f"1000 Cf, upper side at 0.65, {q} of the chord" for q in b)]
    rows = [[*a, r["CL"], r["CD_counts"], r["CDp_counts"], r["CDv_counts"], *([None] * len(b) if not r.get("friction") else [1000 * x for x in r["friction"]])] for a, r in _scenario_rows(J)]
    return h, rows, [None, None, ".4f", ".1f", ".1f", ".1f"] + [".1f"] * len(b)


def v4(J):
    """Interval of the continuum estimate against NASA's finest-grid band, around the extrapolated and the finest-grid value."""
    d = J["continuum"] or {}
    h = ["quantity", "band of NASA's finest grids", "estimate at zero cell size", "U95 of the finest grid", "interval", "band inside",
         "value on the finest grid", "interval around it", "band inside that interval"]
    rows = []
    for q, p in (d.get("parts") or {}).items():
        n = 4 if q == "CL" else 5
        lim = d["limits"][q]
        t = lambda v: None if v is None else f"{v:.{n}f}"
        two = lambda v: None if not v else f"{v[0]:.{n}f} to {v[1]:.{n}f}"
        rows.append([q, f"{lim[0]:.{n}f} to {lim[1]:.{n}f}", t(p.get("extrapolated")) or p.get("reason"), t(p.get("U95")), two(p.get("interval")), p["inside"],
                     t(p.get("finest_value")), two(p.get("interval_around_finest")), p.get("inside_around_finest")])
    return h, rows


def v5(J):
    h = ["grid", "quantity", "HiSA", "SU2", "SU2 minus HiSA", "SU2 minus HiSA, %", "iterative uncertainty, HiSA", "iterative uncertainty, SU2", "note"]
    rows = []
    for r in (J["second_solver"] or {}).get("grids", []):
        if not r["counted"]:
            rows.append([r["grid"].upper(), "all", None, None, None, None, None, None, r.get("reason")])
            continue
        for q in rules.COEFFS:
            v = r[q]
            note = ["mean over the window of the SU2 run"] if r["su2_window_mean"] and q in rules.WITH_HISTORY else []
            if v.get("own_percent") is not None:
                note.append(f"{v['own_percent']:+.2f} % with the forces that the solvers print themselves")
            rows.append([r["grid"].upper(), q, v["hisa"], v["su2"], v["difference"], v["percent"], v["U_it_hisa"], v["U_it_su2"], "; ".join(note)])
        for k, v in r["shock"].items():
            rows.append([r["grid"].upper(), f"shock x/c, station {k}", v["hisa"], v["su2"], v["difference"], "", "", "",
                         "; ".join(([] if v["both_shocks"] else ["not a shock in both solutions"]) + ([] if not v["other_compression"] else [
                             "another compression is the steepest one in SU2" + ("" if v["difference_same_compression"] is None else f"; on the same one the difference is {v['difference_same_compression']:+.3f}")]))])
        if r.get("cp_taps"):
            rows.append([r["grid"].upper(), "RMS difference of Cp at the taps", "", "", r["cp_taps"]["rms"], "", "", "", f"{r['cp_taps']['n']} taps"])
    fm = [[None, None, ".3f", ".3f", "+.3f", None, None, None, None] if r[1].startswith("shock") else ".4f" if r[1].startswith("RMS") else None for r in rows]
    return h, rows, [None, None, ".5f", ".5f", "+.5f", "+.2f", ".1e", ".1e", None], fm


def limiter_spread(J):
    """What another limiter does to the result of SU2 at the NASA case, from development runs on the two coarser grids."""
    h = ["grid", "limiter used", "other limiter", "CL, other minus used, %", "CD, other minus used, counts", "end of the run with the other limiter", "its range of CD over the window, counts"]
    rows = [[r["grid"].upper(), r["production"], r["other"], r["CL_percent"], r["CD_counts"], r["other_status"], r["other_CD_window_range_counts"]]
            for r in (J["second_solver"] or {}).get("limiter_spread", [])]
    return h, rows, [None, None, None, "+.2f", "+.1f", None, ".2f"]


def v6(J):
    d = J["iterative"] or {}
    qs = d.get("coefficients") or list(rules.WITH_HISTORY)
    h = ["case", "grid"] + [f"{q}: {x}" for q in qs for x in ("U_it", "U_it / U_h")] + ["U_it is the change still to come for", "U_h from"]
    rows = []
    for r in d.get("cases", []):
        row = [r["case_id"], r["grid"].upper()]
        for q in qs:
            row += [r[q]["U_it"], r[q]["ratio"]]
        rest = ", ".join(q + (" (at least)" if r[q]["trend"] == STEADY else "") for q in qs if (r[q]["still_to_come"] or 0.0) > (r[q]["window_estimate"] or 0.0))
        rows.append(row + [rest, "its own grid study" if r["own_ladder"] else "the NASA-case study, same grid"])
    return h, rows, [None, None] + [".1e", ".2g"] * len(qs) + [None, None]


def v7(J):
    d = J["sweep_grid"] or {}
    h = ["condition", "quantity", "value on G2", "value on G3", "U95 on G2", "U95, %", "method"]
    rows, on_g3 = [], lambda study, q: study["coefficients"][q]["values"][study["grids"].index("g3")] if "g3" in study["grids"] else None
    a = d.get("anchor") or {}
    for q, v in a.items():
        if q == "Cp at the taps":
            rows.append(["NASA case", "Cp at the taps (RMS of U95)", "", "", v["U95_rms"], "", "per tap"])
        else:
            rows.append(["NASA case", q, v["value"], on_g3(J["grid_study"]["main"], q), v["U95"], v["U95_percent"], (J["grid_study"]["main"]["coefficients"][q]["method"])])
    for c in d.get("corners", []):
        lad, name = c.get("ladder"), f"Mach {c['mach']:g}, alpha {c['alpha_deg']:g} deg"
        if not lad or lad.get("rejected") or "g2" not in lad["grids"] or len(lad["grids"]) < 3:
            no = lad["rejected"] if (lad or {}).get("rejected") else _lacking(c["not_usable"])
            rows.append([name, "all", None, None, None, None, f"not evaluated: {no or 'fewer than three grids'}; planned grids {', '.join(g.upper() for g in c['planned_grids'])}"])
            continue
        i = lad["grids"].index("g2")
        for q in rules.COEFFS:
            r = lad["coefficients"].get(q)
            if r:
                small = near_zero(q, r["values"][i])
                rows.append([name, q, r["values"][i], on_g3(lad, q), r["U95"][i], "" if small else r["U95_percent"][i],
                             r["method"] + (", percent not given (value near zero)" if small else "")])
        if lad.get("taps"):
            rows.append([name, "Cp at the taps (RMS of U95)", "", "", lad["taps"]["U95_rms"].get("g2"), "", lad["taps"]["method"]])
    for p in d.get("planned_corners", []):
        if not any(abs(c["mach"] - p["mach"]) < 1e-4 and abs(c["alpha_deg"] - p["alpha_deg"]) < 1e-3 for c in d.get("corners", [])):
            rows.append([f"Mach {p['mach']:g}, alpha {p['alpha_deg']:g} deg", "all", None, None, None, None, f"not evaluated: {_lacking(p['not_usable'])}"
                         + ("" if p["has_g2"] else "; the campaign has no G2 run here, so G2 cannot be evaluated even when the runs finish")])
    return h, rows, [None, None, ".5f", ".5f", ".5f", ".2f", None]


def _lacking(reasons):
    """Reasons per grid as text; grids with the same reason are named together."""
    by = {}
    for g, t in sorted(reasons.items()):
        by.setdefault(t, []).append(g.upper())
    return "; ".join(f"{', '.join(g)}: {t}" for t, g in by.items())


def anchor(J):
    h = ["quantity", "G3", "G2"]
    A = J["anchor"]["grids"]
    g3, g2 = A.get("g3", {}), A.get("g2", {})
    m3, m2 = g3.get("metrics") or {}, g2.get("metrics") or {}
    pick = lambda m, g, k: (m.get(g) or {}).get(k)
    rows = [["RMS, all taps (A1)", pick(m3, "all", "rms"), pick(m2, "all", "rms")],
            ["taps in A1", pick(m3, "all", "n"), pick(m2, "all", "n")],
            ["RMS with the rule of A2", pick(m3, "plan_A2", "rms"), pick(m2, "plan_A2", "rms")],
            ["taps in A2", pick(m3, "plan_A2", "n"), pick(m2, "plan_A2", "n")],
            ["bias", pick(m3, "all", "bias"), pick(m2, "all", "bias")], ["MAE", pick(m3, "all", "mae"), pick(m2, "all", "mae")],
            ["largest |E|", pick(m3, "all", "max_abs"), pick(m2, "all", "max_abs")]]
    acc = f"±{ref.DCP_EXP:g} as "
    for rd, name in (("u95", acc + "95 %"), ("uniform", acc + "uniform bound"), ("one_sigma", acc + "one standard deviation")):
        a = ((g3.get("readings") or {}).get(rd) or {}).get("all") or {}
        b = ((g2.get("readings") or {}).get(rd) or {}).get("all") or {}
        rows.append([f"share of taps with |E| ≤ 2 u_val, {name}, %", None if a.get("f95") is None else 100 * a["f95"], None if b.get("f95") is None else 100 * b["f95"]])
        rows.append([f"RMS of E / u_val, {name}", a.get("rms_norm"), b.get("rms_norm")])
        rows.append([f"RMS of u_val, {name}", a.get("u_val_rms"), b.get("u_val_rms")])
        rows.append([f"median of u_val, {name}", a.get("u_val_median"), b.get("u_val_median")])
    rows += [["u_num in u_val", g3.get("u_num_included"), g2.get("u_num_included")], ["u_input in u_val", g3.get("u_input_included"), g2.get("u_input_included")],
             ["worst section", m3.get("worst_section"), m2.get("worst_section")]]
    fm = [".4f", "d", ".4f", "d", "+.4f", ".4f", ".3f"] + [".0f", ".2f", ".4f", ".4f"] * 3 + [None, None, "d"]
    return h, rows, [None, None, None], fm


def budget(J):
    """The parts of the uncertainty of E at a tap of test 2308. The tolerances of the inputs are those AR-138 states."""
    b, d = J["anchor"].get("budget"), J["definitions"]
    h = ["part, as a standard uncertainty of Cp", "where it comes from", "how it is read", "in u_val", "RMS over the taps, G3", "median, G3", "RMS over the taps, G2", "median, G2"]
    if not b:
        return h, []
    tol = lambda u: u * math.sqrt(3.0)                                    # the stated ± of an input, read as a uniform bound
    iu = J["anchor"].get("input_uncertainty") or {}
    three = len(((J["grid_study"] or {}).get("main") or {}).get("grids") or []) < 4

    def runs(key):
        """The runs behind an input, or why there is no value: its own pair is missing, or that of the other input."""
        own = next((m.split(": ", 1)[1] for m in iu.get("missing", []) if m.startswith(key + ": ")), None)
        return "runs with a changed value on G2" + ("" if not iu.get("reason") else f": {own or iu['reason']}")

    rows = []
    for k, name, origin, reading in (
            ("grid", "grid, u_h", f"grid study at the NASA case, U95 / {d['k']:g}", "95 % value" + ("; without an order a precautionary bound" if three else "")),
            ("iterative", "iterative, u_it", "no iteration history of Cp at the taps is stored", ""),
            ("mach", f"Mach number, ±{tol(d['u_mach']):.3f}", runs("M"), "uniform bound"),
            ("alpha_deg", f"angle of attack, ±{tol(d['u_alpha_deg']):.2f} deg", runs("alpha"), "uniform bound"),
            ("reading", f"tunnel reading, ±{ref.DCP_EXP:.2f}", "accuracy stated in AR-138", "95 % value"),
            ("total", "together, u_val", "root of the sum of the squares", "independent parts")):
        v = [b[g][k] for g in ("g3", "g2")]
        rows.append([name, origin, reading, "" if k == "total" else any(v)] + [x and x[q] for x in v for q in ("rms", "median")])
    return h, rows, [None] * 4 + [".4f"] * 4


def anchor_sections(J, grid="g3"):
    from .validate import SECOND
    a = J["anchor"]["grids"].get(grid) or {}
    m = a.get("metrics")
    h = ["section", "eta", "RMS", "bias", "squared error near the shock, %", "area between curves", "R, rho 0", "R, rho 0.9",
         "measured shock x/c", "± half tap spacing", "shock error", "shock error, same compression", "two compressions measured", "simulated shock in the full curve, x/c"]
    rows = []
    if m:
        st = J["definitions"]["stations"]
        for k, s in m["sections"].items():
            sh = s["shock_exp"]
            rows.append([int(k), st.get(str(k), st.get(k)), s["rms"], s["bias"], 100 * (m["share"][str(k)]["places"].get("shock_region") or {}).get("share", 0.0), s["area"],
                         s["R"]["rho=0"], s["R"]["rho=0.9"], sh["x_c"] if sh["is_shock"] else None, sh["half_width"], s["shock_error"],
                         s["shock_error_same_branch"], bool((sh["second_ratio"] or 0) >= SECOND), a["shock_dense"].get(str(k))])
    return h, rows, [None, ".2f", ".4f", "+.4f", ".0f", ".4f", ".1f", ".1f", ".3f", ".3f", "+.3f", "+.3f", None, ".3f"]


def error_places(J):
    """Where the squared error of test 2308 sits, for our runs and for NASA's finest-grid solutions."""
    from .validate import PLACES
    A = J["anchor"]["grids"]
    src = [(f"HiSA {g.upper()}", A[g]["metrics"]["places"]) for g in ("g3", "g2") if (A.get(g) or {}).get("counted")]
    src += [(f"{r['code']}, finest grid", r["places"]) for r in J["nasa"] if r["level"] == "L1"]
    ours = lambda n: n.startswith("HiSA")
    h = ["place", "taps"] + [f"{n}: {x}" for n, _ in src for x in ["share of the squared error, %", "RMS of E"] + ["RMS of u_val"] * ours(n)]
    rows = []
    for p, text in PLACES.items():
        have = next((d[p]["n"] for _, d in src if p in d), None)
        if have:
            rows.append([text, have] + [v for n, d in src for v in [100 * d[p]["share"], d[p]["rms"]] + [d[p]["u_val"]] * ours(n)])
    return h, rows, [None, None] + [x for n, _ in src for x in [".0f", ".3f"] + [".3f"] * ours(n)]


def anchor_sections_g2(J):
    return anchor_sections(J, "g2")


def nasa(J):
    s = rules.LIM["A3_stations"]
    h = [f"solution (NASA case, Mach {rules.NASA_CASE['mach']:g})", "level", "RMS, all taps", "RMS with the rule of A2", "bias", "MAE", f"largest shock error, stations {s[0]} to {s[-1]}",
         "largest shock error on the measured branch", "worst section"]
    rows = [[r["code"], {"L1": "finest", "L3": "about 1 M cells"}.get(r["level"], r["level"]), r["rms"], r["rms_A2"], r["bias"], r["mae"],
             r["largest_shock_error_1_5"], r["largest_same_branch_1_5"], r["worst_section"]] for r in J["nasa"]]
    return h, rows, [None, None, ".4f", ".4f", "+.4f", ".4f", ".3f", ".3f", None]


def tests(J):
    h = ["test", "Mach", "alpha, deg", "Reynolds number, million", "Reynolds number of the run, difference in %", "marked in advance as likely to be poor", "case", "taps", "RMS", "taps, rule of A2",
         "RMS, rule of A2", "bias", "MAE", "share of taps with |E| ≤ 2 u_val, %", "median of u_val", "RMS of E / u_val", "area between curves, mean", "worst section",
         "reversed flow on the upper surface, %", "status or note"]
    rows = []
    for t in J["tests"]:
        rf = (t.get("reversed_flow") or {}).get("whole")
        rows.append([t["test"], t["mach"], t["alpha_deg"], t["re_million"], (t.get("condition_difference") or {}).get("re_percent"), "yes" if t["expected_poor"] else "", t.get("case_id"),
                     t.get("n", t["taps"]), t.get("rms"), t.get("n_excluding"), t.get("rms_excluding"),
                     t.get("bias"), t.get("mae"), None if t.get("f95") is None else 100 * t["f95"], t.get("u_val_median"), t.get("rms_norm"), t.get("area_mean"), t.get("worst_section"),
                     None if rf is None else 100 * rf, _test_note(t) or t["status"]])
    return h, rows, [None, ".4f", ".2f", ".2f", "+.2f", None, None, "d", ".4f", "d", ".4f", "+.4f", ".4f", ".0f", ".4f", ".2f", ".4f", None, ".1f", None]


def tests_why(J):
    h = ["test", "worst section", "RMS there", "worst section without the flagged taps", "RMS there without them", "where the error of that section sits"]
    rows = [[t["test"], t["worst_section"], t["worst_rms"], t["worst_clean"], t["worst_clean_rms"], t["worst_clean_why"]] for t in J["tests"] if t.get("worst_clean_why")]
    return h, sorted(rows, key=lambda r: -r[4]), [None, None, ".4f", None, ".4f", None]


def trailing(J):
    d = J["trailing"] or dict(groups=[])
    h = ["nominal Mach number", "tests", "tunnel: below the free stream from, deg", "simulation: below the free stream from, deg", "simulation earlier by, deg"]
    never = lambda g, v: f"not up to {g['alpha_top']:.1f}" if v is None else f"{v:.1f}"
    rows = []
    for g in d["groups"]:
        a, b = g["onset_tunnel"], g["onset_simulated"]
        rows.append([f"{g['nominal_mach']:.2f}", g["n_tests"], never(g, a), never(g, b), f"{g['early']:.1f}" if g["early"] is not None else f"more than {at_least(g['alpha_top'] - b)}" if b is not None else "n/a"])
    return h, rows, [None, "d", None, None, None]


def trailing_tests(J):
    h = ["test", "Mach", "alpha, deg", "mean Cp near the trailing edge, tunnel", "mean Cp near the trailing edge, simulation on G2", "simulated wall shear points upstream there, % of the area",
         "RMS of Cp over all taps", "case"]
    return h, [[r["test"], r["mach"], r["alpha_deg"], r["tunnel"], r["simulated"], None if r["reversed"] is None else 100 * r["reversed"], r["rms"], r["case_id"]] for r in (J["trailing"] or dict(rows=[]))["rows"]], \
        [None, ".4f", ".2f", "+.3f", "+.3f", ".0f", ".4f", None]


def refinement(J):
    h = ["condition of the grid study", "tunnel test next to it", "test minus study, Mach", "test minus study, alpha, deg", "grid", "cells", "RMS of Cp, all taps", "RMS, sections 1 to 4",
         "RMS, sections 5 to 7", "reversed wall shear around sections 5 to 7, % of the upper surface", "reversed wall shear on the whole upper surface, %"]
    rows = [[f"Mach {q['mach']:g}, alpha {q['alpha_deg']:g} deg", q["test"], q["d_mach"], q["d_alpha_deg"], r["grid"].upper(), r["cells"], r["rms"], r["rms_inner"], r["rms_outer"],
             *(None if r[k] is None else 100 * r[k] for k in ("reversed_outer", "reversed_whole"))] for q in J["refinement"] for r in q["grids"]]
    return h, rows, [None, None, "+.4f", "+.2f", None, ",d", ".3f", ".3f", ".3f", ".0f", ".0f"]


def flat_plate(J):
    d = J["flat_plate"] or {}
    h = ["grid", "cells", "Cf at the station", "difference from CFL3D, same grid, %", "difference from FUN3D, same grid, %",
         "largest difference from the finest NASA values, %", "residual drop, orders", "change of the drag over the last 1000 iterations, %"]
    rows = [[r["grid"], r["cells"], r["cf"], r["diff_percent_same_grid"].get("CFL3D"), r["diff_percent_same_grid"].get("FUN3D"),
             r["largest_diff_percent_finest"], r["residual_drop_orders"], 100 * r["cd_rel_change_last_1000"]] for r in d.get("runs", [])]
    rows += [[r["grid"], r["cells"], "not used", "", "", "", "", None if r["cd_rel_change_last_1000"] is None else 100 * r["cd_rel_change_last_1000"]] for r in d.get("not_used", [])]
    rows.sort(key=lambda r: -r[1])
    return h, rows, [None, "d", ".7f", "+.2f", "+.2f", "+.2f", ".1f", ".2g"]


def provenance(J):
    """For each block of results: the cases, solver versions, grids and other files behind it (hashes of the cases: case_files)."""
    h = ["results", "cases", "solver and version", "grids", "other files, sha256 (first 12 digits)"]
    by = {c["case_id"]: c for c in J["cases"]}
    files = {f["path"]: f["sha256"] for f in J["files"]}
    rows = []

    def add(name, ids, extra=()):
        ids = [i for i in dict.fromkeys(ids) if i in by]
        rows.append([name, ", ".join(ids) or "none", ", ".join(sorted({f"{by[i]['solver']} {by[i]['solver_version'] or 'version not recorded'}" for i in ids})) or "n/a",
                     ", ".join(sorted({by[i]["grid"].upper() for i in ids})) or "n/a",
                     ", ".join(f"{f.rsplit('/', 1)[-1]} {files[f][:12]}" for f in dict.fromkeys(extra) if f in files) or "none"])

    exp = [J["tunnel_table"]["file"]] if J["tunnel_table"]["file"] else []
    nasa_files = [f["path"] for f in J["files"] if "NASA" in " ".join(f["roles"]) and "tunnel" not in " ".join(f["roles"])]
    forces = [f for f in nasa_files if "forces" in f]
    made = lambda text: [f["path"] for f in J["files"] if any(text in r for r in f["roles"])]
    t = {x["id"]: x for x in J["targets"]}
    add("set-up of every record", [], made("frozen set-up"))
    add("V1", [], t["V1"]["files"] + made("flat-plate runs"))
    pairs = [i for r in (J["second_solver"] or {}).get("grids", []) if r["counted"] for i in (r["hisa"], r["su2"])]
    for k in ("V2", "V3", "V4", "V5", "V6", "V7"):
        add(k, t[k]["case_ids"] + (pairs if k == "V5" else []), forces if k == "V3" else made("two limiters") if k == "V5" else [])
        if k == "V4":
            rows[-1][-1] = "band: Diskin and others 2018, table 5 (see References)"
    corner = [c["id"] for q in (J["sweep_grid"] or {}).get("corners", []) for c in q["cases"].values()]
    add("V7, other conditions", corner)
    add("A1 to A4", t["A1"]["case_ids"] + [e["case_id"] for e in J["anchor"]["grids"].values() if e.get("counted")], exp)
    add("input uncertainty", [v for r in (J["anchor"].get("input_uncertainty") or {}).get("runs", {}).values() for v in (r["plus"], r["minus"])])
    add("all other tests", [x["case_id"] for x in J["tests"] if x.get("counted")], exp)
    add("solutions of NASA", [], nasa_files)
    return h, rows


def case_files(J):
    """Hashes of the files of every record that is used for a number of the report."""
    h = ["case", "solver and version", "grid", "used for", "case.json", "taps.csv", "sections.csv", "history.csv"]
    files = {f["path"]: f["sha256"] for f in J["files"]}
    rows = []
    for c in J["cases"]:
        if not c["used_for"]:
            continue
        got = {p.rsplit("/", 1)[-1]: files.get(p, "")[:12] for p in c["files"]}
        rows.append([c["case_id"], f"{c['solver']} {c['solver_version'] or 'version not recorded'}", c["grid"].upper(), "; ".join(c["used_for"])]
                    + [got.get(n) for n in ("case.json", "taps.csv", "sections.csv", "history.csv")])
    return h, rows


def v6_report(J, n=rules.V6_ROWS):
    """The cases with the largest ratios; the full table is tables/v6.csv."""
    h, rows, spec = v6(J)
    ratio = [i for i, x in enumerate(h) if x.endswith("U_h") and i > 1]
    rows = sorted(rows, key=lambda r: -max([r[i] for i in ratio if r[i] is not None], default=0.0))
    return h, rows[:n], spec


def provenance_report(J, n=8):
    """The same with long lists of cases replaced by their number; the next table names them."""
    h, rows = provenance(J)
    for r in rows:
        k = r[1].count(",") + 1
        if k > n:
            r[1] = f"{k} cases, marked in the next table"
    return h, rows


def scenarios(J):
    """Every planned scenario run and the run it is held against, one row each with everything that is known (CSV only)."""
    S = list(ref.STATIONS)
    h = ["run", "test", "Mach", "alpha, deg", "set-up", "start", "end of the run", "settled", "settings and start as planned", "deviation from the plan", "grad(U) in the run folder", "runs that broke down before", "reason", "compared with",
         "iterations", "RMS of E, all taps", *(f"RMS of E, section {k}" for k in S), "RMS change of Cp, all taps", "largest change", *(f"RMS change, section {k}" for k in S),
         "reversed flow behind the nose, share", *(f"begin of the reversed flow, station {k}" for k in (3, 4, 5)), "turbulent from x/c, station 3", "CL", "CD, counts", "pressure part, counts", "friction part, counts",
         "Cf, 0 to 1 % chord", "Cf, 1 to 2 % chord", "Cf, 5 to 10 % chord"]
    rows, s = [], J.get("scenarios") or {}
    for r in (s.get("base") or []) + (s.get("runs") or []):
        t, c, f = r.get("tunnel") or {}, r.get("change") or {}, r.get("flow") or {}
        rows.append([r["case_id"], r["test"], r.get("mach"), r.get("alpha_deg"), r["what"], r.get("start"), r.get("status"), r.get("settled"), r.get("as_planned"), r.get("deviation"), r.get("grad_U_file"), r.get("n_broken"), r.get("reason"),
                     r.get("base"), r.get("iterations"), t.get("rms"), *(_at(t.get("sections") or {}, k) for k in S), c.get("rms"), c.get("max_abs"), *(_at(c.get("sections") or {}, k) for k in S),
                     f.get("share"), *((_at(f.get("stations") or {}, k) or [None])[0] for k in (3, 4, 5)), r.get("turbulent_from"), r.get("CL"), r.get("CD_counts"), r.get("CDp_counts"), r.get("CDv_counts"),
                     *(r.get("friction") or [None] * 3)])
    return h, rows


def files(J):
    h = ["file", "role", "sha256"]
    return h, [[f["path"], ", ".join(f["roles"]), f["sha256"]] for f in J["files"]]


def versions(J):
    return ["software", "version"], [[k, v] for k, v in J["versions"].items()]


def values(J):
    h = ["key", "value", "unit", "definition", "status", "case ids"]
    return h, [[k, v["value"], v["unit"], v["definition"], v["status"], " ".join(v["case_ids"])] for k, v in J["values"].items()]


def field_list(J):
    """Unit and definition of the numbers of validation.json outside the block `values`."""
    return ["field", "unit", "definition"], [["how to read this list", "", J["fields_rule"]]] + [[k, v["unit"], v["definition"]] for k, v in J["fields"].items()]


CSV_TABLES = dict(targets=targets, cases=cases, failed_runs=failed_runs, cases_not_run=cases_not_run, before_plan=before_plan, grids=grids, grid_study=grid_study, shock_study=shock_study,
                  tap_study=tap_study, v3=v3, scheme_spread=scheme_spread, solutions=solutions, boundary_layer=boundary_layer, v4=v4, v5=v5, limiter_spread=limiter_spread, v6=v6, v7=v7, anchor=anchor, budget=budget, anchor_sections=anchor_sections,
                  anchor_sections_g2=anchor_sections_g2, error_places=error_places, nasa=nasa, tests=tests, tests_sections=tests_sections, tests_why=tests_why, trailing=trailing, trailing_tests=trailing_tests, refinement=refinement, flat_plate=flat_plate,
                  provenance=provenance, case_files=case_files, scenarios=scenarios, grid_properties=grid_properties, files=files, versions=versions, values=values, fields=field_list)


def write_all(J, folder):
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for name, fn in CSV_TABLES.items():
        r = fn(J)
        write_csv(folder / f"{name}.csv", r[0], r[1])
        out.append(name)
    return out

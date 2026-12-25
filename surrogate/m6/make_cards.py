"""Model card, datasheet and croissant.json, generated from results.json and the dataset folder. No number is typed by hand.

    python surrogate/m6/make_cards.py RESULTS_FOLDER DATASET_FOLDER [CARD_FOLDER]

Texts are in templates/. A digit in a template outside a placeholder is refused unless it is part of a name on the ALLOWED list.
Placeholders: {{path/to/value|format}}  {{table:name}}  {{owner:what}}  {{#if path}} .. {{else}} .. {{/if}}
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
from importlib.metadata import version
from pathlib import Path

import regimes

HERE = Path(__file__).resolve().parent
CELLS_RATIO = (958320 / 368640) ** (1 / 3)                       # mean cell size of g2 over that of g3, from the numbers of cells
V7 = HERE.parents[1] / "report/validation/tables/v7.csv"     # uncertainty of grid g2 at three conditions, from the validation report
NAMES = {"nearest": "Nearest run", "linear": "Linear interpolation", "idw": "Inverse distance", "tps": "Thin-plate spline",
         "podgp": "POD + Gaussian process", "nfield": "Neural-field ensemble"}
SETS = {"cv": "Cross-validation", "tunnel": "Tunnel-condition runs", "hidden": "Hidden points"}
GROUPS = {"all": "all", "interior": "inside the hull", "edge": "outside the hull"}
KNOWN = {"interior": ", blind", "edge": ", announced"}             # added to these names for the hidden points
TOKEN = re.compile(r"\{\{(.+?)\}\}", re.S)
IF = re.compile(r"\{\{#if ([^{}]+)\}\}\n?((?:(?!\{\{#if ).)*?)\{\{/if\}\}\n?", re.S)
ALLOWED = [r"`[^`]*`", r"\bM6\b", r"\bg[0-4]\b", r"\bAR-138\b", r"\bGRIDPRO|TMR\b", r"\b90 % (?:whole-field )?band\b", r"\b0\.96 and 0\.99\b",
           r"\bsection \d+\b", r"\bRAI 1\.0\b", r"\bCroissant 1\.1\b"]
MISSING, PRIVATE = "not available", "not published"
FORBIDDEN = [r"validated (?:solver|model|code|surrogate)", r"(?:surrogate|model) (?:is |was )?validated", r"validated against", r"grid[- ]independen", r"asymptotic range",
             r"second[- ]order convergence", r"within (?:the )?experimental", r"(?:experimental|measured) (?:CL|CD|CMy|lift|drag|loads?|forces?)", r"SU2 confirms",
             r"compliant with", r"\bcertified\b", r"first M6 dataset", r"guarantee",
             r"\b(?:excellent|outstanding|remarkabl\w*|impressive\w*|superb|robust\w*|powerful|state[- ]of[- ]the[- ]art|high[- ]fidelity|world[- ]class|flawless|perfect|"
             r"(?:highly|very) accurate|cutting[- ]edge|seamless\w*)\b"]


class CardError(ValueError):
    pass


# ---------------------------------------------------------------- templates
def lint(text):
    bare = TOKEN.sub(" ", text)
    for a in ALLOWED:
        bare = re.sub(a, " ", bare, flags=re.M)
    return [f"line {i}: {s.strip()[:90]}" for i, s in enumerate(bare.splitlines(), 1) if re.search(r"\d", s)]


def claims(text):
    """Claims this project does not make (SPEC section 2.2), found in a finished card."""
    return [f"line {i}: '{m[0]}'" for i, s in enumerate(text.splitlines(), 1) for f in FORBIDDEN if (m := re.search(f, s, re.I))]


def dig(ctx, path, strict=True):
    o = ctx
    for k in path.strip().split("/"):
        if isinstance(o, dict) and k in o:
            o = o[k]
        elif isinstance(o, list) and k.isdigit() and int(k) < len(o):
            o = o[int(k)]
        elif strict:
            raise CardError(f"no entry '{path}'")
        else:
            return None
    return o


def show(v, spec="", none=MISSING):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return none
    return format(v, spec) if spec else str(v)


def render(text, ctx, tables):
    bad = lint(text)
    if bad:
        raise CardError("numbers typed in the template: " + "; ".join(bad[:8]))

    def choose(m):
        yes, _, no = m[2].partition("{{else}}")
        return (yes if dig(ctx, m[1], False) else no).lstrip("\n")
    while IF.search(text):
        text = IF.sub(choose, text)

    def fill(m):
        t = m[1].strip()
        if t.startswith("table:"):
            return markdown(*tables[t[6:]](ctx))
        if t.startswith("owner:"):
            return f"**[OWNER TO FILL IN: {t[6:].strip()}]**"
        if t.startswith("#") or t.startswith("/") or t == "else":
            raise CardError(f"block mark left over: {t}")
        path, _, spec = t.partition("|")
        return show(dig(ctx, path), spec.strip())
    out = re.sub(r"\n{3,}", "\n\n", TOKEN.sub(fill, text)).strip() + "\n"
    if claims(out):
        raise CardError("claims this project does not make: " + "; ".join(claims(out)[:8]))
    return out


def markdown(head, rows):
    if not rows:
        return "None."
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(str(c) for c in r) + " |" for r in rows)])


# ---------------------------------------------------------------- tables
def sets_of(c):
    return {"cv": c["cv"]["models"], **{k: v["models"] for k, v in (c.get("test") or {}).items()}}


def one_run(k):
    """What stands in the place of a value of a single run: such values of the hidden set are not published."""
    return PRIVATE if k == "hidden" else MISSING


def t_models(c):
    rows = []
    for m, v in c["cv"]["models"].items():
        f, l = v["field"]["all"], v["loads"]["all"]
        rows.append([NAMES[m] + (" **(selected)**" if m == c["selection"]["selected"] else ""), show(f["rmse"], ".4f"), show(f["worst_rmse"], ".4f"),
                     show(f["shock_score_pct"], ".2f"), show(f["paired_mae_pct"], ".2f"), f"{f['n_missed']} / {f['n_false']} of {f['n_ref']}",
                     show(l["CL"]["mae"], ".5f"), show(1e4 * l["CD"]["mae"], ".2f"), show(l["CMy"]["mae"], ".5f")])
    return ["Model", "Cp RMSE", "Worst run", "Shock-position error, % chord", "Matched shocks only", "Missed / false shocks", "CL error", "CD error, counts", "CMy error"], rows


def t_tests(c):
    rows = []
    for k, v in (c.get("test") or {}).items():
        for m, q in v["models"].items():
            f, l = q["field"]["all"], q["loads"]["all"]
            rows.append([SETS[k], NAMES[m], f["n_runs"], show(f["rmse"], ".4f"), show(f.get("worst_rmse"), ".4f", one_run(k)), show(f["shock_score_pct"], ".2f", one_run(k)),
                         one_run(k) if f["n_ref"] is None else f"{f['n_missed']} / {f['n_false']} of {f['n_ref']}", show(l["CL"]["mae"], ".5f"), show(1e4 * l["CD"]["mae"], ".2f"), show(l["CMy"]["mae"], ".5f")])
    return ["Set", "Model", "Runs", "Cp RMSE", "Worst run", "Shock-position error, % chord", "Missed / false shocks", "CL error", "CD error, counts", "CMy error"], rows


def ahead(c):
    """Models with a lower error than the selected one, on every set that has been scored."""
    m, out = c["selection"]["selected"], []
    where = {"cv": "in cross-validation", "tunnel": "at the tunnel conditions", "hidden": "at the hidden points"}
    for k, v in sets_of(c).items():
        for q, key in (("Cp RMSE", "rmse"), ("shock-position error", "shock_score_pct")):
            mine = v[m]["field"]["all"][key]
            names = [NAMES[n] for n in v if n != m and mine is not None and v[n]["field"]["all"][key] is not None and v[n]["field"]["all"][key] < mine]
            if names:
                out.append(f"{where[k]}, {q}: {', '.join(names)}")
    return "Models with a lower error than the selected one: " + "; ".join(out) + "." if out else (
        "On every set scored so far no other model, simple controls included, has a lower Cp RMSE or shock-position error.")


def t_paired(c):
    m, rows = c["selection"]["selected"], []
    for key, name, u in (("rmse", "Cp RMSE", "+.4f"), ("shock_score_pct", "shock-position error, % chord", "+.2f")):
        for p in c["cv"]["paired"]:
            if p["metric"] == key and m in (p["model_a"], p["model_b"]):
                s = 1 if p["model_a"] == m else -1
                lo, hi = sorted((s * p["lo95"], s * p["hi95"]))
                rows.append([NAMES[p["model_b"] if s == 1 else p["model_a"]], name, show(s * p["a_minus_b"], u), f"{show(lo, u)} to {show(hi, u)}"])
    return ["Selected model minus", "Quantity", "Difference", "95 % bootstrap interval over runs"], rows


def t_regions(c):
    s, m = {k: v for k, v in sets_of(c).items()}, c["selection"]["selected"]
    get = {k: v[m]["field"]["all"] for k, v in s.items()}
    names = ["whole wing", *get["cv"]["regions"], "within 0.05 chord of a shock", "away from shocks"]
    val = lambda f, n: {"whole wing": f["rmse"], "within 0.05 chord of a shock": f["rmse_near_shocks"], "away from shocks": f["rmse_away_from_shocks"]}.get(n, f["regions"].get(n))
    def cell(f, n):
        w = f.get("regions_worst", {}).get(n) or ({"rmse": f["worst_rmse"], "case": f["worst_case"]} if n == "whole wing" and "worst_case" in f else None)
        return show(val(f, n), ".4f") + (f" (worst {w['rmse']:.4f}, `{w['case']}`)" if w else "")
    return ["Region", *(SETS[k] for k in s)], [[n, *(cell(f, n) for f in get.values())] for n in names]


def split_groups(d):
    """all, inside, outside; only "all" if nothing lies outside the hull."""
    return [(g, v) for g, v in d.items() if g == "all" or "edge" in d]


def t_groups(c):
    s, m = sets_of(c), c["selection"]["selected"]
    rows = []
    for k, v in s.items():
        for g, f in split_groups(v[m]["field"]):
            l = v[m]["loads"][g]
            rows.append([SETS[k], GROUPS[g] + (KNOWN.get(g, "") if k == "hidden" and dig(c, "x/parts", False) else ""), f["n_runs"], show(f["rmse"], ".4f"),
                         show(f.get("worst_rmse"), ".4f", one_run(k)) + (f" (`{f['worst_case']}`)" if f.get("worst_case") else ""),
                         show(f["shock_score_pct"], ".2f", one_run(k)), show(l["CL"]["mae"], ".5f"), show(1e4 * l["CD"]["mae"], ".2f"), show(l["CMy"]["mae"], ".5f")])
    return ["Set", "Runs relative to the training hull", "Runs", "Cp RMSE", "Worst run", "Shock-position error, % chord", "CL error", "CD error, counts", "CMy error"], rows


def t_nose(c):
    s = c["x"]["regimes"]
    row = lambda name, k, u, unit="": [name, *(show(s[f"{k}_{g}"], u) + unit for g in ("separated", "rest"))]
    return ["In front of " + s["nose_pct"] + " % chord", f"{s['n_separated']} runs that separate", f"{s['n_rest']} other runs"], [
        row(f"Cp RMSE, upper side between {s['span']} of the semispan", "rmse", ".3f"), row("Cp RMSE, whole wing, both sides", "wing", ".3f"),
        row(f"Share inside the 90 % band, upper side between {s['span']} of the semispan", "band", ".0f", " %")]


def t_separated(c):
    use = {r["case_id"]: r for r in c["_cases"]}
    place = {"nose": "behind the nose", "shock": "behind the shock"}
    return ["Run that separates", "Use", "Mach", "Alpha", "Where", "Reversed flow behind the nose, % of that area", "Over the whole chord, %"], [
        [r["case_id"], used(use[r["case_id"]]), use[r["case_id"]]["mach"], use[r["case_id"]]["alpha_deg"], place[r["kind"]], f"{100 * r['reversed_share']:.0f}", f"{100 * r['reversed_share_chord']:.0f}"]
        for r in sorted((r for r in c["_regimes"] if r["kind"]), key=lambda r: r["kind"])]


def t_stations(c):
    s, m = {k: v for k, v in sets_of(c).items() if k != "hidden"}, c["selection"]["selected"]
    rows = []
    for i, d in enumerate(s["cv"][m]["stations"]):
        r = [f"{i + 1} ({d['eta']:.2f})", show(d["cell_pct_chord"], ".1f")]
        for v in s.values():
            q = v[m]["stations"][i]
            r += [f"{q['section_rmse']:.4f} ({q['worst_rmse']:.4f})", show(q["shock_score_pct"], ".2f"), f"{q['n_missed']} / {q['n_false']} of {q['n_ref']}"]
        rows.append(r)
    return ["Station (y / semispan)", "Cell at the shock, % chord", *(f"{SETS[k]}: {x}" for k in s for x in ("Cp RMSE (worst run)", "shock error, % chord", "missed / false"))], rows


def t_loads(c):
    m, rows = c["selection"]["selected"], []
    for k, v in sets_of(c).items():
        for n, f, u in (("CL", 1, ".5f"), ("CD", 1e4, ".2f"), ("CMy", 1, ".5f")):
            d = v[m]["loads"]["all"][n]
            rows.append([SETS[k], n + (", counts" if n == "CD" else ""), show(f * d["mae"], u), show(None if d.get("max_abs") is None else f * d["max_abs"], u, one_run(k)) + (f" (`{d['worst_case']}`)" if d.get("worst_case") else ""),
                         "calibrated on these" if k == "cv" else f"{d['hits_90']} of {d['n_runs']}"])
    return ["Set", "Load", "Mean absolute error", "Largest error", "Runs inside the 90 % band"], rows


def t_coverage(c):
    m, rows = c["selection"]["selected"], []
    at = lambda e, n, k: "band needs more runs" if e["mean_width"] is None else one_run(k) if e.get(n) is None else f"{100 * e[n]:.1f} %"
    for k, v in (c.get("test") or {}).items():
        for g, d in split_groups(v["models"][m]["coverage"]):
            for q, e in d["pointwise"].items():
                w = d["whole_field"][q]
                few = "band needs more runs"
                rows.append([SETS[k], GROUPS[g], d["n_runs"], f"{100 * float(q):.0f} %",
                             f"{100 * e['coverage']:.1f} %" if e["mean_width"] is not None else few, f"{100 * e['worst_run']:.1f} %" if e.get("worst_run") is not None else one_run(k),
                             at(e, "steep_coverage", k),
                             at(e, "shock_coverage", k) + (f" ({e['shock_runs']} runs)" if None not in (e["mean_width"], e.get("shock_coverage")) else ""),
                             f"{w['hits']} of {w['n']}" if w["mean_width"] is not None else few, show(e["mean_width"], ".4f")])
    return ["Set", "Runs", "Number", "Nominal level", "Wing area inside the band", "Worst run", "Steepest 5 % of the area", "Within 0.05 chord of a shock", "Whole wing inside the whole-field band", "Mean width of the band, Cp"], rows


def t_curve(c):
    rows = []
    for k, q in c["curve"].items():
        for m, ds in q.items():
            if m in ("idw",):
                continue
            for name, f, u in (("Cp RMSE", "rmse", ".4f"), ("shock error, % chord", "shock_score_pct", ".2f")):
                rows.append([SETS[k], NAMES[m], name, "; ".join(f"{d['n_fit'] if d['n_fit'] != 'all' else d['n_fit_largest']}: {show(d[f], u)}" for d in ds)])
    return ["Set", "Model", "Quantity", "Training runs: value"], rows


def t_openings(c):
    k = c["lock"]
    return ["Set", "Opened (UTC)", "Runs", "Reason", "Model hash", "Code hash"], [
        [SETS[o["set"]], o["utc"], o["n_runs"], o["reason"], o["model_sha256"][:12], o["code_sha256"][:12]] for o in k["openings"]]


def t_experiment(c):
    e = dig(c, "test/tunnel/experiment", False)
    if not e:
        return [], []
    f = lambda d: [show(d["surrogate - CFD"], ".4f"), show(d["CFD - tunnel"], ".4f"), show(d["surrogate - tunnel"], ".4f")]
    rows = [["all", "", "", e["all"]["n_taps"], *f(e["all"])]] + [[t["test"], f"{t['mach']:.4f}", f"{t['alpha_deg']:.2f}", t["n_taps"], *f(t)] for t in e["tests"]]
    return ["Test", "Mach", "Alpha, deg", "Taps", "Surrogate minus CFD", "CFD minus tunnel", "Surrogate minus tunnel"], rows


def t_grid(c):
    rows = []
    for cond, v in (c.get("grid_error") or {}).items():
        for g, d in v["runs"].items():
            e = v["difference"].get(f"g2 - {g}")
            rows.append([f"{ {'nasa': 'NASA case', 'tun': 'Tunnel test 2308'}[cond] }, Mach {d['mach']:g}, alpha {d['alpha_deg']:g} deg, Re {d['re_million']:.2f} million", g, f"{d['n_cells']:,}" if d.get("n_cells") else "", d["status"],
                         f"{d['CL']:.4f}", f"{1e4 * d['CD']:.1f}", f"{d['CMy']:.4f}", f"{e['CL_pct']:+.2f} %, {e['CD_counts']:+.1f} counts, {e['CMy_pct']:+.2f} %" if e else ""])
    return ["Condition", "Grid", "Cells", "Status", "CL", "CD, counts", "CMy", "g2 minus this grid (CL, CD, CMy)"], rows


def grid_u95(rows):
    """The uncertainty of grid g2 from the table of the validation report: one entry for each condition whose grid study could be evaluated."""
    at, num = {}, lambda s: float(s) if s not in (None, "") else None
    for r in rows:
        at.setdefault(r["condition"], {})[r["quantity"]] = {k: num(r[n]) for k, n in (("g2", "value on G2"), ("g3", "value on G3"), ("u95", "U95 on G2"), ("pct", "U95, %"))}
    at = {k: q for k, q in at.items() if all(q.get(n) and None not in (q[n]["g2"], q[n]["g3"], q[n]["u95"]) for n in ("CL", "CD", "CMy"))}
    step = [1e4 * (q["CD"]["g3"] - q["CD"]["g2"]) for q in at.values()]
    if not at:
        return None
    # the change from g2 to g3 carried on to zero cell size with a fixed order p: how far the errors of two conditions are apart
    h = CELLS_RATIO
    apart = {p: (max(step) - min(step)) * h**p / (h**p - 1) for p in (1, 2)}
    return {"at": at, "n": len(at), "level": 95, "cd_from": min(step), "cd_to": max(step), "apart1": apart[1], "apart2": apart[2], "limit": 10 * math.ceil(apart[2] / 10)}


def t_u95(c):
    rows = []
    for cond, q in c["x"]["u95"]["at"].items():
        cell = lambda n, f, spec: f"{f * q[n]['g2']:{spec}} ± {f * q[n]['u95']:{spec}} ({q[n]['pct']:.0f} %)" if q[n]["pct"] is not None else "close to zero"
        rows.append([cond, cell("CL", 1, ".4f"), cell("CD", 1e4, ".0f"), cell("CMy", 1, ".4f"), f"{1e4 * (q['CD']['g3'] - q['CD']['g2']):+.1f}"])
    return ["Condition", "CL on g2", "CD on g2, counts", "CMy on g2", "CD on g3 minus CD on g2, counts"], rows


def t_timing(c):
    return ["Step", "Calls", "Wall time, s", "Processor time, s"], [[t["step"], t["calls"], f"{t['wall_s']:.0f}", f"{t['cpu_s']:.0f}"] for t in c["timing"]]


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def used(r):
    """Design point or tunnel test of a row of cases.csv."""
    return r["split"] + (f" {r['design_order']}" if r["design_order"] else f" (test {r['test']})")


def t_runs(c):
    L = {r["case_id"]: r for r in c["_loads"]}
    rows = []
    for r in c["_cases"]:
        q = L[r["case_id"]]
        rows.append([r["case_id"], used(r), r["mach"], r["alpha_deg"], r["status"] + (", absolute ranges" if r["accepted_by"] == "absolute ranges" else ""),
                     r["iterations"], r["solver_starts"], r["start_type"], *(f"{float(r[k]):.1e}" if r[k] else "" for k in ("U_it_CL", "U_it_CD", "U_it_CMy")), f"{float(q['CL']):.5f}", f"{1e4 * float(q['CD']):.1f}", f"{float(q['CMy']):.5f}"])
    return ["Case", "Use", "Mach", "Alpha", "Status", "Iterations", "Solver starts", "Start", "U_it CL", "U_it CD", "U_it CMy", "CL", "CD, counts", "CMy"], rows


def t_excluded(c):
    return ["Case", "Use", "Mach", "Alpha", "Status", "Iterations", "U_it CL", "U_it CD", "U_it CMy", "Reason"], [
        [r["case_id"], r["split"] + (f" (test {r['test']})" if r["test"] else ""), r["mach"], r["alpha_deg"], r["status"], r["iterations"], r["U_it_CL"], r["U_it_CD"], r["U_it_CMy"], r["reason"]] for r in c["_excluded"]]


def t_files(c):
    return ["File", "Content"], [[f"`{k}`", t] for k, (_, t) in FILE_TEXT.items()] + [["`croissant.json`", "Machine-readable description (Croissant 1.1, RAI 1.0)."]]


def t_limits(c):
    a = c["dataset"]["acceptance"]
    return ["Coefficient", "Largest iterative uncertainty accepted"], [
        [k, f"{1e4 * v:g} counts" if k == "CD" else f"{v:g}, or {100 * a['U_it_share'][k]:g} % of {k} if that is larger"] for k, v in a["U_it_absolute"].items()]


def t_columns(c):
    return ["Column of cases.csv", "Meaning"], [[f"`{k}`", COLUMN_TEXT[k][1]] for k in COLUMN_TEXT]


TABLES = {k[2:]: v for k, v in globals().items() if k.startswith("t_")}
COLUMN_TEXT = {                                      # type for croissant, meaning
    "case_id": ("sc:Text", "name of the run"), "split": ("sc:Text", "train = design point, tunnel = wind-tunnel condition (never used for training or tuning)"),
    "mach": ("sc:Float", "free-stream Mach number"), "alpha_deg": ("sc:Float", "angle of attack, degrees"),
    "re_million": ("sc:Float", "Reynolds number in millions, on the mean aerodynamic chord of the tunnel model"),
    "design_order": ("sc:Integer", "place in the design; any prefix covers the range"), "test": ("sc:Integer", "number of the wind-tunnel test with this condition"),
    "fold": ("sc:Integer", "cross-validation fold, training runs only"), "hull_vertex": ("sc:Integer", "1 if the run is a corner of the convex hull of the training conditions"),
    "in_training_hull": ("sc:Integer", "1 if a tunnel condition lies inside that hull"), "status": ("sc:Text", "verdict of the convergence monitor"),
    "accepted_by": ("sc:Text", "monitor, or absolute ranges (near zero lift, see the rules)"), "iterations": ("sc:Integer", "pseudo-time iterations"),
    "residual_drop_orders": ("sc:Float", "how far the final residual lies below that of a uniform start, orders of magnitude"), "range_CL_pct": ("sc:Float", "range of CL over the last window, percent of its mean"),
    "range_CD_counts": ("sc:Float", "range of CD over the last window, counts"), "range_CMy_pct": ("sc:Float", "range of CMy over the last window, percent of its mean"),
    "U_it_CL": ("sc:Float", "iterative uncertainty of CL"), "U_it_CD": ("sc:Float", "iterative uncertainty of CD"), "U_it_CMy": ("sc:Float", "iterative uncertainty of CMy"),
    "start_type": ("sc:Text", "warm = from a finished run, cold = from the free stream"), "start_from": ("sc:Text", "run that gave the start solution"),
    "solver_starts": ("sc:Integer", "how often the solver was started for this run"), "cfl_max": ("sc:Float", "limit of the pseudo-time CFL number"),
    "y_plus_mean": ("sc:Float", "mean y+ of the wall cells, cell centre"), "y_plus_max": ("sc:Float", "largest y+ of the wall cells, cell centre"),
    "machine": ("sc:Text", "machine that computed the run"), "template_hash": ("sc:Text", "hash of the solver settings, the same in all runs")}
MARK_TEXT = {                                        # columns of regimes.csv
    "case_id": ("sc:Text", "name of the run"), "mach": ("sc:Float", "free-stream Mach number"), "alpha_deg": ("sc:Float", "angle of attack, degrees"),
    "reversed_share": ("sc:Float", f"share of the upper surface between {100 * regimes.PATCH[0]:.0f} and {100 * regimes.PATCH[1]:.0f} % chord and between {regimes.SPAN_TEXT} of the semispan where the wall shear points upstream"),
    "separated": ("sc:Integer", f"1 if that share is at least {regimes.LIMIT:g}"),
    "friction_minimum_x_c": ("sc:Float", f"x/c behind the nose where the skin friction stops falling and rises again, in front of {regimes.NOSE:g}, upper side, same part of the span; empty in separated runs, where the separation covers it"),
    "reversed_share_chord": ("sc:Float", f"share of the upper surface over the whole chord, between {regimes.SPAN_TEXT} of the semispan, where the wall shear points upstream"),
    "kind": ("sc:Text", f"nose: separated = 1; shock: not separated behind the nose, but reversed_share_chord at least {regimes.LIMIT_CHORD:g}, the flow separates behind the shock; empty: neither")}
FILE_TEXT = {
    "cases.csv": ("text/csv", "One row per accepted run: condition, use, convergence, provenance. Row i belongs to row i of the arrays."),
    "loads.csv": ("text/csv", "CL, CD, CMy and the pressure and friction parts of CD, from the solver, at the iteration of the stored fields."),
    "excluded.csv": ("text/csv", "Runs that were left out or are not finished, with the reason."),
    "regimes.csv": ("text/csv", "Which runs separate behind the leading edge or behind the shock (kind), the shares of reversed flow that decide it, and where the skin friction behind the nose has its minimum."),
    "cp.npy": ("application/x-npy", "Pressure coefficient, float32, runs x faces."),
    "cf.npy": ("application/x-npy", "Shear force on the wing per area divided by the dynamic pressure, float32, runs x faces x 3 (x, y, z)."),
    "surface_mesh.npz": ("application/x-npz", "points, faces (triangles padded with -1), centres, outward normals and areas of the wing faces, metres."),
    "build.json": ("application/json", "Counts, tolerances and the largest differences found by the checks of the build.")}


# ---------------------------------------------------------------- context
def against_cv(c, m):
    """The hidden points inside the hull against cross-validation inside the hull, whole wing and the places that differ most. Totals only."""
    a, b = dig(c, f"test/hidden/models/{m}/field/interior", False), c["cv"]["models"][m]["field"]["interior"]
    if not a:
        return None
    pick = lambda f: {"rmse": f["rmse"], "nose": f["regions"]["x/c below 0.10"], "outer": f["regions"]["eta 0.50 to 0.95"], "shocks": f["rmse_near_shocks"]}
    return {"hidden": pick(a), "cv": pick(b), "n": a["n_runs"], "worse": a["rmse"] > b["rmse"]}


def hidden_parts(c, m):
    """Totals of the hidden points inside the hull, which were blind, and outside it, which had been announced. None if the two do not fall together."""
    t = dig(c, f"test/hidden/models/{m}", False)
    if not t or "edge" not in t["field"] or t["field"]["edge"]["n_runs"] != c["hidden_counts"].get("outside_design"):
        return None
    return {name: {"n": t["field"][g]["n_runs"], "rmse": t["field"][g]["rmse"], "CL": t["loads"][g]["CL"]["mae"], "CD": 1e4 * t["loads"][g]["CD"]["mae"]}
            for name, g in (("blind", "interior"), ("announced", "edge"))}


APART = (0.012, 0.35)                 # Mach number and degrees: a hidden point was drawn again if a training point was closer in both (campaign/PLAN.md, block D)


def easier(c):
    """How many tunnel conditions lie closer to a training run than the hidden points were allowed to, and the error of the selected model there and at the others.
    None if there are fewer than three on one side, or if the error is not smaller there."""
    runs, train = dig(c, "test/tunnel/runs", False), [(float(r["mach"]), float(r["alpha_deg"])) for r in c["_cases"] if r["split"] == "train"]
    if not runs:
        return None
    side = {True: [], False: []}
    for r in runs:
        side[any(abs(float(r["mach"]) - m) < APART[0] - 1e-9 and abs(float(r["alpha_deg"]) - a) < APART[1] - 1e-9 for m, a in train)].append(float(r["rmse"]))
    if min(map(len, side.values())) < 3:
        return None
    err = {k: (sum(v * v for v in q) / len(q)) ** 0.5 for k, q in side.items()}
    return {"n": len(side[True]), "of": len(runs), "near": err[True], "rest": err[False], "n_rest": len(side[False]), "mach": f"{APART[0]:g}", "alpha": f"{APART[1]:g}"} if err[True] < err[False] else None


def flow_marks(c):
    """The runs that regimes.csv marks as separated, and where the skin friction behind the nose is lowest in the others."""
    sep, rest = ([r for r in c["_regimes"] if bool(r["separated"]) == q] for q in (True, False))
    if not sep:
        return None
    (test, start), low = ({r["case_id"]: r[k] for r in c["_cases"]} for k in ("test", "start_from")), [r["friction_minimum_x_c"] for r in rest]
    tests = sorted(test[r["case_id"]] for r in sep if test[r["case_id"]])
    mark = {r["case_id"]: bool(r["separated"]) for r in c["_regimes"]}
    source = {r["case_id"]: mark.get(start[r["case_id"]]) for r in sep}                 # was the run that gave the start separated? None: it is not in the dataset
    starts = None if None in source.values() else {"separated": sum(source.values()), "attached": sum(not v for v in source.values()),
                                                   "tests": bool(tests) and all(v for k, v in source.items() if test[k])}
    aft = [100 * r["reversed_share_chord"] for r in rest if r.get("kind") == "shock"]
    other = [100 * r["reversed_share_chord"] for r in rest if "kind" in r and not r["kind"]]
    return {"n": len(sep), "shock": {"n": len(aft), "limit": 100 * regimes.LIMIT_CHORD, "low": min(aft), "high": max(aft), "next": max(other)} if aft and other else None,
            "n_train": len(sep) - len(tests), "tests": " and ".join(tests), "limit_pct": 100 * regimes.LIMIT, "span": regimes.SPAN_TEXT,
            "patch_pct": f"{100 * regimes.PATCH[0]:.0f} and {100 * regimes.PATCH[1]:.0f}", "n_rest": len(rest), "starts": starts,
            "nose_pct": " to ".join(sorted({f"{100 * v:.1f}" for v in (min(low), max(low))}, key=float)) if low and None not in low else None}


def context(results, dataset):
    c = json.loads((Path(results) / "results.json").read_text())
    d = Path(dataset)
    c["_cases"], c["_loads"], c["_excluded"] = read(d / "cases.csv"), read(d / "loads.csv"), read(d / "excluded.csv")
    c["_regimes"] = regimes.read(d / "regimes.csv")
    m, v = c["selection"]["selected"], c["cv"]["models"]
    x = {"selected": m, "name": NAMES[m], "is_podgp": m == "podgp", "cv": v[m], "provisional": not c["selection"]["final"], "waiting": "; ".join(c["waiting"]),
         "field_scored": "nfield" in v, "n_out_public": len([r for r in c["_excluded"] if r["status"] != "pending"]), "n_pending": len([r for r in c["_excluded"] if r["status"] == "pending"])}
    x["ahead"] = ahead(c)
    lost = sorted(r["test"] for r in c["_excluded"] if r["split"] == "tunnel" and r["status"] != "pending")
    x["tests_left_out"] = ", ".join(lost)
    opened = [o["set"] for o in c["lock"]["openings"]]
    x["reopened"] = " and ".join(SETS[k].lower() for k in SETS if opened.count(k) > 1)
    for k in ("tunnel", "hidden"):
        t = dig(c, f"test/{k}/models/{m}", False)
        x[k] = t
        if t:
            q = t["coverage"]["all"]["pointwise"]["0.9"]
            x[f"{k}_cov"] = q["mean_width"] is not None and q.get("shock_coverage") is not None and {"area": 100 * q["coverage"], "shock": 100 * q["shock_coverage"]}
            x[f"{k}_opened"] = [o for o in c["lock"]["openings"] if o["set"] == k][-1]["utc"]
            x[f"{k}_twice"] = len([o for o in c["lock"]["openings"] if o["set"] == k]) > 1
    x["scored"], x["easier"] = bool(x["tunnel"] or x["hidden"]), easier(c)
    f = Path(results) / "tables/regimes.csv"
    x["regimes"], x["high"] = (g(regimes.read(f)) if f.exists() else None for g in (regimes.summary, regimes.high_mach))
    x["area"] = regimes.by_area(regimes.read(f), c["_regimes"]) if f.exists() else None
    drop = [float(r["residual_drop_orders"]) for r in c["_cases"] if r.get("residual_drop_orders")]
    enough = c["facts"]["monitor"].get("residual_orders")
    x["drop"] = {"low": min(drop), "high": max(drop), "limit": enough} if enough and len(drop) == len(c["_cases"]) and max(drop) < enough else None
    x["inside"], x["parts"], x["flow"] = against_cv(c, m), hidden_parts(c, m), flow_marks(c)
    x["nose_pct"], x["span"] = regimes.NOSE_TEXT, regimes.SPAN_TEXT              # the regions of scoring.py with the same limits
    n = (c.get("hidden_counts") or {}).get("left_out")
    why = json.loads((HERE / "page_texts.json").read_text(encoding="utf-8")).get("hidden_left_out", [])
    x["lost"] = {"n": n, "blind": bool(x["parts"]), "why": " ".join(why) if len(why) == n and c["mode"] == "real" else None} if n and x["hidden"] else None
    w = v[m]["field"]["all"]["worst_case"]
    x["worst"] = next({"case": r["case_id"], "mach": r["mach"], "alpha": r["alpha_deg"]} for r in c["_cases"] if r["case_id"] == w)
    if x["tunnel"]:
        r = max(c["test"]["tunnel"]["runs"], key=lambda q: q["rmse"])
        x["worst_tunnel"] = {"test": next(q["test"] for q in c["_cases"] if q["case_id"] == r["case_id"]), "mach": f"{r['mach']:.4f}", "alpha": f"{r['alpha_deg']:.2f}", "rmse": r["rmse"]}
    g = dig(c, "grid_error/nasa/difference", False) or {}
    for k in ("g3", "g4"):
        q = g.get(f"g2 - {k}")
        x[f"grid_{k}"] = q and {"CD": f"{abs(q['CD_counts']):.1f} counts {'above' if q['CD_counts'] > 0 else 'below'}", "CL": f"{abs(q['CL_pct']):.2f} % {'above' if q['CL_pct'] > 0 else 'below'}"}
    x["u95"] = grid_u95(read(V7)) if c["mode"] == "real" and V7.is_file() else None
    if g.get("g2 - g3"):
        q, l = g["g2 - g3"], v[m]["loads"]["all"]
        x["load_ratio"] = {n: abs(q[n]) / l[n]["mae"] if l[n]["mae"] else None for n in ("CL", "CD")}
    x["n_faces"], x["n_cells"] = f"{c['n_faces']:,}", f"{c['facts']['grid']['cells']:,}"
    x["err"] = {k: {"n": q["field"]["all"]["n_runs"], **{a: q["field"]["all"].get(b) for a, b in (("rmse", "rmse"), ("worst", "worst_rmse"), ("shock", "shock_score_pct"))},
                    "CL": q["loads"]["all"]["CL"]["mae"], "CD": 1e4 * q["loads"]["all"]["CD"]["mae"], "CMy": q["loads"]["all"]["CMy"]["mae"]}
                for k, q in (("cv", v[m]), ("tunnel", x["tunnel"]), ("hidden", x["hidden"])) if q}
    x["n_public"], x["stand_in"] = len(c["_cases"]), c["dataset"].get("stand_in")
    if c["envelope"].get("share_of_designed_area") is not None:
        x["share"] = 100 * c["envelope"]["share_of_designed_area"]
    x["polygon"] = ", ".join(f"({a:.4f}, {b:.2f})" for a, b in c["envelope"]["polygon"])
    x["absolute"] = ", ".join(r["case_id"] for r in c["_cases"] if r["accepted_by"] == "absolute ranges")
    c["x"] = x
    return c


# ---------------------------------------------------------------- croissant
OWNER = "OWNER TO FILL IN"


def croissant(c, dataset):
    """Croissant 1.1 description with the RAI 1.0 fields that apply."""
    d = Path(dataset)
    ctx = {"@language": "en", "@vocab": "https://schema.org/", "sc": "https://schema.org/", "cr": "http://mlcommons.org/croissant/", "rai": "http://mlcommons.org/croissant/RAI/",
           "dct": "http://purl.org/dc/terms/", "conformsTo": "dct:conformsTo", "citeAs": "cr:citeAs", "column": "cr:column", "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
           "examples": {"@id": "cr:examples", "@type": "@json"}, "data": {"@id": "cr:data", "@type": "@json"}, "equivalentProperty": "cr:equivalentProperty", "extract": "cr:extract", "field": "cr:field", "fileProperty": "cr:fileProperty", "fileObject": "cr:fileObject",
           "fileSet": "cr:fileSet", "format": "cr:format", "includes": "cr:includes", "isLiveDataset": "cr:isLiveDataset", "jsonPath": "cr:jsonPath", "key": "cr:key", "md5": "cr:md5",
           "parentField": "cr:parentField", "path": "cr:path", "recordSet": "cr:recordSet", "references": "cr:references", "regex": "cr:regex", "repeated": "cr:repeated",
           "replace": "cr:replace", "samplingRate": "cr:samplingRate", "separator": "cr:separator", "source": "cr:source", "subField": "cr:subField", "transform": "cr:transform"}
    files = [{"@type": "cr:FileObject", "@id": n, "name": n, "description": t, "contentUrl": n, "encodingFormat": e, "contentSize": f"{(d / n).stat().st_size} B",
              "sha256": hashlib.sha256((d / n).read_bytes()).hexdigest()} for n, (e, t) in FILE_TEXT.items() if (d / n).exists()]
    flow = c["x"]["flow"]
    field = lambda rs, n, typ, text, ref=None: {"@type": "cr:Field", "@id": f"{rs}/{n}", "name": n, "description": text, "dataType": typ,
                                                "source": {"fileObject": {"@id": f"{rs}.csv"}, "extract": {"column": n}}, **({"references": {"field": {"@id": ref}}} if ref else {})}
    head = read(d / "cases.csv")
    cols = [k for k in COLUMN_TEXT if head and k in head[0]]
    loads = [("CL", "lift coefficient"), ("CD", "drag coefficient"), ("CMy", "pitching-moment coefficient about the root leading edge, nose up positive"), ("CDp", "pressure part of CD"), ("CDv", "friction part of CD")]
    a = c["dataset"]["accepted"]
    return {"@context": ctx, "@type": "sc:Dataset", "name": "m6lab-onera-m6-rans-sweep", "conformsTo": ["http://mlcommons.org/croissant/1.1", "http://mlcommons.org/croissant/RAI/1.0"],
            "description": ("DRY RUN, not the dataset. " if c["banner"] else "") + f"Steady RANS runs of the ONERA M6 wing on one structured grid (g2, wing faces: {c['n_faces']}): {a['train']} design points and {a['tunnel']} wind-tunnel conditions, "
            "each with surface pressure, wall shear stress and loads. Solver HiSA in OpenFOAM, Spalart-Allmaras model. Computed data, not measurements.",
            "url": OWNER, "license": OWNER, "creator": {"@type": "sc:Person", "name": OWNER}, "datePublished": c["created_utc"][:10], "version": "1.0.0", "citeAs": OWNER, "isLiveDataset": False,
            "keywords": ["computational fluid dynamics", "RANS", "transonic", "ONERA M6", "surrogate modelling"], "distribution": files,
            "recordSet": [{"@type": "cr:RecordSet", "@id": "cases", "name": "cases", "description": FILE_TEXT["cases.csv"][1], "key": {"@id": "cases/case_id"},
                           "field": [field("cases", k, COLUMN_TEXT[k][0], COLUMN_TEXT[k][1]) for k in cols]},
                          {"@type": "cr:RecordSet", "@id": "loads", "name": "loads", "description": FILE_TEXT["loads.csv"][1], "key": {"@id": "loads/case_id"},
                           "field": [field("loads", "case_id", "sc:Text", "name of the run", "cases/case_id"), *(field("loads", k, "sc:Float", t) for k, t in loads)]},
                          {"@type": "cr:RecordSet", "@id": "regimes", "name": "regimes", "description": FILE_TEXT["regimes.csv"][1], "key": {"@id": "regimes/case_id"},
                           "field": [field("regimes", k, *q, "cases/case_id" if k == "case_id" else None) for k, q in MARK_TEXT.items()]}],
            "rai:dataCollection": "Numerical simulation. Settings, start solution, convergence and checks of every run are in README.md and cases.csv.",
            "rai:dataCollectionType": ["Others"],
            "rai:dataLimitations": ["One wing, one Reynolds number, one turbulence model, one grid.", "The change of the loads from grid g2 to finer grids is quoted in README.md." + (" In CD it is larger than the mean error of the surrogate." if ((c["x"].get("load_ratio") or {}).get("CD") or 0) > 1 else ""),
                                    *([f"In {flow['n']} runs the flow separates behind the leading edge (regimes.csv). Whether such a solution depends on the start was tested at one condition only."] if flow else []),
                                    "The stations at 0.96 and 0.99 of the semispan are affected by the grid at the wing tip.", "Not for design decisions."],
            "rai:dataUseCases": ["Training and testing of surrogate models of surface pressure and loads", "Teaching"],
            "rai:dataBiases": ["Runs that did not converge are left out and listed in excluded.csv. If they lie where the flow separates, the accepted runs favour attached flow."] if c["x"]["n_out_public"] else ["No finished run was left out."],
            "rai:personalSensitiveInformation": ["None"]}


def check_croissant(path, n_cases):
    """Validate with mlcroissant and read all records back. Returns a line for the log."""
    try:
        import mlcroissant
    except ImportError:
        return "croissant.json: not validated, mlcroissant is not installed"
    d = mlcroissant.Dataset(jsonld=str(path))                       # raises on an error
    n = [len(list(d.records(k))) for k in ("cases", "loads", "regimes")]
    if n != 3 * [n_cases]:
        raise CardError(f"croissant.json gives {n} records for {n_cases} runs")
    issues = d.metadata.ctx.issues.report()
    return f"croissant.json: read back with mlcroissant {version('mlcroissant')}, {n[0]} runs, " + (f"warnings: {issues}" if issues else "no error, no warning")


def make(results, dataset, cards=None):
    results, dataset, cards = Path(results), Path(dataset), Path(cards or results)
    regimes.mark(dataset)
    c = context(results, dataset)
    cards.mkdir(parents=True, exist_ok=True)
    for template, target in (("MODEL_CARD.md", cards / "MODEL_CARD.md"), ("DATASHEET.md", dataset / "README.md")):
        text = (HERE / "templates" / template).read_text(encoding="utf-8")
        mark = f"\n<!-- Written by surrogate/m6/make_cards.py from the template with sha256 {hashlib.sha256(text.encode()).hexdigest()} -->\n"      # the release compares it with the template
        target.write_text(render(text, c, TABLES).rstrip("\n") + "\n" + mark, encoding="utf-8", newline="\n")
    (dataset / "croissant.json").write_text(json.dumps(croissant(c, dataset), indent=1) + "\n", encoding="utf-8", newline="\n")
    print(check_croissant(dataset / "croissant.json", len(c["_cases"])))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    make(*sys.argv[1:4])

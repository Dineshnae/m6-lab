#!/usr/bin/env python3
"""Fills the validation part of the web app's report file from report/validation/validation.json.

    python analysis/validation/to_app.py [--json report/validation/validation.json] [--app app/data/report.json]
                                         [--out report/validation/app_report_fragment.json]

The output is a complete copy of the app file in which only the validation fields and the headline number of the
validation are replaced (app/REPORT_SCHEMA.md). Values that were not computed stay null, so the page prints "pending".
Surrogate, benchmark, versions, texts and dates are copied unchanged. Copy the result over app/data/report.json by hand.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
if (ROOT / "src" / "m6lab").exists():
    sys.path.insert(1, str(ROOT / "src"))
SOURCE = "report/validation/validation.json"
OWN = ("validation_targets", "anchor_grid", "anchor_note", "anchor_sections", "grids", "convergence", "tests",
       "solver_comparison", "flat_plate", "anchor_context", "uval_note")
HEAD = ("cp_rms_2308",)


def rnd(v, n):
    return None if v is None else round(float(v), n)


def signed(v, spec, unit):
    """A signed number as text, with a real minus sign as everywhere else on the page."""
    return f"{v:{spec}} {unit}".replace("-", "\N{MINUS SIGN}")


def target_value(t):
    v = t["value"]
    if v is None or isinstance(v, str):
        return v
    return {"V1": signed(v, "+.2f", "%"), "A1": round(v, 4), "A2": round(v, 4), "A3": round(v, 3)}.get(t["id"], v)


def fragment(J, app):
    """The app file with the validation part replaced. Raises KeyError if the app file has other targets than the plan."""
    out = json.loads(json.dumps(app))
    T = {t["id"]: t for t in J["targets"]}
    if [t["id"] for t in out["validation_targets"]] != list(T):
        raise KeyError("the targets of the app file and of validation.json differ")
    for row in out["validation_targets"]:
        t = T[row["id"]]
        note = "; ".join(x for x in (t["reason"], t["note"]) if x) or None
        row.update(value=target_value(t), met=t["met"], note=note, source=SOURCE)

    a = (J["anchor"]["grids"].get("g3") or {})
    ok = bool(a.get("counted"))
    out["anchor_grid"] = "G3" if ok else None
    cur = (J["anchor"].get("curves") or {}).get("g3") or {}
    m = a.get("metrics") or {}
    cut = J["anchor"].get("a2_excluded") or {}
    rows = []
    for s in out["anchor_sections"]:
        k = str(s["section"])
        q = (m.get("sections") or {}).get(k) or {}
        c = cur.get(k) or {}
        has = ok and bool(c.get("upper_x_c")) and bool(c.get("lower_x_c"))
        rows.append(dict(section=s["section"], eta=s["eta"], rms=rnd(q.get("rms"), 4) if ok else None,
                         shock_error=rnd(q.get("shock_error"), 3) if ok and (q.get("shock_exp") or {}).get("is_shock") else None,
                         upper_x_c=c["upper_x_c"] if has else None, upper_cp=c["upper_cp"] if has else None,
                         lower_x_c=c["lower_x_c"] if has else None, lower_cp=c["lower_cp"] if has else None,
                         **{f"a2_excluded_{sf}": [rnd(x, 4) for x in e] if (e := (cut.get(k) or {}).get(sf)) else None for sf in ("upper", "lower")}))
    out["anchor_sections"] = rows
    if ok:
        note = "x/c is on the chord of the simulated wing; every tap is compared at its own distance from the leading edge. " \
               "Shock error: steepest compression of the simulation minus the steepest one of the measurement."
        sw = [k for k, q in m["sections"].items() if q["shock_branch_switch"] and q["shock_exp"]["is_shock"]]
        if sw:
            from m6val.validate import counterpart_text
            for k in sw:
                said = counterpart_text(k, a["counterpart"].get(k) or a["counterpart"][int(k)], m["sections"][k]["shock_error_same_branch"])
                note += f" {said[0].upper()}{said[1:]}."
        out["anchor_note"] = note
        out["uval_note"] = _uval_note(J, a)               # without a result the text of the app file stays: it describes the plan
    else:
        out["anchor_note"] = None
    mach = J["values"]["cond.nasa_mach"]["value"]
    out["anchor_context"] = [dict(label=f"{r['code']}, {dict(L1='finest grid', L3='about 1 M cells')[r['level']]} (Mach {mach:.2f})", group="NASA", rms=rnd(r["rms"], 4),
                                  source=SOURCE) for r in sorted(J.get("nasa") or [], key=lambda r: (r["level"], r["code"]))]

    study = J.get("grid_study") or {}
    avail = {r["grid"]: r for r in study.get("available", []) if r["counted"]}
    fine = max((r["cells"] for r in avail.values()), default=None)
    names = sorted(set(avail) | {"g1", "g2", "g3", "g4"})
    out["grids"] = [dict(grid=g.upper(), cells=r.get("cells"), h=rnd((fine / r["cells"]) ** (1 / 3), 4) if r.get("cells") else None,
                         CL=rnd(r.get("CL"), 5), CD=rnd(r.get("CD"), 6), CDp=rnd(r.get("CDp"), 6), CDv=rnd(r.get("CDv"), 6),
                         CMy=rnd(r.get("CMy"), 5), y_plus_mean=rnd(r.get("y_plus_mean"), 2), y_plus_max=rnd(r.get("y_plus_max"), 2))
                    for g in names for r in [avail.get(g, {})]]
    out["convergence"] = _convergence(study, out["convergence"])
    out["tests"] = _tests(J)
    out["solver_comparison"] = _solver(J, out["solver_comparison"])
    out["flat_plate"] = _plate(J, out["flat_plate"])

    for h in out["headline"]:
        if h["id"] == "cp_rms_2308":
            h.update(value=rnd(T["A1"]["numbers"].get("rms"), 4), source=SOURCE if T["A1"]["numbers"].get("rms") is not None else None)
    changed = [k for k in out if out[k] != app.get(k)]
    if set(changed) - set(OWN) - {"headline"}:
        raise AssertionError(f"fields outside the validation part changed: {set(changed) - set(OWN)}")
    return out


def _uval_note(J, a):
    """What u_val contains in this state of the runs, and what it does not."""
    have, miss = [], []
    (have if a.get("u_num_included") else miss).append("the grid uncertainty of the simulation")
    (have if a.get("u_input_included") else miss).append("the effect of the stated accuracy of Mach number and angle of attack")
    have.append("the accuracy of the reading")
    miss.append("the iterative error of Cp, because the runs store no history of it")
    v = J["values"]
    return (f"u_val combines {', '.join(have[:-1])}{' and ' if have[:-1] else ''}{have[-1]}. The reading counts as {v['u_D.u95']['value']:.3f} in Cp, which assumes that the "
            f"±{v['dcp_exp']['value']:.2f} of AR-138 is a 95 % value. Not included: {'; '.join(miss)}.")


def _convergence(study, old):
    main = study.get("main") if study.get("kind") else None
    if not main or main.get("rejected"):
        return [dict(o, method=None, grid=None, order=None, extrapolated=None, u95=None, u95_percent=None, note=None) for o in old]
    sys.path.insert(0, str(HERE))
    from m6val.ladder import order_text, rule_text

    out, extra = [], []
    note = None if study["kind"] == "plan" else study["label"]
    for q in ("CL", "CD", "CMy", "CDp", "CDv"):
        r = main["coefficients"].get(q)
        if not r:
            continue
        for i, g in enumerate(main["grids"]):
            if i and g != "g2":
                continue
            e = dict(coefficient=q, grid=g.upper(), method=f"{r['method']}, {rule_text(r)}", order=order_text(r) if not i else None,
                     extrapolated=rnd(r.get("extrapolated"), 6) if not i else None, u95=rnd(r["U95"][i], 6),
                     u95_percent=rnd(r["U95_percent"][i], 2), note=note if not i else "grid used for the dataset")
            (out if not i else extra).append(e)
    return out + extra


def _tests(J):
    rows = []
    for t in J["tests"]:
        ok = bool(t.get("counted"))
        note = "; ".join(x for x in ("expected to be poor (stated in advance)" if t["expected_poor"] else None,
                                     t.get("note") or t.get("reason")) if x) or None
        g = lambda k, n: rnd(t.get(k), n) if ok else None
        rows.append(dict(test=str(t["test"]), mach=t["mach"], alpha_deg=t["alpha_deg"], taps=t["taps"], rms=g("rms", 4),
                         rms_excluding=g("rms_excluding", 4), bias=g("bias", 4), mae=g("mae", 4),
                         f95_percent=rnd(100 * t["f95"], 1) if ok and t.get("f95") is not None else None, rms_over_uval=g("rms_norm", 2),
                         area=g("area_mean", 4), worst_section=t.get("worst_section") if ok else None, note=note))
    return rows


def _solver(J, old):
    d = J.get("second_solver") or {}
    r = next((x for x in d.get("grids", []) if x["grid"] == "g3" and x["counted"]), None)
    if not r or not d.get("checks"):                      # no run, or a shock position is missing: nothing was judged
        return [dict(o, hisa=None, su2=None, difference=None, met=None, u95=None) for o in old]
    c = d["checks"]
    k, sh = max(((k, v) for k, v in r["shock"].items() if int(k) in c["stations"]), key=lambda x: abs(x[1]["difference"]))
    main = (J.get("grid_study") or {}).get("main") or {}

    def u95(kind, name, field, scale, spec, unit):
        """Grid uncertainty of the HiSA value on G3 in the unit of the difference, or None."""
        v = ((main.get(kind) or {}).get(name) or {}).get(field)
        i = main["grids"].index("g3") if "g3" in main.get("grids", []) else None
        return None if v is None or i is None or v[i] is None else f"{scale * v[i]:{spec}} {unit}"

    new = {"CL": dict(hisa=rnd(r["CL"]["hisa"], 5), su2=rnd(r["CL"]["su2"], 5), difference=signed(c["CL_percent"], "+.2f", "%"), met=c["CL_ok"],
                      u95=u95("coefficients", "CL", "U95_percent", 1, ".1f", "%")),
           "CD": dict(hisa=rnd(r["CD"]["hisa"], 6), su2=rnd(r["CD"]["su2"], 6), difference=signed(c["CD_counts"], "+.1f", "counts"), met=c["CD_ok"],
                      u95=u95("coefficients", "CD", "U95", 1e4, ".1f", "counts"))}
    out = []
    for o in old:
        if o["quantity"] in new:
            out.append(dict(o, **new[o["quantity"]]))
        elif o["quantity"].startswith("Shock position"):
            out.append(dict(o, hisa=rnd(sh["hisa"], 3), su2=rnd(sh["su2"], 3), difference=signed(sh["difference"], "+.3f", "chord"), met=c["shock_ok"],
                            u95=u95("shocks", k, "U95", 1, ".3f", "chord")))
        else:
            out.append(o)
    return out


def _plate(J, old):
    d = J.get("flat_plate")
    if not d or not d.get("runs"):
        return [dict(o, grid=None, cells=None, cf=None, cf_reference=None, difference_percent=None, met=None) for o in old]
    rows = []
    for r in sorted(d["runs"], key=lambda r: r["cells"]):
        k = max(r["diff_percent_nasa_finest"], key=lambda c: abs(r["diff_percent_nasa_finest"][c])) if r["diff_percent_nasa_finest"] else None
        last = r["grid"] == d["finest_grid"]
        met = next(t["met"] for t in J["targets"] if t["id"] == "V1") if last else None
        rows.append(dict(grid=r["grid"], cells=r["cells"], cf=rnd(r["cf"], 7), cf_reference=rnd(d["nasa_finest"].get(k), 7) if k else None,
                         difference_percent=rnd(r["largest_diff_percent_finest"], 3), met=met))
    return rows


def texts(v):
    """Every text inside a structure of the app file."""
    if isinstance(v, dict):
        v = list(v.values())
    return [x for q in v for x in texts(q)] if isinstance(v, list) else [v] if isinstance(v, str) else []


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", default=str(ROOT / SOURCE))
    p.add_argument("--app", default=str(ROOT / "app" / "data" / "report.json"))
    p.add_argument("--out", default=str(ROOT / "report" / "validation" / "app_report_fragment.json"))
    p.add_argument("--allow-development", action="store_true", help="accept a validation.json made from development data")
    a = p.parse_args(argv)
    J = json.loads(Path(a.json).read_text(encoding="utf-8"))
    if J.get("development") and not a.allow_development:
        raise SystemExit("validation.json was made from development data; the web app shows only results. "
                         "Use --allow-development for a trial.")
    app = json.loads(Path(a.app).read_text(encoding="utf-8"))
    out = fragment(J, app)
    from m6val.report import lint_claims

    bad = lint_claims("\n\n".join(texts([out[k] for k in OWN])))
    if bad:
        raise SystemExit("stopped: a text for the web app holds a wording this project does not use: " + "; ".join(bad[:5]))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    n = sum(t["value"] is not None for t in out["validation_targets"])
    print(f"wrote {a.out}: {n} of {len(out['validation_targets'])} targets with a value, {sum(t['rms'] is not None for t in out['tests'])} tests")
    return out


if __name__ == "__main__":
    main()

"""Runs every computation and collects one JSON-ready dictionary (validation.json) plus arrays for the figures.

Every number of the report, the tables and the web app comes from this dictionary. Each entry of `values` has a value,
unit, definition, case ids and a status; a value that could not be computed is null and its status says why. The numbers
of the other blocks have their unit and definition in `fields` and their case ids beside them.
"""
from __future__ import annotations

import datetime as dt
import re

import numpy as np
import pandas as pd
from m6lab import post, ref, vv

from . import fields, nose, rules, scenarios, trailing, validate, verify
from .inputs import ABSOLUTE, MONITOR, RECORD, number
from .rules import NOT_EVALUATED

SCHEMA = "m6lab-validation/1"


def public(d):
    """Drop private entries (keys starting with '_') recursively."""
    if isinstance(d, dict):
        return {k: public(v) for k, v in d.items() if not (isinstance(k, str) and k.startswith("_"))}
    if isinstance(d, (list, tuple)):
        return [public(v) for v in d]
    return d


class Values:
    def __init__(self, now):
        self.d, self.now = {}, now

    def put(self, key, value, unit="-", definition="", case_ids=(), reason=None):
        if isinstance(value, (float, np.floating)) and not np.isfinite(value):
            value, reason = None, reason or "not finite"
        self.d[key] = dict(value=value, unit=unit or "-", definition=definition, case_ids=sorted(set(case_ids)),
                           status="ok" if value is not None else NOT_EVALUATED + (f": {reason}" if reason else ""))

    def target(self, t, key, value, unit, definition):
        self.put(key, value, unit, definition, t["case_ids"], t.get("reason") if value is None else None)


def compute(inp, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    V = Values(now)
    # None unless the table holds all taps of the test: a verdict on fewer taps would be another target
    taps = None if inp.no_verdict(rules.ANCHOR_TEST) else inp.test_taps(rules.ANCHOR_TEST)
    T = {}
    T["V1"], flat = verify.flat_plate(inp)
    T["V2"], study = verify.study(inp)
    T["V3"], v3 = verify.code_to_code(inp)
    T["V4"], v4 = verify.continuum(inp, study)
    T["V5"], v5 = verify.second_solver(inp, taps)
    T["V7"], v7 = verify.sweep_grid(inp, study)
    at, anc = validate.anchor(inp, study, taps)
    T.update(at)
    tests, refined = validate.tests(inp, study), validate.refinement(inp, study, v7)
    nasa = validate.nasa_scores(inp, taps)
    apart, schemes, layer = validate.solutions(inp, taps), verify.scheme_spread(inp), nose.layer(inp)
    scn = scenarios.scenarios(inp)
    at_taps = tests_taps(tests)
    edge = trailing.trailing(tests, at_taps)
    T["V6"], v6 = verify.iterative(inp, study)
    resid = verify.residuals(inp)

    targets = []
    for tid, what, target in rules.TARGETS:
        t = T[tid]
        targets.append(dict(id=tid, what=what, target=target, status=t["status"], met=t["met"], value=t["value"],
                            reason=t["reason"], note=t["note"], numbers=t["numbers"], case_ids=t["case_ids"], files=t["files"]))
    _values(V, inp, T, flat, study, v3, v4, v5, v6, v7, anc, tests, nasa, scn, resid)
    lack = "analysis/validation/evidence/boundary_layer.json is missing or holds no run that counts"
    V.put("layer.free_stream", layer["free_stream"], "-", "eddy viscosity over laminar viscosity in the free stream of the runs", reason=lack)
    V.put("layer.depth_percent", None if layer["depth_chord"] is None else 100 * layer["depth_chord"], "%", "distance from the wall within which the largest eddy viscosity is taken, percent of the local chord", reason=lack)
    V.put("layer.eta", layer["eta"], "-", "distance of the station from the root over the semispan, for the figure and the skin friction")

    cases = [_case_row(inp, c) for c in inp.cases]
    have = {c.id for c in inp.cases} | {c.id.removesuffix("_" + c.ids["extra"]) for c in inp.cases if c.counted and c.ids["extra"]}
    not_run = [dict(case_id=k, reason=inp.no_record(k)) for k in sorted(inp.public) if k not in have]
    failed = [dict({q: r.get(q) or None for q in ("case_id", "status", "finished_utc", "notes")}, iterations=number(r.get("iterations")), wall_time_s=number(r.get("wall_time_s")),
                   afterwards=_afterwards(inp, r)) for r in inp.attempts]
    J = dict(
        schema=SCHEMA, created_utc=now.isoformat(timespec="seconds"),
        development=dict(label=inp.development) if inp.development else None,
        plan={k: v for k, v in inp.plan.items() if k != "text"},
        plan_text=_plan_sections(inp.plan.get("text")),
        problems_text=inp.problems or ["none found"],
        selection_rules=rules.SELECTION_RULES, expected_poor_rule=rules.EXPECTED_POOR,
        references=rules.REFERENCES, grids=_grid_rows(inp),
        definitions=dict(k=vv.K_NUM, u_D={q: ref.U_D[q] for q in ref.U_D}, u_mach=ref.U_MACH, u_alpha_deg=ref.U_ALPHA_DEG,
                         S_ref=ref.S_REF, c_ref=ref.C_REF, b=ref.B_SEMI, c_root=ref.C_ROOT, stations=ref.STATIONS),
        tunnel_table=dict(file=inp.exp_file, label=inp.exp_label, preliminary=inp.exp_preliminary,
                          tests=int(inp.exp.test.nunique()) if inp.exp is not None else 0,
                          rows=int(len(inp.exp)) if inp.exp is not None else 0, **inp.exp_info),
        targets=targets, flat_plate=flat, grid_study=study, code_to_code=v3, continuum=v4, second_solver=v5,
        iterative=v6, sweep_grid=v7, anchor=anc, tests=tests, trailing=edge, refinement=refined, scenarios=scn, boundary_layer=layer, solutions=apart, scheme_spread=schemes, nasa=nasa,
        nasa_ranges=validate.nasa_ranges(inp, nasa), nasa_forces=_nasa_rows(inp),
        tests_without_run=[dict(test=t["test"], reason=t["reason"]) for t in tests if not t.get("case_id")],
        cases=cases, cases_not_run=not_run, failed_runs=failed, campaign_tables=", ".join(f"`{f['path']}`" for f in inp.files.values() if "campaign results" in f["roles"]) or None,
        residual=resid, before_plan=_before_plan(inp), versions=inp.versions,
        files=sorted(inp.files.values(), key=lambda f: f["path"]), problems=inp.problems, notes=inp.notes, values=V.d, fields=fields.FIELDS, fields_rule=fields.RULE,
    )
    J["anchor"]["curves"] = curves(anc)
    mem = dict(inp=inp, study=study, anchor=anc, tests=tests, taps=taps, layer=layer, scenarios=scn, anchor_taps=anchor_taps(anc, taps), tests_taps=at_taps)
    return public(J), mem


def _afterwards(inp, r):
    """What followed on a run that broke down or was interrupted."""
    c = next((c for c in inp.cases if c.id == r["case_id"]), None)
    if c is not None:
        return f"repeated; the record of the new run says {c.words}"
    q = inp.results[r["case_id"]]
    if q is r:
        return "not repeated so far"
    return "repeated; the new run has not finished" if q["status"] == "running" else f"repeated; the new run ended as {q['status'].replace('_', ' ')}"


def _before_plan(inp):
    """Runs of this wing from the solvers' shipped examples around the time of the plan, each with its time against the recorded hash."""
    at = inp.plan.get("recorded_utc")
    if not at:
        return []
    t0, out = _time(at), []
    for r in (inp.evidence.get("runs_before_plan") or {}).get("runs", []):
        a, b = _time(r["start_utc"]), _time(r["end_utc"])
        out.append(dict({k: r.get(k) for k in ("what", "solver", "mach", "alpha_deg", "cells", "iterations", "start_utc", "end_utc", "forces", "CL", "CD")},
                        when="before" if b <= t0 else "after" if a > t0 else "across", seconds_after_plan=(b - t0).total_seconds()))
    return sorted(out, key=lambda r: r["start_utc"])


def _time(t):
    return dt.datetime.fromisoformat(t.replace("Z", "+00:00"))


def curves(anc):
    """Dense upper and lower Cp curves of the anchor runs at the stations (x/c on the sharp chord), for the web app."""
    out = {}
    for g in ("g3", "g2"):
        e = anc["grids"].get(g) or {}
        c = e.get("_case")
        if c is None or not e.get("counted") or c.sections is None:
            continue
        s = c.sections
        out[g] = {}
        for k in ref.STATIONS:
            e = {}
            for sf in ("upper", "lower"):
                d = s[(s.section == k) & (s.surface == sf)].sort_values("x_c")
                e[sf + "_x_c"], e[sf + "_cp"] = d.x_c.round(5).tolist(), d.cp.round(5).tolist()
            out[g][k] = e
    return out


def anchor_taps(anc, taps):
    """One row per tap of test 2308: measured, simulated, difference and each part of u_val."""
    if taps is None:
        return None
    t = taps[["section", "tap", "eta", "x_c", "x_c_sharp", "surface", "flag", "cp"]].rename(columns={"cp": "cp_tunnel"}).copy()
    for g in ("g3", "g2"):
        e = anc["grids"].get(g) or {}
        if "_score" not in e:
            continue
        s = e["_score"]
        un = np.broadcast_to(np.asarray(s["u_num"], float), len(t))
        ui = vv.input_uncertainty(s["s"], s["u_x"]) if len(s["s"]) else np.full(len(t), np.nan)
        t[f"cp_{g}"], t[f"E_{g}"] = e["_sim"], s["E"]
        t[f"u_num_{g}"] = un if e["u_num_included"] else np.nan
        t[f"u_input_{g}"] = ui
        t[f"u_val_{g}"] = vv.validation_uncertainty(un, np.nan_to_num(ui), ref.U_D["u95"])
        t["shock_region"] = s["shock"]
    return t


def tests_taps(tests):
    """Measured and simulated Cp at every tap of every counted test."""
    parts = []
    for r in tests:
        if "_score" not in r:
            continue
        t = r["_taps"][["section", "tap", "eta", "x_c", "surface", "flag", "cp"]].rename(columns={"cp": "cp_tunnel"}).copy()
        t.insert(0, "test", r["test"])
        t["cp_g2"] = r["_taps"].cp.to_numpy() + r["_score"]["E"]
        t["E"] = r["_score"]["E"]
        t["u_val"] = vv.validation_uncertainty(np.broadcast_to(np.asarray(r["_score"]["u_num"], float), len(t)), 0.0, ref.U_D["u95"])
        t["shock_region"], t["expected_poor"] = r["_score"]["shock"], r["expected_poor"]
        parts.append(t)
    return pd.concat(parts, ignore_index=True) if parts else None


def _nasa_rows(inp):
    if inp.nasa_forces is None:
        return []
    return inp.nasa_forces.to_dict("records")


def _plan_sections(text):
    """Sections 3 and 4 of the plan, copied word for word for the appendix."""
    if not text:
        return None
    a = text.find("## 3. Verification targets")
    b = text.find("## 5. Scenario runs")
    # heading levels are lowered so that the plan fits below an appendix heading; the words are unchanged
    return re.sub(r"^#", "##", text[a:b].strip(), flags=re.M) if 0 <= a < b else None


def _start(inp, c):
    """How the run was started. The source is named only if it is a public case; paths of the machines are left out."""
    s = c.js.get("start") or {}
    src = s.get("from")
    known = src in inp.public or src in {x.id for x in inp.cases}
    return dict(type=s.get("type"), source=None if not src else (src if known else "another run"))


def _case_row(inp, c):
    r = c.row or {}
    run = c.js.get("run") or {}
    num = lambda *v: next((x for x in map(number, v) if x is not None), None)
    w = c.ranges
    prov = c.js.get("provenance") or {}
    files = []
    for f in RECORD:
        if (c.path / f).exists():
            files.append(inp.reg(c.path / f, "case record"))
    conv = c.conv
    return dict(case_id=c.id, solver=c.solver, solver_version=inp.solver_version(c), grid=c.grid, cells=c.cells,
                mach=c.mach, alpha_deg=c.alpha, re=c.cond.get("re"), re_length_m=c.cond.get("re_length_m"), tag=c.ids["tag"],
                status=c.status, counted=c.counted, accepted_by=c.accepted_by or None, reason=c.reason or None, source=c.source, used_for=c.used_for,
                iterations=num(run.get("iterations"), r.get("iterations")), wall_time_s=max(filter(None, (num(run.get("wall_time_s")), num(r.get("wall_time_s")))), default=None),
                cores=num(run.get("cores"), r.get("cores")), CL=c.coeff("CL"), CD=c.coeff("CD"), CDp=c.coeff("CDp"),
                CDv=c.coeff("CDv"), CMy=c.coeff("CMy"), CL_window_range=w["CL"], CD_window_range=w["CD"], CMy_window_range=w["CMy"],
                window_mean=conv.get("window_mean"), U_it=conv.get("U_it"), residual_drop_orders=conv.get("residual_drop_orders"),
                residual_start_orders=c.residual_path()["start"], residual_flat=conv.get("residual_flat"), y_plus_mean=(c.js.get("y_plus") or {}).get("mean"),
                y_plus_max=(c.js.get("y_plus") or {}).get("max"), start=_start(inp, c), cfl_limit=(c.js.get("numerics") or {}).get("cfl_max"),
                template_hash=prov.get("template_hash"), created_utc=prov.get("created_utc"), files=files,
                results_note=r.get("notes") or None)


def _values(V, inp, T, flat, study, v3, v4, v5, v6, v7, anc, tests, nasa, scn, resid):
    P, L = V.put, rules.LIM
    P("created", V.now.strftime("%Y-%m-%d %H:%M UTC"), "", "time of this run of the report")
    mark = [t for t in rules.TARGETS if t[0] not in rules.NO_PASS_MARK]
    st = [T[t[0]]["met"] for t in mark]
    P("targets.n_mark", len(mark), "targets", "targets with a pass mark")
    P("targets.n_met", sum(x is True for x in st), "targets", "targets that are met")
    P("targets.n_missed", sum(x is False for x in st), "targets", "targets that are missed")
    P("targets.n_open", sum(x is None for x in st), "targets", "targets that could not be judged, or only in part")
    exp_ids = [f"AR-138 test {rules.ANCHOR_TEST}"]
    P("k_num", vv.K_NUM, "-", "coverage factor that turns a grid uncertainty U_h into a standard uncertainty u_h = U_h / k")
    P("dcp_exp", ref.DCP_EXP, "Cp", "accuracy of Cp stated by AR-138 at Mach 0.84, no confidence level given")
    for q in ref.U_D:
        P(f"u_D.{q}", ref.U_D[q], "Cp", f"±{ref.DCP_EXP:g} read as " + dict(u95="a 95 % value", uniform="a uniform bound", one_sigma="one standard deviation")[q])
    P("S_ref", ref.S_REF, "m2", "reference area, NASA TMR half wing")
    P("c_ref", ref.C_REF, "m", "reference chord, NASA TMR")
    P("n_taps", rules.N_TAPS, "taps", "pressure taps of the model in 7 sections")
    P("n_tests", int(inp.exp.test.nunique()) if inp.exp is not None else None, "tests", "tests in the tunnel table", reason="no tunnel table")
    P("n_cases", len(inp.cases), "cases", "records found in the case folder")
    P("n_counted", sum(c.counted for c in inp.cases), "cases", "records that pass the selection rules")
    P("n_not_counted", sum(not c.counted for c in inp.cases), "cases", "records shown but not used for a target")
    nt = [t for t in tests if t.get("counted")]
    P("n_scenarios", scn["n_finished"] or None, "runs", "labelled scenario runs that have ended; they are in no other count", [r["case_id"] for r in scn["runs"] if "settled" in r], "no scenario run has ended")
    P("n_scenarios_planned", scn["n_planned"], "runs", "labelled scenario runs of block S")
    P("n_tests_run", len(nt), "tests", "tunnel tests with a counted run on G2")

    # tunnel data
    ei = inp.exp_info
    sc, src_ = ei["status_counts"], ei["source_counts"]
    no = None if inp.exp is not None else "no tunnel table"
    P("exp.n_values", len(inp.exp) if inp.exp is not None else None, "values", "pressure readings in the tunnel table", reason=no)
    P("exp.n_digital", src_.get("nasa_tmr_digital", 0) if no is None else None, "values", "readings taken from NASA's digital files", reason=no)
    P("exp.n_scan", src_.get("scan_transcribed", 0) if no is None else None, "values", "readings transcribed from the scanned report", reason=no)
    P("exp.n_doubtful", sc.get("agreed_doubtful", 0) + sc.get("low_confidence", 0) if no is None else None, "values",
      "readings where both transcriptions agree but the print is hard to read, or with low confidence", reason=no)
    lack = no or "the transcription report of the final table is missing"
    P("exp.n_readers_differ", ei["readers_differ"], "values", "readings where the two independent transcriptions differ", reason=lack)
    P("exp.n_checked", ei["checked"], "values", "transcribed readings that can be compared with NASA's digital files", reason=lack)
    P("exp.n_check_wrong", ei["check_wrong"], "values", "of these, transcribed wrongly", reason=lack)
    P("exp.n_flagged", int((inp.exp.flag == "suspect_tap").sum() / max(1, inp.exp.test.nunique())) if no is None else None, "taps",
      "taps per test flagged as suspect", reason=no)

    # V1
    n1 = T["V1"]["numbers"]
    P("V1.difference_percent", n1.get("largest_diff_percent"), "%", f"largest difference of Cf at x = {L['V1_x']} on the finest flat-plate grid from the finest-grid values of CFL3D and FUN3D", reason=T["V1"]["reason"])
    P("V1.grid", n1.get("grid"), "", "finest flat-plate grid with a finished run", reason=T["V1"]["reason"])
    P("V1.cf", n1.get("cf"), "-", f"skin-friction coefficient at x = {L['V1_x']} on the finest grid", reason=T["V1"]["reason"])

    # V2 and the grid study
    main = study.get("main") if study else None
    if main and not main.get("rejected"):
        for q, r in main["coefficients"].items():
            P(f"grid.{q}.U95_finest", r["U95"][0], "-", f"U95 of {q} on the finest grid of the study ({main['grids'][0]})", main["case_ids"])
            P(f"grid.{q}.U95_finest_percent", r["U95_percent"][0], "%", f"the same, percent of {q}", main["case_ids"])
            P(f"grid.{q}.extrapolated", r.get("extrapolated"), "-", f"extrapolated value of {q} (zero cell size)", main["case_ids"], reason="no order")
            for i, g in enumerate(main["grids"]):
                P(f"grid.{q}.U95.{g}", r["U95"][i], "-", f"U95 of {q} on {g.upper()}", main["case_ids"])
                P(f"grid.{q}.U95_percent.{g}", r["U95_percent"][i], "%", f"U95 of {q} on {g.upper()}, percent", main["case_ids"])
        if main.get("taps"):
            for g in main["grids"]:
                P(f"grid.Cp.U95_rms.{g}", main["taps"]["U95_rms"].get(g), "Cp", f"RMS over the taps of the U95 of Cp on {g.upper()}", main["case_ids"])
                P(f"grid.Cp.U95_max.{g}", main["taps"]["U95_max"].get(g), "Cp", f"largest U95 of Cp at a tap on {g.upper()}", main["case_ids"])
            P("grid.Cp.n_reliable", main["taps"]["n_reliable_order"], "taps", "taps with an observed order that may be claimed", main["case_ids"])
    for q in ("CL", "CD"):
        for g in ("g2", "g3"):
            P(f"nasa_case.{q}.{g}", next((r[q] for r in (study or {}).get("available", []) if r["grid"] == g and r["counted"]), None),
              "-", f"{q} of HiSA on {g.upper()} at the NASA case", reason="no run that counts")

    # model, conditions, geometry, grid quality, limits
    src = inp.one(solver="hisa", grid="g3", mach=rules.NASA_CASE["mach"], alpha=rules.NASA_CASE["alpha_deg"], tag="nasa", counted=True) or \
        next((c for c in inp.cases if c.solver == "hisa" and c.counted), None) or next((c for c in inp.cases if c.solver == "hisa"), None)
    why = "no HiSA record exists yet"
    mo, nu = (src.js.get("model") or {}, src.js.get("numerics") or {}) if src else ({}, {})
    for key, v, d in (("solver", inp.solver_version(src) and f"HiSA {inp.solver_version(src)}" if src else (f"HiSA {inp.versions['HiSA']}" if inp.versions.get("HiSA") else None), "HiSA version"),
                      ("openfoam", inp.versions.get("OpenFOAM ESI") and f"OpenFOAM {inp.versions['OpenFOAM ESI']}", "OpenFOAM version"),
                      ("su2", inp.versions.get("SU2") and f"SU2 {inp.versions['SU2']}", "SU2 version"),
                      ("turbulence", mo.get("turbulence"), "turbulence model of the HiSA runs"), ("variant", mo.get("variant"), "variant of the turbulence model"),
                      ("wall_treatment", mo.get("wall_treatment"), "wall treatment"), ("flux", nu.get("flux"), "convective flux scheme"),
                      ("limiter", nu.get("limiter"), "limiter for pressure and temperature"), ("limiter_U", nu.get("limiter_U"), "limiter for velocity"),
                      ("turb_convection", nu.get("turb_convection"), "convection scheme of the turbulence variable"), ("case_id", src.id if src else None, "record the model settings are read from")):
        P(f"model.{key}", v, "", d, [src.id] if src else (), why if src is None else "not in the record")
    P("cond.nasa_mach", rules.NASA_CASE["mach"], "-", "Mach number of the NASA numerical case")
    P("cond.nasa_alpha", rules.NASA_CASE["alpha_deg"], "deg", "angle of attack of the NASA numerical case")
    P("cond.nasa_re_million", rules.NASA_CASE["re"] / 1e6, "million", "Reynolds number of the NASA case on the root chord")
    t08 = inp.exp[inp.exp.test == rules.ANCHOR_TEST] if inp.exp is not None else None
    P("cond.tunnel_re_million", float(t08.re_million.iloc[0]) if t08 is not None and len(t08) else None, "million", "Reynolds number of test 2308 on the mean aerodynamic chord", exp_ids, "no tunnel table")
    P("cond.T_inf", (src.cond.get("T_inf") if src else None), "K", "free-stream static temperature of the runs", [src.id] if src else (), why)
    P("cond.accuracy_mach", 0.84, "-", "Mach number at which AR-138 states the accuracy of Cp")
    P("geom.chord_difference_percent", 100 * (1 - ref.C_ROOT_BLUNT / ref.C_ROOT), "%", "chord of the blunt tunnel model relative to the sharp simulated wing, shorter by")
    g2 = (inp.grids or {}).get("g2") or {}
    cm, inn = g2.get("checkmesh") or {}, g2.get("internal_faces")
    P("mesh.share_over_threshold", 100 * cm["faces_over_70_deg"] / inn if cm.get("faces_over_70_deg") is not None and inn else None, "%", "share of the internal faces of G2 more than 70 degrees non-orthogonal", reason="data/grids/g2/grid.json is missing")
    P("mesh.threshold", 70.0, "deg", "limit of checkMesh for severe non-orthogonality")
    for k, v in rules.LIM.items():
        if isinstance(v, (int, float)):
            unit = next((u for e, u in dict(percent="%", counts="counts", shock="chord", rms="Cp").items() if k.endswith(e)), "-")
            P(f"lim.{k}", float(v), unit, f"limit of target {k.split('_')[0]} in the plan")
    P("V2.summary", T["V2"]["value"], "", "order and uncertainty of CL and CD, finest grid of the study", T["V2"]["case_ids"], T["V2"]["reason"])
    for q in rules.COEFFS:
        if f"grid.{q}.U95_finest_percent" not in V.d:
            P(f"grid.{q}.U95_finest_percent", None, "%", f"U95 of {q} on the finest grid", (), T["V2"]["reason"])

    # the convergence rule as stored in the records of the runs that count by the word of their monitor, and the residual of all runs used here
    hs = [c for c in inp.cases if c.solver == "hisa" and c.counted and c.used_for]
    word = [c for c in hs if c.accepted_by == MONITOR]
    ids = [c.id for c in word]
    for k, u, d in (("window", "iterations", "length of the window of the convergence rule"), ("cl_tol_pct", "%", "largest range of CL in the window"),
                    ("cd_tol_counts", "counts", "largest range of CD in the window"), ("cm_tol_pct", "%", "largest range of CMy in the window"),
                    ("residual_orders", "orders", "distance of the residual below that of a uniform start that is enough on its own")):
        v = {(c.conv.get("criteria") or {}).get(k) for c in word}
        P(f"conv.{k}", float(v.copy().pop()) if len(v) == 1 and None not in v else None, u, d + ", from the records of the HiSA runs used here", ids,
          "no HiSA run counts yet" if not hs else "the HiSA runs do not state one common rule")
    P("conv.n_hisa", len(hs), "runs", "HiSA runs that pass the selection rules and are used for a number of this report", [c.id for c in hs])
    ids = [c.id for c in hs if c.accepted_by == ABSOLUTE]
    P("conv.n_absolute", len(ids) or None, "runs", "of these, runs near zero lift that count by absolute ranges", ids, "no such run")
    low = [r for r in resid["runs"] if not r["enough"]]
    ids = [r["case_id"] for r in low]
    P("conv.n_level", len(low) or None, "runs", "of the runs used here, those whose residual stayed level before it was low enough to pass on its own", ids, "no such run")
    P("conv.level_min", min((r["end_orders"] for r in low), default=None), "orders", "smallest distance of their residual below that of a uniform start", ids, "no such run")
    P("conv.level_max", max((r["end_orders"] for r in low), default=None), "orders", "largest distance of their residual below that of a uniform start", ids, "no such run")
    for k, u, d in (("alpha_deg", "deg", "angle of attack below which absolute ranges decide"), ("CL", "-", "largest range of CL there"),
                    ("CMy", "-", "largest range of CMy there"), ("CD_counts", "counts", "largest range of CD there")):
        P(f"near_zero.{k}", rules.NEAR_ZERO[k], u, d + " (campaign/PLAN.md, amendment of 2026-12-24, 08:49 IST)")
    fs = inp.free_stream
    why = "the free stream of the stored solutions has not been read back yet"
    P("freestream.n", len(fs) or None, "runs", "OpenFOAM runs whose free stream was read back from the stored solution", [r["case_id"] for r in fs], why)
    P("freestream.n_ok", sum(r["ok"] for r in fs) if fs else None, "runs", "of these, runs whose free stream is that of their condition", [r["case_id"] for r in fs if r["ok"]], why)
    for k, u, d in (("mach", "-", "Mach number"), ("alpha_deg", "deg", "angle of attack"), ("p_percent", "%", "static pressure")):
        P(f"freestream.{k}", max((r[k] for r in fs), default=None), u, f"largest difference in {d} between the stored far field and the design table", [r["case_id"] for r in fs], why)
    ce = [r for r in fs if "coldest" in r]
    ids, why = [r["case_id"] for r in ce], "the cells of the stored solutions have not been looked at yet"
    low = min((r["coldest"] for r in ce), default=None)
    P("cells.n", len(ce) or None, "runs", "OpenFOAM runs in which the temperature of every cell was looked at", ids, why)
    P("cells.mach_limit", 3.0, "-", "local Mach number whose temperature is the limit for a cold cell (campaign/far_field.py)")
    P("cells.hot_limit", 5.0, "%", "excess over the stagnation temperature from which a cell is counted as too hot (campaign/far_field.py)")
    P("cells.n_broken", sum(r["cold"] > 0 for r in ce) if ce else None, "runs", "of these, runs with a cell colder than that limit", ids, why)
    P("cells.mach_max", None if low is None else (5 * (1 / low - 1)) ** 0.5, "-", "local Mach number that belongs to the coldest cell of all runs", ids, why)
    P("cells.hot_max", max((r["hot"] for r in ce), default=None), "cells", "largest number of cells of one run that are too hot by that measure", ids, why)
    P("cells.hot_percent", max((100 * (r["hottest"] - 1) for r in ce), default=None), "%", "hottest cell of all runs, above the stagnation temperature", ids, why)
    P("shock_range.low", post.SHOCK_RANGE[0], "chord", "start of the range in which a shock is searched")
    P("shock_range.high", post.SHOCK_RANGE[1], "chord", "end of the range in which a shock is searched")

    # V3 to V7
    P("V3.CL", T["V3"]["numbers"].get("CL"), "-", "CL of HiSA on G3 at the NASA case", T["V3"]["case_ids"], T["V3"]["reason"])
    P("V3.CD", T["V3"]["numbers"].get("CD"), "-", "CD of HiSA on G3 at the NASA case", T["V3"]["case_ids"], T["V3"]["reason"])
    for q in ("CL", "CD"):
        p = (T["V4"]["numbers"] or {}).get(q) or {}
        P(f"V4.{q}", p.get("extrapolated"), "-", f"extrapolated {q}", T["V4"]["case_ids"], T["V4"]["reason"] or p.get("reason"))
        P(f"V4.{q}.U95", p.get("U95"), "-", f"U95 of {q} on the finest grid", T["V4"]["case_ids"], T["V4"]["reason"] or p.get("reason"))
    ck = (v5 or {}).get("checks") or {}
    P("V5.CL_percent", ck.get("CL_percent"), "%", "CL of SU2 minus HiSA on G3, percent of HiSA", T["V5"]["case_ids"], T["V5"]["reason"])
    P("V5.CD_counts", ck.get("CD_counts"), "counts", "CD of SU2 minus HiSA on G3 (one count is 0.0001)", T["V5"]["case_ids"], T["V5"]["reason"])
    P("V5.shock_max", ck.get("shock_max"), "chord", f"largest shock position difference SU2 minus HiSA at stations {L['V5_stations'][0]} to {L['V5_stations'][-1]} on G3", T["V5"]["case_ids"], T["V5"]["reason"])
    spread = {r["grid"]: r for r in (v5 or {}).get("limiter_spread") or []}
    for g in ("g1", "g2"):
        r = spread.get(g) or {}
        P(f"limiter.{g}.CL_percent", r.get("CL_percent"), "%", f"CL of SU2 on {g.upper()} at the NASA case with the other limiter minus that with the limiter used, percent", reason="no such pair of runs")
        P(f"limiter.{g}.CD_counts", r.get("CD_counts"), "counts", f"the same for CD on {g.upper()}, in counts", reason="no such pair of runs")
    r = next(iter(spread.values()), {})
    P("limiter.used", r.get("production"), "", "limiter of the SU2 runs of this report", reason="no such pair of runs")
    P("limiter.other", r.get("other"), "", "limiter of the runs it is compared with", reason="no such pair of runs")
    n6 = T["V6"]["numbers"].get("n_cases")
    P("V6.n_cases", n6, "cases", "counted cases on a grid of the grid study", T["V6"]["case_ids"], T["V6"]["reason"])
    P("V6.n_shown", None if n6 is None else min(rules.V6_ROWS, n6), "cases", "cases shown in the report", (), T["V6"]["reason"])
    P("V6.largest_ratio", T["V6"]["numbers"].get("largest_ratio"), "-", "largest U_it / U_h over CL, CD and CMy of the counted cases", T["V6"]["case_ids"], T["V6"]["reason"])
    P("V6.n_values", (v6 or {}).get("n_values"), "-", "values checked, counted cases times coefficients with a history", T["V6"]["case_ids"], T["V6"]["reason"])
    P("V6.n_no_extrapolation", (v6 or {}).get("n_no_extrapolation"), "-", "values without a trend, for which no change still to come can be formed", T["V6"]["case_ids"], T["V6"]["reason"])
    P("V6.n_steady", (v6 or {}).get("n_steady") or None, "-", "values that still changed at a steady rate, for which the change still to come is only a lower bound", T["V6"]["case_ids"],
      T["V6"]["reason"] or "no such value")
    P("V6.steady_ratio", verify.STEADY_RATIO, "-", "largest ratio of two successive changes with which the change still to come is formed (the limit of cfd/su2/monitor.py)")
    for q in ("CL", "CD"):
        P(f"V7.{q}_percent", T["V7"]["numbers"].get(f"{q}_percent"), "%", f"U95 of {q} on G2 at the NASA case, percent of the G2 value", T["V7"]["case_ids"], T["V7"]["reason"])

    # anchor
    for g in ("g3", "g2"):
        a = anc["grids"].get(g, {})
        ids = [a["case_id"]] if a.get("case_id") else []
        why = None if a.get("counted") else anc["no_verdict"] or f"{g.upper()} at test {rules.ANCHOR_TEST}: {a.get('reason', 'no run')}"
        m = a.get("metrics") or {}
        al, a2 = m.get("all") or {}, m.get("plan_A2") or {}
        P(f"anchor.{g}.rms", al.get("rms"), "Cp", f"RMS of Cp(sim) - Cp(tunnel), test 2308, {g.upper()}, all taps", ids + exp_ids, why)
        P(f"anchor.{g}.rms_A2", a2.get("rms"), "Cp", "the same outside the shock region and without the two flagged taps", ids + exp_ids, why)
        P(f"anchor.{g}.bias", al.get("bias"), "Cp", "mean of Cp(sim) - Cp(tunnel)", ids + exp_ids, why)
        P(f"anchor.{g}.mae", al.get("mae"), "Cp", "mean of |Cp(sim) - Cp(tunnel)|", ids + exp_ids, why)
        P(f"anchor.{g}.f95", None if al.get("f95") is None else 100 * al["f95"], "%", "share of taps with |E| <= 2 u_val", ids + exp_ids, why)
        P(f"anchor.{g}.rms_norm", al.get("rms_norm"), "-", "RMS of E / u_val over the taps", ids + exp_ids, why)
        P(f"anchor.{g}.u_val_rms", al.get("u_val_rms"), "Cp", "RMS over the taps of the validation uncertainty u_val", ids + exp_ids, why)
        P(f"anchor.{g}.u_val_median", al.get("u_val_median"), "Cp", "median over the taps of the validation uncertainty u_val", ids + exp_ids, why)
        P(f"anchor.{g}.n_beyond", al.get("n_beyond"), "taps", "taps with |E| > 2 u_val: the stated uncertainties do not explain the difference", ids + exp_ids, why)
        P(f"anchor.{g}.worst_section", m.get("worst_section"), "", "section with the largest RMS", ids + exp_ids, why)
        P(f"anchor.{g}.worst_clean", a.get("worst_clean"), "", "section with the largest RMS when the flagged taps are left out", ids + exp_ids, why)
        P(f"anchor.{g}.worst_clean_rms", a.get("worst_clean_rms"), "Cp", "RMS of that section without the flagged taps", ids + exp_ids, why)
        P(f"anchor.{g}.u_num_rms", a.get("u_num_rms"), "Cp", "RMS over the taps of u_num = U95 / k", ids, why or "no grid study")
        for k in ref.STATIONS:
            q = (m.get("sections") or {}).get(k) or {}
            P(f"anchor.{g}.S{k}.rms", q.get("rms"), "Cp", f"RMS of section {k}", ids + exp_ids, why)
            P(f"anchor.{g}.S{k}.shock_error", q.get("shock_error"), "chord", f"steepest compression of the simulation minus that of the data, section {k}, upper surface", ids + exp_ids, why)
            P(f"anchor.{g}.S{k}.shock_error_same_branch", q.get("shock_error_same_branch"), "chord", "the same on the compression branch of the data", ids + exp_ids, why)
        for rd in ("u95", "uniform", "one_sigma"):
            z = ((a.get("readings") or {}).get(rd) or {}).get("all") or {}
            P(f"anchor.{g}.f95.{rd}", None if z.get("f95") is None else 100 * z["f95"], "%", f"share of taps with |E| <= 2 u_val, u_D by the reading {rd}", ids + exp_ids, why)
            P(f"anchor.{g}.u_val_rms.{rd}", z.get("u_val_rms"), "Cp", f"RMS of u_val with the reading {rd}", ids + exp_ids, why)
            P(f"anchor.{g}.rms_norm.{rd}", z.get("rms_norm"), "-", f"RMS of E / u_val with the reading {rd}", ids + exp_ids, why)
    P("A2.rms_literal", T["A2"]["numbers"].get("rms_literal"), "Cp", "A2 with the plan's words read literally on every surface", T["A2"]["case_ids"], T["A2"]["reason"])
    iu = anc.get("input_uncertainty") or {}
    P("u_input.rms", iu.get("u_input_rms"), "Cp", "RMS over the taps of u_input from central differences in Mach and alpha on G2", iu.get("runs", {}) and [v["plus"] for v in iu["runs"].values()] + [v["minus"] for v in iu["runs"].values()], iu.get("reason"))
    P("u_input.max", iu.get("u_input_max"), "Cp", "largest u_input at a tap", (), iu.get("reason"))
    for g in ("g3", "g2"):
        b = (anc.get("budget") or {}).get(g) or {}
        P(f"budget.{g}.grid_share", b.get("grid_share_percent"), "%", f"share of the grid part in the mean square of u_val over the taps of test 2308, {g.upper()}",
          T["V2"]["case_ids"], "no tunnel table" if not b else "no grid study with taps on this grid")
    tr = anc.get("transfer") or {}
    P("transfer.rms_difference", tr.get("rms_difference"), "Cp", tr.get("definition", "grid effect G2 minus G3 at the NASA case minus the same at test 2308, RMS over the taps"), tr.get("case_ids", ()), tr.get("reason"))
    P("transfer.rms_nasa", tr.get("rms_nasa"), "Cp", "RMS over the taps of Cp(G2) - Cp(G3) at the NASA case", tr.get("case_ids", ()), tr.get("reason"))
    P("transfer.rms_tunnel", tr.get("rms_tunnel"), "Cp", "RMS over the taps of Cp(G2) - Cp(G3) at test 2308", tr.get("case_ids", ()), tr.get("reason"))

    # NASA's own solutions on test 2308
    fin, none = [r for r in nasa if r["level"] == "L1"], anc["no_verdict"] or "no NASA Cp file"
    P("nasa.n_finest", len(fin) or None, "solutions", "NASA solutions on their finest grid, scored on test 2308", exp_ids, none)
    P("nasa.n_meet_A1", sum(r["rms"] <= L["A1_rms"] for r in fin) if fin else None, "solutions", "of these, within the limit of A1", exp_ids, none)
    P("nasa.n_meet_A2", sum(r["rms_A2"] <= L["A2_rms"] for r in fin) if fin else None, "solutions", "of these, within the limit of A2", exp_ids, none)
    P("nasa.n_meet_A3", sum(r["largest_shock_error_1_5"] <= L["A3_shock"] + 1e-9 for r in fin) if fin else None, "solutions", "of these, within the limit of A3", exp_ids, none)
    for r in nasa:
        if r["level"] == "L1":
            P(f"nasa.{r['code']}.rms", r["rms"], "Cp", f"RMS of {r['code']} finest-grid Cp (NASA case) - tunnel, test 2308, all taps", exp_ids)
            P(f"nasa.{r['code']}.rms_A2", r["rms_A2"], "Cp", "the same with the rule of A2", exp_ids)

    # tests
    if nt:
        ok = [t for t in nt if not t["expected_poor"]]
        po = [t for t in nt if t["expected_poor"]]
        words = dict(all="all", attached="outside the group marked in advance as likely to be poor", poor="in the group marked in advance as likely to be poor")
        for name, group in (("all", nt), ("attached", ok), ("poor", po)):
            ids = [t["case_id"] for t in group]
            P(f"tests.{name}.n", len(group), "tests", "tests with a counted run, " + words[name], ids)
            P(f"tests.{name}.rms_min", min((t["rms"] for t in group), default=None), "Cp", "smallest RMS over a test", ids, reason="no test in this group")
            P(f"tests.{name}.rms_max", max((t["rms"] for t in group), default=None), "Cp", "largest RMS over a test", ids, reason="no test in this group")
            P(f"tests.{name}.rms_median", float(np.median([t["rms"] for t in group])) if group else None, "Cp", "median RMS over a test", ids, reason="no test in this group")
            P(f"tests.{name}.f95_median", float(np.median([100 * t["f95"] for t in group])) if group else None, "%", "median over the tests of the share of taps with |E| <= 2 u_val", ids, reason="no test in this group")
    else:
        for name in ("all", "attached", "poor"):
            for q in ("n", "rms_min", "rms_max", "rms_median", "f95_median"):
                P(f"tests.{name}.{q}", None, "", f"group '{name}'", (), "no tunnel test has a counted run on G2")



def _grid_rows(inp):
    """Properties of the HiSA grids from data/grids/<grid>/grid.json."""
    out = []
    for g in ("g0", "g1", "g2", "g3", "g4"):
        d = inp.grids.get(g)
        if not d:
            continue
        li, cm, n = d.get("lines_root_chord_units") or {}, d.get("checkmesh") or {}, d.get("internal_faces")
        f70 = cm.get("faces_over_70_deg")
        h1 = d.get("first_cell_height_m")
        out.append(dict(grid=g, cells=d.get("cells"), faces_around_section=li.get("faces_around_section"),
                        faces_along_span=li.get("faces_along_span_incl_tip"), first_cell_height_um=None if h1 is None else 1e6 * h1,
                        y_plus_estimate=(d.get("y_plus_estimate_nasa_condition") or {}).get("cell_centre"),
                        growth=(d.get("wall_normal_growth") or {}).get("median"), max_non_orthogonality_deg=cm.get("max_non_orthogonality_deg"),
                        share_over_70_deg_percent=100 * f70 / n if f70 is not None and n else None, file=inp.rel(d["_dir"] / "grid.json")))
    return out

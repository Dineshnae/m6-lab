"""The labelled scenario runs, block S of campaign/PLAN.md: what a run with other settings, another start or the other solver changes at a tunnel test.

inputs.py keeps these runs apart (`inp.scenario_cases`), so no target, no list of tests and no count of runs can contain one. The rule by which the three
runs of test 2565 are read stands in campaign/PLAN.md. It was written down before any of them had a result; `reading` applies it. A fourth run of this test
on a finer grid and one with another turbulence model were added after the three had been read; their own rules stand there too, and `grid_reading` and
`model_reading` apply them."""
from __future__ import annotations

import re
import shlex

import numpy as np
from m6lab import post, ref

from . import nose, rules
from .validate import score
from .verify import use

QUESTION = 2565                                            # the test whose failure the runs are to explain
PLAN = "campaign/PLAN.md"
RULE = re.compile(r"if the flow at 2565 stays attached.*?anything else is reported as it is\.", re.S)
GRID_RULE = re.compile(r"if it separates, a grid with.*?the grid stays an open cause\.", re.S)
MODEL_RULE = re.compile(r"if it separates, the failure is not special to.*?says nothing about the model\.", re.S)
GRID = "g2"                                                # grid of the runs of this report at the tunnel tests, and of the three runs of the rule
KINDS = dict(gauss="HiSA, `Gauss linear` for the gradient of the velocity", frozen="HiSA, frozen settings", su2="SU2, its frozen settings", sst="SU2 with the SST model, otherwise its frozen settings", other="HiSA, other settings", grid="HiSA, frozen settings, grid {grid}",
             angle="HiSA, frozen settings, {shift:+.1f} degrees")
SHOWN = nose.STATIONS[1:]                                  # 0.65, 0.80 and 0.90 of the semispan
BESIDE = re.compile(r"scenario: test (\d+), angle of attack")   # a run at another angle than its test: the note of the case table names the test
RAMP = ("--cfl-init", "--cfl-max", "--cfl-start")          # pseudo-time step: the way to the steady state, not the equations


def kind(row):
    """What a planned scenario run varies, from its row in the case table."""
    if row["solver"] == "su2":
        return "sst" if "sst" in str(row.get("tag") or "").split("_") else "su2"
    w = wanted(row)
    if row.get("grid", GRID) != GRID:
        return "other" if w else "grid"
    if not w and BESIDE.match(row.get("note") or ""):
        return "angle"
    return "frozen" if not w else "gauss" if w == {"--grad-u": "Gauss linear"} else "other"


def wanted(row):
    """The options of the case maker in a row of the table that change the equations solved, {name: value}."""
    a = shlex.split(row.get("make_args") or "")
    return {k: v for k, v in zip(a[::2], a[1::2]) if k not in RAMP}


def ramp(c):
    """First and largest CFL number of the pseudo-time step of a HiSA run, None if the record does not say."""
    n = c.js.get("numerics") or {}
    return None if c.solver != "hisa" or n.get("cfl_init") is None or n.get("cfl_max") is None else [float(n["cfl_init"]), float(n["cfl_max"])]


def settled(c):
    """Whether the state of a run may be read as its steady state: it counts by the rules, or it is a limit cycle within the ranges of the usual rule."""
    if c.counted:
        return True
    S, r = rules.SETTLED, c.ranges
    lim = dict(CL_pct=S["cl_tol_pct"], CD_counts=S["cd_tol_counts"], CMy_pct=S["cm_tol_pct"])
    return c.status == "limit_cycle" and not c.gaps and all(r[q] is not None and r[q] <= x for q, x in lim.items())


def _flow(inp, c, facts):
    """The numbers of one run, scenario or not: flow behind the nose, friction, loads."""
    f = facts.get(c.id) or {}
    cd = lambda q: None if c.coeff(q) is None else 1e4 * c.coeff(q)
    d = dict(case_id=c.id, status=c.words, settled=settled(c), ranges=c.ranges, iterations=(c.js.get("run") or {}).get("iterations"), CL=c.coeff("CL"), CD_counts=cd("CD"), CDp_counts=cd("CDp"), CDv_counts=cd("CDv"),
             flow=nose.state(inp, c), friction=nose.bands(nose.friction(inp, c, nose.STATION)),
             turbulent_from=((f.get("stations") or {}).get(str(nose.STATION)) or {}).get("upper", {}).get("onset", {}).get(nose.TURBULENT))
    return d


def _start(inp, c):
    """How a run began: from a uniform flow, or from a public run whose own flow is attached or separated behind the nose."""
    s = c.js.get("start") or {}
    src = next((x for x in inp.cases if x.id == s.get("from")), None)
    if not s.get("from"):
        return "uniform flow"
    t = nose.test_of(inp, src.mach, src.alpha) if src else None
    name = "another run" if src is None else f"test {t}" if t else src.id
    q = nose.state(inp, src) if src else None
    return name + ("" if q is None else ", separated" if q["separated"] else ", attached")


def _against_tunnel(inp, c, test):
    taps = None if test is None or inp.no_verdict(test) else inp.test_taps(test)
    sim = None if taps is None else c.tap_cp(taps)
    if sim is None:
        return None
    m = score(taps, sim, float(taps.mach.iloc[0]), None, None, detail=False)["main"]
    return dict(rms=m["all"]["rms"], bias=m["all"]["bias"], sections={int(k): q["rms"] for k, q in m["sections"].items()})


def _against(c, twin):
    """RMS change of Cp at the tap positions, in total and per section."""
    layout = None if c.taps is None else c.taps[["section", "tap"]]
    a, b = (None, None) if layout is None else (c.tap_cp(layout), twin.tap_cp(layout))
    if a is None or b is None:
        return None
    e, k = a - b, layout.section.to_numpy()
    rms = lambda v: float(np.sqrt((v**2).mean()))
    return dict(rms=rms(e), max_abs=float(np.abs(e).max()), sections={int(s): rms(e[k == s]) for s in np.unique(k)})


def scenarios(inp):
    """Everything the section on scenario runs shows. Works with none, some or all of the planned runs."""
    facts = {r["case_id"]: r for r in (inp.evidence.get("boundary_layer") or {}).get("runs", [])}
    have, runs, base = {c.id: c for c in inp.scenario_cases}, [], {}
    for cid, row in inp.scenario_rows.items():
        mach, alpha = float(row["mach"]), float(row["alpha_deg"])
        test, c, at = nose.test_of(inp, mach, alpha), have.get(cid), (mach, alpha)
        if kind(row) == "angle":                                                              # held against the run and the readings of the test that its note names
            test = int(BESIDE.match(row["note"])[1])
            at = next(((float(q.mach), float(q.alpha_deg)) for q in inp.tests().itertuples() if q.test == test), at)
        d = dict(case_id=cid, test=test, mach=mach, alpha_deg=alpha, grid=row["grid"], solver=row["solver"], kind=kind(row), what=KINDS[kind(row)].format(grid=row["grid"].upper(), shift=alpha - at[1]), reason=None, base=None,
                 n_broken=sum(r["case_id"] == cid and r["status"] == "failed" for r in inp.scenario_attempts))
        same = dict(solver="hisa", mach=at[0], alpha=at[1], tag="tun", counted=True)
        twin = inp.one(grid=row["grid"], **same) or inp.one(grid=GRID, **same)
        if twin is not None:
            d["base"] = twin.id
            if twin.id not in base:
                base[twin.id] = dict(_flow(inp, twin, facts), test=test, what="HiSA, frozen settings, the run of this report", start=_start(inp, twin), tunnel=_against_tunnel(inp, twin, test), _case=twin)
        if c is None:
            why = inp.no_record(cid)
            d["reason"] = "not finished yet" if why == "no run yet" else why                 # the lists of the lanes hold ended runs only, so it may be under way
            runs.append(d)
            continue
        d.update(_flow(inp, c, facts), start=_start(inp, c), tunnel=_against_tunnel(inp, c, test), change=None if twin is None else _against(c, twin), _case=c)
        d.update(_variant(inp, row, c, facts.get(cid)))
        a, b = ramp(c), None if twin is None else ramp(twin)
        d["other_ramp"] = [*a, *b] if a and b and a != b else None
        if not d["settled"]:
            d["reason"] = c.reason or c.words
        runs.append(d)
        if twin is not None:
            use(twin, "base of a scenario run")
    s, p, shock, fs = nose.SPAN, nose.PATCH, _measured_shock(inp), inp.scenario_free_stream
    out = dict(runs=runs, base=list(base.values()), n_planned=len(runs), n_finished=sum("settled" in r for r in runs), n_settled=sum(bool(r.get("settled")) for r in runs),
               limit_percent=100 * nose.LIMIT, span=list(s), patch=list(p), rule=_rule(inp, runs), reading=reading(runs), grid=grid_reading(inp, runs), model=model_reading(inp, runs), angle_text=_angle_text(runs, base), shock=shock, free_stream=dict(n=len(fs), n_ok=sum(r["ok"] for r in fs)))
    out["definition"] = f"A flow counts as separated here if the wall shear points upstream on at least {100 * nose.LIMIT:.0f} % of the area of the upper side between {p[0]:.2f} and {p[1]:.2f} of the chord and " \
                        f"between {s[0]:.2f} and {s[1]:.2f} of the semispan. The training runs of the surrogate are sorted by the same definition (`surrogate/m6/regimes.py`)."
    where = [f"{v[0]:.2f} to {v[1]:.2f} at {ref.STATIONS[k]:.2f} of the semispan" for k, v in sorted((shock or {}).items())]
    out["shock_text"] = f"In the measurement of test {QUESTION} the steepest compression on the upper side lies at x/c " + (", ".join(where[:-1]) + " and " if where[1:] else "") + where[-1] + "." if where else None
    out["open"] = [f"`{r['case_id']}`: " + "; ".join(q for q in (r["reason"], r.get("deviation")) if q) for r in runs if r["reason"] or r.get("deviation")]
    other = [f"`{r['case_id']}` ({r['other_ramp'][0]:g} to {r['other_ramp'][1]:g} instead of {r['other_ramp'][2]:g} to {r['other_ramp'][3]:g})" for r in runs if r.get("other_ramp")]
    out["ramp_text"] = "Another ramp of the pseudo-time step (CFL number) than in the run of this report was used by " + ", ".join(other) + ". It is the way to the steady state and does not change the equations." if other else None
    if fs:
        out["free_text"] = f"The free stream of {len(fs)} HiSA scenario runs was read back from the stored solution (`campaign/runs_scenario.csv` lists the runs): {out['free_stream']['n_ok']} have that of their condition."
    return out


def _variant(inp, row, c, fact):
    """Were the planned settings and the planned start really used, and nothing else changed? A lane repeats a run that broke down without the options of the
    table and from a uniform flow. The record says how the case was made, and evidence/boundary_layer.py reads grad(U) from system/fvSchemes of the run folder."""
    frozen = ((inp.frozen.get(row["solver"]) or {}).get("numerics") or {}).get("grad_U")
    want = wanted(row).get("--grad-u") or frozen
    used, stored = (c.js.get("numerics") or {}).get("grad_U"), (fact or {}).get("grad_U")
    other = {k: v for k, v in (inp.setup_differences(c) or {}).items() if k != "grad_U"}
    why = []
    if kind(row) == "sst":                                  # the model is what this run varies, and with it the template; everything else has to be as frozen
        other = {k: v for k, v in other.items() if k not in ("turbulence", "variant", "template")}
        if (c.js.get("model") or {}).get("turbulence") != "SST":
            why.append("the run did not use the SST model")
    if other or (row["solver"] == "hisa" and not (used == want and stored in (None, want))):
        why.append("the run did not use the planned settings")
    source, came = (row.get("start_from") or "").strip() or None, (c.js.get("start") or {}).get("from")
    if (source or row.get("start") == "cold") and came != source:
        why.append(f"the run began from {'a uniform flow' if not came else f'`{came}`'} and not from {'a uniform flow' if not source else f'`{source}`'} as planned")
    return dict(as_planned=not why, deviation=" and ".join(why) or None, grad_U=used, grad_U_file=stored, other_differences=", ".join(other.values()) or None)


def _rule(inp, runs, rule=RULE):
    """The rule in the words of campaign/PLAN.md."""
    p = inp.p(inp.cfg.get("campaign_plan", PLAN))
    if not runs:
        return None
    m = rule.search(p.read_text(encoding="utf-8")) if p.is_file() else None
    if m is None:
        inp.problem(f"{PLAN} is missing or does not hold the rule for reading the scenario runs of test {QUESTION}")
        return None
    inp.reg(p, "campaign plan")
    return re.sub(r"\s+", " ", m[0])


def _measured_shock(inp):
    """Where the steepest compression of the measurement of test 2565 stands on the upper side at the stations of the figure."""
    if inp.no_verdict(QUESTION):
        return None
    taps = inp.test_taps(QUESTION)
    t = post.shock_table_taps(taps, taps.cp.to_numpy(float), float(taps.mach.iloc[0]))
    t = t[(t.surface == "upper") & t.section.isin(SHOWN) & t.is_shock]
    return {int(r.section): [float(r.x_c - r.half_width), float(r.x_c + r.half_width)] for r in t.itertuples()} or None


def _beside(runs):
    """What the three runs show although the rule does not apply, because at least one of them has ended without settling. Only if the flow separates in all of
    them: the rule asks for settled runs because one that is still on its way could look attached, and that cannot be the case here."""
    if not all(r and r.get("as_planned") and r.get("flow") and r["flow"]["separated"] for _, r in runs):
        return None
    S, loose = rules.SETTLED, [(n, r["ranges"]) for n, r in runs if not r["settled"] and r["ranges"].get("CL_pct") is not None and r["ranges"].get("CD_counts") is not None]
    if not loose:
        return None
    moves = "; ".join(f"{n} by {q['CL_pct']:.2f} % in CL and {q['CD_counts']:.1f} counts in CD" for n, q in loose)
    return ("Beside the rule, and written after the runs were seen: the rule asks for settled runs because one that is still on its way could look attached. None of the three does. The wall shear points upstream on "
            + ", ".join(f"{100 * r['flow']['share']:.1f} % {n}" for n, r in runs) + f" of the area behind the nose. Over their last {S['window']} iterations the runs that have not settled still moved: {moves} "
            f"(limits {S['cl_tol_pct']:g} % and {S['cd_tol_counts']:g} count).")


def reading(runs):
    """The rule of campaign/PLAN.md for the three runs of test 2565: outcome and text."""
    at = {r["kind"]: r for r in runs if r["test"] == QUESTION and r["kind"] in ("gauss", "su2", "frozen")}
    if not at:
        return dict(outcome=None, text=None)
    names = dict(gauss="with `Gauss linear`", su2="with SU2", frozen="with the frozen settings from an attached start")
    lack = []
    for k, name in names.items():
        r = at.get(k)
        if r is None:
            lack.append(f"{name}: no such run is planned")
        elif "settled" not in r:
            lack.append(f"{name}: {r['reason']}")
        elif not r["as_planned"]:
            lack.append(f"{name}: {r['deviation']}")
        elif not r["settled"]:
            lack.append(f"{name}: {r['reason']}, so it has not settled")
        elif not r["flow"]:
            lack.append(f"{name}: the record has no wing surface")
    if lack:
        text = "The rule cannot be applied yet, and the cause of the failure stays open. " + "; ".join(lack)[0].upper() + "; ".join(lack)[1:] + "."
        return dict(outcome="open", text=" ".join(filter(None, (text, _beside([(names[k], at.get(k)) for k in names])))))
    s = {k: at[k]["flow"]["separated"] for k in names}
    share = lambda k: f"{100 * at[k]['flow']['share']:.1f} %"
    seen = f"The wall shear points upstream on {share('gauss')} of the area behind the nose {names['gauss']}, on {share('su2')} {names['su2']} and on {share('frozen')} {names['frozen']}. "
    if s["frozen"] and not s["gauss"] and not s["su2"]:
        k, t = "set-up", f"So the flow stays attached with `Gauss linear` and with SU2 and separates with the frozen settings. By the rule the failure at test {QUESTION} comes from the set-up."
    elif all(s.values()):
        k, t = "model", f"So the flow separates in all three runs. By the rule the failure at test {QUESTION} comes from the model or from the steady method."
    elif not s["frozen"]:
        k, t = "start", "So the flow stays attached with the frozen settings if the run starts from an attached flow. By the rule the solution at this condition depends on the start."
        if at["frozen"].get("other_ramp"):
            t += " The ramp of the pseudo-time step was another one than in the run of this report too, so the two effects cannot be told apart."
    else:
        yes = " and ".join(names[q] for q in names if s[q])
        k, t = "other", f"So the flow separates {yes}, but not {' and '.join(names[q] for q in names if not s[q])}. The rule names no cause for this outcome; it is reported as it is."
    return dict(outcome=k, text=seen + t)


def _angle_text(runs, base):
    """What a small error of the flow angle does to the pressure at a test: the runs beside it, in one sentence. None unless all of them can be read."""
    q = [r for r in runs if r["kind"] == "angle"]
    if not q or any(_lack(r) or not r.get("change") or not r.get("tunnel") for r in q) or len({r["test"] for r in q}) > 1 or not (b := base.get(q[0]["base"])) or not b.get("tunnel"):
        return None
    q = sorted(q, key=lambda r: r["alpha_deg"])
    name = [r["what"].split(", ")[-1] for r in q]
    return (f"An error of the flow angle does little at test {q[0]['test']}. With " + " and ".join(name) + " the pressure at the taps changes by " + " and ".join(f"{r['change']['rms']:.3f}" for r in q)
            + " (RMS of Cp), and the RMS difference from the readings is " + " and ".join(f"{r['tunnel']['rms']:.3f}" for r in q) + f", against {b['tunnel']['rms']:.3f} at the angle of the test.")


def _lack(r):
    """Why a single run cannot be read by its rule, None if it can."""
    return r["reason"] if "settled" not in r else r["deviation"] if not r["as_planned"] else f"{r['reason']}, so it has not settled" if not r["settled"] else None if r["flow"] else "the record has no wing surface"


def model_reading(inp, runs):
    """The run of test 2565 with another turbulence model: outcome (open, separated, attached; None without such a run), text, and the rule for it in the words of the plan."""
    r = next((r for r in runs if r["test"] == QUESTION and r["kind"] == "sst"), None)
    if r is None:
        return dict(outcome=None, text=None, rule=None)
    out = dict(rule=_rule(inp, runs, MODEL_RULE))
    first = "All these runs use Spalart-Allmaras, so they cannot tell a fault of this model from a fault of the steady method. So SU2 was run with the SST model too, on the same grid and from a uniform flow, after the others had been read."
    if lack := _lack(r):
        return dict(out, outcome="open", text=f"{first} State of that run: {lack}. It says nothing about the model.")
    share = f"{100 * r['flow']['share']:.1f} %"
    if r["flow"]["separated"]:
        return dict(out, outcome="separated", text=f"{first} There the wall shear points upstream on {share} of the area behind the nose, so the flow separates as well. The failure is not special to Spalart-Allmaras.")
    return dict(out, outcome="attached", text=f"{first} There the wall shear points upstream on {share} of the area behind the nose, so the flow stays attached. The failure comes from the Spalart-Allmaras model.")


def grid_reading(inp, runs):
    """The run of test 2565 on a finer grid: outcome (open, separated, attached; None without such a run), text, and the rule for it in the words of the plan."""
    r = next((r for r in runs if r["test"] == QUESTION and r["kind"] == "grid"), None)
    if r is None:
        return dict(outcome=None, text=None, rule=None, factor=None)
    G, n = r["grid"].upper(), [(inp.grids.get(g) or {}).get("cells") for g in (r["grid"], GRID)]
    out = dict(rule=_rule(inp, runs, GRID_RULE), factor=n[0] / n[1] if all(n) else None)
    first = f"The rule does not name the grid, and its three runs are all on {GRID.upper()}. So the frozen settings were run on {G} too, after the three had been read."
    if lack := _lack(r):
        return dict(out, outcome="open", text=f"{first} State of that run: {lack}. The grid stays an open cause.")
    share, times = f"{100 * r['flow']['share']:.1f} %", f"{out['factor']:.1f} times as many cells" if out["factor"] else "more cells"
    if r["flow"]["separated"]:
        return dict(out, outcome="separated", text=f"{first} There the wall shear points upstream on {share} of the area behind the nose, so the flow separates again. A grid with {times} does not remove the separation.")
    return dict(out, outcome="attached", text=f"{first} There the wall shear points upstream on {share} of the area behind the nose, so the flow stays attached. The failure comes from the grid, and what the rule above says about its cause is withdrawn.")

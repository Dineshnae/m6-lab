"""Verification: flat plate (V1), grid study (V2), code-to-code (V3 to V5), iteration (V6), sweep grid (V7)."""
from __future__ import annotations

import csv
import math

import numpy as np
from m6lab import ref
from m6lab.cli import _same_setup

from . import ladder, rules
from .inputs import V5_ONLY, WORDS, number, same_setting
from .rules import LIM, MET, MISSED, NOT_EVALUATED, PARTLY, REPORTED

NASA = rules.NASA_CASE
PART_MARGIN = 0.05  # the margin that V3 puts on the range of NASA's total drag
BRANCH = 0.1        # chord; two positions further apart belong to different compressions (as in m6lab.vv.compare_taps)


def result(tid, status, reason=None, value=None, numbers=None, case_ids=(), files=(), note=None):
    met = {MET: True, MISSED: False}.get(status)
    return dict(id=tid, status=status, met=met, reason=reason, value=value, numbers=numbers or {},
                case_ids=list(case_ids), files=list(files), note=note)


def within(x, lo_hi):
    return x is not None and lo_hi[0] <= x <= lo_hi[1]


def use(case, role):
    if case is not None and role not in case.used_for:
        case.used_for.append(role)
    return case


def nasa_id(solver, grid):
    return f"{solver}_{grid}_m{round(NASA['mach'] * 1e4):05d}_a{round(NASA['alpha_deg'] * 100):04d}_nasa"


def why(inp, c, cid=None):
    """Why a run cannot be used: the reason of its record, or without a record what the campaign tables say about it."""
    if c is None:
        return inp.no_record(cid) if cid else "no run"
    return c.reason or c.words


# ---------------------------------------------------------------- V1
# Settings in the result file of the plate and their names in the frozen set-up. The second group only changes the path to the steady state.
SCHEME_KEYS = dict(FLUX="flux", LIMITER="limiter", LIMITER_U="limiter_U", GRAD_DEFAULT="grad_default", GRAD_U="grad_U", GRAD_NUT_K="grad_nuTilda",
                   TURB_CONV="turb_convection", NONORTH="nonorth", NUT_WALL="wall_treatment")
PATH_KEYS = dict(RELAX_NUT="relax_nuTilda", CFL_MAX="cfl_max")
PATH_WORDS = dict(relax_nuTilda="relaxation of the turbulence variable", cfl_max="CFL limit")


def flat_plate(inp):
    r = inp.flat
    if not r:
        return result("V1", NOT_EVALUATED, "no result of the flat-plate verification was found (looked for "
                      + ", ".join(inp.cfg.get("flat_plate", [])) + ")"), None
    ref_cf = {k: v["cf"] for k, v in (r.get("nasa_finest") or {}).items() if v.get("cf")}
    flux = {q["case"]: q.get("flux") for q in (inp.evidence.get("plate_schemes") or {}).get("cases", [])}
    rows, unused = [], []
    for q in sorted((q for q in r.get("runs", []) + r.get("unconverged_runs_not_used", []) if number(q.get("cells"))), key=lambda q: -q["cells"]):
        cf, change = number(q.get("cf_wss")), number(q.get("CD_rel_change_last_1000"))
        if cf is None or change is None or change > rules.PLATE_CHANGE:
            unused.append(dict(grid=q.get("grid"), cells=q["cells"], iterations=q.get("iterations"), cd_rel_change_last_1000=change,
                               reason="no skin friction in the result file" if cf is None else "the result file does not say how steady the drag is" if change is None
                               else f"not finished: {q.get('iterations') or 0:.0f} iterations, drag still changing by {100 * change:.2g} %"))
            continue
        same = {k: 100 * (cf / v["cf"] - 1) for k, v in (q.get("nasa_same_grid") or {}).items() if v.get("cf")}
        fin = {k: 100 * (cf / v - 1) for k, v in ref_cf.items()}
        settings = dict(q.get("settings") or {})
        if flux.get(q.get("case")):
            settings.setdefault("FLUX", flux[q["case"]])
        rows.append(dict(case=q.get("case"), grid=q.get("grid"), cells=q["cells"], h=q.get("h"), cf=cf, CD=q.get("CD"),
                         iterations=q.get("iterations"), cf_nasa_same_grid={k: v["cf"] for k, v in (q.get("nasa_same_grid") or {}).items()},
                         diff_percent_same_grid=same, diff_percent_nasa_finest=fin,
                         largest_diff_percent_finest=max(fin.values(), key=abs) if fin else None,
                         largest_diff_percent_same_grid=max(same.values(), key=abs) if same else None,
                         residual_drop_orders=(q.get("residual_drop_orders") or {}).get("rho"),
                         cd_rel_change_last_1000=change, settings=settings))
    if not rows:
        return result("V1", NOT_EVALUATED, "the flat-plate result file holds no finished run", files=[inp.flat_file]), None
    x = r.get("x_station")
    d = dict(x_station=x, reference_files=r.get("reference_files"), nasa_finest=ref_cf, runs=rows, not_used=unused,
             finest_grid=rows[0]["grid"], settings_check=_settings(inp, rows[0]))
    if not ref_cf or x is None or abs(x - LIM["V1_x"]) > 0.005:
        return result("V1", NOT_EVALUATED, f"the flat-plate result has no NASA reference at x = {LIM['V1_x']}", files=[inp.flat_file]), d
    worst, chk = rows[0]["largest_diff_percent_finest"], d["settings_check"]
    ok = abs(worst) <= LIM["V1_percent"]
    status, reason = (MET if ok else MISSED), None
    note = f"grid {rows[0]['grid']}; largest difference from the finest-grid values of CFL3D and FUN3D"
    finer = list(dict.fromkeys(q["grid"] for q in unused if q["cells"] > rows[0]["cells"]))
    if finer:
        note += f"; the finer {'grid' if len(finer) == 1 else 'grids'} {' and '.join(finer)} {'has' if len(finer) == 1 else 'have'} no finished run and {'is' if len(finer) == 1 else 'are'} not used"
    if chk["same"] is False:                               # the plan asks for the same schemes; without them the test is another one
        status, reason = PARTLY, f"the plate runs used other settings than the wing runs: {chk['text']}; would be {'met' if ok else 'missed'}"
    elif chk["same"] is None:
        status, reason = PARTLY, f"it is not shown that the plate runs used the schemes of the wing runs; would be {'met' if ok else 'missed'}"
    return result("V1", status, reason, value=worst, files=[inp.flat_file],
                  numbers=dict(largest_diff_percent=worst, grid=rows[0]["grid"], cf=rows[0]["cf"], x=x,
                               reference={k: v for k, v in ref_cf.items()}), note=note), d


def _settings(inp, run):
    """Do the flat-plate runs share schemes and turbulence model with the wing runs? Two checks against the frozen set-up of the wing runs, the one
    every counted record is held against: the settings in the result file one by one, and the files with all schemes and the turbulence model."""
    f, flat = inp.frozen.get("hisa"), run["settings"]
    out = dict(compared=0, same=None, different=[], path_different=[], text=None, path_text=None, not_stated=None, files_same=None)
    if not f or not flat:
        return out
    want = dict(f["numerics"], wall_treatment=f["model"].get("wall_treatment"), **f.get("not_compared", {}))

    def differ(keys):
        n, d, lost = 0, [], []
        for fk, k in keys.items():
            a, b = flat.get(fk), want.get(k)
            if b is None:
                continue
            if a is None:
                lost.append(WORDS.get(k, k))
                continue
            n += 1
            if fk == "GRAD_NUT_K":                         # the plate file holds only the factor of the limited gradient
                b = str(b).split()[-1]
            if not same_setting(a, b):
                d.append(dict(setting=WORDS.get(k) or PATH_WORDS.get(k, k), flat_plate=_plain(a), m6=_plain(b)))
        return n, d, lost

    n, d, lost = differ(SCHEME_KEYS)
    p = differ(PATH_KEYS)[1]
    mine = next((q.get("files") for q in (inp.evidence.get("plate_schemes") or {}).get("cases", []) if q["case"] == run["case"]), None)
    files = None if not mine or not f.get("files") else all(mine.get(k) == v for k, v in f["files"].items())
    say = lambda q: ", ".join(f"{x['setting']} {x['flat_plate']} instead of {x['m6']}" for x in q) or None
    if files is False and not d:
        d = [dict(setting="a scheme that is not in the result file", flat_plate="another", m6="that of the frozen files")]
    same = False if d else True if files or (n and not lost) else None
    out.update(compared=n, same=same, different=d, path_different=p, text=say(d), path_text=say(p), not_stated=", ".join(lost) or None, files_same=files)
    return out


def _plain(v):
    try:
        return f"{float(v):g}"
    except (TypeError, ValueError):
        return str(v).strip()


# ---------------------------------------------------------------- grid ladders
def nasa_cases(inp, solver="hisa"):
    """Best record per grid at the NASA case (counted ones first), coarse to fine by cell count."""
    out = {}
    for g in ("g0", "g1", "g2", "g3", "g4"):
        c = inp.one(solver=solver, grid=g, mach=NASA["mach"], alpha=NASA["alpha_deg"], tag="nasa")
        if c:
            out[g] = c
    return out


def build_ladder(cases, grids, label):
    """Grid study on the counted cases of `grids` (finest first inside). Returns None if fewer than two."""
    use_ = [cases[g] for g in grids if g in cases and cases[g].counted and cases[g].cells]
    if len(use_) < 2:
        return None
    use_ = sorted(use_, key=lambda c: -c.cells)
    try:
        setup = _same_setup([c.js for c in use_])
    except SystemExit as e:
        return dict(label=label, grids=[c.grid for c in use_], rejected=str(e), case_ids=[c.id for c in use_])
    cells = [c.cells for c in use_]
    out = dict(label=label, grids=[c.grid for c in use_], case_ids=[c.id for c in use_], cells=cells,
               setup={k: v for k, v in setup.items() if k != "numerics"}, coefficients={}, shocks={}, _cases=use_)
    for q in rules.COEFFS:
        v = [c.coeff(q) for c in use_]
        if all(x is not None for x in v):
            out["coefficients"][q] = ladder.scalar(v, cells)
    sh = [c.shocks() for c in use_]
    for k in ref.STATIONS:
        rows = [s.get(k) for s in sh]
        if any(r is None for r in rows):
            continue
        # A wing with two compressions can have another one steepest on a coarser grid. The study follows the one that is
        # steepest on the finest grid; the steepest position of every grid is kept beside it.
        steepest = [r["x_c"] for r in rows]
        other = [c.grid for c, x in zip(use_, steepest) if abs(x - steepest[0]) > BRANCH]
        rows = [c.compression_near(k, steepest[0]) if c.grid in other else r for c, r in zip(use_, rows)]
        if any(r is None for r in rows):
            continue
        entry = dict(is_shock=[bool(r["is_shock"]) for r in rows], x_c=[r["x_c"] for r in rows], steepest_x_c=steepest, other_compression_on=other,
                     half_width=[r["half_width"] for r in rows])
        if all(entry["is_shock"]):
            entry.update(ladder.scalar(entry["x_c"], cells))
        else:
            entry["reason"] = "no shock (Cp not below critical ahead of the steepest rise) on at least one grid"
        out["shocks"][k] = entry
    add_taps(out)
    return out


def add_taps(lad):
    """Uncertainty of Cp at every tap position of the records. It needs no tunnel data, so a gap in the tunnel table cannot shift it."""
    if len(lad["_cases"]) < 3:
        return
    layout = lad["_cases"][0].taps[["section", "tap"]].astype(int).sort_values(["section", "tap"], ignore_index=True)
    cps = [c.tap_cp(layout) for c in lad["_cases"]]
    if any(v is None for v in cps):
        lad["taps_missing"] = "the records do not have the same taps"
        return
    t = ladder.taps(cps, lad["cells"])
    lad["taps"] = dict(n=len(layout), U95_rms=dict(zip(lad["grids"], t["rms"])), U95_median=dict(zip(lad["grids"], t["median"])),
                       U95_max=dict(zip(lad["grids"], t["max"])), n_reliable_order=t["n_reliable"],
                       branch_count=t["branch_count"],
                       method="Eca-Hoekstra at every tap" if len(cps) >= 4 else "grid convergence index at every tap, three grids")
    lad["_tapU"] = {g: layout.assign(U=t["U"][i]) for i, g in enumerate(lad["grids"])}


def tapU(lad, grid, taps):
    """U95 of Cp on a grid at the taps of `taps`, in their order, or None. The rows are matched by section and tap number."""
    t = None if not lad or lad.get("rejected") else (lad.get("_tapU") or {}).get(grid)
    if t is None:
        return None
    u = taps[["section", "tap"]].merge(t, on=["section", "tap"], how="left", validate="many_to_one").U.to_numpy(float)
    return u if np.isfinite(u).all() else None


def study(inp):
    """V2 and the ladders used by V4, V6, V7 and for u_num."""
    cases = nasa_cases(inp)
    avail = [g for g in cases if cases[g].counted]
    g4 = inp.public.get(nasa_id("hisa", "g4"))
    g4_off = bool(g4) and str(g4.get("enabled", "1")).strip() == "0"
    if all(g in avail for g in rules.PLAN_GRIDS):
        kind, chosen = "plan", rules.PLAN_GRIDS
    elif g4_off and all(g in avail for g in rules.FALLBACK_GRIDS):
        kind, chosen = "fallback", rules.FALLBACK_GRIDS
    elif len(avail) >= 3:
        kind, chosen = "provisional", tuple(avail[-4:])
    else:
        kind, chosen = None, None
    labels = {"plan": "grids G1 to G4, as planned", "fallback": "grids G0 to G3; the G4 run is switched off, so the "
              "fallback of campaign/PLAN.md section 2 is used", "provisional": "grids " + ", ".join(g.upper() for g in chosen or ())
              + ", not yet the planned set"}
    main = build_ladder(cases, chosen, labels[kind]) if kind else None
    if main and main.get("rejected"):
        kind = None
    extra = None
    if kind and set(avail) != set(chosen):
        extra = build_ladder(cases, avail, "all available grids, for information")
    for c in cases.values():
        use(c, "V2 grid study" if c.counted else "V2 grid study, shown but not counted")
    rows = []
    for g, c in cases.items():
        yp = c.js.get("y_plus") or {}
        rows.append(dict(grid=g, case_id=c.id, cells=c.cells, status=c.status, counted=c.counted, reason=c.reason,
                         **{q: c.coeff(q) for q in rules.COEFFS}, y_plus_mean=yp.get("mean"), y_plus_max=yp.get("max"),
                         **{q + "_range": c.ranges[q] for q in rules.WITH_HISTORY}))
    d = dict(kind=kind, label=labels[kind] if kind else None, main=main, all_grids=extra, available=rows,
             g4_switched_off=g4_off)
    missing = [g for g in rules.PLAN_GRIDS if g not in avail]
    if kind in ("plan", "fallback"):
        cf = main["coefficients"]
        order = lambda r: f"order {ladder.order_text(r)}" if ladder.order_text(r)[0].isdigit() else "no reliable order"
        txt = "; ".join(f"{q}: U95 {cf[q]['U95_percent'][0]:.2f} % ({order(cf[q])}; {ladder.rule_text(cf[q])})" for q in ("CL", "CD") if q in cf)
        st = result("V2", REPORTED, value=txt, case_ids=main["case_ids"], numbers=dict(ladder=kind, grids=main["grids"]),
                    note=labels[kind] + "; U95 of the finest grid")
        if kind == "fallback":
            st["note"] += "; this is a change to the plan, recorded in campaign/PLAN.md before the first production run"
    else:
        no = "; ".join(f"{g.upper()}, {why(inp, cases.get(g), nasa_id('hisa', g))}" for g in missing)
        no = f"grids without a run that counts: {no}" if no else ""
        if main and main.get("rejected"):
            no = "the grids do not share one setup: " + main["rejected"]
        st = result("V2", NOT_EVALUATED, no or "fewer than three converged grids", case_ids=[c.id for c in cases.values()],
                    note=(f"a provisional study on {', '.join(g.upper() for g in main['grids'])} is shown" if main and not main.get("rejected") else None))
    return st, d


# ---------------------------------------------------------------- V3, V4
def nasa_level(inp, n_lo, n_hi):
    f = inp.nasa_forces
    if f is None:
        return None
    d = f[(f.n >= n_lo) & (f.n <= n_hi)]
    return dict(n=[dict(code=r.code, n=int(r.n), count=r.count_, CL=r.CL, CD=r.CD, CDp=r.CDp, CDv=r.CDv, CMy=r.CMy) for r in
                   d.rename(columns={"count": "count_"}).itertuples()],
                **{q: [float(d[q].min()), float(d[q].max())] for q in ("CL", "CD", "CDp", "CDv")}) if len(d) else None


def code_to_code(inp):
    c = nasa_cases(inp).get(rules.ANCHOR_GRID)
    lvl = nasa_level(inp, 0.9e6, 1.2e6)
    d = dict(nasa_level=lvl, limits=dict(CL=LIM["V3_CL"], CD=LIM["V3_CD"]))
    if c is None or not c.counted:
        note = None
        if c is not None and not c.contested and c.coeff("CL") is not None and c.coeff("CD") is not None:
            d["information"] = dict(case_id=c.id, status=c.words, CL=c.coeff("CL"), CD=c.coeff("CD"))
            note = f"for information, not a result: this run stands at CL {c.coeff('CL'):.4f} and CD {c.coeff('CD'):.5f}"
        return result("V3", NOT_EVALUATED, f"HiSA on G3 at the NASA case: {why(inp, c, nasa_id('hisa', rules.ANCHOR_GRID))}", case_ids=[c.id] if c else [], note=note), d
    cl, cd = c.coeff("CL"), c.coeff("CD")
    ok = within(cl, LIM["V3_CL"]) and within(cd, LIM["V3_CD"])
    use(c, "V3 code-to-code")
    d.update(case_id=c.id, CL=cl, CD=cd, CL_inside=within(cl, LIM["V3_CL"]), CD_inside=within(cd, LIM["V3_CD"]))
    note = None
    if lvl:
        d["CL_vs_nasa_percent"] = [100 * (cl / x - 1) for x in lvl["CL"]]
        d["CD_vs_nasa_percent"] = [100 * (cd / x - 1) for x in lvl["CD"]]
        note = f"{_side('CL', cl, lvl['CL'], '.4f')}; {_side('CD', cd, lvl['CD'], '.5f')}"
        d["parts"], d["parts_text"] = drag_parts(c, lvl)
        out = {q: p["outside_percent"] for q, p in (d["parts"] or {}).items() if p["outside_counts"]}
        if out:
            note += "; for the " + ", for the ".join(f"{PARTS[q]} alone it is {abs(v):.1f} % {'above' if v > 0 else 'below'} their range" for q, v in out.items())
    return result("V3", MET if ok else MISSED, value=f"CL {cl:.4f}; CD {cd:.5f}", numbers=dict(CL=cl, CD=cd),
                  case_ids=[c.id], note=note), d


PARTS = dict(CDp="pressure part", CDv="friction part")


def drag_parts(c, lvl):
    """The two parts of the drag against the range of NASA's codes at this size, in counts, and what they do to the total. V3 judges only the total."""
    parts = {}
    for q in PARTS:
        v, (lo, hi) = c.coeff(q), lvl[q]
        if v is None:
            return None, None
        out = v - hi if v > hi else v - lo if v < lo else 0.0
        parts[q] = dict(counts=1e4 * v, nasa_counts=[1e4 * lo, 1e4 * hi], outside_counts=1e4 * out, outside_percent=100 * out / (hi if out > 0 else lo),
                        inside_margin=bool(lo * (1 - PART_MARGIN) <= v <= hi * (1 + PART_MARGIN)))
    words = []
    for q, p in parts.items():
        a = f"the {PARTS[q]} is {p['counts']:.1f} counts"
        o = p["outside_counts"]
        words.append(f"{a}, inside the range of NASA's codes" if not o else f"{a}, {abs(o):.1f} counts ({abs(p['outside_percent']):.1f} %) {'above' if o > 0 else 'below'} the range of NASA's codes")
    text = f"{words[0][0].upper()}{words[0][1:]}; {words[1]}."
    if parts["CDp"]["outside_counts"] * parts["CDv"]["outside_counts"] < 0:
        text += " In the total these two differences partly cancel."
        n = [PARTS[q] for q, p in parts.items() if not p["inside_margin"]]
        if n:
            text += f" With the margin of V3 ({100 * PART_MARGIN:.0f} %) on each part, {'neither part' if len(n) == 2 else 'the ' + n[0]} would {'' if len(n) == 2 else 'not '}be within the limit."
    return parts, text


def _side(name, x, r, f):
    """Where a value lies relative to the range of NASA's codes. The margin of the target is not part of this."""
    where = "inside" if r[0] <= x <= r[1] else f"{100 * (x / r[1] - 1):.1f} % above" if x > r[1] else f"{100 * (1 - x / r[0]):.1f} % below"
    return f"{name} is {where} the range of NASA's codes at this size ({r[0]:{f}} to {r[1]:{f}})"


def continuum(inp, std):
    main = std.get("main")
    finest = nasa_level(inp, 5e7, 1e12)
    d = dict(nasa_finest=finest, limits=dict(CL=LIM["V4_CL"], CD=LIM["V4_CD"]), parts=None)
    if not main or main.get("rejected") or std["kind"] is None:
        return result("V4", NOT_EVALUATED, "no grid study with at least three converged grids", case_ids=[]), d
    parts = {}
    for q, lim in (("CL", LIM["V4_CL"]), ("CD", LIM["V4_CD"])):
        r = main["coefficients"].get(q)
        if not r:
            parts[q] = dict(inside=None, reason=f"{q} is missing in a record")
            continue
        holds = lambda c, u: bool(c - u <= lim[0] and lim[1] <= c + u)
        e, u, f1 = r.get("extrapolated"), r["U95"][0], r["values"][0]
        parts[q] = dict(U95=u, finest_value=f1, interval_around_finest=[f1 - u, f1 + u], inside_around_finest=holds(f1, u),
                        method=r["method"], branch=r["branch"], extrapolated=e, inside=None)
        if e is None:
            parts[q]["reason"] = "none (the grids give no order)"
        else:
            parts[q].update(interval=[e - u, e + u], inside=holds(e, u))
    verdict = lambda v: False if False in v else (None if None in v else True)
    ok = verdict([p["inside"] for p in parts.values()])
    other = verdict([p.get("inside_around_finest") for p in parts.values()])
    d.update(parts=parts, ladder=std["kind"], grids=main["grids"])
    val = "; ".join(f"{q} {p['extrapolated']:.4f} ± {p['U95']:.4f}" if q == "CL" else f"{q} {p['extrapolated']:.5f} ± {p['U95']:.5f}"
                    for q, p in parts.items() if p.get("extrapolated") is not None)
    status = (MET if ok else MISSED) if ok is not None else NOT_EVALUATED
    reason = None if ok is not None else "the grids give no value at zero cell size for at least one coefficient"
    note = [] if std["kind"] == "provisional" else [std["label"]]                # otherwise the reason says it
    if ok is not None and other is not None and other != ok:
        note.append(f"the interval around the value of the finest grid would give '{MET if other else MISSED}'")
    if std["kind"] == "provisional" and status in (MET, MISSED):
        status, reason = PARTLY, f"provisional: {std['label']}"
        val = f"{val} (would be {'met' if ok else 'missed'})"
    for c in main["_cases"]:
        use(c, "V4 continuum estimate")
    return result("V4", status, reason, value=val or None, numbers=parts, case_ids=main["case_ids"], note="; ".join(note) or None), d


# ---------------------------------------------------------------- V5
def _shock_pair(su2, k, x, y):
    """Shock position of both codes at a station. If they have different compressions as the steepest one, the difference
    on the compression that is steepest in HiSA is given too."""
    d = y["x_c"] - x["x_c"]
    other, same = abs(d) > BRANCH, d
    if other:
        q = su2.compression_near(k, x["x_c"])
        same = None if q is None else q["x_c"] - x["x_c"]
    return dict(hisa=x["x_c"], su2=y["x_c"], difference=d, other_compression=other, difference_same_compression=same,
                half_width=max(x["half_width"], y["half_width"]), both_shocks=bool(x["is_shock"] and y["is_shock"]))


def judge_v5(cl_percent, cd_counts, shocks):
    """The three parts of V5. `shocks`: difference in chord at each station of the target."""
    c = dict(CL_ok=abs(cl_percent) <= LIM["V5_CL_percent"], CD_ok=abs(cd_counts) <= LIM["V5_CD_counts"], shock_ok=all(abs(v) <= LIM["V5_shock"] for v in shocks))
    return all(c.values()), c


def limiter_spread(inp):
    """Change of SU2's result with another limiter on G1 and G2, from development runs (analysis/validation/evidence). Quoted beside V5."""
    return [dict(grid=r["grid"], production=r["production"]["limiter"], other=r["other"]["limiter"], CL_percent=r["CL_percent"], CD_counts=r["CD_counts"],
                 other_status=r["other"]["status"].replace("_", " "), other_CD_window_range_counts=r["other"]["CD_window_range_counts"])
            for r in (inp.evidence.get("limiter_spread") or {}).get("grids", [])]


def scheme_spread(inp):
    """HiSA with another limiter and with another flux on G1 and G2 at the NASA case, against the frozen schemes on the same grid. The table was made by the
    owner of the set-up (cfd/hisa/SCHEME_SENSITIVITY.md) after the settings had been frozen."""
    p = inp.p(inp.cfg.get("scheme_spread", "cfd/hisa/scheme_sensitivity.csv"))
    if not p.is_file():
        return dict(rows=[], text=None)
    inp.reg(p, "HiSA with other schemes")
    rows = []
    with open(p, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["scheme"] != "production" and number(r.get("dCD_counts")) is not None:
                rows.append(dict(grid=r["grid"], scheme=r["scheme"], iterations=number(r["iterations"]), status=r["status"].replace("_", " "), CL_percent=number(r["dCL_pct"]), CD=1e-4 * number(r["CD_counts"]),
                                 CD_counts=number(r["dCD_counts"]), CD_percent=number(r["dCD_pct"]), CDp_counts=number(r["dCDp_counts"]), CDv_counts=number(r["dCDv_counts"])))
    if not rows:
        return dict(rows=[], text=None)
    lvl, v = nasa_level(inp, 0.9e6, 1.2e6), [r["CD_counts"] for r in rows]
    span = f"{min(map(abs, v)):.1f} to {max(map(abs, v)):.1f} counts"
    text = f"The drag of HiSA depends on its schemes too. With another limiter or another flux it changes by {span}" if min(v) < 0 < max(v) else \
           f"The drag of HiSA depends on its schemes too. With another limiter or another flux it is {span} {'lower' if max(v) < 0 else 'higher'}"
    text += " on the two coarser grids."
    if lvl and max(v) < 0 and all(r["CD"] - r["CD_counts"] * 1e-4 > r["CD"] >= lvl["CD"][1] for r in rows):
        text += " Both changes move it towards the values of NASA's codes."
    return dict(rows=rows, text=text)


def second_solver(inp, taps):
    rows = []
    hisa, su2 = nasa_cases(inp), nasa_cases(inp, "su2")
    for g in ("g1", "g2", "g3"):
        a, b = hisa.get(g), su2.get(g)
        if b is None and g != rules.ANCHOR_GRID:
            continue
        r = dict(grid=g, hisa=a.id if a else None, su2=b.id if b else None, su2_status=b.status if b else "no run", counted=bool(a and a.counted and b and b.counted))
        if not r["counted"]:
            r["reason"] = f"HiSA: {why(inp, a, nasa_id('hisa', g)) if a is None or not a.counted else 'counts'}; " \
                          f"SU2: {why(inp, b, nasa_id('su2', g)) if b is None or not b.counted else 'counts'}"
            rows.append(r)
            continue
        use(a, "V5 second solver")
        use(b, "V5 second solver")
        r["su2_window_mean"] = b.accepted_by == V5_ONLY
        for q in rules.COEFFS:
            x, y = a.coeff(q), b.coeff(q)
            r[q] = dict(hisa=x, su2=y, difference=y - x, percent=100 * (y / x - 1) if x else None, U_it_hisa=a.u_it(q), U_it_su2=b.u_it(q))
            own = a.solver_coeff(q), b.solver_coeff(q)
            if None not in own and own[0]:
                r[q].update(own_difference=own[1] - own[0], own_percent=100 * (own[1] / own[0] - 1))
        sa, sb = a.shocks(), b.shocks()
        r["shock"] = {k: _shock_pair(b, k, sa[k], sb[k]) for k in ref.STATIONS if k in sa and k in sb}
        layout = a.taps[["section", "tap"]] if taps is None else taps
        pa, pb = a.tap_cp(layout), b.tap_cp(layout)
        if pa is not None and pb is not None:
            e = pb - pa
            r["cp_taps"] = dict(n=len(e), rms=float(np.sqrt((e**2).mean())), max_abs=float(np.abs(e).max()),
                                bias=float(e.mean()))
        rows.append(r)
    d = dict(grids=rows, limiter_spread=limiter_spread(inp))
    g3 = next(r for r in rows if r["grid"] == rules.ANCHOR_GRID)
    if not g3["counted"]:
        return result("V5", NOT_EVALUATED, f"on G3 at the NASA case, {g3['reason']}", case_ids=[i for r in rows if r["su2"] for i in (r["hisa"], r["su2"]) if i]), d
    sh = {k: g3["shock"].get(k) for k in LIM["V5_stations"]}
    ids = [g3["hisa"], g3["su2"]]
    if any(v is None for v in sh.values()):
        return result("V5", NOT_EVALUATED, f"a shock position is missing at stations {LIM['V5_stations'][0]} to {LIM['V5_stations'][-1]}", case_ids=ids), d
    dcl, dcd = g3["CL"]["percent"], 1e4 * g3["CD"]["difference"]
    move = [v["difference"] for v in sh.values()]
    ds = max(move, key=abs)
    ok, parts = judge_v5(dcl, dcd, move)
    d["checks"] = dict(CL_percent=dcl, CD_counts=dcd, shock_max=ds, stations=list(LIM["V5_stations"]), **parts)
    note = ["SU2 minus HiSA on the same grid; a code-to-code comparison, not validation"]
    if g3["su2_window_mean"]:
        b = su2[rules.ANCHOR_GRID]
        note.append(f"the SU2 run ended as a limit cycle within the limits of the HiSA runs, so its CL and CD are means over the last {b.window} iterations "
                    f"({rules.V5_RULE}); shock position and Cp are those of its last iteration")
    sw = [k for k, v in sh.items() if v["other_compression"]]
    if sw:
        note.append(f"at station {', '.join(map(str, sw))} the codes differ in which of two compressions is steeper; on the one that is steepest in HiSA the difference is "
                    + ", ".join("not known" if sh[k]["difference_same_compression"] is None else f"{sh[k]['difference_same_compression']:+.3f}" for k in sw))
    if g3["CD"].get("own_difference") is not None and g3["CL"].get("own_percent") is not None:
        own = judge_v5(g3["CL"]["own_percent"], 1e4 * g3["CD"]["own_difference"], move)[0]
        d["checks"].update(own_CL_percent=g3["CL"]["own_percent"], own_CD_counts=1e4 * g3["CD"]["own_difference"], own_ok=own)
        if own != ok:
            note.append(f"with the forces that each solver prints itself the verdict would be '{MET if own else MISSED}'")
    return result("V5", MET if ok else MISSED, numbers=d["checks"], case_ids=ids,
                  value=f"ΔCL {dcl:+.2f} %; ΔCD {dcd:+.1f} counts; shock up to {abs(ds):.3f} chord", note="; ".join(note)), d


# ---------------------------------------------------------------- V6
SHRINKING, STEADY, NO_TREND, SHORT = "shrinking", "steady", "no trend", "too short"
STEADY_RATIO = 0.95                                        # ratio of two successive changes, the limit of cfd/su2/monitor.py


def still_to_come(x, parts=4, limit=STEADY_RATIO):
    """Change of a coefficient after the last iteration, from its changes over the last four tenths of the run, and what these changes do.

    Shrinking: they have one sign and get smaller; the rest is the sum of all later changes at the same rate (campaign/PLAN.md, amendment of
    2026-12-24, 01:25 IST, for the grid study; used here for every run). Steady: one sign, but hardly smaller (ratio above 0.95, the limit of
    cfd/su2/monitor.py). The sum is then formed with that limit, 19 times the last change; the true rest can be larger. No trend: the
    changes have both signs, or there are none, or the values between the points swing so far that a steady drift explains less than nine tenths
    of them (a ripple whose period happens to fit). Nothing can be extrapolated and the value is None, as for a run that is too short."""
    x = np.asarray(x, float)
    b = len(x) // 10
    if b < 5 or not np.isfinite(x[-parts * b - 1:]).all():
        return None, SHORT
    c = np.diff([x[len(x) - 1 - k * b] for k in range(parts, -1, -1)])
    if not ((c > 0).all() or (c < 0).all()):
        return None, NO_TREND
    q = abs(c[-1] / c[0]) ** (1 / (parts - 1))
    if q <= limit:
        return float(abs(c[-1]) * q / (1 - q)), SHRINKING
    w = x[-parts * b - 1:]
    if abs(w[-1] - w[0]) < 0.9 * (w.max() - w.min()):
        return None, NO_TREND
    return float(abs(c[-1]) * limit / (1 - limit)), STEADY


def iterative(inp, std):
    """U_it against U_h of the same grid. The plan says "every reported coefficient": the report lists the coefficients of every
    counted case (appendix A), so the runs of the dataset are checked too, not only those compared with something here."""
    main = std.get("main")
    if not main or main.get("rejected"):
        return result("V6", NOT_EVALUATED, "the grid uncertainty U_h is not known (no grid study)"), None
    use_ = [c for c in inp.cases if c.counted and c.solver == "hisa" and c.grid in main["grids"]]
    # CDp and CDv join as soon as the records hold their iterative uncertainty (convergence.U_it)
    covered = [q for q in rules.COEFFS if q in rules.WITH_HISTORY or any(c.u_it(q) is not None for c in use_)]
    open_ = [q for q in rules.COEFFS if q not in covered]
    rows, bad, missing = [], [], []
    for c in use_:
        i = main["grids"].index(c.grid)
        use(c, "V6 iterative error")
        r = dict(case_id=c.id, grid=c.grid, own_ladder=c.id in main["case_ids"])
        for q in covered:
            co = main["coefficients"].get(q)
            uh = None if not co else co["U95"][i]
            w = c.u_it(q)
            rest, trend = still_to_come(c.history[q]) if q in c.history else (None, SHORT)
            ui = None if w is None else max(w, rest or 0.0)
            ratio = ui / uh if ui is not None and uh else None
            ok = None if ratio is None else ratio <= LIM["V6_ratio"]
            r[q] = dict(U_it=ui, window_estimate=w, still_to_come=rest, trend=trend, U_h=uh, ratio=ratio, ok=ok)
            if ok is False:
                bad.append(f"{c.id} {q} ({ratio:.2g})")
            if ok is None:
                missing.append(f"{c.id} {q}")
        rows.append(r)
    if not rows:
        return result("V6", NOT_EVALUATED, "no counted case on a grid of the grid study"), dict(cases=[])
    count = lambda *kinds: sum(r[q]["trend"] in kinds for r in rows for q in covered)
    d = dict(cases=rows, coefficients=covered, failed=bad, missing=missing, not_covered=open_, ladder=std["kind"],
             n_values=len(rows) * len(covered), n_no_extrapolation=count(NO_TREND, SHORT), n_steady=count(STEADY),
             all_shown=len(rows) <= rules.V6_ROWS,
             note="U_h of a tunnel or sweep case is taken from the grid study at the NASA case on the same grid")
    ratios = [r[q]["ratio"] for r in rows for q in covered if r[q]["ratio"] is not None]
    n, names = len(rows), ", ".join(covered)
    gap = [f"no iteration history is stored for {' and '.join(open_)}, so they are not evaluated"] if open_ else []
    if missing:
        gap.append(f"{len(missing)} value(s) have no iterative uncertainty")
    if bad:
        st = MISSED
        reason = f"{len(bad)} value(s) above the limit: " + ", ".join(bad[:6]) + (" and more" if len(bad) > 6 else "")
    elif gap:
        st, reason = PARTLY, f"every value that could be checked passes ({names}); " + "; ".join(gap)
    else:
        st, reason = MET, None
    if std["kind"] == "provisional":
        st, reason = PARTLY, f"provisional: {std['label']}" + (f"; {reason}" if reason else "")
    val = f"largest U_it/U_h {max(ratios):.2g} ({names}; {n} case{'' if n == 1 else 's'})" if ratios else None
    return result("V6", st, reason, value=val, case_ids=[r["case_id"] for r in rows],
                  numbers=dict(largest_ratio=max(ratios) if ratios else None, n_cases=n, failed=bad)), d


# ---------------------------------------------------------------- V7
ANCHOR_CONDITION = (0.8395, 3.06)
CORNER_TAGS = ("swp", "tun", "sens")


def corners(inp):
    """Ladders at other conditions that have HiSA runs on more than one grid (tunnel Reynolds setting)."""
    seen = {}
    for c in inp.cases:
        if c.solver == "hisa" and c.ids["tag"] in CORNER_TAGS and not c.ids["extra"]:
            seen.setdefault((round(c.ids["mach"], 4), round(c.ids["alpha_deg"], 2)), {}).setdefault(c.grid, []).append(c)
    plan, out = planned_corners(inp), []
    for (m, a), by in sorted(seen.items()):
        if len(by) < 2 or (abs(m - ANCHOR_CONDITION[0]) < 1e-4 and abs(a - ANCHOR_CONDITION[1]) < 1e-3):
            continue
        cases = {g: sorted(v, key=lambda c: not c.counted)[0] for g, v in by.items()}
        lad = build_ladder(cases, [g for g in ("g0", "g1", "g2", "g3", "g4") if g in cases], "corner ladder")
        out.append(dict(mach=m, alpha_deg=a, ladder=lad, cases={g: dict(id=c.id, status=c.status, counted=c.counted) for g, c in cases.items()},
                        planned_grids=sorted(set(plan.get((m, a), {})) | set(cases)),
                        not_usable={g: why(inp, cases.get(g), cid) for g, cid in {**{g: c.id for g, c in cases.items()}, **plan.get((m, a), {})}.items()
                                    if g not in cases or not cases[g].counted}, _ladder=lad))
    return out


def planned_corners(inp):
    """Conditions of the public table that have rows on more than one grid (the ladders of block J2): {(Mach, alpha): {grid: case id}}."""
    by = {}
    for r in inp.rows(solver="hisa"):
        if r["tag"] in CORNER_TAGS:
            by.setdefault((round(float(r["mach"]), 4), round(float(r["alpha_deg"]), 2)), {})[r["grid"]] = r["case_id"]
    return {k: dict(sorted(v.items())) for k, v in sorted(by.items()) if len(v) > 1 and k != ANCHOR_CONDITION}


def near_zero(q, value):
    """A coefficient so small that a percentage of it says nothing: CL and CMy near zero lift."""
    return q in ("CL", "CMy") and value is not None and abs(value) < 0.02


def sweep_grid(inp, std):
    main, g = std.get("main"), rules.SWEEP_GRID
    cs = corners(inp)
    d = dict(grid=g, corners=[{k: v for k, v in c.items() if k != "_ladder"} for c in cs],
             planned_corners=[dict(mach=k[0], alpha_deg=k[1], grids=list(v), has_g2=g in v, not_usable={x: inp.no_record(cid) for x, cid in v.items() if not inp.find(
                 solver="hisa", grid=x, mach=k[0], alpha=k[1])}) for k, v in planned_corners(inp).items()])
    if not main or main.get("rejected") or g not in main["grids"]:
        return result("V7", NOT_EVALUATED, "no grid study that contains G2 (the uncertainty of G2 needs at least three converged grids)"), d
    i = main["grids"].index(g)
    cl, cd = main["coefficients"]["CL"], main["coefficients"]["CD"]
    pc, pd_ = cl["U95_percent"][i], cd["U95_percent"][i]
    d["anchor"] = {q: dict(value=main["coefficients"][q]["values"][i], U95=main["coefficients"][q]["U95"][i],
                           U95_percent=main["coefficients"][q]["U95_percent"][i]) for q in main["coefficients"]}
    if main.get("taps"):
        d["anchor"]["Cp at the taps"] = dict(U95_rms=main["taps"]["U95_rms"].get(g), U95_median=main["taps"]["U95_median"].get(g),
                                             U95_max=main["taps"]["U95_max"].get(g))
    for c in main["_cases"]:
        use(c, "V7 uncertainty of G2")
    ok = pc <= LIM["V7_CL_percent"] and pd_ <= LIM["V7_CD_percent"]
    status, reason = (MET if ok else MISSED), None
    if std["kind"] == "provisional":
        status, reason = PARTLY, f"provisional: {std['label']}; would be {'met' if ok else 'missed'}"
    good = [c for c in cs if c["_ladder"] and not c["_ladder"].get("rejected") and len(c["_ladder"]["grids"]) >= 3 and g in c["_ladder"]["grids"]]
    for c in good:
        for x in c["_ladder"]["_cases"]:
            use(x, "V7 uncertainty of G2 at another condition")
    n_plan = len(d["planned_corners"])
    return result("V7", status, reason, value=f"U95(CL) {pc:.2f} %; U95(CD) {pd_:.2f} %", case_ids=main["case_ids"],
                  numbers=dict(CL_percent=pc, CD_percent=pd_, corners_evaluated=len(good)),
                  note=f"at the NASA case; {len(good)} of {max(n_plan, len(good))} planned grid studies at other conditions could be evaluated on G2"), d


# ---------------------------------------------------------------- the residual of the HiSA runs
def residuals(inp):
    """How far the residual of the HiSA runs used here lies below that of a uniform start, at the first iteration and at the end, with a text.

    The monitor counts the orders from the residual of a uniform start, also for a run that started from another solution. Such a run
    begins low, and its residual can rise to the level at which it stays."""
    rows = []
    for c in inp.cases:
        if c.solver == "hisa" and c.counted and c.used_for:
            p = c.residual_path()
            if p["end"] is not None:
                rows.append(dict(case_id=c.id, uniform_start=(c.js.get("start") or {}).get("type") == "cold", start_orders=p["start"], end_orders=p["end"],
                                 enough=p["end"] >= rules.SETTLED["residual_orders"]))
    low = [r for r in rows if not r["enough"]]
    out = dict(runs=rows, n=len(rows), n_level=len(low), text=None)
    if not rows:
        return out
    out["text"] = _residual_text(rows, low)
    return out


def _residual_text(rows, low):
    def span(v):
        a, b = f"{min(v):.1f}", f"{max(v):.1f}"
        return a if a == b else f"{a} to {b}"
    runs = lambda k: f"{k} run{'' if k == 1 else 's'}"
    need = f"{rules.SETTLED['residual_orders']:g} orders"
    if not low:
        return f"In all {len(rows)} HiSA runs used here the residual fell to {need} or more below that of a uniform start."
    which = f"all {len(rows)}" if len(low) == len(rows) else f"{len(low)} of the {len(rows)}"
    t = f"In {which} HiSA runs used here the residual did not reach {need} below that of a uniform start. It settled {span([r['end_orders'] for r in low])} " \
        "orders below it and stayed level."
    other = [r for r in low if not r["uniform_start"]]
    if len(low) > len(other):
        t += f" {runs(len(low) - len(other)).capitalize()} of these began with a uniform flow."
    known = [r for r in other if r["start_orders"] is not None]
    if other:
        t += f" {runs(len(other)).capitalize()} of these began with the solution of another run" + (
            f", {span([r['start_orders'] for r in known])} orders below a uniform start already." if known else ".")
    rise = [r["start_orders"] - r["end_orders"] for r in known if r["start_orders"] - r["end_orders"] > 0.1]
    fall = [r["end_orders"] - r["start_orders"] for r in known if r["end_orders"] - r["start_orders"] > 0.1]
    if rise:
        t += f" In {'all of them' if len(rise) == len(other) else runs(len(rise))} the residual rose by {span(rise)} orders to its final level."
    if fall:
        t += f" In {'all of them' if len(fall) == len(other) else runs(len(fall))} it fell by {span(fall)} orders."
    if known and len(rise) + len(fall) < len(known):
        t += f" In {runs(len(known) - len(rise) - len(fall))} it hardly changed."
    return t

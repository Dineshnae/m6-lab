"""Validation against the tunnel: test 2308 (A1 to A4), every other test, NASA's solutions, input uncertainty."""
from __future__ import annotations

import numpy as np
from m6lab import io, post, ref, vv
from m6lab.cli import ALPHA_TOL, MACH_TOL, condition_difference

from . import rules, trailing
from .inputs import number
from .rules import LIM, MET, MISSED, NOT_EVALUATED, REPORTED
from .verify import ANCHOR_CONDITION, NASA, nasa_level, result, tapU, use, why

ACCURACY = ref.U_D["one_sigma"]                            # Cp; the accuracy AR-138 states for Mach 0.84, as a half-width
READINGS = (("u95", f"±{ACCURACY:g} is a 95 % value (assumed, the plan's reading)"),
            ("uniform", f"±{ACCURACY:g} is a uniform bound"), ("one_sigma", f"±{ACCURACY:g} is one standard deviation"))
AT_ANCHOR = dict(mach=ANCHOR_CONDITION[0], alpha=ANCHOR_CONDITION[1])


def anchor_id(grid):
    return f"hisa_{grid}_m{round(ANCHOR_CONDITION[0] * 1e4):05d}_a{round(ANCHOR_CONDITION[1] * 100):04d}_tun"


# ---------------------------------------------------------------- input uncertainty
def sensitivities(inp, taps):
    """dCp/dM and dCp/dalpha at the taps from central differences around test 2308 on G2, or the reason why not."""
    base = inp.one(solver="hisa", grid="g2", tag="tun", **AT_ANCHOR)
    out = dict(available=False, base=base.id if base else None, runs={}, missing=[])
    if base is None or not base.counted:
        out["reason"] = f"the G2 run of test {rules.ANCHOR_TEST}: {why(inp, base, anchor_id('g2'))}"
        return out
    pairs = {}
    for name, key, u in (("mach", "M", ref.U_MACH), ("alpha_deg", "alpha", ref.U_ALPHA_DEG)):
        def step(mach, alpha):
            """Distance from test 2308 in this input, or None if the other input differs too."""
            a, b = (mach - base.mach, alpha - base.alpha) if name == "mach" else (alpha - base.alpha, mach - base.mach)
            return a if abs(b) < 1e-6 < abs(a) else None
        side = {}
        for c in inp.find(solver="hisa", grid="g2", tag="sens"):                       # runs that count come first
            s = step(c.mach, c.alpha)
            if s is not None:
                side.setdefault(round(abs(s), 6), {}).setdefault("+" if s > 0 else "-", c)
        d = next((d for d in sorted(side) if set(side[d]) == {"+", "-"} and all(x.counted for x in side[d].values())), None)
        if d is None:
            have = {x.id: why(inp, x) for s in side.values() for x in s.values() if not x.counted}
            have |= {r["case_id"]: inp.no_record(r["case_id"]) for r in inp.rows(solver="hisa", grid="g2", tag="sens")
                     if step(float(r["mach"]), float(r["alpha_deg"])) is not None and not any(c.id == r["case_id"] for c in inp.cases)}
            out["missing"].append(f"{key}: " + ("; ".join(f"{i} ({t})" for i, t in sorted(have.items())) or "no pair of runs"))
            continue
        pairs[name] = (d, side[d]["+"], side[d]["-"], u)
        out["runs"][key] = dict(step=d, plus=side[d]["+"].id, minus=side[d]["-"].id, u=u)
    if out["missing"]:
        out["reason"] = "the input sensitivity runs are not complete: " + "; ".join(out["missing"])
        return out
    cp0 = base.tap_cp(taps)
    vals = {k: (p[1].tap_cp(taps), p[2].tap_cp(taps)) for k, p in pairs.items()}
    if cp0 is None or any(v is None for pair in vals.values() for v in pair):
        out["reason"] = "a sensitivity run does not cover all taps"
        return out
    s, end = [], []
    for k, (d, plus, minus, u) in pairs.items():
        use(plus, "input uncertainty")
        use(minus, "input uncertainty")
        fp, fm = vals[k]
        s.append(vv.central_sensitivity(fp, fm, d))
        end.append(np.maximum(np.abs(fp - cp0), np.abs(fm - cp0)) / d)
    use(base, "input uncertainty")
    ux = [p[3] for p in pairs.values()]
    lin = vv.input_uncertainty(s, ux)
    fin = vv.input_uncertainty(end, ux)
    out.update(available=True, s=s, end=end, u_x=ux, keys=list(pairs), u_input=lin, u_input_endpoint=fin)
    return out


def shared_inputs(sens, shock):
    """Sensitivities for the metrics: near a measured shock the larger of the linear value and the end-point runs."""
    if not sens["available"]:
        return [], []
    s = []
    for a, b in zip(sens["s"], sens["end"]):
        a = np.array(a)
        k = shock & (b > np.abs(a))
        a[k] = np.sign(np.where(a[k] == 0, 1.0, a[k])) * b[k]
        s.append(a)
    return s, sens["u_x"]


def budget(std, sens, taps):
    """The parts of u_val at the taps of test 2308, each a standard uncertainty in Cp: RMS and median over the taps."""
    s, ux = shared_inputs(sens, post.shock_region(taps, taps.cp.to_numpy(float), float(taps.mach.iloc[0]), HALF))
    inputs = {k: np.abs(a) * u for k, a, u in zip(sens.get("keys", ()), s, ux)}
    mean2, out = (lambda v: float((v**2).mean())), {}
    for g in (rules.ANCHOR_GRID, rules.SWEEP_GRID):
        un = tapU(std.get("main") if std else None, g, taps)
        p = dict(grid=None if un is None else un / vv.K_NUM, iterative=None, mach=inputs.get("mach"), alpha_deg=inputs.get("alpha_deg"),
                 reading=np.full(len(taps), ref.U_D["u95"]))
        p["total"] = np.sqrt(sum(v**2 for v in p.values() if v is not None))
        out[g] = {k: None if v is None else dict(rms=mean2(v) ** 0.5, median=float(np.median(v))) for k, v in p.items()}
        out[g]["grid_share_percent"] = None if un is None else 100 * mean2(p["grid"]) / mean2(p["total"])
    return out


# ---------------------------------------------------------------- metrics of one test
HALF = rules.LIM["A2_shock_half"]                          # chord, half-width of the shock region that A2 leaves out


def literal_exclusion(taps, cp_exp, mach, half=HALF):
    """The plan's words read literally: within 0.05 chord of the steepest rise on every surface, shock or not."""
    t = post.shock_table_taps(taps, cp_exp, mach)
    out = np.zeros(len(taps), bool)
    for r in t.itertuples():
        out |= ((taps.section == r.section) & (taps.surface == r.surface)
                & ((taps.x_c_sharp - r.x_c).abs() <= half + 1e-9)).to_numpy()
    return out | (taps.flag == "suspect_tap").to_numpy()


def a2_excluded(taps, mach, half=HALF):
    """The range of x/c around each measured shock that A2 leaves out, per section and surface (None: no shock, nothing left out)."""
    out = {}
    for r in post.shock_table_taps(taps, taps.cp.to_numpy(float), mach).itertuples():
        out.setdefault(int(r.section), {})[r.surface] = [float(r.x_c - half), float(r.x_c + half)] if r.is_shock else None
    return out


def score(taps, sim, mach, u_num=None, sens=None, readings=("u95",), detail=True):
    """vv.compare_taps for the readings of the tunnel accuracy, plus the numbers the report needs beside it."""
    cp = taps.cp.to_numpy(float)
    shock = post.shock_region(taps, cp, mach, HALF)
    s, ux = shared_inputs(sens, shock) if sens else ([], [])
    un = 0.0 if u_num is None else u_num
    r = {q: vv.compare_taps(taps, sim, mach, un, ref.U_D[q], s, ux) for q in readings}
    main = r[readings[0]]
    E = sim - cp
    # how large u_val is at a typical tap, and how many taps it does not explain: |E| alone says nothing without them
    u_in, uv = (vv.input_uncertainty(s, ux) if len(s) else 0.0), {}
    for q in readings:
        uv[q] = vv.validation_uncertainty(np.broadcast_to(np.asarray(un, float), len(taps)), u_in, ref.U_D[q])
        a = r[q]["all"]
        a.update(u_val_median=float(np.median(uv[q])), n_beyond=int(round((1 - a["f95"]) * a["n"])))
    lit = literal_exclusion(taps, cp, mach)
    main["literal_A2"] = dict(n=int((~lit).sum()), rms=float(np.sqrt((E[~lit] ** 2).mean())))
    if detail:
        place = places(taps, cp, mach, shock)
        main["share"], main["places"] = decompose(taps, E, place), by_place(E, place, uv[readings[0]])
    return dict(main=main, readings=r, E=E, u_num=un, shock=shock, s=s, u_x=ux)


# Places on the wing for the question "where does the error sit". Every tap belongs to exactly one, the first that fits.
SECOND, NOSE = 0.8, 0.02                                   # steepness of a second compression against the first; x/c
PLACES = dict(flagged_taps="taps flagged as suspect", shock_region=f"within {HALF:g} chord of the measured shock",
              second_compression=f"within {HALF:g} chord of a second measured compression at least {SECOND:g} as steep",
              leading_edge=f"leading edge, x/c up to {NOSE:g}", upper_ahead="upper surface ahead of the shock",
              upper_behind="upper surface behind the shock", upper="upper surface (no shock measured)", lower="lower surface")


def places(taps, cp, mach, shock):
    """The place of every tap, from the measured curves only (so it is the same for every solution)."""
    x = taps.x_c_sharp.to_numpy(float)
    out = np.full(len(taps), "lower", dtype=object)
    for r in post.shock_table_taps(taps, cp, mach).itertuples():
        i = ((taps.section == r.section) & (taps.surface == r.surface)).to_numpy()
        if r.surface == "upper":
            out[i] = np.where(x[i] < r.x_c, "upper_ahead", "upper_behind") if r.is_shock else "upper"
        if r.is_shock and r.second_ratio >= SECOND:
            out[i & (np.abs(x - r.second_x_c) <= HALF + 1e-9)] = "second_compression"
    out[x <= NOSE] = "leading_edge"
    out[shock] = "shock_region"
    out[(taps.flag == "suspect_tap").to_numpy()] = "flagged_taps"
    return out


def by_place(E, place, u_val=None):
    """Number of taps, share of the squared error, RMS of E and RMS of u_val at each place."""
    t, rms = float((E**2).sum()) or 1.0, lambda v: float(np.sqrt((v**2).mean()))
    return {p: dict(n=int(j.sum()), share=float((E[j] ** 2).sum() / t), rms=rms(E[j]), u_val=None if u_val is None else rms(u_val[j]))
            for p in PLACES if (j := place == p).any()}


def decompose(taps, E, place):
    """For each section: the squared error by place, the largest difference, and the RMS without the flagged taps."""
    out = {}
    for k in sorted(taps.section.unique()):
        i = np.flatnonzero((taps.section == k).to_numpy())
        clean = i[place[i] != "flagged_taps"]
        w = clean[np.argmax(np.abs(E[clean]))]
        out[int(k)] = dict(places=by_place(E[i], place[i]), rms_without_flagged=float(np.sqrt((E[clean] ** 2).mean())),
                           largest=dict(E=float(E[w]), tap=int(taps.tap.iloc[w]), x_c=float(taps.x_c.iloc[w]), surface=str(taps.surface.iloc[w])))
    return out


def worst_without_flagged(share):
    """Section with the largest RMS when the flagged taps are left out, and that RMS."""
    k = max(share, key=lambda q: share[q]["rms_without_flagged"])
    return int(k), share[k]["rms_without_flagged"]


def section_why(k, m, share, dense=None):
    """Where the error of a section sits and how far its shock is displaced. Numbers only, no cause is claimed."""
    s, q = share[k], m["sections"][k]
    top = sorted(((v["share"], v["n"], PLACES[p]) for p, v in s["places"].items()), reverse=True)
    top = [x for x in top if x[0] >= 0.1] or top[:1]
    t = "Shares of its squared error: " + ", ".join(f"{100 * a:.0f} % {p} ({n} tap{'s' if n > 1 else ''})" for a, n, p in top)
    b = s["largest"]
    t += f". Largest difference{' without the flagged taps' if 'flagged_taps' in s['places'] else ''}: {b['E']:+.3f} at x/c {b['x_c']:.3f}, {b['surface']} surface"
    e = q["shock_error"]
    if q["shock_exp"]["is_shock"]:
        t += (f". The steepest compression of the simulation is {abs(e):.3f} chord {'downstream' if e > 0 else 'upstream'} of the measured one"
              if abs(e) > 1e-9 else ". The steepest compressions of both curves fall on the same tap interval")
        if q["shock_branch_switch"]:
            t += f" (a different compression; on the measured one the difference is {q['shock_error_same_branch']:+.3f} chord)"
    if dense and dense.get("reversed_strip") is not None and dense["reversed_strip"] >= 0.005:
        t += f". The wall shear is reversed on {100 * dense['reversed_strip']:.0f} % of the upper surface around this section"
    return t + "."


def worst_texts(m, rev):
    """Worst section over all taps and without the flagged taps, each with the place of its error."""
    k, (c, rms) = m["worst_section"], worst_without_flagged(m["share"])
    say = lambda q: section_why(q, m, m["share"], {"reversed_strip": (rev or {}).get("strips", {}).get(q)})
    return dict(worst_why=say(k), worst_clean=c, worst_clean_rms=rms, worst_clean_why=say(c))


# ---------------------------------------------------------------- reversed flow
def reversed_flow(inp, case):
    """Area share of the upper surface with negative streamwise wall shear: whole wing, strips at the stations, and the rear of the outer wing that trailing.py looks at."""
    s = case.surface
    g = inp.grids.get(case.grid)
    if s is None or "cf" not in s.files or g is None or not (g["_dir"] / "surface.npz").exists():
        return None
    grid = io.read_grid_surface(g["_dir"] / "surface.npz")
    inp.reg(g["_dir"] / "surface.npz", "grid surface")
    cf = s["cf"]
    if cf.shape[0] != grid.n_faces:
        return None
    up = grid.normals[:, 2] > 0
    rev = up & (cf[:, 0] < 0)
    A, y = grid.areas, grid.centres[:, 1]
    out = dict(whole=float(A[rev].sum() / A[up].sum()), strips={})
    for k, eta in ref.STATIONS.items():
        j = up & (np.abs(y - eta * ref.B_SEMI) <= 0.015 * ref.B_SEMI)
        out["strips"][k] = float(A[j & rev].sum() / A[j].sum()) if j.any() else None
    span = [ref.STATIONS[trailing.SECTIONS[i]] * ref.B_SEMI for i in (0, -1)]
    j = up & (ref.x_over_c(grid.centres[:, 0], y) >= trailing.FROM) & (y >= span[0]) & (y < span[1])
    out["rear"] = float(A[j & rev].sum() / A[j].sum()) if j.any() else None
    return out


# ---------------------------------------------------------------- runs that do not count
def information(c, taps, mach):
    """Labelled numbers of a run that does not count: its last iteration against the test. Never used for anything else."""
    sim = c.tap_cp(taps)
    if sim is None or c.status == "failed" or c.contested:
        return None
    m = score(taps, sim, mach, None, None, detail=False)["main"]
    return dict(status=c.words, window=c.window_text(), rms=m["all"]["rms"], rms_A2=m["plan_A2"]["rms"], bias=m["all"]["bias"],
                worst_section=m["worst_section"], shock_errors={k: m["sections"][k]["shock_error"] for k in LIM["A3_stations"] if k in m["sections"]})


def info_text(i):
    return f"for information, not a result: the last iteration of this run gives an RMS of {i['rms']:.4f} ({i['rms_A2']:.4f} with the rule of A2)"


# ---------------------------------------------------------------- the anchor
def anchor(inp, std, taps):
    """A1 to A4 for test 2308 on G3, and the same numbers on G2 for information. `taps` is None if the tunnel table allows no verdict."""
    main = std.get("main") if std else None
    d = dict(test=rules.ANCHOR_TEST, grids={}, u_num_source=std["label"] if std and std["kind"] else None, no_verdict=inp.no_verdict(rules.ANCHOR_TEST))
    targets = {}
    if taps is None or d["no_verdict"]:
        return {t: result(t, NOT_EVALUATED, d["no_verdict"] or f"no tunnel data for test {rules.ANCHOR_TEST}") for t in ("A1", "A2", "A3", "A4")}, d
    mach = float(taps.mach.iloc[0])
    sens = sensitivities(inp, taps)
    d["input_uncertainty"] = {k: v for k, v in sens.items() if k not in ("s", "end", "u_input", "u_input_endpoint")}
    if sens["available"]:
        d["input_uncertainty"].update(u_input_rms=float(np.sqrt((sens["u_input"] ** 2).mean())),
                                      u_input_max=float(sens["u_input"].max()),
                                      u_input_endpoint_rms=float(np.sqrt((sens["u_input_endpoint"] ** 2).mean())),
                                      u_input_endpoint_max=float(sens["u_input_endpoint"].max()))
    for g in ("g3", "g2"):
        c = inp.one(solver="hisa", grid=g, tag="tun", **AT_ANCHOR)
        e = dict(grid=g, case_id=c.id if c else None, status=c.status if c else "no run", counted=bool(c and c.counted))
        if c is None or not c.counted:
            e["reason"] = why(inp, c, anchor_id(g))
            if c is not None:
                e["_case"], e["information"] = c, information(c, taps, mach)
                use(c, "test 2308, shown but not counted")
            d["grids"][g] = e
            continue
        diff = condition_difference(dict(c.cond, mach=c.mach, alpha_deg=c.alpha), taps)
        sim = c.tap_cp(taps)
        if sim is None or not diff["within_limits"] or abs(diff["re_percent"]) > rules.TEST_RE_PERCENT:
            e.update(counted=False, reason="the record does not cover all taps" if sim is None else
                     f"the condition of the run is not that of the test (Mach {diff['mach']:+.4f}, alpha {diff['alpha_deg']:+.2f} deg, Reynolds number per metre {diff['re_percent']:+.1f} %)")
            d["grids"][g] = e
            continue
        un = tapU(main, g, taps)
        u_num = None if un is None else un / vv.K_NUM
        r = score(taps, sim, mach, u_num, sens if sens["available"] else None, readings=[q for q, _ in READINGS])
        use(c, "A1 to A4" if g == "g3" else "test 2308 on G2, for information")
        e.update(condition_difference=diff, metrics=r["main"], n_taps=len(taps),
                 readings={q: _short(r["readings"][q]) for q, _ in READINGS},
                 u_num_included=un is not None, u_input_included=sens["available"],
                 u_num_rms=float(np.sqrt((u_num**2).mean())) if u_num is not None else None,
                 reversed_flow=reversed_flow(inp, c), worst=r["main"]["worst_section"])
        e.update(worst_texts(r["main"], e["reversed_flow"]))
        e["shock_dense"] = {k: v["x_c"] for k, v in c.shocks().items() if v["is_shock"]}
        e["_score"], e["_sim"], e["_case"] = r, sim, c
        e["counterpart"] = counterparts(taps, sim, r["main"], mach)
        d["grids"][g] = e
    d["a2_excluded"] = a2_excluded(taps, mach)
    d["transfer"] = transfer(inp, taps)
    d["budget"] = budget(std, sens, taps)
    a = d["grids"].get("g3", {})
    if not a.get("counted"):
        no = f"HiSA on G3 at test {rules.ANCHOR_TEST}: {a.get('reason', 'no run')}"
        i = a.get("information")
        note = dict(A1=info_text(i), A3=f"for information, not a result: its largest shock error at stations {LIM['A3_stations'][0]} to {LIM['A3_stations'][-1]} is "
                    f"{max(map(abs, i['shock_errors'].values())):.3f} chord") if i else {}
        return {t: result(t, NOT_EVALUATED, no, case_ids=[a["case_id"]] if a.get("case_id") else [], note=note.get(t)) for t in ("A1", "A2", "A3", "A4")}, d
    m, ids = a["metrics"], [a["case_id"]]
    v1, v2 = m["all"]["rms"], m["plan_A2"]["rms"]
    targets["A1"] = result("A1", MET if v1 <= LIM["A1_rms"] else MISSED, value=v1, case_ids=ids,
                           numbers=dict(rms=v1, n=m["all"]["n"]), note=f"{m['all']['n']} taps")
    lit = m["literal_A2"]["rms"]
    note = f"{m['plan_A2']['n']} taps"
    if (lit <= LIM["A2_rms"]) != (v2 <= LIM["A2_rms"]):
        note += f"; read literally on every surface, {m['literal_A2']['n']} taps give {lit:.4f}, which changes the verdict"
    targets["A2"] = result("A2", MET if v2 <= LIM["A2_rms"] else MISSED, value=v2, case_ids=ids, note=note,
                           numbers=dict(rms=v2, n=m["plan_A2"]["n"], rms_literal=lit, n_literal=m["literal_A2"]["n"]))
    err = {k: m["sections"][k]["shock_error"] for k in LIM["A3_stations"]}
    same = {k: m["sections"][k]["shock_error_same_branch"] for k in LIM["A3_stations"]}
    worst = max(err, key=lambda k: abs(err[k]))
    noshock = [k for k in LIM["A3_stations"] if not m["sections"][k]["shock_exp"]["is_shock"]]
    ok = all(abs(v) <= LIM["A3_shock"] + 1e-9 for v in err.values())
    note = f"largest at station {worst}"
    pair = {k: v for k, v in a["counterpart"].items() if k in LIM["A3_stations"]}
    for k, v in pair.items():
        said = counterpart_text(k, v, same[k])
        note += said.replace(f"at station {k} the rule", ", where the rule", 1) if k == worst else f"; {said}"
    if noshock:
        note += f"; no shock in the data at station {', '.join(map(str, noshock))}"
    targets["A3"] = result("A3", MET if ok else MISSED, value=abs(err[worst]), case_ids=ids, note=note,
                           numbers=dict(errors=err, same_branch=same, counterpart=pair, search_from=post.SHOCK_RANGE[0], largest=abs(err[worst]), station=worst))
    q = m["all"]
    targets["A4"] = result("A4", REPORTED, case_ids=ids,
                           value=(f"bias {q['bias']:+.4f}; MAE {q['mae']:.4f}; f95 {100 * q['f95']:.0f} %; "
                                  f"worst section {m['worst_section']}"),
                           numbers=dict(bias=q["bias"], mae=q["mae"], f95=q["f95"], rms_norm=q["rms_norm"], worst_section=m["worst_section"]),
                           note="u_val includes the grid uncertainty and the input uncertainty" if a["u_num_included"] and a["u_input_included"] else
                           ("u_val " + ("includes" if a["u_num_included"] else "does NOT include") + " the grid uncertainty and "
                            + ("includes" if a["u_input_included"] else "does NOT include") + " the input uncertainty"))
    return targets, d


def _short(r):
    return dict(all={k: r["all"][k] for k in ("n", "rms", "rms_norm", "f95", "n_beyond", "u_val_rms", "u_val_median")},
                plan_A2={k: r["plan_A2"][k] for k in ("n", "rms_norm", "f95", "u_val_rms")},
                sections={k: dict(rms_norm=s["rms_norm"], f95=s["f95"], R=s["R"]) for k, s in r["sections"].items()})


def transfer(inp, taps):
    """Is the grid effect at the NASA case the same as at test 2308? Compares Cp(G2) - Cp(G3) at the taps."""
    def pair(mach, tag):
        a = inp.one(solver="hisa", grid="g2", mach=mach, alpha=AT_ANCHOR["alpha"], tag=tag, counted=True)
        b = inp.one(solver="hisa", grid="g3", mach=mach, alpha=AT_ANCHOR["alpha"], tag=tag, counted=True)
        if a is None or b is None:
            return None
        x, y = a.tap_cp(taps), b.tap_cp(taps)
        return None if x is None or y is None else (x - y, a.id, b.id)
    n, t = pair(NASA["mach"], "nasa"), pair(AT_ANCHOR["mach"], "tun")
    if n is None or t is None:
        return dict(available=False, reason="needs G2 and G3 at both conditions")
    rms = lambda v: float(np.sqrt((v**2).mean()))
    return dict(available=True, rms_nasa=rms(n[0]), rms_tunnel=rms(t[0]), rms_difference=rms(n[0] - t[0]),
                correlation=float(np.corrcoef(n[0], t[0])[0, 1]), case_ids=[n[1], n[2], t[1], t[2]],
                definition="Cp on G2 minus Cp on G3 at the 271 taps, at the NASA case and at test 2308")


# ---------------------------------------------------------------- scenario runs
# ---------------------------------------------------------------- NASA's solutions
def curve_at_taps(curves, taps):
    """One of NASA's Cp solutions read at the tap positions, or None if a section is missing."""
    sim = np.empty(len(taps))
    for (k, sf), g in taps.groupby(["section", "surface"]):
        q = curves[(curves.section == k) & (curves.surface == sf)].sort_values("x_c")
        if q.empty:
            return None
        sim[g.index] = np.interp(g.x_c_sharp, q.x_c, q.cp)
    return sim


def counterparts(taps, sim, main, mach):
    """The sections in which the readings and the simulation are steepest at different compressions: {section: numbers}.

    measured, simulated: the two places that the rule of the plan takes. other: the simulated one against the steepest compression of the readings near it.
    nose: whether the place in the readings is the end of the pressure rise behind the nose. That rise begins in front of the range that the rule searches."""
    out = {}
    for k, q in main["sections"].items():
        if not q["shock_branch_switch"]:
            continue
        g = taps[(taps.section == k) & (taps.surface == "upper")].sort_values("x_c_sharp")
        x, cp = g.x_c_sharp.to_numpy(float), g.cp.to_numpy(float)
        at = lambda lo, hi: float(post.shock_position(x, cp, mach, dense=False, x_range=(max(lo, 0.0), min(hi, post.SHOCK_RANGE[1])))["x_c"])
        a, b, first = q["shock_sim_at_taps"]["x_c"], q["shock_exp"]["x_c"], at(0.0, 1.0)
        rise = np.diff(cp)[(0.5 * (x[1:] + x[:-1]) >= first - 1e-9) & (0.5 * (x[1:] + x[:-1]) <= b + 1e-9)]
        out[k] = dict(measured=float(b), simulated=float(a), other=float(a - at(a - 0.1, a + 0.1)), nose=bool(first < post.SHOCK_RANGE[0] and (rise > 0).all()))
    return out


def counterpart_text(k, v, same):
    """One sentence on such a section."""
    return (f"at station {k} the rule finds {'the end of the pressure rise behind the nose' if v['nose'] else 'the compression'} at {v['measured']:.3f} chord in the readings and "
            f"the compression at {v['simulated']:.3f} chord in the simulation; compared like with like the errors are {same:+.3f} and {v['other']:+.3f} chord")


def nasa_scores(inp, taps):
    """NASA's finest-grid solutions scored on test 2308 with the same code (their own case, M 0.84)."""
    if taps is None:
        return []
    rows = []
    for (code, lv), c in sorted(inp.nasa_curves.items()):
        sim = curve_at_taps(c, taps)
        if sim is None:
            continue
        r = score(taps, sim, float(taps.mach.iloc[0]), None, None, readings=("u95",))
        m = r["main"]
        rows.append(dict(code=code, level=lv, rms=m["all"]["rms"], rms_A2=m["plan_A2"]["rms"], bias=m["all"]["bias"],
                         mae=m["all"]["mae"], worst_section=m["worst_section"], largest_shock_error_1_5=max(
                             (abs(m["sections"][k]["shock_error"]) for k in LIM["A3_stations"]), default=None),
                         largest_same_branch_1_5=max(abs(m["sections"][k]["shock_error_same_branch"]) for k in LIM["A3_stations"]),
                         counterpart=counterparts(taps, sim, m, float(taps.mach.iloc[0])),
                         sections={k: m["sections"][k]["rms"] for k in m["sections"]}, places={p: dict(v, u_val=None) for p, v in m["places"].items()}, note="u_num of NASA's solutions unknown"))
    return rows


def nasa_ranges(inp, rows):
    """The two groups of NASA's solutions by grid size, with their range of the RMS over all taps, and the sentence that names the grids."""
    out = {}
    for key, lv, lo, hi in (("finest", "L1", 5e7, 1e8), ("similar", "L3", 0.9e6, 1.2e6)):      # the pressure files hold no tetrahedral grid (363 million cells)
        size, v = nasa_level(inp, lo, hi), [r["rms"] for r in rows if r["level"] == lv]
        if size and v:
            n = [q["n"] for q in size["n"]]
            out[key] = dict(rms=[min(v), max(v)], n_solutions=len(v), grid_size=[min(n), max(n)])
    g3 = (inp.grids.get(rules.ANCHOR_GRID) or {}).get("cells")
    if len(out) == 2:
        a, b = out["finest"], out["similar"]
        two = lambda v: f"{v[0]:.4f} to {v[1]:.4f}"
        out["text"] = f"On their finest grids ({a['grid_size'][0] / 1e6:.0f} to {a['grid_size'][1] / 1e6:.0f} million cells or points) the RMS of NASA's codes is {two(a['rms'])}, on grids of about one million it is {two(b['rms'])}."
        if g3:
            out["text"] += f" G3 has {int(g3):,d} cells, so the second range is the one for a similar grid size."
    return out


def solutions(inp, taps):
    """How far the solutions of the NASA case are apart at the tap positions of test 2308, and how far each is from the tunnel. All are read at the same positions."""
    if taps is None:
        return dict(names=[], rows=[], text=None)
    cp, S = taps.cp.to_numpy(float), []
    for solver, name, grids in (("hisa", "HiSA", ("g2", "g3", "g4")), ("su2", "SU2", ("g3",))):
        for g in grids:
            c = inp.one(solver=solver, grid=g, mach=NASA["mach"], alpha=NASA["alpha_deg"], tag="nasa", counted=True)
            v = None if c is None else c.tap_cp(taps)
            if v is not None:
                use(c, "distance between the solutions")
                S.append(dict(name=f"{name}, {g.upper()}", case_id=c.id, own=True, _cp=v))
    for (code, lv), q in sorted(inp.nasa_curves.items()):
        v = curve_at_taps(q, taps) if lv == "L1" else None
        if v is not None:
            S.append(dict(name=f"{code}, finest grid", case_id=None, own=False, _cp=v))
    rms = lambda e: float(np.sqrt((e**2).mean()))
    rows = [dict(name=a["name"], case_id=a["case_id"], own=a["own"], rms_tunnel=rms(a["_cp"] - cp), distance={b["name"]: rms(a["_cp"] - b["_cp"]) for b in S if b is not a}) for a in S]
    return dict(names=[a["name"] for a in S], rows=rows, text=_apart(rows))


def _apart(rows):
    """One paragraph: NASA's codes among themselves, HiSA against them, and why the comparison with the tunnel cannot show it."""
    nasa, own = [r for r in rows if not r["own"]], [r for r in rows if r["own"] and r["name"].startswith("HiSA")]
    if len(nasa) < 2 or not own:
        return None
    names, two = {r["name"] for r in nasa}, lambda v: f"{min(v):.3f} to {max(v):.3f}" if f"{min(v):.3f}" != f"{max(v):.3f}" else f"{min(v):.3f}"
    among = [d for r in nasa for n, d in r["distance"].items() if n in names]
    text = f"On their finest grids NASA's codes differ from each other by {two(among)} (RMS over the taps). "
    part = [f"by {two([r['distance'][n] for n in names])} on {r['name'].split(', ')[1]}" for r in own]
    text += "HiSA differs from them " + (part[0] if len(part) == 1 else ", ".join(part[:-1]) + " and " + part[-1]) + ". "
    far = [r["rms_tunnel"] for r in rows]
    return text + f"All of them are {two(far)} away from the tunnel, so the comparison with the tunnel hardly tells them apart."


# ---------------------------------------------------------------- every other test
def _distance(t, mach, alpha, re_per_metre):
    """How far a condition is from that of a test (0: the same), or None if it is outside the limits of the selection rules."""
    dm, da = abs(mach - t.mach), abs(alpha - t.alpha_deg)
    off = 0.0 if re_per_metre is None else abs(re_per_metre / (t.re_million * 1e6 / ref.MAC_EXP) - 1)
    return dm / MACH_TOL + da / ALPHA_TOL if dm <= MACH_TOL + 1e-9 and da <= ALPHA_TOL + 1e-9 and off <= rules.TEST_RE_PERCENT / 100 else None


def match(inp, t):
    """The run on G2 made for a test, and without one the id of the planned run: (case or None, case id or None)."""
    runs, plans = [], []
    for c in inp.find(solver="hisa", grid=rules.SWEEP_GRID, tag="tun"):
        re_, length = number(c.cond.get("re")), number(c.cond.get("re_length_m"))
        # for a record that does not count the Reynolds number is not asked for: it can be the reason, and the reason has to be shown
        d = _distance(t, c.ids["mach"], c.ids["alpha_deg"], re_ / length if c.counted and re_ and length else None)
        if d is not None:
            runs.append((not c.counted, d, c.id, c))
    for r in inp.rows(solver="hisa", grid=rules.SWEEP_GRID, tag="tun"):
        d = _distance(t, float(r["mach"]), float(r["alpha_deg"]), None)
        if d is not None:
            plans.append((d, r["case_id"]))
    return (min(runs)[-1] if runs else None), (min(plans)[-1] if plans else None)


NEAR = dict(mach=0.005, alpha_deg=0.1)                       # a grid study is compared with a test if both differences are at most this


def refinement(inp, study, sweep):
    """Every grid study on each of its grids against the tunnel test next to its condition: does a finer grid come closer to the readings? No target. The runs
    are at the condition of the study, the difference is given. A study without a test that near is left out."""
    main = (study or {}).get("main") or {}
    todo = [(main["setup"]["mach"], main["setup"]["alpha_deg"], dict(zip(main["grids"], main["case_ids"])))] if main.get("setup") else []      # no setup: the runs of the study do not share one
    todo += [(q["mach"], q["alpha_deg"], {g: c["id"] for g, c in q["cases"].items() if c["counted"]}) for q in (sweep or {}).get("corners", [])]
    T, by, out = inp.tests(), {c.id: c for c in inp.cases if c.counted}, []
    for mach, alpha, ids in todo:
        if not len(T) or len(ids) < 3:
            continue
        dm, da = T.mach - mach, T.alpha_deg - alpha
        t = T.loc[np.hypot(dm / NEAR["mach"], da / NEAR["alpha_deg"]).idxmin()]
        dm, da = float(t.mach - mach), float(t.alpha_deg - alpha)
        if abs(dm) > NEAR["mach"] + 1e-9 or abs(da) > NEAR["alpha_deg"] + 1e-9 or inp.no_verdict(int(t.test)):
            continue
        taps, rows = inp.test_taps(int(t.test)), []
        outer, rms = taps.section.to_numpy() >= 5, lambda e: float(np.sqrt((e**2).mean()))
        for g in sorted(ids):
            c = by.get(ids[g])
            sim = None if c is None else c.tap_cp(taps)
            if sim is None:
                continue
            e, rev = sim - taps.cp.to_numpy(), reversed_flow(inp, c)
            strips = [rev["strips"][k] for k in (5, 6, 7)] if rev else []
            rows.append(dict(grid=g, case_id=c.id, cells=int(c.cells), rms=rms(e), rms_inner=rms(e[~outer]), rms_outer=rms(e[outer]), reversed_outer=float(np.mean(strips)) if strips and None not in strips else None,
                             reversed_whole=rev["whole"] if rev else None))
            use(c, "grid study against the tunnel test next to it")
        if len(rows) >= 3:
            out.append(dict(mach=mach, alpha_deg=alpha, test=int(t.test), d_mach=dm, d_alpha_deg=da, grids=rows))
    return out


def tests(inp, std):
    """The same metrics for every test of the tunnel table on G2, no target."""
    out = []
    main = std.get("main") if std else None
    taken = {}
    for t in inp.tests().itertuples():
        poor = rules.expected_poor(t.mach, t.alpha_deg)
        r = dict(test=int(t.test), mach=float(t.mach), alpha_deg=float(t.alpha_deg), re_million=float(t.re_million),
                 taps=int(t.taps), nominal_mach=rules.nominal_mach(t.mach), expected_poor=poor)
        c, planned = match(inp, t)
        if c is None:
            state = inp.results.get(planned, {}).get("status")
            r.update(status=state if state in ("failed", "interrupted", "running") else "no run", planned_case=planned,
                     reason=inp.no_record(planned) if planned else "no run at this condition is planned on G2")
            out.append(r)
            continue
        r.update(case_id=c.id, status=c.status, counted=c.counted)
        taps = inp.test_taps(t.test)
        few = taps.groupby(["section", "surface"]).size()
        few = sorted({int(k) for k in ref.STATIONS for sf in ("upper", "lower") if few.get((k, sf), 0) < 5})
        if few:                                              # no curve to compare with
            r.update(counted=False, reason=f"the tunnel table has too few taps of this test at station {', '.join(map(str, few))}")
            out.append(r)
            continue
        if not c.counted:
            r.update(reason=c.reason, information=information(c, taps, float(t.mach)))
            use(c, "tunnel tests on G2, shown but not counted")
            out.append(r)
            continue
        diff = condition_difference(dict(c.cond, mach=c.mach, alpha_deg=c.alpha), taps)
        sim = c.tap_cp(taps)
        if sim is None:
            r.update(counted=False, reason="the record does not cover all taps")
            out.append(r)
            continue
        un = tapU(main, rules.SWEEP_GRID, taps)
        s = score(taps, sim, float(t.mach), None if un is None else un / vv.K_NUM, None)
        m = s["main"]
        use(c, "tunnel tests on G2")
        rev = reversed_flow(inp, c)
        k = m["worst_section"]
        area = float(np.mean([q["area"] for q in m["sections"].values()]))
        r.update(condition_difference=diff, n=m["all"]["n"], n_excluding=m["plan_A2"]["n"], rms=m["all"]["rms"], rms_excluding=m["plan_A2"]["rms"], bias=m["all"]["bias"],
                 mae=m["all"]["mae"], f95=m["all"]["f95"], rms_norm=m["all"]["rms_norm"], u_val_median=m["all"]["u_val_median"], area_mean=area,
                 u_num_included=un is not None, worst_section=k, worst_rms=m["sections"][k]["rms"],
                 **worst_texts(m, rev),
                 sections={q: dict({k: v[k] for k in ("n", "rms", "bias", "mae", "f95", "rms_norm", "area", "R", "shock_error", "shock_error_same_branch")},
                                   shock_in_data=v["shock_exp"]["is_shock"]) for q, v in m["sections"].items()},
                 share=m["share"], reversed_flow=rev, CL=c.coeff("CL"), CD=c.coeff("CD"), CMy=c.coeff("CMy"),
                 case_condition=dict(mach=c.mach, alpha_deg=c.alpha))
        r["_score"], r["_taps"] = s, taps
        if c.id in taken:
            r["note"] = f"same run as test {taken[c.id]}"
        taken[c.id] = int(t.test)
        out.append(r)
    return out

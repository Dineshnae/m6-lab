#!/usr/bin/env python3
"""Tables behind cfd/hisa/NOTES.md and cfd/hisa/SCHEME_SENSITIVITY.md, computed from stored run output. Reads only.

  run_tables.py runs <out.csv> [--machine N] <case> ...       one row per run (numpy only)
  run_tables.py start <reference case> <case> ...             distance from the reference against the iteration number
  run_tables.py overlap <case A> <case B>                     speed of two runs while both were running (needs the logs)
  run_tables.py limits <case> ...                             when monitor.py would have stopped a run with other limits (needs the logs)
  run_tables.py scheme <out.csv> --dev <dir> --prod <dir> [--settle <case> ...]
                                                              scheme comparison on g1 and g2; needs PYTHONPATH=<repo>/src

Drag is in counts (1e-4). Everything is one numpy process and takes seconds, so it may run outside the queue.
"""
import csv, datetime, glob, json, math, os, re, sys
import numpy as np

NAME = "hisa_{}_m08400_a0306_nasa"                      # NASA case: M 0.84, alpha 3.06 deg, Re 14.6e6 on the root chord
LAST = 100                                             # iterations used for the drift
RUN_COLS = """machine run grid cells mach alpha_deg start start_from cfl_start flux limiter turb_convection grad_nuTilda grad_U nonorth nut_wall
    cfl_ramp cfl_cap cores wall_s_per_it solver_wall_s iterations status exit_code CL CD_counts CDp_counts CDv_counts CMy window_its
    CL_range_pct CD_range_counts CMy_range_pct residual_drop_orders final_cfl yplus_min yplus_mean yplus_max first_it_force_rule
    it_CL_in_0p2pct it_CL_in_0p1pct it_CD_in_1count note""".split()    # fixed, so that tables from both machines can be joined


def history(case):
    p = f"{case}/history.csv"
    return np.atleast_1d(np.genfromtxt(p, delimiter=",", names=True)) if os.path.exists(p) else None


def summary(case):
    p = f"{case}/run_summary.json"
    return json.load(open(p)) if os.path.exists(p) else {}


def settings(case):
    """What the case files really contain, not what the folder name says."""
    s = re.sub(r"//.*", "", open(f"{case}/system/fvSchemes").read())
    q = re.sub(r"//.*", "", open(f"{case}/system/fvSolution").read())
    g = lambda pat, t: re.search(pat, t).group(1).strip()
    lim = [g(rf"reconstruct\({v}\)\s+([^;]+);", s).split()[0] for v in ("rho", "U", "T")]
    return dict(flux=g(r"fluxScheme\s+(\w+)\s*;", s), limiter=lim[0] if len(set(lim)) == 1 else "/".join(lim),
                turb_convection=g(r"div\(phi,nuTilda\)\s+([^;]+);", s), grad_nuTilda=g(r"grad\(nuTilda\)\s+([^;]+);", s),
                grad_U=g(r"grad\(U\)\s+([^;]+);", s), nonorth=g(r"snGradSchemes\s*\{\s*default\s+([^;]+);", s),
                cfl_ramp=float(g(r"pseudoCoNum\s+([\d.eE+-]+)", q)), cfl_cap=float(g(r"pseudoCoNumMax\s+([\d.eE+-]+)", q)))


def logs(case):
    """Per solver start: first and last iteration, cores, start time [UTC], clock per iteration."""
    out = []
    for f in sorted(glob.glob(f"{case}/log.hisa.*"), key=lambda q: int(q.rsplit(".", 1)[1])):
        it, rows, h = None, [], {}
        for ln in open(f, errors="replace"):
            if ln.startswith("Time = "):
                it = int(round(float(ln.split()[2])))
            elif ln.startswith("ExecutionTime"):
                rows.append((it, float(re.search(r"ClockTime = ([\d.]+)", ln).group(1))))
            elif it is None and re.match(r"(Date|Time|nProcs) +:", ln):
                h[ln.split()[0]] = ln.split(":", 1)[1].strip()
        t0 = datetime.datetime.strptime(h["Date"] + " " + h["Time"], "%b %d %Y %H:%M:%S") if "Date" in h else None
        out.append(dict(file=f, start=t0, cores=int(h.get("nProcs", 0)), rows=rows))
    return out


def s_per_it(rows):
    """Wall time per iteration without the first fifth of the run."""
    k = len(rows) // 5
    return (rows[-1][1] - rows[k][1]) / (rows[-1][0] - rows[k][0]) if len(rows) > 20 else float("nan")


def tail(y, n=LAST):
    """Range and straight-line slope (change per 100 iterations) over the last n values."""
    y = y[-n:]
    return float(np.ptp(y)), float(np.polyfit(np.arange(len(y)), y, 1)[0] * 100) if len(y) > 5 else float("nan")


def settled(y, ref, tol):
    """First iteration after which y stays within tol of ref; None if it is outside at the end."""
    k = len(y)
    while k > 0 and abs(y[k - 1] - ref) <= tol:
        k -= 1
    return k + 1 if k < len(y) else None


def first_window(h, N=500):
    """First iteration at which the force part of the stopping rule holds over the last N iterations."""
    for e in range(N, len(h) + 1):
        w = h[e - N:e]
        if (np.ptp(w["CL"]) <= 1e-3 * abs(w["CL"].mean()) and np.ptp(w["CD"]) <= 0.5e-4
                and np.ptp(w["CMy"]) <= 5e-3 * abs(w["CMy"].mean())):
            return e
    return None


def fail_reason(case):
    for f in sorted(glob.glob(f"{case}/log.hisa.*")):
        t = [re.sub(r"^\[\d+\]\s*", "", ln).strip() for ln in open(f, errors="replace")]
        for i, ln in enumerate(t):
            if "FOAM FATAL" in ln:
                return next((x for x in t[i + 1:] if x), "fatal error")
    return "no history"


def row(case, machine=""):
    c, s, h = json.load(open(f"{case}/conditions.json")), summary(case), history(case)
    st, cond, L = c["start"], c["condition"], logs(case)
    r = dict(machine=machine, run=os.path.basename(os.path.abspath(case)), grid=c["grid_id"], cells=c["n_cells"],
             mach=cond["mach"], alpha_deg=cond["alpha_deg"], start=st["type"],
             start_from=(st.get("from") or "") + (f"@{st['from_iteration']:g}" if "from_iteration" in st else ""),
             cfl_start=st.get("cfl_start", ""), **settings(case), nut_wall=c["model"]["wall_treatment"])
    r["cores"] = "+".join(str(l["cores"]) for l in L) if L else (s.get("run") or {}).get("cores", "")
    r["wall_s_per_it"] = "+".join(f"{s_per_it(l['rows']):.3f}" for l in L if len(l["rows"]) > 20) or \
        (f"{s['wall_s_per_iteration']:.3f}" if s.get("wall_s_per_iteration") else "")
    r["solver_wall_s"] = round(sum(l["rows"][-1][1] for l in L if l["rows"])) if L else round((s.get("run") or {}).get("wall_time_s") or 0)
    if h is None:
        return dict(r, iterations=0, status="failed", note=fail_reason(case))
    q, v = s["coefficients_last"], s["convergence"]
    y = s.get("y_plus", {})
    r.update(iterations=len(h), status=s["status"], exit_code=(s.get("run") or {}).get("solver_exit_code"),
             CL=round(q["CL"], 6), CD_counts=round(1e4 * q["CD"], 3),
             CDp_counts=round(1e4 * q["CDp"], 3), CDv_counts=round(1e4 * q["CDv"], 3), CMy=round(q["CMy"], 6),
             window_its=min(500, len(h)), CL_range_pct=round(v["CL_window_range_pct"], 3),
             CD_range_counts=round(v["CD_window_range_counts"], 3), CMy_range_pct=round(v["CM_window_range_pct"], 3),
             residual_drop_orders=round(v["residual_drop_orders"], 2) if v["residual_drop_orders"] is not None else "",
             final_cfl=round(s["final_cfl"], 1), **{f"yplus_{k}": round(y[k], 3) for k in ("min", "mean", "max") if k in y},
             first_it_force_rule=first_window(h))
    if len(h) >= 300:
        a, b = h["CL"][-LAST:].mean(), h["CD"][-LAST:].mean()
        r.update(it_CL_in_0p2pct=settled(h["CL"], a, 2e-3 * a), it_CL_in_0p1pct=settled(h["CL"], a, 1e-3 * a),
                 it_CD_in_1count=settled(h["CD"], b, 1e-4))
    return r


def write(path, rows, keys=None):
    keys = keys or list(dict.fromkeys(k for r in rows for k in r))
    f = sys.stdout if path == "-" else open(path, "w", newline="")
    w = csv.DictWriter(f, keys, lineterminator="\n")
    w.writeheader()
    w.writerows({k: ("" if v is None else v) for k, v in r.items()} for r in rows)


# ---------------------------------------------------------------- warm and mapped starts, throughput
def start_table(ref, cases):
    h0 = history(ref)
    a, b = h0["CL"][-LAST:].mean(), h0["CD"][-LAST:].mean()
    print(f"reference {os.path.basename(ref)}: mean of its last {LAST} iterations CL {a:.6f} CD {1e4 * b:.3f} counts")
    marks = (50, 100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 700, 900, 1100, 1300, 1500, 2000)
    for c in cases:
        h, s = history(c), settings(c)
        print(f"{os.path.basename(c)}: ramp {s['cfl_ramp']:g} cap {s['cfl_cap']:g}, {len(h)} iterations; "
              "distance from the reference (mean of 10 iterations), CL in % and CD in counts")
        print("   " + " | ".join(f"{i}: {100 * (h['CL'][i - 10:i].mean() / a - 1):+.2f} {1e4 * (h['CD'][i - 10:i].mean() - b):+.2f}"
                                 for i in marks if i <= len(h)))
        print("   stays within " + ", ".join([f"CL {t} %: {settled(h['CL'], a, t / 100 * a)}" for t in (1, 0.5, 0.2, 0.1)]
                                              + [f"CD {t} counts: {settled(h['CD'], b, t * 1e-4)}" for t in (5, 2, 1, 0.5)]))


def overlap(a, b):
    R = []
    for c in (a, b):
        n = json.load(open(f"{c}/conditions.json"))["n_cells"]
        R.append((n, [(l["start"] + datetime.timedelta(seconds=t), i) for l in logs(c) for i, t in l["rows"]], logs(c)[0]["cores"]))
    t0, t1 = max(r[1][0][0] for r in R), min(r[1][-1][0] for r in R)
    tot = 0.0
    for c, (n, rows, cores) in zip((a, b), R):
        k = [i for t, i in rows if t0 <= t <= t1]
        sp = (t1 - t0).total_seconds() / (k[-1] - k[0])
        tot += n / sp
        print(f"{os.path.basename(c)}: {n} cells, {cores} cores, {k[-1] - k[0]} iterations, {sp:.3f} s per iteration, {n / sp:.0f} cells/s")
    print(f"both together over {(t1 - t0).total_seconds():.0f} s: {tot:.0f} cells/s")


# ---------------------------------------------------------------- stopping rule with other limits
FIXED = dict(CL_window_range=2.7e-4, CD_window_range_counts=0.5, CM_window_range=9.5e-4)    # surrogate/m6/RULES.md section 1


def limits(cases, step=10):
    """Replays monitor.py, unchanged, on stored histories that are cut off at growing iteration numbers."""
    import argparse
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import monitor
    table, logs_, late, seen, slope = monitor.table, monitor.parse_logs, 0, 0, []
    print("fixed: ranges of CL, CD (counts), CMy over 500 iterations at most " + ", ".join(f"{x:g}" for x in FIXED.values()) + "\n"
          "lane:  --cl-tol 1e12 --cm-tol 1e12 --min-iter 1200, the options of campaign/prelane.py below 0.5 deg\n"
          "alpha: --cl-tol 0.29/alpha --cm-tol 1.34/alpha, the fixed limits over the largest slopes on g2 (printed at the end)")
    for case in (c for c in cases if summary(c)):                       # finished runs only
        T, G, end = table(case, "forceCoeffs", "coefficient.dat"), logs_(case), [0]
        monitor.table = lambda *a: (T[0], {i: v for i, v in T[1].items() if i <= end[0]})
        monitor.parse_logs = lambda c: {i: v for i, v in G.items() if i <= end[0]}
        a, n = json.load(open(f"{case}/conditions.json"))["condition"]["alpha_deg"], max(T[1])
        if 0 < a < 3.1:
            q = summary(case)["coefficients_last"]
            slope.append((q["CL"] / a, -q["CMy"] / a, os.path.basename(case)))

        def stop(cl, cm, least=500, fixed=False):
            o = argparse.Namespace(window=500, cl_tol=cl, cd_tol=0.5, cm_tol=cm, res_orders=3.0, min_iter=least)

            def at(i):
                end[0] = i
                v = monitor.evaluate(case, o)[0]["convergence"]
                small = all(v[k] <= x for k, x in FIXED.items())
                return (v["residual_ok"] and small) if fixed else v["status"] != "not_converged", v, small
            for i in range(least, n + 1, step):
                if at(i)[0]:
                    i = next(j for j in range(max(least, i - step + 1), i + 1) if at(j)[0])
                    return (i, *at(i)[1:])
            return None, None, None
        show = lambda r: "no stop" if r[0] is None else (f"{r[0]} {r[1]['status']}, CL {r[1]['CL_window_range']:.6f} CD {r[1]['CD_window_range_counts']:.2f}"
                                                         f" CMy {r[1]['CM_window_range']:.6f}{'' if r[2] else ' ABOVE FIXED'}")
        lane = stop(1e12, 1e12, 1200)
        seen, late = seen + (lane[0] is not None), late + (lane[2] is False)
        print(f"{os.path.basename(case)}: {n} iterations, {summary(case).get('status')} | rule in force: {show(stop(0.1, 0.5))} | "
              f"fixed: first met at {stop(0, 0, fixed=True)[0]} | lane: {show(lane)}"
              + (f" | alpha: {show(stop(0.29 / a, 1.34 / a))}" if 0 < a < 0.5 else ""), flush=True)
    print(f"lane options: {seen} runs are long enough to tell, {late} of them would have stopped above a fixed limit")
    if slope:
        top = [max(slope, key=lambda q: q[i]) for i in (0, 1)]
        print(f"largest slopes per degree, alpha below 3.1 deg: CL {top[0][0]:.4f} ({top[0][2]}), -CMy {top[1][1]:.4f} ({top[1][2]})")


# ---------------------------------------------------------------- scheme comparison
def by_chord(surf, drag, ref):
    """Sums of `drag` (one value per face) over the chord regions of CHORD, then the tip cap. A face that crosses a limit is split
    in proportion to its x/c extent, so that the regions can be compared between grids."""
    c = np.where(surf.faces < 0, surf.faces[:, [2]], surf.faces)
    y = np.minimum(np.abs(surf.points[:, 1]), 0.999 * ref.B_SEMI)
    xc = ref.x_over_c(surf.points[:, 0], y)[c]
    lo, hi = xc.min(1), xc.max(1)
    tip = np.abs(surf.centres[:, 1]) > ref.B_SEMI
    share = [np.clip(np.minimum(hi, b) - np.maximum(lo, a), 0, None) / np.maximum(hi - lo, 1e-12) for a, b in zip(CHORD, CHORD[1:])]
    return [float((drag * s)[~tip].sum()) for s in share] + [float(drag[tip].sum())]


SHOCK = {2: "044", 3: "065", 4: "080"}                  # m6lab station number -> eta 0.44, 0.65, 0.80
CHORD = (-9, 0.05, 0.15, 0.60, 9)                      # x/c limits of the drag split


def scheme(out, dev, prod, settle):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "mesh"))
    import shock_compare as sc
    from m6lab import io, post, ref, vv
    P, D = (lambda g: f"{prod}/{NAME.format(g)}"), (lambda g, x: f"{dev}/{NAME.format(g)}_{x}")
    runs = [("g1", "production", P("g1")), ("g1", "limiter wMUSCL", D("g1", "muscl")), ("g1", "flux HLLC", D("g1", "hllc")),
            ("g2", "production", P("g2")), ("g2", "limiter wMUSCL", D("g2", "muscl")), ("g2", "flux HLLC", D("g2", "hllc")),
            ("g3", "production", P("g3")), ("g4", "production", P("g4"))]
    rows, curve = [], {}
    regions = [f"xc_{max(a, 0):g}_{min(b, 1):g}" for a, b in zip(CHORD, CHORD[1:])] + ["tip"]
    for g, what, case in runs:
        c, s, h, st = json.load(open(f"{case}/conditions.json")), summary(case), history(case), settings(case)
        assert st["turb_convection"] == "bounded Gauss upwind phi" and st["grad_nuTilda"] == "cellLimited Gauss linear 0.1" \
            and st["grad_U"] == "cellLimited faceLeastSquares linear 0.6" and st["nonorth"] == "corrected", case
        q, v = s["coefficients_last"], s["convergence"]
        r = dict(grid=g, cells=c["n_cells"], scheme=what, run=os.path.basename(case), flux=st["flux"], limiter=st["limiter"],
                 cfl_ramp=st["cfl_ramp"], cfl_cap=st["cfl_cap"], start=c["start"]["type"],
                 start_from=(c["start"].get("from") or "") + (f"@{c['start']['from_iteration']:g}" if "from_iteration" in c["start"] else ""),
                 iterations=len(h), status=s["status"], CL=q["CL"], CD_counts=1e4 * q["CD"], CDp_counts=1e4 * q["CDp"],
                 CDv_counts=1e4 * q["CDv"], CMy=q["CMy"], residual_drop_orders=v["residual_drop_orders"], final_cfl=s["final_cfl"],
                 window_its=min(500, len(h)), CL_range_pct=v["CL_window_range_pct"], CD_range_counts=v["CD_window_range_counts"],
                 CMy_range_pct=v["CM_window_range_pct"])
        for k, u, sfx in (("CL", 100 / q["CL"], "pct"), ("CD", 1e4, "counts"), ("CMy", 100 / abs(q["CMy"]), "pct")):
            a, b = tail(h[k] * u)
            r[f"{k}_range_last{LAST}_{sfx}"], r[f"{k}_drift_per100_{sfx}"] = a, b
        cond = c["condition"]
        fs = ref.freestream(cond["mach"], cond["alpha_deg"], cond["re"], cond["re_length_m"], cond["T_inf"])
        f = max(glob.glob(f"{case}/postProcessing/wingSurface/*/wing.vtp"), key=lambda p: float(p.split("/")[-2]))
        assert int(f.split("/")[-2]) == len(h), "surface file is not from the last iteration"
        surf = io.read_openfoam_surface(f, fs)
        F = post.forces(surf, cond["alpha_deg"])
        assert abs(F["CD"] - q["CD"]) < 1e-6 and abs(F["CL"] - q["CL"]) < 1e-5, f"{case}: surface file does not give the forces of the run"
        sec = post.cut_stations(surf)
        for k in ref.STATIONS:
            curve[g, what, k] = {b: sec[k].branch(b) for b in ("upper", "lower")}
        for k, e in SHOCK.items():
            x, cp = curve[g, what, k]["upper"]
            p = post.shock_position(x, cp, fs.mach, x_range=(0.15, 0.95))
            n = int(np.searchsorted(x, p["x_c"]))
            if x[n] - x[n - 1] > post.SHOCK_WINDOW:       # the slope is constant inside one interval: take its middle
                p["x_c"] = float(0.5 * (x[n] + x[n - 1]))
            r[f"shock_steepest_{e}"], r[f"shock_halfwidth_{e}"] = p["x_c"], p["half_width"]
        d = np.array([math.cos(math.radians(cond["alpha_deg"])), 0, math.sin(math.radians(cond["alpha_deg"]))])
        fd = -1e4 * np.asarray(surf.face_values("cp"), float) * (surf.normals @ d) * surf.areas / ref.S_REF
        r.update({f"CDp_{n}": v for n, v in zip(regions, by_chord(surf, fd, ref))})
        rows.append(r)
    R = {(r["grid"], r["scheme"]): r for r in rows}
    fine = ("g3", "production")
    for k, e in SHOCK.items():                          # one pressure level per station for all runs: middle of the rise on g3
        x, cp = curve[(*fine, k)]["upper"]
        x0 = R[fine][f"shock_steepest_{e}"]
        level = float(np.interp([x0 - 0.02, x0 + 0.02], x, cp).mean())
        for key, r in R.items():
            r[f"shock_level_{e}"] = sc.crossing(*curve[(*key, k)]["upper"], level, x0)
            r[f"shock_level_cp_{e}"] = level
    grid = np.linspace(0.02, 0.98, 193)
    for key, r in R.items():                            # difference of section pressures from production on g3, all 7 stations
        dc = [np.interp(grid, *curve[(*key, k)][b]) - np.interp(grid, *curve[(*fine, k)][b]) for k in ref.STATIONS for b in ("upper", "lower")]
        r["rms_dcp_vs_g3_production"] = float(np.sqrt(np.mean(np.square(dc))))
        b = R[r["grid"], "production"]
        if r is not b:
            r.update(dCL_pct=100 * (r["CL"] / b["CL"] - 1), dCD_counts=r["CD_counts"] - b["CD_counts"],
                     dCD_pct=100 * (r["CD_counts"] / b["CD_counts"] - 1), dCDp_counts=r["CDp_counts"] - b["CDp_counts"],
                     dCDv_counts=r["CDv_counts"] - b["CDv_counts"], dCMy_pct=100 * (r["CMy"] / b["CMy"] - 1))
            r.update({f"dCDp_{n}": r[f"CDp_{n}"] - b[f"CDp_{n}"] for n in regions})
    write(out, [{k: (float(f"{v:.6g}") if isinstance(v, float) else v) for k, v in r.items()} for r in rows])

    print("differences from production on the same grid, and what grid refinement does to production")
    for g in ("g1", "g2"):
        for w in ("limiter wMUSCL", "flux HLLC"):
            r = R[g, w]
            print(f"  {g} {w:15s} dCL {r['dCL_pct']:+.2f} % dCD {r['dCD_counts']:+.2f} (pressure {r['dCDp_counts']:+.2f}, friction {r['dCDv_counts']:+.2f}) dCMy {r['dCMy_pct']:+.2f} %"
                  f" | dCDp by region " + " ".join(f"{n} {r[f'dCDp_{n}']:+.2f}" for n in regions) +
                  f" | shock (level) " + " ".join(f"{r['shock_level_' + e] - R[g, 'production']['shock_level_' + e]:+.4f}" for e in SHOCK.values()))
    p = [R[g, "production"] for g in ("g1", "g2", "g3", "g4")]
    for a, b in zip(p, p[1:]):
        print(f"  {a['grid']} to {b['grid']}: h ratio {(b['cells'] / a['cells']) ** (1 / 3):.3f} dCL {100 * (b['CL'] / a['CL'] - 1):+.2f} % dCD {b['CD_counts'] - a['CD_counts']:+.2f}"
              f" (pressure {b['CDp_counts'] - a['CDp_counts']:+.2f}, friction {b['CDv_counts'] - a['CDv_counts']:+.2f}) dCMy {100 * (b['CMy'] / a['CMy'] - 1):+.2f} %"
              f" | dCDp by region " + " ".join(f"{n} {b[f'CDp_{n}'] - a[f'CDp_{n}']:+.2f}" for n in regions) +
              f" | shock (level) " + " ".join(f"{b['shock_level_' + e] - a['shock_level_' + e]:+.4f}" for e in SHOCK.values()))
    for w in ("limiter wMUSCL", "flux HLLC"):
        q = [(R["g2", w][k] - p[1][k]) / (p[2][k] - p[1][k]) for k in ("CD_counts", "CL", "CMy")]
        print(f"  g2 {w}: gap as a share of the step g2 to g3: CD {q[0]:+.2f}, CL {q[1]:+.2f}, CMy {q[2]:+.2f}; of the step g2 to g4: CD"
              f" {(R['g2', w]['CD_counts'] - p[1]['CD_counts']) / (p[3]['CD_counts'] - p[1]['CD_counts']):+.2f}")
    print("distance of the g2 results from production on g4: " + "; ".join(
        f"{w} CL {100 * (R['g2', w]['CL'] / p[3]['CL'] - 1):+.2f} %, CD {R['g2', w]['CD_counts'] - p[3]['CD_counts']:+.2f} counts, CMy {100 * (R['g2', w]['CMy'] / p[3]['CMy'] - 1):+.2f} %"
        for w in ("production", "limiter wMUSCL", "flux HLLC")))
    rr = (R["g2", "production"]["cells"] / R["g1", "production"]["cells"]) ** (1 / 3)
    for w in ("limiter wMUSCL", "flux HLLC"):
        q = R["g1", w]["dCD_counts"] / R["g2", w]["dCD_counts"]
        print(f"  {w}: drag difference shrinks by {q:.2f} from g1 to g2 (h ratio {rr:.3f}); a power law through the two points and zero has exponent {math.log(q) / math.log(rr):.2f}")
    print("three-grid power-law fit of production CD (m6lab.vv.order3), an indication only:")
    for gs in (("g3", "g2", "g1"), ("g4", "g3", "g2")):
        f, n = [R[g, "production"]["CD_counts"] for g in gs], [R[g, "production"]["cells"] for g in gs]
        hh = vv.grid_size(n)
        o = vv.order3(f, hh)
        f0 = f[0] - o["e21"] / (o["r21"] ** o["p"] - 1)
        print(f"  {'/'.join(gs)}: exponent {o['p']:.2f}, limit {f0:.1f} counts, production on g2 is {R['g2', 'production']['CD_counts'] - f0:.1f} above it,"
              f" wMUSCL {R['g2', 'limiter wMUSCL']['CD_counts'] - f0:.1f}, HLLC {R['g2', 'flux HLLC']['CD_counts'] - f0:.1f}")
        print("      with this limit the drag error is, relative to production on the same grid: " + "; ".join(
            f"{w} " + ", ".join(f"{(R[g, w]['CD_counts'] - f0) / (R[g, 'production']['CD_counts'] - f0):.2f} on {g}" for g in ("g1", "g2")) for w in ("limiter wMUSCL", "flux HLLC")))
    print("cells at which production would reach the g2 drag of the variants (CD linear in h^2 between neighbouring grids):")
    for w in ("limiter wMUSCL", "flux HLLC"):
        cd = R["g2", w]["CD_counts"]
        x = np.interp(cd, [r["CD_counts"] for r in p[::-1]], [r["cells"] ** (-2 / 3) for r in p[::-1]])
        print(f"  {w}: {cd:.2f} counts, about {x ** -1.5:.3g} cells")
    print(f"how far finished runs were from their final values (mean of the last {LAST}) whenever their last {LAST} iterations looked as quiet as the g2 variants at their end")
    for w in ("limiter wMUSCL", "flux HLLC"):
        r = R["g2", w]
        tol = r[f"CD_range_last{LAST}_counts"], r[f"CL_range_last{LAST}_pct"]
        worst, used = [], 0
        for c in settle:
            h = history(c)
            cl, cd, cm = h["CL"], 1e4 * h["CD"], h["CMy"]
            e = [y[-LAST:].mean() for y in (cl, cd, cm)]
            ok = [i for i in range(LAST, len(h) + 1) if np.ptp(cd[i - LAST:i]) <= tol[0] and 100 * np.ptp(cl[i - LAST:i]) <= tol[1] * abs(e[0])]
            if ok:
                used += 1
                j = np.array(ok) - 1
                worst.append((np.abs(cd[j] - e[1]).max(), 100 * np.abs(cl[j] / e[0] - 1).max(), 100 * np.abs(cm[j] / e[2] - 1).max(), os.path.basename(c)))
        w_ = [max(worst, key=lambda t: t[i]) for i in range(3)]
        print(f"  {w} (CD range {tol[0]:.3f} counts, CL range {tol[1]:.3f} %): {used} of {len(settle)} runs qualify; largest distance"
              f" CD {w_[0][0]:.2f} counts ({w_[0][3]}), CL {w_[1][1]:.3f} % ({w_[1][3]}), CMy {w_[2][2]:.3f} % ({w_[2][3]})")
        for t in sorted(worst, key=lambda t: -t[0])[:4]:
            print(f"      {t[3]}: CD {t[0]:.2f} counts, CL {t[1]:.3f} %, CMy {t[2]:.3f} %")
    print("CD of the g2 variants in counts, means of 50 iterations")
    for x in ("muscl", "hllc"):
        y = 1e4 * history(D("g2", x))["CD"]
        print(f"  {x}: " + " ".join(f"{y[i:i + 50].mean():.2f}" for i in range(0, len(y), 50)))
    print("same question on g1: distance of the variants at iteration 350 from the end of their own runs (mean of 20 and of 100 iterations)")
    for x in ("muscl", "hllc"):
        h = history(D("g1", x))
        e = {k: h[k][-LAST:].mean() for k in ("CL", "CD", "CMy")}
        m = {k: h[k][330:350].mean() for k in e}
        print(f"  {x}: CD {1e4 * (m['CD'] - e['CD']):+.2f} counts, CL {100 * (m['CL'] / e['CL'] - 1):+.3f} %, CMy {100 * (m['CMy'] / e['CMy'] - 1):+.3f} %"
              f" (CD drift per 100 iterations there {tail(1e4 * h['CD'][:350])[1]:+.3f} counts)")


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    if a[0] == "runs":
        m = ""
        if "--machine" in a:
            i = a.index("--machine")
            m = a[i + 1]
            del a[i:i + 2]
        write(a[1], [row(c.rstrip("/"), m) for c in a[2:]], RUN_COLS)
    elif a[0] == "start":
        start_table(a[1].rstrip("/"), [c.rstrip("/") for c in a[2:]])
    elif a[0] == "overlap":
        overlap(a[1].rstrip("/"), a[2].rstrip("/"))
    elif a[0] == "limits":
        limits([c.rstrip("/") for c in a[1:]])
    elif a[0] == "scheme":
        o = {k: a[a.index(k) + 1] for k in ("--dev", "--prod")}
        scheme(a[1], o["--dev"].rstrip("/"), o["--prod"].rstrip("/"), [c.rstrip("/") for c in a[a.index("--settle") + 1:]] if "--settle" in a else [])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

"""Command line: m6lab {case, compare, grid, exp-convert}. `m6lab <command> -h` for options."""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import exp, io, plots, post, ref, refdata, vv

MACH_TOL, ALPHA_TOL = 0.002, 0.05       # compare: largest accepted case-minus-test difference (alpha in deg)
LE_TOL = 5e-4                           # case: largest leading-edge offset / chord with --chord planform
V6_RATIO = 0.1                          # validation plan V6: U_it <= 0.1 U_h


def _fs(meta, a):
    """Free stream from --mach/--alpha/--re or from the `condition` block of the meta file."""
    c = dict(meta.get("condition", {}))
    for k, v in dict(mach=a.mach, alpha_deg=a.alpha, re=a.re, re_length_m=a.re_length, T_inf=a.t_inf,
                     p_inf=a.p_inf).items():
        if v is not None:
            c[k] = v
    for k in ("mach", "alpha_deg", "re"):
        if k not in c:
            raise SystemExit(f"condition '{k}' missing: give it on the command line or in --meta")
    fs = ref.freestream(c["mach"], c["alpha_deg"], c["re"], c.get("re_length_m", ref.MAC_EXP),
                        c.get("T_inf", ref.T_INF))
    if "p_inf" in c and abs(c["p_inf"] / fs.p_inf - 1) > 1e-9:
        # The solver's own pressure level wins; density follows from the gas law.
        if abs(c["p_inf"] / fs.p_inf - 1) > 2e-3:
            print(f"warning: p_inf {c['p_inf']} differs from the calculator ({fs.p_inf:.3f})", file=sys.stderr)
        p = float(c["p_inf"])
        fs = ref.FreeStream(fs.mach, fs.alpha_deg, fs.re, fs.re_length_m, fs.T_inf, p,
                            p / (ref.R_GAS * fs.T_inf), fs.U_inf, fs.mu_inf)
    return fs


def _case_dir(a):
    """Fill the options from a finished solver folder: HiSA (cfd/hisa) or an SU2 record (cfd/su2)."""
    d = Path(a.case_dir)
    if (d / "conditions.json").exists():
        c = io.read_json(d / "conditions.json")
        m = {k: c[k] for k in ("solver", "grid_id", "n_cells", "condition", "gas", "model", "numerics",
                               "start", "provenance") if k in c}
        m["case_id"] = c["case_id"] + c.get("suffix", "")
        s = d / "run_summary.json"
        if s.exists():
            s = io.read_json(s)
            m["run"] = {**s.get("run", {}), "iterations": s.get("iterations")}
            m["convergence"] = {k: v for k, v in s.get("convergence", {}).items() if k != "iterative_uncertainty"}
            m["run"]["stop_reason"] = s.get("stop_reason")
        t = sorted((d / "postProcessing/wingSurface").glob("*/wing.vtp"), key=lambda p: float(p.parent.name))
        if not t:
            raise SystemExit(f"{d}: no postProcessing/wingSurface/*/wing.vtp")
        a.format, a.surface = "openfoam", [str(t[-1])]
    elif (d / "surface_nodes.npz").exists():
        m = io.read_json(d / "case.json")
        a.format, a.surface = "su2", [str(d / "surface_nodes.npz")]
    else:
        raise SystemExit(f"{d}: neither a HiSA case (conditions.json) nor an SU2 record (surface_nodes.npz)")
    if (d / "history.csv").exists():
        a.history = str(d / "history.csv")
    return m


def _read_surface(a, fs):
    files = sorted(sum((glob.glob(p) for p in a.surface), []))
    if not files:
        raise SystemExit(f"no surface file matches {a.surface}")
    if a.format == "openfoam":
        return io.read_openfoam_surface(files, fs, a.axes, a.scale)
    if files[0].endswith(".npz"):
        return io.read_su2_nodes(files[0])
    if files[0].endswith(".csv"):
        if not a.grid:
            raise SystemExit("an SU2 CSV has no connectivity: give --grid")
        return io.read_su2_csv(files[0], io.read_grid_surface(a.grid), scale=a.scale)
    return io.read_su2_surface(files[0], a.axes, a.scale)


def _history(a):
    df = pd.read_csv(a.history) if a.history else None
    files = sorted(sum((glob.glob(p) for p in a.coeffs), []))
    if a.format == "openfoam":
        if files:
            df = io.read_openfoam_coeffs(files)
        if a.log:
            r = io.read_hisa_log(a.log)
            df = r if df is None else df.merge(r, on="iteration", how="outer").sort_values("iteration")
    elif files:
        df = io.read_su2_history(files[0])
    return None if df is None else df.reset_index(drop=True)


def convergence_block(h):
    """The `convergence` block of case.json from a history table."""
    out = dict(residual_drop_orders=None, status="unknown", notes="")
    it = {}
    for c in ("CL", "CD", "CMy"):
        if c in h and h[c].notna().sum() >= 50:
            it[c] = vv.iterative_uncertainty(h[c].dropna().to_numpy())
    if it:
        st = [v["status"] for v in it.values()]
        out["status"] = next((s for s in ("failed", "limit_cycle", "not_converged") if s in st), "converged")
        out["CL_window_range"] = it.get("CL", {}).get("window_range")
        out["CD_window_range_counts"] = it["CD"]["window_range"] * 1e4 if "CD" in it else None
        out["CM_window_range"] = it.get("CMy", {}).get("window_range")
        out["U_it"] = {k: v["U_it"] for k, v in it.items()}
        out["window_mean"] = {k: v["mean"] for k, v in it.items()}
        out["notes"] = "status from the coefficient histories with vv.iterative_uncertainty"
    rho = next((c for c in ("res_rho", "rms_rho", "rms[Rho]") if c in h), None)
    if rho:
        r = h[rho].dropna().to_numpy()
        r = r if rho.startswith("rms") else np.log10(np.maximum(r, 1e-300))
        out["residual_drop_orders"] = float(r[:100].max() - r[-1])      # from the early peak
    return out


def tap_alignment(sec, mode, allow=False):
    """The `tap_alignment` block of case.json: leading-edge offset of the grid from our planform line.

    With --chord planform a tap keeps its physical x, so an offset moves it relative to the nose and
    gives wrong Cp there. Above LE_TOL this stops unless `allow` is set.
    """
    off = {str(k): (float(q.xz[q.i_le, 0]) - float(ref.x_le(q.y))) / float(ref.chord(q.y)) for k, q in sec.items()}
    big = max(off.values(), key=abs)
    r = dict(mode=mode, le_offset_over_chord=off, max_le_offset_over_chord=big, limit=LE_TOL,
             within_limit=abs(big) <= LE_TOL)
    if mode == "planform" and not r["within_limit"]:
        msg = (f"the grid's leading edge is up to {big:+.5f} chord from the planform line (limit {LE_TOL:g}); "
               "tap values near the nose are wrong with --chord planform")
        if not allow:
            raise SystemExit(msg + ". Use --chord aligned for a foreign grid, or --allow-le-offset to go on")
        print("warning: " + msg, file=sys.stderr)
    return r


def cmd_case(a):
    meta = _case_dir(a) if a.case_dir else {}
    if a.meta:
        meta.update(io.read_json(a.meta))
    if not a.surface:
        raise SystemExit("give --case-dir or --surface")
    fs = _fs(meta, a)
    s = _read_surface(a, fs)
    if "solver" in meta and meta["solver"] == "su2" and meta.get("coefficients"):
        meta["solver_coefficients"] = meta["coefficients"]
    cid = a.case_id or meta.get("case_id") or Path(a.out).name
    io.parse_case_id(cid)
    node = "cp" in s.point_data
    fields = {k: s.face_values(k) for k in ("cp", "cf", "y_plus") if k in s.cell_data or k in s.point_data}
    new_grid = False
    if a.grid and Path(a.grid).exists():
        grid = io.read_grid_surface(a.grid)
        i = io.match_faces(s, grid)
        # Go on with the stored double-precision geometry; solver files are often single precision.
        if not node:
            s = io.Surface(grid.points, grid.faces, {k: v[i] for k, v in fields.items()}, {},
                           grid.centres, grid.normals, grid.areas)
            fields, i = s.cell_data, np.arange(s.n_faces)
    elif a.grid:
        i, new_grid = np.arange(s.n_faces), True
    else:
        i = np.arange(s.n_faces)
        print("warning: no --grid; surface.npz is in the order of the solver file", file=sys.stderr)
    sec = post.cut_stations(s, chord=a.chord)
    align = tap_alignment(sec, a.chord, a.allow_le_offset)       # may stop: nothing is written before this
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if new_grid:
        io.write_grid_surface(a.grid, s)
        print(f"wrote new grid surface {a.grid}")
    io.write_case_surface(out / "surface.npz", *(fields[k][i] if k in fields else None
                                                 for k in ("cp", "cf", "y_plus")))
    co = post.forces(s, fs.alpha_deg)
    post.sections_table(sec).to_csv(out / "sections.csv", index=False, float_format="%.6g", lineterminator="\n")
    taps = exp.tap_table(_exp(a.exp, None))
    t = taps[["section", "tap", "eta", "x_c", "surface"]].copy()
    t["cp"] = post.at_taps(sec, taps)
    t["cp_position"] = post.at_taps(sec, taps, "position")
    t.to_csv(out / "taps.csv", index=False, float_format="%.6g", lineterminator="\n")
    case = dict(meta)
    case["tap_alignment"] = align
    case.update(case_id=cid, condition=fs.as_condition(),
                coefficients={**{k: co[k] for k in ("CL", "CD", "CDp", "CDv", "CMy", "S_ref", "c_ref",
                                                    "moment_centre")},
                              "source": "m6lab.post.forces, integrated over the wing faces"
                                        + (" from node averages" if node else "")},
                y_plus=post.y_plus_stats(s) if "y_plus" in fields else None,
                shocks=post.shock_table(sec, fs.mach).to_dict("records"))
    h = _history(a)
    if h is not None:
        io.write_history(out / "history.csv", h)
        case["convergence"] = {**convergence_block(h), **meta.get("convergence", {})}
        if "status" in meta.get("convergence", {}):
            case["convergence"]["notes"] = " ".join(filter(None, [
                meta["convergence"].get("notes"), "status from the solver run's own monitor; U_it and",
                "window_mean from vv.iterative_uncertainty"]))
        if "CL" in h and "solver_coefficients" not in case:
            last = h.dropna(subset=["CL"]).iloc[-1]
            case["solver_coefficients"] = {k: last.get(k) for k in ("CL", "CD", "CMy")}
        plots.history(h, out / "history.png", cid)
    case["provenance"] = {**meta.get("provenance", {}), "created_utc":
                          dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    io.write_json(out / "case.json", case)
    print(f"{cid}: CL {co['CL']:.5f}  CD {co['CD']:.6f} (p {co['CDp']:.6f}, v {co['CDv']:.6f})  CMy {co['CMy']:.5f}")
    if "solver_coefficients" in case:
        print("solver:", case["solver_coefficients"])


def _exp(path, test):
    if str(path).endswith(".dat"):
        return exp.load_tmr_dat(path)
    d = exp.load_csv(path, test)
    if d.empty:
        raise SystemExit(f"test {test} not in {path}")
    return d


def condition_difference(c, d):
    """Case condition minus tunnel condition. Reynolds number is compared per metre, for information."""
    dm, da = c["mach"] - float(d.mach.iloc[0]), c["alpha_deg"] - float(d.alpha_deg.iloc[0])
    re = (c["re"] / c["re_length_m"]) / (float(d.re_million.iloc[0]) * 1e6 / ref.MAC_EXP)
    return dict(mach=dm, alpha_deg=da, re_percent=100 * (re - 1), mach_limit=MACH_TOL, alpha_limit_deg=ALPHA_TOL,
                within_limits=bool(abs(dm) <= MACH_TOL + 1e-9 and abs(da) <= ALPHA_TOL + 1e-9))


def cmd_compare(a):
    case = Path(a.case)
    js = io.read_json(case / "case.json")
    d = _exp(a.exp, a.test)
    if d.test.nunique() != 1:
        raise SystemExit("the experiment file has several tests: give --test")
    t = pd.read_csv(case / "taps.csv")
    key = ["section", "tap"]
    m = d.merge(t[key + ["cp", "cp_position"]], on=key, suffixes=("", "_sim"), validate="one_to_one")
    if len(m) != len(d):
        raise SystemExit("taps.csv does not cover all taps of the test")
    mach = float(d.mach.iloc[0])
    diff = condition_difference(js["condition"], d)
    cond_note = (f"Simulation minus test: Mach {diff['mach']:+.4f}, alpha {diff['alpha_deg']:+.3f} deg, "
                 f"unit Reynolds number {diff['re_percent']:+.1f} %.")
    if not diff["within_limits"]:
        if not a.allow_condition_mismatch:
            raise SystemExit(f"{js['case_id']} is not at the condition of test {int(d.test.iloc[0])}. {cond_note} Limits: "
                             f"Mach {MACH_TOL}, alpha {ALPHA_TOL} deg. Use --allow-condition-mismatch for a labelled scenario")
        cond_note = "CONDITION MISMATCH, not a validation comparison. " + cond_note
        print("warning: " + cond_note, file=sys.stderr)
    r = dict(case_id=js["case_id"], test=int(d.test.iloc[0]), label=a.label,
             test_condition=dict(mach=mach, alpha_deg=float(d.alpha_deg.iloc[0]), re_million=float(d.re_million.iloc[0])),
             case_condition=js["condition"], condition_difference=diff,
             tap_alignment=js.get("tap_alignment"), u_num=a.u_num, u_d=a.u_d,
             note="u_num is the value given on the command line; 0 means it was NOT included",
             x_matched=vv.compare_taps(m, m.cp_sim, mach, a.u_num, a.u_d),
             position_matched=vv.compare_taps(m, m.cp_position, mach, a.u_num, a.u_d))
    out = Path(a.out or case)
    out.mkdir(parents=True, exist_ok=True)
    dense = pd.read_csv(case / "sections.csv")
    dense["section"] = dense.eta.map({v: k for k, v in ref.STATIONS.items()})
    stem = f"cp_vs_test{r['test']}"
    curves = [(a.name or js["case_id"], dense)]
    if a.reference:
        c = refdata.load_cp_curves(a.reference)
        curves.append((f"NASA {c.code.iloc[0]}, finest grid (M 0.84, alpha 3.06)", c))
    plots.cp_stations(curves, m, mach, a.title or f"{js['case_id']} and AR-138 test {r['test']}",
                      out / f"{stem}.png", note=" ".join(filter(None, [a.label, cond_note])))
    io.write_json(out / f"metrics_test{r['test']}.json", r)
    x = r["x_matched"]
    print(f"RMS all {x['all']['n']} taps {x['all']['rms']:.4f}, bias {x['all']['bias']:+.4f}, "
          f"A2 set ({x['plan_A2']['n']} taps) {x['plan_A2']['rms']:.4f}, worst section {x['worst_section']}")
    print("by section:", " ".join(f"{k}:{v['rms']:.3f}" for k, v in x["sections"].items()))


def _same_setup(cs):
    """Stop unless all cases share solver, model, schemes and free stream; return the common setup.

    Only settings of the path to convergence (cfl*, relax*, linear_solver) may differ between grids.
    """
    def setup(c):
        q = c.get("condition") or {}
        s = dict(solver=c.get("solver"), model=c.get("model"), mach=q.get("mach"), alpha_deg=q.get("alpha_deg"),
                 re_per_m=q["re"] / q["re_length_m"] if q.get("re") and q.get("re_length_m") else None,
                 T_inf=q.get("T_inf"))
        lack = [k for k, v in s.items() if v is None or v == {}]
        if lack:
            raise SystemExit(f"{c['case_id']}: case.json lacks {', '.join(lack)}, so the setups cannot be compared")
        s["numerics"] = {k: v for k, v in (c.get("numerics") or {}).items()
                         if not k.startswith(("cfl", "relax", "linear_solver"))}
        return s

    ss = [setup(c) for c in cs]
    for c, s in zip(cs[1:], ss[1:]):
        for k, v in s.items():
            v0 = ss[0][k]
            same = abs(v - v0) <= 1e-6 * max(1.0, abs(v0)) if isinstance(v, (int, float)) else v == v0
            if not same:
                raise SystemExit(f"mixed grid study: {k} is {v0} in {cs[0]['case_id']} but {v} in {c['case_id']}")
    return ss[0]


def _iterative_check(cs, q, U_h):
    """Validation plan V6 for one coefficient: U_it / U_h per grid. None where either is not known."""
    U_it = [((c.get("convergence") or {}).get("U_it") or {}).get(q) for c in cs]
    ratio = [u / v if u is not None and v else None for u, v in zip(U_it, U_h)]
    known = [x for x in ratio if x is not None]
    met = False if any(x > V6_RATIO for x in known) else (True if len(known) == len(cs) else None)
    return dict(U_it=U_it, U_h=U_h, ratio=ratio, limit=V6_RATIO, met=met)


def cmd_grid(a):
    """Grid study from case.json files, given finest first."""
    cs = [io.read_json(Path(c) / "case.json") for c in a.cases]
    setup = _same_setup(cs)
    N = [c["n_cells"] for c in cs]
    if sorted(N, reverse=True) != N:
        raise SystemExit("give the cases finest first")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    status = [(c.get("convergence") or {}).get("status", "unknown") for c in cs]
    h, r = vv.grid_size(N), dict(cases=[c["case_id"] for c in cs], n_cells=N)
    r.update(h=h, setup=setup, case_status=status, all_converged=all(s == "converged" for s in status), warnings=[])
    bad = [f"{c.get('grid_id') or c['case_id']} {s}" for c, s in zip(cs, status) if s != "converged"]
    if bad:
        r["warnings"].append("cases without converged status: " + ", ".join(bad))
    title = "; ".join(r["warnings"])
    print("setup:", setup)
    for c, n, s in zip(cs, N, status):
        print(f"{c['case_id']}  {n} cells  {s}")
    for q in ("CL", "CD", "CDp", "CDv", "CMy"):
        f = [c["coefficients"][q] for c in cs]
        e = vv.eca_hoekstra(f, h) if len(f) >= 4 else None
        g = vv.gci3(f[:3], h[:3]) if len(f) >= 3 else None
        k = vv.celik_gci(f[:3], h[:3]) if len(f) >= 3 else None
        U_h = [float(u) for u in e["U"]] if e else [g["U"] if g else None] + [None] * (len(f) - 1)
        v6 = _iterative_check(cs, q, U_h)
        r[q] = dict(values=f, eca_hoekstra=e, dpw=vv.dpw_extrapolate(f, N), celik=k, gci3=g, iterative=v6)
        if v6["met"] is False:
            r["warnings"].append(f"{q}: U_it exceeds {V6_RATIO} U_h on at least one grid (plan V6)")
        line = f"{q}: finest {f[0]:.6g}"
        if e:
            line += (f"; Eca-Hoekstra U {e['U'][0]:.3g}, branch {e['est']}, order "
                     + (f"{e['p']:.2f}" if e["reliable_order"] else "NOT reliable"))
        if k:
            line += (f"; finest three grids {k['status']}, "
                     + (f"Celik p {k['p']:.2f}, U {k['U']:.3g}" if k["valid"] else "Celik values NOT valid"))
        x = [v for v in v6["ratio"] if v is not None]
        line += (f"; U_it/U_h max {max(x):.3g} on {len(x)} of {len(f)} grids, V6 "
                 + {True: "met", False: "NOT met", None: "open"}[v6["met"]] if x else "; U_it/U_h not known")
        print(line)
        plots.grid_convergence(N, f, [c.get("grid_id", "") for c in cs], out / f"grid_{q}.png", title, e, ylabel=q)
    for w in r["warnings"]:
        print("warning: " + w, file=sys.stderr)
    io.write_json(out / "grid_convergence.json", r)


def main(argv=None):
    p = argparse.ArgumentParser(prog="m6lab", description=__doc__)
    sp = p.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("case", help="solver surface output to case.json, surface.npz, sections.csv, taps.csv")
    q.add_argument("--format", choices=["openfoam", "su2"], default="openfoam")
    q.add_argument("--case-dir", help="finished HiSA case folder, or SU2 record made by su2_to_case.py")
    q.add_argument("--history", help="history table with iteration, residuals, CL, CD, CMy")
    q.add_argument("--surface", nargs="+", default=[], help="surface file(s) or glob(s), without --case-dir")
    q.add_argument("--out", required=True, help="data/cases/<case_id>")
    q.add_argument("--case-id")
    q.add_argument("--exp", required=True, help="AR-138 csv or a NASA case_*.dat, for the tap positions")
    q.add_argument("--grid", help="data/grids/<grid_id>/surface.npz; created if absent")
    q.add_argument("--meta", help="JSON with case.json fields only the run script knows")
    q.add_argument("--coeffs", nargs="*", default=[], help="coefficient.dat file(s), or SU2 history.csv")
    q.add_argument("--log", help="HiSA log for residuals")
    q.add_argument("--axes", choices=list(io.AXES), default="xyz")
    q.add_argument("--scale", type=float, default=1.0, help="file length unit in metres")
    q.add_argument("--chord", choices=["planform", "aligned", "cut"], default="planform")
    q.add_argument("--allow-le-offset", action="store_true",
                   help=f"go on with --chord planform although the leading edge is more than {LE_TOL:g} chord off")
    for n in ("mach", "alpha", "re", "re-length", "t-inf", "p-inf"):
        q.add_argument(f"--{n}", type=float)
    q.set_defaults(fn=cmd_case)
    q = sp.add_parser("compare", help="metrics and Cp figure of a processed case against one test")
    q.add_argument("--case", required=True)
    q.add_argument("--exp", required=True)
    q.add_argument("--test", type=int)
    q.add_argument("--out")
    q.add_argument("--reference", help="NASA *_CP.dat to overlay")
    q.add_argument("--allow-condition-mismatch", action="store_true",
                   help=f"accept a case more than Mach {MACH_TOL} or {ALPHA_TOL} deg from the test; it is labelled")
    q.add_argument("--u-num", type=float, default=0.0)
    q.add_argument("--u-d", type=float, default=ref.U_D["u95"])
    for n in ("title", "name", "label"):
        q.add_argument(f"--{n}", default="")
    q.set_defaults(fn=cmd_compare)
    q = sp.add_parser("grid", help="grid-convergence study from case folders, finest first")
    q.add_argument("cases", nargs="+")
    q.add_argument("--out", required=True)
    q.set_defaults(fn=cmd_grid)
    q = sp.add_parser("exp-convert", help="NASA case_*.dat files to the project CSV")
    q.add_argument("dat", nargs="+")
    q.add_argument("--out", required=True)
    q.set_defaults(fn=lambda a: print(len(exp.convert_tmr(a.dat, a.out)), "rows written"))
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()

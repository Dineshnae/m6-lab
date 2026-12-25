#!/usr/bin/env python3
"""Watch a running HiSA case, decide when it has converged, and write run_summary.json. Standard library only.

  monitor.py watch <case> [limits]     poll; create <case>/STOP when done (converged, limit cycle, or out of time)
  monitor.py summary <case> [limits]   evaluate the stored history once and write <case>/run_summary.json and history.csv

Rule (docs/research/openfoam-solver.md section 6, vv-method.md section 3.6). Over the last N iterations:
  range(CL) <= cl_tol % of |mean CL|, range(CD) <= cd_tol counts, range(CMy) <= cm_tol % of |mean CMy|,
  and the residual is down by >= res_orders orders, or flat (its log10 mean moved by < 0.1 between the two half windows).
A limit cycle is: the ranges are not met, but over three consecutive windows the window means of CL, CD and CMy agree
within the same tolerances, the CL and CD ranges stay within a factor of 2, and CL crosses its mean at least 4 times
in every window. It is labelled limit_cycle; the mean and the range are both reported.
"""
import argparse, glob, json, math, os, re, time

P = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
P.add_argument("mode", choices=("watch", "summary"))
P.add_argument("case")
P.add_argument("--window", type=int, default=500)
P.add_argument("--cl-tol", type=float, default=0.1, help="percent of mean CL")
P.add_argument("--cd-tol", type=float, default=0.5, help="drag counts (1e-4)")
P.add_argument("--cm-tol", type=float, default=0.5, help="percent of mean CMy")
P.add_argument("--res-orders", type=float, default=3.0)
P.add_argument("--min-iter", type=int, default=0, help="iterations since this start before any stop; 0 means the window")
P.add_argument("--max-seconds", type=float, default=0, help="ask the solver to stop after this wall time; 0 means never")
P.add_argument("--cores", type=int, default=0)
P.add_argument("--wall", type=float, default=None, help="solver wall time [s] of this start")
P.add_argument("--rc", type=int, default=None, help="solver exit code")


def table(case, fo, fname):
    """Rows of a function-object file over all restarts; a later restart replaces overlapping iterations."""
    rows, head = {}, None
    for f in sorted(glob.glob(f"{case}/postProcessing/{fo}/*/{fname}"), key=lambda q: float(q.split("/")[-2])):
        for ln in open(f, errors="replace"):
            if ln.startswith("#"):
                if "Time" in ln:
                    head = ln[1:].split()
                continue
            v = ln.replace("(", " ").replace(")", " ").split()
            if not v or not ln.endswith("\n"):
                continue
            try:
                rows[int(round(float(v[0])))] = [float(x) for x in v[1:]]
            except ValueError:
                pass
    return head, rows


NUM = r"[-+0-9.eEnainf]+"
RES = re.compile(rf"GMRES iteration: 0\s+Residual:\s+({NUM})\s+\(({NUM})\s+({NUM})\s+({NUM})\)\s+({NUM})")


def parse_logs(case):
    """iteration -> initial residuals (rho, rhoU x y z, rhoE), CFL, ExecutionTime; plus the nuTilda residual."""
    out = {}
    for f in sorted(glob.glob(f"{case}/log.hisa*"), key=os.path.getmtime):
        it = None
        for ln in open(f, errors="replace"):
            if ln.startswith("Time = "):
                it = int(round(float(ln.split()[2])))
                out[it] = {}
            elif it is None:
                continue
            elif "GMRES iteration: 0" in ln:
                m = RES.search(ln)
                if m:
                    out[it]["res"] = [float(x) for x in m.groups()]
            elif ln.startswith("Pseudo Courant No:"):
                out[it]["cfl"] = float(ln.split(":")[1])
            elif "Solving for nuTilda" in ln:
                m = re.search(r"Initial residual = ([^,]+),", ln)
                out[it]["nut"] = float(m.group(1))
            elif ln.startswith("ExecutionTime"):
                out[it]["t"] = float(ln.split()[2])
                m = re.search(r"ClockTime = ([\d.]+)", ln)
                out[it]["clock"] = float(m.group(1))
    return out


def res_norm(r):
    return math.sqrt(sum(x * x for x in r))


def stats(x):
    m = sum(x) / len(x)
    return m, max(x) - min(x)


def crossings(x):
    m = sum(x) / len(x)
    s = [v > m for v in x if v != m]
    return sum(a != b for a, b in zip(s, s[1:]))


def iter_uncertainty(x):
    """vv-method 3.6: the largest of a Ferziger estimate (when usable) and two range or drift measures."""
    n = len(x)
    if n < 40:
        return None
    t20, t10, p10 = x[-n // 5:], x[-n // 10:], x[-n // 5:-n // 10]
    half = 0.5 * (max(t20) - min(t20))
    drift = abs(sum(t10) / len(t10) - sum(p10) / len(p10))
    ferz = None
    k = max(1, n // 50)                       # differences over blocks, less sensitive to round-off
    d = [abs(x[-1 - i * k] - x[-1 - (i + 1) * k]) for i in range(min(10, n // k - 2))]
    lam = [a / b for a, b in zip(d, d[1:]) if b > 0]
    if lam:
        la = sum(lam) / len(lam)
        if la < 0.98:
            ferz = d[0] / (1 - la)
    return dict(half_range_last20pct=half, drift_last10pct=drift, ferziger=ferz, U_it=max(half, drift, ferz or 0.0))


def evaluate(case, a):
    head, rows = table(case, "forceCoeffs", "coefficient.dat")
    if not rows:
        return dict(status="failed", notes="no force history", iterations=0), None
    ic = {k: head.index(k) - 1 for k in ("Cl", "Cd", "CmPitch")}
    its = sorted(rows)
    H = {k: [rows[i][ic[k]] for i in its] for k in ic}
    log = parse_logs(case)
    resn = {i: res_norm(v["res"]) for i, v in log.items() if "res" in v}
    st = json.load(open(f"{case}/conditions.json"))["start"]["type"] if os.path.exists(f"{case}/conditions.json") else "cold"
    ref = None
    for d in (glob.glob(f"{case}/0/uniform/pseudotimeState") if st != "cold" else []):
        m = re.search(r"firstResiduals\s+([^;]+);", open(d, "rb").read().decode("latin1"))
        v = [float(x) for x in re.findall(r"[-+0-9.]+(?:[eE][-+]?\d+)?", m.group(1))] if m else []
        ref = res_norm(v) if len(v) == 5 else None
    ri = sorted(resn)
    if ref is None and ri:
        ref = max(resn[i] for i in ri[:5])
    N, n = a.window, len(its)
    bad = any(not math.isfinite(v) for k in H for v in H[k][-5:])
    w = min(N, n)
    s = {k: stats(H[k][-w:]) for k in H}
    flat, drop = False, None
    if len(ri) > 20:
        tail = [math.log10(max(resn[i], 1e-300)) for i in ri[-min(N, len(ri)):]]
        h = len(tail) // 2
        flat = abs(sum(tail[:h]) / h - sum(tail[h:]) / (len(tail) - h)) < 0.1
        q = tail[-max(10, len(tail) // 10):]
        drop = math.log10(ref) - sum(q) / len(q)
    pct = lambda k: 100 * s[k][1] / max(abs(s[k][0]), 1e-12)
    rng = dict(CL_window_range=s["Cl"][1], CL_window_range_pct=pct("Cl"), CD_window_range_counts=1e4 * s["Cd"][1],
               CM_window_range=s["CmPitch"][1], CM_window_range_pct=pct("CmPitch"))
    forces_ok = n >= N and pct("Cl") <= a.cl_tol and 1e4 * s["Cd"][1] <= a.cd_tol and pct("CmPitch") <= a.cm_tol
    res_ok = drop is not None and (drop >= a.res_orders or flat)
    cyc = False
    if n >= 3 * N and not forces_ok:
        W = [{k: H[k][n - (j + 1) * N:n - j * N] for k in H} for j in range(3)]
        S = [{k: stats(x[k]) for k in x} for x in W]
        near = lambda k, tol: max(q[k][0] for q in S) - min(q[k][0] for q in S) <= tol
        rr = lambda k: max(q[k][1] for q in S) <= 2 * max(min(q[k][1] for q in S), 1e-30)
        cyc = (near("Cl", a.cl_tol / 100 * abs(s["Cl"][0])) and near("Cd", a.cd_tol * 1e-4)
               and near("CmPitch", a.cm_tol / 100 * abs(s["CmPitch"][0])) and rr("Cl") and rr("Cd")
               and all(crossings(x["Cl"]) >= 4 for x in W))
    if bad:
        status = "failed"
    elif forces_ok and res_ok:
        status = "converged"
    elif cyc:
        status = "limit_cycle"
    else:
        status = "not_converged"
    last = {k: H[k][-1] for k in H}
    lc = log[ri[-1]] if ri else {}
    conv = dict(status=status, residual_drop_orders=drop, residual_flat=flat, forces_ok=forces_ok, residual_ok=res_ok, **rng,
                criteria=dict(window=N, cl_tol_pct=a.cl_tol, cd_tol_counts=a.cd_tol, cm_tol_pct=a.cm_tol,
                              residual_orders=a.res_orders),
                iterative_uncertainty=dict(CL=iter_uncertainty(H["Cl"]), CD=iter_uncertainty(H["Cd"]),
                                           CMy=iter_uncertainty(H["CmPitch"])))
    d = dict(status=status, iterations=its[-1], convergence=conv,
             coefficients_last=dict(CL=last["Cl"], CD=last["Cd"], CMy=last["CmPitch"]),
             coefficients_window_mean=dict(CL=s["Cl"][0], CD=s["Cd"][0], CMy=s["CmPitch"][0], window=w),
             final_residuals=dict(zip(("rho", "rhoUx", "rhoUy", "rhoUz", "rhoE"), lc.get("res", []))), final_cfl=lc.get("cfl"),
             final_residual_nuTilda=lc.get("nut"), reference_residual=ref)
    # first iteration after which the criteria hold (evaluated afterwards, window by window)
    return d, dict(its=its, H=H, log=log, resn=resn)


def settle(x, its, tol):
    """First iteration after which x stays within +/- tol of its last value."""
    k = len(x)
    while k > 0 and abs(x[k - 1] - x[-1]) <= tol:
        k -= 1
    return its[min(k, len(x) - 1)]


def summary(a):
    case = a.case
    d, h = evaluate(case, a)
    cond = json.load(open(f"{case}/conditions.json")) if os.path.exists(f"{case}/conditions.json") else {}
    d = dict(case_id=cond.get("case_id"), suffix=cond.get("suffix"), grid_id=cond.get("grid_id"),
             n_cells=cond.get("n_cells"), start=cond.get("start"), **d)
    if h:
        L = h["log"]
        t = [(i, L[i]["clock"]) for i in sorted(L) if "clock" in L[i]]
        et = [(i, L[i]["t"]) for i in sorted(L) if "t" in L[i]]
        k = len(et) // 5
        if len(et) > 10 and et[-1][1] > et[k][1]:
            d["cpu_s_per_iteration_rank0"] = (et[-1][1] - et[k][1]) / (et[-1][0] - et[k][0])
        if len(t) > 10 and t[-1][1] > t[k][1]:
            d["wall_s_per_iteration"] = (t[-1][1] - t[k][1]) / (t[-1][0] - t[k][0])
        its, H = h["its"], h["H"]
        d["settled_at_iteration"] = {
            "CL_1pct": settle(H["Cl"], its, 0.01 * abs(H["Cl"][-1])),
            "CL_0.1pct": settle(H["Cl"], its, 0.001 * abs(H["Cl"][-1])),
            "CD_1count": settle(H["Cd"], its, 1e-4)}
        # pressure and viscous split from the forces object
        fh, fr = table(case, "forces", "force.dat")
        if fr and cond:
            r = cond["reference"]
            q = cond["condition"]["q_inf"] * r["S_ref"]
            f = fr[max(fr)]                    # total xyz, pressure xyz, viscous xyz
            dot = lambda v, e: sum(p * c for p, c in zip(v, e)) / q
            d["coefficients_last"].update(CDp=dot(f[3:6], r["drag_dir"]), CDv=dot(f[6:9], r["drag_dir"]),
                                          CLp=dot(f[3:6], r["lift_dir"]), CLv=dot(f[6:9], r["lift_dir"]))
        yp = table(case, "yPlus", "yPlus.dat")[1] or {}
        for f in sorted(glob.glob(f"{case}/postProcessing/yPlus/*/yPlus.dat"), key=lambda q: float(q.split("/")[-2])):
            for ln in open(f):
                v = ln.split()
                if len(v) == 5 and v[1] == "wing":
                    d["y_plus"] = dict(min=float(v[2]), max=float(v[3]), mean=float(v[4]),
                                       note="cell-centre distance; the first grid node is at twice this y+; mean over faces")
        with open(f"{case}/history.csv", "w", newline="\n") as f:
            f.write("iteration,res_rho,res_rhoUx,res_rhoUy,res_rhoUz,res_rhoE,res_nuTilda,cfl,CL,CD,CMy\n")
            for j, i in enumerate(its):
                v = L.get(i, {})
                r = v.get("res", [math.nan] * 5)
                f.write(",".join([str(i)] + [f"{x:.6g}" for x in r + [v.get("nut", math.nan), v.get("cfl", math.nan)]]
                                 + [f"{H[c][j]:.9g}" for c in ("Cl", "Cd", "CmPitch")]) + "\n")
    d["run"] = dict(cores=a.cores or cond.get("cores"), wall_time_s=a.wall, solver_exit_code=a.rc)
    if a.rc not in (None, 0):
        d["status"] = "failed"
        if "convergence" in d:
            d["convergence"]["status"] = "failed"
    p = f"{case}/stop_reason.txt"
    d["stop_reason"] = open(p).read().strip() if os.path.exists(p) else "iteration cap or solver end"
    with open(f"{case}/run_summary.json", "w", newline="\n") as f:
        json.dump(d, f, indent=1)
    c = d.get("coefficients_last", {})
    print(f"summary: {d['status']} it={d['iterations']} " + " ".join(f"{k}={v:.6f}" for k, v in c.items()))


def watch(a):
    t0 = time.time()
    start = None
    while not os.path.exists(f"{a.case}/SOLVER_DONE"):
        time.sleep(5)
        try:
            _, rows = table(a.case, "forceCoeffs", "coefficient.dat")
            why = None
            if a.max_seconds and time.time() - t0 > a.max_seconds:
                why = "time limit"
            if rows:
                if start is None:
                    start = max(rows)
                if max(rows) - start >= max(a.min_iter, a.window) or any(not math.isfinite(v) for v in rows[max(rows)][:4]):
                    d, _ = evaluate(a.case, a)
                    if d["status"] != "not_converged":
                        why = d["status"]
            if why:
                open(f"{a.case}/stop_reason.txt", "w").write(f"{why} at iteration {max(rows) if rows else 0}\n")
                open(f"{a.case}/STOP", "w").close()
                print("monitor: stop requested,", why, flush=True)
                return
        except (OSError, ValueError, IndexError) as e:   # files are being written; try again
            print("monitor: retry,", e, flush=True)


if __name__ == "__main__":
    args = P.parse_args()
    (watch if args.mode == "watch" else summary)(args)

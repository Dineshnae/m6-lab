#!/usr/bin/env python3
"""Watches one SU2 segment and stops it, then merges and summarises (standard library only; used by run_case.sh).

  monitor.py watch   <case> --launcher-pid P --cores N --max-seconds S --window ... : stop with SIGTERM (SU2 saves and exits)
  monitor.py finish  <case> --cores N --rc R --window ...                            : merge history, write run_summary.json
  monitor.py summary <case> --window ...                                             : label the stored run again, merge nothing

Two rules end a run early. converged: over the last window the ranges of CL, CD and CMy are within the tolerances.
limit_cycle: they are not, but the forces have stopped drifting and only oscillate (same definition as cfd/hisa/monitor.py).
status in run_summary.json: converged, limit_cycle, not_converged (can be continued) or failed (broke down).
"""
import argparse
import csv
import glob
import json
import math
import os
import re
import shutil
import signal
import time

COLS = ["iteration", "segment", "rms_rho", "rms_rhou", "rms_rhov", "rms_rhow", "rms_rhoe", "rms_nutilda",
        "CL", "CD", "CMy", "avg_cfl", "linsol_res", "nonphysical_points", "t_iter_s"]
SU2 = {"rms_rho": "rms[Rho]", "rms_rhou": "rms[RhoU]", "rms_rhov": "rms[RhoV]", "rms_rhow": "rms[RhoW]",
       "rms_rhoe": "rms[RhoE]", "rms_nutilda": "rms[nu]", "CL": "CL", "CD": "CD", "CMy": "CMy", "avg_cfl": "Avg CFL",
       "linsol_res": "LinSolRes", "nonphysical_points": "Nonphysical_Points", "t_iter_s": "Time(sec)"}


def read_su2_history(path):
    """Rows of SU2's history.csv as dicts with our names; an incomplete last line is ignored."""
    try:
        text = open(path).read()
    except FileNotFoundError:
        return []
    lines = text[:text.rfind("\n") + 1].splitlines()
    if len(lines) < 2:
        return []
    head = [h.strip().strip('"').strip() for h in lines[0].split(",")]
    ix = {k: head.index(v) for k, v in SU2.items()}      # index() takes the first of the two "Time(sec)" columns
    it = head.index("Inner_Iter")
    out = []
    for ln in lines[1:]:
        c = ln.split(",")
        if len(c) != len(head):
            continue
        r = {k: float(c[i]) for k, i in ix.items()}
        r["inner"] = int(c[it])
        out.append(r)
    return out


def read_full(case):
    p = os.path.join(case, "history_full.csv")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [{k: (int(v) if k in ("iteration", "segment") else float(v)) for k, v in r.items()} for r in csv.DictReader(f)]


def window(rows, n):
    """Range, mean and last value over the last n iterations, plus an estimate of what is still to come."""
    w = rows[-n:]
    out = {"iterations": len(w)}
    for k in ("CL", "CD", "CMy"):
        v = [r[k] for r in w]
        out[k] = {"range": max(v) - min(v), "mean": sum(v) / len(v), "last": v[-1]}
        # three block means -> geometric (Aitken) estimate of the remaining change; None if they do not contract
        if len(rows) >= 3 * n:
            m = [sum(r[k] for r in rows[-(j + 1) * n: len(rows) - j * n]) / n for j in (2, 1, 0)]
            d1, d2 = m[1] - m[0], m[2] - m[1]
            q = d2 / d1 if d1 else 0.0
            out[k]["remaining_estimate"] = d2 * q / (1 - q) if abs(q) < 0.95 else None
    out["CD_range_counts"] = out["CD"]["range"] * 1e4
    return out


def is_converged(rows, a):
    if len(rows) < max(a.window, a.min_iter):
        return False
    w = window(rows, a.window)
    return w["CL"]["range"] <= a.tol_cl and w["CD_range_counts"] <= a.tol_cd_counts and w["CMy"]["range"] <= a.tol_cm


RESTART_SKIP = 100      # after a restart SU2 begins at the lowest CFL number again; that moves CD by up to 1 count for about 100 iterations


def crossings(v):
    m = sum(v) / len(v)
    s = [x > m for x in v if x != m]
    return sum(p != q for p, q in zip(s, s[1:]))


def is_limit_cycle(rows, a):
    """Over three consecutive windows the means of CL, CD and CMy agree within the tolerances, the ranges of CL and CD stay
    within a factor of 2, and CL crosses its mean at least 4 times in every window. The first iterations after a restart
    are left out."""
    use, seg, k = [], None, 0
    for r in rows:
        if r["segment"] != seg:
            seg, k = r["segment"], 0
        if seg == 1 or k >= RESTART_SKIP:
            use.append(r)
        k += 1
    n = a.window
    if len(use) < 3 * n:
        return False
    w = [use[len(use) - (j + 1) * n: len(use) - j * n] for j in range(3)]
    for c, tol in (("CL", a.tol_cl), ("CD", a.tol_cd_counts * 1e-4), ("CMy", a.tol_cm)):
        m = [sum(r[c] for r in q) / n for q in w]
        if max(m) - min(m) > tol:
            return False
        g = [max(r[c] for r in q) - min(r[c] for r in q) for q in w]
        if c != "CMy" and max(g) > 2 * min(g):
            return False
    return all(crossings([r["CL"] for r in q]) >= 4 for q in w)


def finite(r):
    return all(math.isfinite(r[k]) for k in ("CL", "CD", "CMy", "rms_rho")) and abs(r["CL"]) < 10


def su2_pids(case):
    out = []
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            if open(f"/proc/{p}/comm").read().strip() == "SU2_CFD" and os.path.realpath(f"/proc/{p}/cwd") == case:
                out.append(int(p))
        except OSError:
            pass
    return out


def peak_rss_mb(pids):
    tot = 0
    for p in pids:
        try:
            tot += int(re.search(r"VmHWM:\s+(\d+)", open(f"/proc/{p}/status").read()).group(1))
        except (OSError, AttributeError):
            pass
    return tot / 1024


def breakdown(path):
    """Pressure and friction parts from forces_breakdown.dat."""
    out = {}
    try:
        for ln in open(path):
            m = re.match(r"Total (CL|CD|CMy):\s+(\S+) \| Pressure \(.*?\):\s+(\S+) \| Friction \(.*?\):\s+(\S+)", ln)
            if m:
                out[m[1]], out[m[1] + "p"], out[m[1] + "v"] = map(float, m.groups()[1:])
    except FileNotFoundError:
        pass
    return out if len(out) == 9 else {}


def watch(a):
    # A queue kill sends SIGTERM to every process of the job. This one goes on until SU2 has saved its files and ended.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    case = a.case
    t0 = time.time()
    done_rows = read_full(case)
    base = done_rows[-1]["iteration"] if done_rows else 0
    seg = done_rows[-1]["segment"] + 1 if done_rows else 1
    seen_ranks, peak, stop_sent, reason, last_bd, last_ck = 0, 0.0, None, None, 0.0, base
    hist, bdf, rst = (os.path.join(case, f) for f in ("history.csv", "forces_breakdown.dat", "restart_flow.dat"))
    split = os.path.join(case, "forces_split.csv")
    rst_state = None
    while os.path.exists(f"/proc/{a.launcher_pid}"):
        time.sleep(a.poll)
        pids = su2_pids(case)
        seen_ranks = max(seen_ranks, len(pids))
        peak = max(peak, peak_rss_mb(pids))
        rows = read_su2_history(hist)
        for r in rows:
            r["segment"] = seg
        n = base + len(rows)
        # pressure and friction parts, sampled each time SU2 writes its files
        try:
            mt = os.path.getmtime(bdf)
        except OSError:
            mt = 0.0
        if mt > max(last_bd, t0) and time.time() - mt > 0.5:
            b = breakdown(bdf)
            if b:
                new = not os.path.exists(split)
                with open(split, "a") as f:
                    if new:
                        f.write("iteration_approx,CL,CLp,CLv,CD,CDp,CDv,CMy,CMyp,CMyv\n")
                    f.write(f"{n}," + ",".join(f"{b[k]:.6f}" for k in ("CL", "CLp", "CLv", "CD", "CDp", "CDv", "CMy", "CMyp", "CMyv")) + "\n")
                last_bd = mt
        # keep two older restart files, about ck_every iterations apart, in case the run goes bad later
        if n - last_ck >= a.ck_every and os.path.exists(rst) and stop_sent is None:
            st = os.stat(rst)
            key = (st.st_mtime, st.st_size)
            if key == rst_state and st.st_mtime > t0:
                if os.path.exists(rst + ".old1"):
                    os.replace(rst + ".old1", rst + ".old2")
                shutil.copy2(rst, rst + ".old1")
                last_ck = n
            rst_state = key
        if stop_sent is None and rows:
            if not finite(rows[-1]):
                reason = "diverged"
            elif is_converged(done_rows + rows, a):
                reason = "converged"
            elif is_limit_cycle(done_rows + rows, a):
                reason = "limit_cycle"
            elif time.time() - t0 > a.max_seconds:
                reason = "time_limit"
            if reason:
                stop_sent = time.time()
                for p in pids:
                    os.kill(p, signal.SIGKILL if reason == "diverged" else signal.SIGTERM)
        elif stop_sent and time.time() - stop_sent > a.grace:
            for p in pids:
                os.kill(p, signal.SIGKILL)
            reason += "+killed"
    with open(os.path.join(case, "watch.json"), "w") as f:
        json.dump(dict(ranks_seen=seen_ranks, peak_rss_mb_sum=round(peak, 1), stop_reason=reason or "su2_ended",
                       wall_time_s=round(time.time() - t0, 1)), f)


def saved(rc, log):
    """SU2 wrote its files and ended by itself; also true after a SIGTERM."""
    return not rc and "Exit Success" in log


def merge(a, full, log):
    """Append the segment's history.csv to history_full.csv; returns all rows and the entry for run_summary.json."""
    case = a.case
    base = full[-1]["iteration"] if full else 0
    seg = full[-1]["segment"] + 1 if full else 1
    rows = read_su2_history(os.path.join(case, "history.csv"))
    if not saved(a.rc, log):       # only what the last restart file holds
        rows = rows[: (len(rows) // a.wrt_freq) * a.wrt_freq]
    p = os.path.join(case, "history_full.csv")
    if rows:
        new = not os.path.exists(p)
        with open(p, "a", newline="\n") as f:
            if new:
                f.write(",".join(COLS) + "\n")
            for i, r in enumerate(rows):
                r["iteration"], r["segment"] = base + i + 1, seg
                f.write(",".join(repr(r[c]) for c in COLS) + "\n")
    hist = os.path.join(case, "history.csv")
    if os.path.exists(hist):
        os.replace(hist, os.path.join(case, f"history_seg{seg:02d}.csv"))
    try:
        w = json.load(open(os.path.join(case, "watch.json")))
        os.remove(os.path.join(case, "watch.json"))
    except (OSError, ValueError):
        w = {}
    reason = w.get("stop_reason", "su2_ended")
    if "SU2 has diverged" in log:
        reason = "diverged"
    elif reason == "su2_ended" and saved(a.rc, log):
        reason = "terminated_from_outside" if "Interrupt signal received" in log else "iteration_cap"
    elif reason == "su2_ended":
        reason = "su2_error" if "Error Exit" in log else "killed"
    w["stop_reason"] = reason
    med = sorted(r["t_iter_s"] for r in rows)[len(rows) // 2] if rows else None
    return full + rows, dict(segment=seg, iterations=len(rows), rc=a.rc, cores=a.cores, median_s_per_iteration=med, scripts_sha256=a.scripts, **w)


def finish(a):
    case = a.case
    full = read_full(case)
    sp = os.path.join(case, "run_summary.json")
    segs = json.load(open(sp)).get("segments", []) if os.path.exists(sp) else []
    logs = sorted(glob.glob(os.path.join(case, "su2_seg*.log")))
    log = open(logs[-1], errors="replace").read() if logs else ""
    if a.mode == "finish":
        full, seg = merge(a, full, log)
        segs.append(seg)
    reason = segs[-1]["stop_reason"]
    clean = saved(segs[-1]["rc"], log)
    if not full or "diverged" in reason or reason == "su2_error" or not finite(full[-1]):
        status = "failed"
    elif clean and (reason == "converged" or is_converged(full, a)):    # the rule was met when the stop was sent, a few iterations ago
        status = "converged"
    elif clean and (reason == "limit_cycle" or is_limit_cycle(full, a)):
        status = "limit_cycle"
    else:
        status = "not_converged"
    out = dict(case_id=json.load(open(os.path.join(case, "case_meta.json")))["case_id"], status=status, last_stop_reason=reason,
               iterations=len(full), wall_time_s=round(sum(s.get("wall_time_s", 0) for s in segs), 1), cores=segs[-1]["cores"],
               peak_rss_mb_sum=max((s.get("peak_rss_mb_sum", 0) for s in segs), default=None),
               criterion=dict(window=a.window, tol_cl=a.tol_cl, tol_cd_counts=a.tol_cd_counts, tol_cm=a.tol_cm, min_iter=a.min_iter),
               segments=segs)
    if full:
        # the largest residual of the run is the reference: the first one is flattered by the uniform start
        out["residuals_log10"] = {}
        for k in ("rms_rho", "rms_rhoe", "rms_nutilda"):
            top = max(full, key=lambda r: r[k])
            out["residuals_log10"][k] = dict(first=full[0][k], peak=top[k], peak_iteration=top["iteration"], last=full[-1][k],
                                             drop_from_peak=top[k] - full[-1][k])
        out["force_window"] = window(full, a.window)
        out["nonphysical_points_last"] = full[-1]["nonphysical_points"]
        out["forces_breakdown_last"] = breakdown(os.path.join(case, "forces_breakdown.dat"))
    with open(sp, "w", newline="\n") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({k: out.get(k) for k in ("case_id", "status", "last_stop_reason", "iterations", "wall_time_s", "force_window")}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["watch", "finish", "summary"])
    ap.add_argument("case")
    ap.add_argument("--launcher-pid", type=int)
    ap.add_argument("--cores", type=int, default=0)
    ap.add_argument("--rc", type=int, help="exit code of the segment; leave it out if unknown")
    ap.add_argument("--scripts", help="fingerprint of the script folder, stored with the segment")
    ap.add_argument("--max-seconds", type=float, default=1e9)
    ap.add_argument("--window", type=int, default=500)
    ap.add_argument("--tol-cl", type=float, default=1e-4)
    ap.add_argument("--tol-cd-counts", type=float, default=0.1)
    ap.add_argument("--tol-cm", type=float, default=1e-4)
    ap.add_argument("--min-iter", type=int, default=1000)
    ap.add_argument("--ck-every", type=int, default=1000)
    ap.add_argument("--wrt-freq", type=int, default=250)
    ap.add_argument("--poll", type=float, default=2.0)
    ap.add_argument("--grace", type=float, default=300.0)
    args = ap.parse_args()
    args.case = os.path.realpath(args.case)
    watch(args) if args.mode == "watch" else finish(args)

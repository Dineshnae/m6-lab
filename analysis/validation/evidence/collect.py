"""Facts the validation report needs and no case record holds. Runs on a project machine, Python standard library only.

    python3 - frozen       model and schemes of the frozen solver copies, from their own case makers (machine 2)
    python3 - limiter      forces of SU2 with two limiters on g1 and g2 (machine 1)
    python3 - before-plan  runs of the wing from the solvers' shipped examples, with their times (machine 1)
    python3 - plate        files with the schemes and the turbulence model of the flat-plate cases (machine 1)
    python3 - lanes        end of every public campaign run, also of runs that broke down (both machines, CSV)

The script comes on standard input (see collect.sh) and prints its result. `frozen` writes two small case folders below
~/m6/runs/validation/tmp and deletes them; everything else only reads. `lanes` needs the case table after the script, behind
a line that starts with the marker below: only ids marked public there are printed.
"""
import csv
import datetime as dt
import glob
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

M6 = os.path.expanduser("~/m6")
RUNS = f"{M6}/runs"


def utc(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def tilde(p):
    return p.replace(os.path.expanduser("~"), "~")


# settings that change the path to the steady state only; m6lab.cli._same_setup leaves out the same ones
PATH = ("cfl", "relax", "linear_solver")
SCHEME_FILES = ("system/fvSchemes", "constant/turbulenceProperties")      # HiSA: every scheme and the turbulence model


def frozen():
    """What the frozen copies write for the NASA case on g1 with their default options."""
    out = {}
    os.makedirs(f"{RUNS}/validation/tmp", exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="frozen_", dir=f"{RUNS}/validation/tmp")
    try:
        for solver, folder, args, name in (
                ("hisa", "hisa_v1", ["--grid", "g1", "--mach", "0.84", "--alpha", "3.06", "--re", "14.6e6", "--tag", "nasa", "--out", tmp], "*/conditions.json"),
                ("su2", "su2_v1", ["--grid", "g1", "--tag", "nasa", "--out", f"{tmp}/su2"], "su2/case_meta.json")):
            d = f"{M6}/frozen/{folder}"
            subprocess.run([sys.executable, f"{d}/make_case.py", *args], check=True, stdout=subprocess.DEVNULL)
            p = glob.glob(f"{tmp}/{name}")[0]
            j = json.load(open(p))
            mark = subprocess.run("find . -type f | LC_ALL=C sort | xargs sha256sum | sha256sum", shell=True, cwd=d, check=True, capture_output=True, text=True)
            out[solver] = dict(folder=tilde(d), fingerprint=mark.stdout.split()[0], template_hash=j.get("template_hash") or j["provenance"]["template_hash"],
                               model=j["model"], numerics={k: v for k, v in j["numerics"].items() if not k.startswith(PATH)},
                               not_compared={k: v for k, v in j["numerics"].items() if k.startswith(PATH)},
                               files={f: sha(f"{os.path.dirname(p)}/{f}") for f in SCHEME_FILES} if solver == "hisa" else {})
    finally:
        shutil.rmtree(tmp)
    return dict(_doc="Set-up of the frozen solver copies: case made with their own case maker and default options. `not_compared` changes only the path to the steady state.",
                solvers=out)


def limiter():
    """SU2 with Van Albada (the production limiter) and with Venkatakrishnan-Wang, NASA case, on g1 and g2."""
    rows = []
    for g in ("g1", "g2"):
        r = {}
        for tag, name in (("nasa", "production"), ("sens", "other")):
            p = f"{RUNS}/dev_su2/cases/su2_{g}_m08400_a0306_{tag}/case.json"
            j = json.load(open(p))
            v = j["convergence"]
            r[name] = dict(case_id=j["case_id"], limiter=j["numerics"]["limiter"], status=v["status"], iterations=j["run"]["iterations"],
                           CL_window_range=v["CL_window_range"], CD_window_range_counts=v["CD_window_range_counts"], CM_window_range=v["CM_window_range"],
                           **{q: j["coefficients"][q] for q in ("CL", "CD", "CDp", "CDv", "CMy")},
                           template_hash=j["provenance"]["template_hash"],
                           file=tilde(p), sha256=sha(p))
        a, b = r["production"], r["other"]
        rows.append(dict(grid=g, **r, CL_percent=100 * (b["CL"] / a["CL"] - 1), CD_counts=1e4 * (b["CD"] - a["CD"])))
    return dict(_doc="Change of the SU2 result when the limiter is changed, from development runs on machine 1. Other limiter minus production limiter.", grids=rows)


def before_plan():
    """Runs of the wing made from the shipped examples of the solvers. The time of the plan is in docs/plan/validation_plan.sha256."""
    rows = []

    def add(what, log, start, iterations, cells, **kw):
        rows.append(dict(what=what, start_utc=utc(os.path.getmtime(start)), end_utc=utc(os.path.getmtime(log)), iterations=iterations, cells=cells,
                         file=tilde(log), sha256=sha(log), **kw))

    d = f"{RUNS}/su2_m6_inviscid_tutorial"
    text, cfg = open(f"{d}/su2.log").read(), open(f"{d}/inv_ONERAM6.cfg").read()
    get = lambda k: float(re.search(rf"^{k}\s*=\s*([-\d.]+)", cfg, re.M)[1])
    cells = re.search(r"(\d+) (?:interior )?volume elements", text) or re.search(r"(\d+) tetrahedra", text)
    head = [x.strip() for x in next(x for x in text.splitlines() if x.startswith("|") and "Inner_Iter" in x).strip("|").split("|")]
    last = [x.strip() for x in [x for x in text.splitlines() if re.match(r"\|\s*\d+\|", x)][-1].strip("|").split("|")]
    val = dict(zip(head, last))
    add("SU2 tutorial, inviscid", f"{d}/su2.log", f"{d}/inv_ONERAM6.cfg", int(val["Inner_Iter"]) + 1, int(cells[1]), solver="su2", mach=get("MACH_NUMBER"),
        alpha_deg=get("AOA"), forces="printed", CL=float(val["CL"]), CD=float(val["CD"]))
    logs = sorted(glob.glob(f"{RUNS}/bench/run_h_oneraM6*/log.run"), key=os.path.getmtime) + [f"{RUNS}/bench/hisa_oneraM6_full/log.run"]
    size = {r[0]: int(r[2]) for r in csv.reader(open(f"{RUNS}/bench/results.csv")) if len(r) > 3 and r[2].isdigit()}
    for p in logs:
        c = os.path.dirname(p)
        name, full = os.path.basename(c), c.endswith("_full")
        n = len(re.findall(r"^Time = ", open(p).read(), re.M))
        q = open(f"{c}/0.org/include/freestreamConditions").read()
        u = [float(x) for x in re.search(r"^U\s*\(\s*([^)]+)\)", q, re.M)[1].split()]
        speed, a = math.sqrt(sum(x * x for x in u)), math.sqrt(1.4 * 287.05 * float(re.search(r"^T\s+([\d.]+)", q, re.M)[1]))
        f = sorted(glob.glob(f"{c}/postProcessing/**/*oeff*.dat", recursive=True))
        kw = dict(forces="not computed", CL=None, CD=None)
        if f:
            lines = [x for x in open(f[0]).read().splitlines() if x.strip()]
            col, end = next(x for x in reversed(lines) if x.startswith("#")).lstrip("# ").split(), lines[-1].split()
            kw = dict(forces="written", CL=float(end[col.index("Cl")]), CD=float(end[col.index("Cd")]))
        add("HiSA example, run to its end" if full else "HiSA example, timing test" + (" on the refined grid" if "_ref_" in name else "") + f", processes: {name.rsplit('np', 1)[1]}",
            p, f"{c}/foamLog.db.res", n, size["h_oneraM6_ref" if "_ref_" in name else "h_oneraM6"], solver="hisa", mach=round(speed / a, 4),
            alpha_deg=round(math.degrees(math.atan2(u[1], u[0])), 3), **kw)
    return dict(_doc="Runs of the ONERA M6 wing made from the examples that ship with SU2 and HiSA. They use the grids of the examples, not the grids of this project.", runs=rows)


def plate():
    """The files with the schemes and the turbulence model of every flat-plate case. The result file of the plate names no flux."""
    rows = []
    for d in sorted(glob.glob(f"{RUNS}/dev_flatplate/t0_*/system/fvSchemes")):
        c = os.path.dirname(os.path.dirname(d))
        rows.append(dict(case=os.path.basename(c), flux=re.search(r"^\s*fluxScheme\s+(\S+?);", open(d).read(), re.M)[1],
                         template_sha256=json.load(open(f"{c}/case_settings.json"))["template_sha256"], files={f: sha(f"{c}/{f}") for f in SCHEME_FILES}))
    return dict(_doc="Scheme files of the flat-plate runs, from the case folders on machine 1. `files`: sha256, to compare with frozen_setup.json.", folder=f"{tilde(RUNS)}/dev_flatplate", cases=rows)


def whole_time(folder):
    """Wall time of a HiSA run over all its starts: the last ClockTime of every solver log. run_summary.json holds the time of the last start only."""
    t = []
    for p in glob.glob(f"{folder}/log.hisa.*"):
        with open(p, "rb") as f:
            f.seek(max(0, os.path.getsize(p) - 20000))
            m = re.findall(rb"ClockTime = ([\d.]+) s", f.read())
        t.append(float(m[-1]) if m else None)
    return None if not t or None in t else sum(t)


def lanes(table):
    """One row per attempt. A broken run is kept by campaign/prelane.py as <case>.failed<time>, a run without an end as <case>.partial<time>.
    The wall time covers all starts of a run that was continued. If the end of a run had a cause that its own log cannot know, the file
    stop_note.txt in its folder says it, and that text is shown instead of the note of the run script."""
    ids = {r["case_id"] for r in csv.DictReader(io.StringIO(table)) if (r.get("visibility") or "").strip().lower() == "public"}
    ids -= {r["case_id"] for r in csv.DictReader(io.StringIO(table)) if (r.get("visibility") or "").strip().lower() != "public"}
    rows = []
    for d in glob.glob(f"{RUNS}/campaign/*/"):
        name = os.path.basename(d.rstrip("/"))
        m = re.fullmatch(r"(.+?)(?:\.(failed|partial)(\d+))?", name)
        if m[1] not in ids:
            continue
        try:
            s = json.load(open(f"{d}/run_summary.json"))
        except (OSError, ValueError):
            s = {}
        w, t = (s.get("run") or {}).get("wall_time_s") or s.get("wall_time_s"), s.get("iterations")
        w = max(filter(None, (w, whole_time(d) if s else None)), default=None)
        end = int(m[3]) if m[3] else os.path.getmtime(f"{d}/run_summary.json") if s else None
        status = s.get("status") or ("interrupted" if m[2] == "partial" else "failed" if m[2] else "running")
        if m[2] == "failed" and status in ("converged", "limit_cycle", "not_converged"):
            status = "failed"
        note = str(s.get("stop_reason") or ("the run folder holds no summary of the run" if m[2] else ""))
        if m[2] and os.path.isfile(f"{d}/stop_note.txt"):
            note = open(f"{d}/stop_note.txt", encoding="utf-8").read()
        rows.append([m[1], status, t, None if w is None else round(w, 1), re.sub(r"\s+", " ", note).strip()[:200], utc(end) if end else ""])
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(["case_id", "status", "iterations", "wall_time_s", "notes", "finished_utc"])
    w.writerows(["" if x is None else x for x in r] for r in sorted(rows, key=lambda r: (r[0], r[5])))


what = sys.argv[1]
if what == "lanes":
    lanes(TABLE)                                             # noqa: F821  set by collect.sh
else:
    d = {"frozen": frozen, "limiter": limiter, "before-plan": before_plan, "plate": plate}[what]()
    doc = d.pop("_doc")
    print(json.dumps(dict(_doc=doc, made_by=f"analysis/validation/evidence/collect.py {what}", made_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **d), indent=1))

#!/usr/bin/env python3
"""Run the simulation campaign unattended on one machine. Python standard library only. See campaign/README.md.

  runner.py run --machine N [--cores 8] [--lanes 1] [--tables campaign/cases.csv[,private.csv]] [--dry-run]
  runner.py status
  runner.py redo <case_id>      forget a finished case, so that the runner does it again

The first table is public. Every row of a further table is treated as hidden. Hidden cases are written only below
~/m6/bench/hidden; public files and logs know them as "hidden h01", without condition, start source or result.
--root DIR (tests only) puts state, run folders, records and the hidden folder below DIR.
"""
import argparse
import csv
import datetime
import fcntl
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
M6 = os.path.expanduser("~/m6")
M6Q, LOGS = f"{M6}/bin/m6q", f"{M6}/logs"
FROZEN = f"{M6}/frozen/hisa_v1"                # read-only copy of cfd/hisa for production, PLAN.md section 5
HISA = FROZEN if os.path.isdir(FROZEN) else f"{REPO}/cfd/hisa"
GRIDS = f"{M6}/data/grids"
LENGTHS = {"root": 0.810491484086, "mac": 0.64607}
FAMILIES = (("g0", "g1", "g2", "g3", "g4"), ("s35_t1", "s35_t2", "s35_t3", "s35_r1"))     # coarse to fine
RE_SAME = 0.02            # "same Reynolds setting": same length and temperature, Re within 2 % (the tests differ by 1.7 %)
CFL_MAX_DEFAULT = 20.0    # make_case.py default, used only if no conditions.json tells the value
USABLE = ("converged", "limit_cycle", "not_converged")          # may serve as a start; failed never
FINAL = USABLE + ("failed",)
MAX_INTERRUPTIONS = 10
MIN_FREE_GB = 3
POLL = 10                 # s
SAVE_EVERY = 50           # the maker's write interval; other run lengths would end with a surface older than the forces
REQUIRED = ("case_id", "block", "priority", "machine", "solver", "grid", "mach", "alpha_deg", "re", "re_length", "t_inf",
            "tag", "cores", "start", "max_iter", "max_seconds", "visibility", "enabled")
RESULT_COLS = ["case_id", "block", "machine", "solver", "grid", "mach", "alpha_deg", "re", "re_length", "start_planned",
               "start_used", "start_source", "status", "iterations", "wall_time_s", "cores", "CL", "CD", "CMy", "CDp", "CDv",
               "CL_window_mean", "CD_window_mean", "CMy_window_mean", "CL_window_range", "CD_window_range_counts",
               "CM_window_range", "residual_drop_orders", "y_plus_mean", "y_plus_max", "stop_reason", "runs", "cold_retries",
               "interruptions", "post", "finished_utc", "notes"]


# ---------------------------------------------------------------- adapter to the HiSA tools in cfd/hisa
def hisa_commands(row, start, src, out, cores, extra_make=()):
    """(argv of the case maker, function case -> shell text of the run). The only place that knows their options."""
    make = ["python3", f"{HISA}/make_case.py", "--grid", row["grid"], "--mach", row["mach"], "--alpha", row["alpha_deg"],
            "--re", row["re"], "--re-length", row["re_length"], "--T-inf", row["t_inf"], "--tag", row["tag"],
            "--cores", str(cores), "--max-iter", row["max_iter"], "--start", start, "--out", out]
    if src:
        make += ["--from", src]
    opts = shlex.split(row.get("make_args") or "")
    if extra_make:                                # a retry goes back to the frozen pseudo-time settings
        opts = shlex.split(re.sub(r"--cfl-(init|max|start)[= ]+\S+", "", row.get("make_args") or ""))
    make += opts + list(extra_make)

    def run(limits):
        # the runner changes into the case folder first, so the process list shows no hidden case name
        a = ["bash", f"{HISA}/run_case.sh", ".", "--cores", str(cores), "--max-iter", str(SAVE_EVERY * math.ceil(float(limits["max_iter"]) / SAVE_EVERY)),
             "--max-seconds", str(int(float(limits["max_seconds"])))]
        return shlex.join(a + shlex.split(limits.get("run_args") or ""))
    return make, run


# ---------------------------------------------------------------- small helpers
def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", newline="") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def boot_id():
    try:
        return open("/proc/sys/kernel/random/boot_id").read().strip()
    except OSError:
        return "?"


def booted():
    try:
        return time.time() - float(open("/proc/uptime").read().split()[0]) - 5
    except (OSError, ValueError):
        return 0


def re_len(x):
    return LENGTHS.get(x) or float(x)


def time_dirs(case):
    try:
        t = [d for d in os.listdir(case) if re.fullmatch(r"\d+(\.\d+)?", d) and float(d) > 0]
    except OSError:
        return []
    return sorted(t, key=float)


def last_forces(case):
    """(iteration, {CL, CD, CMy}) from the newest force file, or None."""
    d = f"{case}/postProcessing/forceCoeffs"
    try:
        f = f"{d}/{max(os.listdir(d), key=float)}/coefficient.dat"
        with open(f, "rb") as h:
            head = next(ln for ln in h.read(4096).decode().splitlines() if ln.startswith("# Time"))[1:].split()
            h.seek(max(0, os.path.getsize(f) - 2000))
            ln = h.read().decode(errors="replace").rsplit("\n", 2)[-2].split()
        v = dict(zip(head, map(float, ln)))
        return int(v["Time"]), dict(CL=v["Cl"], CD=v["Cd"], CMy=v["CmPitch"])
    except (OSError, ValueError, StopIteration, IndexError, KeyError):
        return None


def finite(d):
    return bool(d) and all(isinstance(d.get(k), (int, float)) and math.isfinite(d[k]) for k in ("CL", "CD", "CMy"))


# ---------------------------------------------------------------- choice of the start
def choose_start(row, pool):
    """(type, source or None, reason). pool: usable finished cases, dicts with the row fields. Sources must be on the grid
    family of the row. The caller leaves hidden cases out of the pool of a public case."""
    m, a = float(row["mach"]), float(row["alpha_deg"])
    fam = next((f for f in FAMILIES if row["grid"] in f), (row["grid"],))

    def same_re(c):
        return (abs(re_len(c["re_length"]) - re_len(row["re_length"])) < 1e-6
                and abs(float(c["re"]) / float(row["re"]) - 1) <= RE_SAME and abs(float(c["t_inf"]) - float(row["t_inf"])) < 0.5)

    want, why = row["start"], "as planned"
    if want == "cold":
        return "cold", None, why
    if want == "nearest":
        near = [(math.hypot((float(c["mach"]) - m) / 0.22, (float(c["alpha_deg"]) - a) / 6.0), i, c)
                for i, c in enumerate(pool) if c["grid"] == row["grid"] and c["case_id"] != row["case_id"] and same_re(c)]
        if near:
            d, _, c = min(near)
            return "warm", c, f"nearest finished case, scaled distance {d:.3f}"
        why = "no finished case on this grid with this Reynolds setting"
    else:
        c = next((c for c in pool if c["case_id"] == row["start_from"]), None)
        if c and want == "warm" and c["grid"] != row["grid"]:
            why = "planned source is on another grid"
        elif c:
            return want, c, why
        else:
            why = "planned source not finished on this machine or failed"
    if row["grid"] in fam:
        for g in reversed(fam[:fam.index(row["grid"])]):
            for c in pool:
                if c["grid"] == g and same_re(c) and abs(float(c["mach"]) - m) < 1e-6 and abs(float(c["alpha_deg"]) - a) < 1e-6:
                    return "mapped", c, "fallback: " + why
    return "cold", None, "fallback: " + why


# ---------------------------------------------------------------- the runner
class Runner:
    def __init__(self, root):
        if root:
            root = os.path.abspath(os.path.expanduser(root))
            self.home, self.runs, self.rec, self.hid = f"{root}/campaign", f"{root}/runs", f"{root}/cases", f"{root}/hidden"
            self.prefix = "camptest"
        else:
            self.home, self.runs, self.rec, self.hid = f"{M6}/campaign", f"{M6}/runs/campaign", f"{REPO}/data/cases", \
                f"{M6}/bench/hidden"
            self.prefix = "camp"
        self.stop_file = f"{self.home}/STOP"
        self.files = {"public": f"{self.home}/state.json", "hidden": f"{self.hid}/state_hidden.json"}
        self.state = {v: read_json(p) or dict(cases={}) for v, p in self.files.items()}
        self.said, self.active = set(), set()     # active: case ids that a lane of this process is driving
        self.lock = threading.RLock()
        self.rows = []                            # the tables as last read
        self.quiet = False

    # -- log
    def log(self, msg):
        line = f"{now()} {msg}"
        if self.quiet:
            return
        print(line, flush=True)
        try:
            with open(f"{self.home}/runner.log", "a") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def once(self, msg):
        if msg not in self.said:
            self.said.add(msg)
            self.log(msg)

    def name(self, c):
        return f"hidden {c['label']}" if c["vis"] == "hidden" else c["case_id"]

    def detail(self, c, msg):
        """Text that may contain conditions, sources or results: the log for a public case, a private file for a hidden one."""
        if c["vis"] == "hidden":
            with open(f"{self.hid}/runner_hidden.log", "a") as f:
                f.write(f"{now()} {c['label']} {c['case_id']}: {msg}\n")
        else:
            self.log(f"{c['case_id']}: {msg}")

    # -- state
    def save(self, vis):
        if self.quiet:
            return
        if vis == "hidden":
            os.makedirs(self.hid, mode=0o700, exist_ok=True)
        with self.lock:
            for k in range(50):
                try:
                    text = json.dumps(self.state[vis], indent=1)
                    break
                except RuntimeError:              # another lane added a key at this moment
                    if k == 49:
                        raise
                    time.sleep(0.05)
            write_atomic(self.files[vis], text)

    def cases(self, vis=None):
        return [c for v in ("public", "hidden") if vis in (None, v) for c in self.state[v]["cases"].values()]

    def find(self, cid):
        return next((c for c in self.cases() if c["case_id"] == cid), None)

    def folder(self, c):
        if c.get("dir"):                          # adopted folder of prelane.py, named by row number
            return c["dir"]
        return f"{self.hid}/runs/{c['case_id']}" if c["vis"] == "hidden" else f"{self.runs}/{c['case_id']}"

    def record(self, c):
        return f"{self.hid}/cases/{c['case_id']}" if c["vis"] == "hidden" else f"{self.rec}/{c['case_id']}"

    def write_results(self, vis):
        with self.lock:
            self._write_results(vis)

    def _write_results(self, vis):
        path = f"{self.hid}/results_hidden.csv" if vis == "hidden" else f"{self.home}/results.csv"
        rows = [c["result"] for c in self.cases(vis) if c.get("result")]
        if vis == "hidden" and not rows:
            return
        lines = []

        class W:
            write = staticmethod(lines.append)
        w = csv.DictWriter(W, RESULT_COLS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["finished_utc"]))
        write_atomic(path, "".join(lines))

    # -- tables
    def read_table(self, path):
        """Text of a table that is not being written at this moment (a push replaces the file in place)."""
        for k in range(20):
            try:
                a = os.stat(path)
                with open(path, newline="", encoding="utf-8-sig") as f:
                    text = f.read()
                if time.time() - a.st_mtime < 3:
                    time.sleep(1)
                b = os.stat(path)
                if (a.st_mtime_ns, a.st_size, a.st_ino) == (b.st_mtime_ns, b.st_size, b.st_ino) and (text.endswith("\n") or k > 5):
                    return text
            except OSError:
                pass
            time.sleep(1)
        return None

    def read_rows(self, tables):
        rows, seen = [], set()
        for k, path in enumerate(tables):
            text = self.read_table(path)
            if text is None:
                self.once(f"cannot read table {k + 1} ({path}); waiting for it")
                return None
            table = csv.DictReader(text.splitlines())
            lack = [q for q in REQUIRED if q not in (table.fieldnames or [])]
            if lack:                              # a broken file must not look like an empty campaign
                self.once(f"table {k + 1} lacks the columns {', '.join(lack)}; waiting for a good one")
                return None
            for n, r in enumerate(table, 2):
                where = f"table {k + 1} row {n}"
                try:
                    if None in r:
                        raise ValueError("too many fields")
                    r = {a: (b or "").strip() for a, b in r.items()}
                    miss = [q for q in REQUIRED if not r.get(q)]
                    if miss:
                        raise ValueError("empty: " + ", ".join(miss))
                    r["prio"], r["on"] = int(r["priority"]), int(r["enabled"])
                    for q in ("mach", "alpha_deg", "re", "t_inf", "max_iter", "max_seconds"):
                        if not math.isfinite(float(r[q])):
                            raise ValueError(q + " is not finite")
                    int(r["cores"]), re_len(r["re_length"])
                    al = round(float(r["alpha_deg"]) * 100)
                    want = f"{r['solver']}_{r['grid']}_m{round(float(r['mach']) * 10000):05d}_a{'-' if al < 0 else ''}{abs(al):04d}_{r['tag']}"
                    if r["case_id"] != want:
                        raise ValueError("case_id does not match solver, grid, mach, alpha_deg, tag")
                    for q, ok in (("machine", ("1", "2", "any")), ("start", ("cold", "warm", "mapped", "nearest")),
                                  ("visibility", ("public", "hidden")), ("solver", ("hisa", "su2"))):
                        if r[q] not in ok:
                            raise ValueError(f"{q} is not one of {ok}")
                    if r["start"] in ("warm", "mapped") and not r.get("start_from"):
                        raise ValueError("start_from is empty")
                    shlex.split(r.get("make_args") or ""), shlex.split(r.get("run_args") or ""), shlex.split(r.get("post_args") or "")
                except (ValueError, TypeError, AttributeError) as e:
                    self.once(f"skipped {where}: malformed ({e if k == 0 else 'private row, reason not shown'})")
                    continue
                if k > 0:
                    r["visibility"], r["private_row"] = "hidden", n - 1
                if r["case_id"] in seen:
                    self.once(f"skipped {where}: case_id appears twice")
                    continue
                seen.add(r["case_id"])
                rows.append(r)
        self.rows = sorted(rows, key=lambda r: r["prio"])
        return self.rows

    def todo(self, rows, machine):
        out = []
        for r in rows:
            c = self.find(r["case_id"])
            if not r["on"] or r["machine"] not in (str(machine), "any") or (c and c["status"] in FINAL + ("running",)):
                continue
            if r["solver"] != "hisa":
                self.once(f"skipped priority {r['prio']} (block {r['block']}): the runner has no {r['solver']} support")
                continue
            out.append(r)
        # folders that somebody else (prelane.py) began or finished come first: they are sources for the others
        return sorted(out, key=lambda r: not (self.find(r["case_id"]) is None and self.foreign(r)))

    def foreign(self, row):
        """Existing run folder of a row, or None. prelane.py names the folders of the private table h01, h02, ... by row."""
        d = self.folder(dict(vis=row["visibility"], case_id=row["case_id"]))
        names = [d] + ([f"{self.hid}/runs/h{row['private_row']:02d}"] if row.get("private_row") else [])
        return next((x for x in names if os.path.exists(f"{x}/conditions.json")), None)

    def pool(self, vis):
        """Usable start sources that are on this machine. A public case never starts from a hidden one: its record names its source.
        A converged run folder of a table row counts too when this runner did not make it (copied from the other machine)."""
        has = lambda c: any(os.path.exists(f"{self.folder(c)}/{t}/U") for t in time_dirs(self.folder(c))[-1:])
        out = [dict(c["row"], case_id=c["case_id"], path=self.folder(c)) for c in self.cases()
               if c["status"] in USABLE and (vis == "hidden" or c["vis"] == "public") and has(c)]
        for r in self.rows:
            c = dict(vis=r["visibility"], case_id=r["case_id"], dir=self.foreign(r))
            if (vis == "hidden" or c["vis"] == "public") and not self.find(r["case_id"]) and c["dir"] and has(c):
                s = read_json(f"{self.folder(c)}/run_summary.json") or {}
                if s.get("status") in ("converged", "limit_cycle") and finite(s.get("coefficients_last")):
                    out.append(dict(r, path=self.folder(c)))
        return out

    # -- one case
    def begin(self, row):
        vis = row["visibility"]
        c = self.state[vis]["cases"].get(row["case_id"])
        if not c:
            c = dict(case_id=row["case_id"], vis=vis, status="new", phase="make", runs=[], jobs=0, continued=0, cold_retries=0,
                     interruptions=0, errors=0, notes=[], started_utc=now())
            if vis == "hidden":
                n = 1 + max([int(q["label"][1:]) for q in self.cases("hidden") if q["label"][0] == "h"] or [0])
                c["label"] = f"p{row['private_row']:02d}" if row.get("private_row") else f"h{n:02d}"
            c["dir"] = self.foreign(row)
            self.state[vis]["cases"][row["case_id"]] = c
        c["row"] = {k: v for k, v in row.items() if k not in ("prio", "on")}
        c["status"] = "running"
        self.save(vis)
        return c

    def set_aside(self, c, tag, keep_fields=False):
        """Rename the run folder and drop its fields unless told otherwise; the logs stay."""
        d = self.folder(c)
        if os.path.isdir(d):
            k = 1
            while os.path.exists(f"{d}.{tag}{k}"):
                k += 1
            os.rename(d, f"{d}.{tag}{k}")
            for t in [] if keep_fields else os.listdir(f"{d}.{tag}{k}"):
                if t.startswith("processor") or t == "0.bc" or re.fullmatch(r"\d+(\.\d+)?", t):
                    shutil.rmtree(f"{d}.{tag}{k}/{t}", ignore_errors=True)

    def make(self, c):
        row, d = c["row"], self.folder(c)
        if os.path.exists(f"{d}/conditions.json") and not c.get("made"):
            if self.adopt(c):
                return
            self.set_aside(c, "old", keep_fields=True)        # another condition under the same name: never delete it
        elif os.path.isdir(d) and not c.get("dir"):
            shutil.rmtree(d)                      # a half-made case (conditions.json is written last)
        c.update(made=True, dir=None)
        d = self.folder(c)
        self.save(c["vis"])
        extra = []
        if c["cold_retries"]:
            typ, src, why = "cold", None, "retry after a failed run"
            extra = ["--cfl-max", f"{c['retry_cfl_max']:g}"]
        elif c.get("no_map"):
            typ, src, why = "cold", None, "fallback: index mapping failed"
        else:
            typ, src, why = choose_start(row, self.pool(c["vis"]))
        c["start"] = dict(planned=row["start"], used=typ, source=src["case_id"] if src else "", reason=why)
        out = os.path.dirname(d)
        os.makedirs(out, exist_ok=True)
        argv, _ = hisa_commands(row, typ, src["path"] if src else None, out, self.cores(row), extra)
        self.log(f"{self.name(c)}: block {row['block']}, grid {row['grid']}, start {typ}"
                 + (" (planned nearest)" if row["start"] == "nearest" else ""))
        self.detail(c, f"start {typ} from {c['start']['source'] or 'free stream'}: {why}")
        p = subprocess.run(argv, capture_output=True, text=True, timeout=1800)
        if p.returncode:
            msg = (p.stderr.strip().splitlines() or ["no message"])[-1][:300]
            return self.crashed(c, f"case maker exit {p.returncode}: {msg}")
        if not os.path.exists(f"{d}/conditions.json"):
            return self.crashed(c, f"case maker did not create the expected folder {c['case_id']}")
        if typ == "mapped":                       # by grid index, never with mapFields: PLAN.md section 5, 19:42 IST
            p = subprocess.run([f"{M6}/venv/bin/python", f"{REPO}/campaign/index_map.py", d], capture_output=True, text=True, timeout=1800)
            with open(f"{d}/log.index_map", "w") as f:
                f.write(p.stdout + p.stderr)
            if p.returncode:
                shutil.rmtree(d)
                c["no_map"] = True
                msg = "index mapping failed, started cold: " + (p.stderr.strip().splitlines() or ["no message"])[-1][:200]
                self.detail(c, msg)
                c["notes"].append(msg)
                return
        c["phase"] = "submit"
        self.save(c["vis"])

    def adopt(self, c):
        """Take over a run folder that this state file does not know: made by campaign/prelane.py, or the state was lost."""
        cid, d, row = c["case_id"], self.folder(c), c["row"]
        cond = (read_json(f"{d}/conditions.json") or {})
        q = cond.get("condition") or {}
        try:
            same = (abs(q["mach"] - float(row["mach"])) < 1e-6 and abs(q["alpha_deg"] - float(row["alpha_deg"])) < 1e-6
                    and abs(q["re"] / q["re_length_m"] / (float(row["re"]) / re_len(row["re_length"])) - 1) < 1e-4
                    and abs(q["T_inf"] - float(row["t_inf"])) < 1e-6 and cond.get("grid_id") == row["grid"])
        except (KeyError, TypeError):
            same = False
        if not same:
            self.detail(c, "the existing run folder is at another condition; it is renamed, not used")
            return False
        p, st = read_json(f"{d}/prelane.json") or {}, cond.get("start") or {}
        c["start"] = dict(planned=row["start"], used=p.get("used") or st.get("type"), source=p.get("source") or st.get("from") or "",
                          reason=p.get("reason") or "as recorded in the run folder")
        c["made"] = True
        c["notes"].append("run folder adopted")
        jobs = sorted(re.sub(r"\.tsp$", "", f) for f in os.listdir(LOGS) if re.fullmatch(rf"(pre|{self.prefix}_m\d)_({re.escape(cid)}|{os.path.basename(d)})_\d+\.tsp", f))
        # every continuation first renames the earlier run_summary.json
        c["continued"] = int(os.path.exists(f"{d}/run_summary.prev.json"))
        c["cold_retries"] = int("broke down" in p.get("reason", ""))
        if p.get("make_args"):
            c["notes"].append("case maker options: " + p["make_args"])
        for j in jobs:
            if os.path.getmtime(f"{LOGS}/{j}.tsp") < booted():
                continue                          # from before a machine restart
            c.update(job=j, boot=boot_id())
            if self.job_state(c) == "alive":
                c["phase"] = "wait"
                c["continued"] |= int(os.path.exists(f"{d}/run_summary.json"))
                self.save(c["vis"])
                self.log(f"{self.name(c)}: adopted while its job is in the queue")
                self.detail(c, f"adopted job {j}")
                return True
        s, old = read_json(f"{d}/run_summary.json"), read_json(f"{d}/run_summary.prev.json")
        c["wall_time_s"] = sum(((x or {}).get("run") or {}).get("wall_time_s") or 0 for x in (s, old))
        status = (s or {}).get("status")
        c["runs"] += [dict(job="adopted", status=x.get("status"), iterations=x.get("iterations"),
                           wall_time_s=(x.get("run") or {}).get("wall_time_s")) for x in (old, s) if x]
        self.log(f"{self.name(c)}: adopted, status {status or 'unfinished'}")
        if status in USABLE and finite(s.get("coefficients_last")) and (status != "not_converged" or c["continued"]):
            c.update(phase="post", outcome=status)
        elif status == "not_converged":
            c.update(continued=1, phase="submit")
        elif status:
            self.crashed(c, f"adopted run has status {status}")
        else:
            c.update(phase="submit", lost=True)
        self.save(c["vis"])
        return True

    def cores(self, row):
        return max(1, min(int(row["cores"]), self.max_cores))

    def submit(self, c):
        row, d, hidden = c["row"], self.folder(c), c["vis"] == "hidden"
        c["jobs"] += 1
        lost = bool(c.get("lost"))
        c["job"] = job = f"{self.prefix}_m{self.machine}_{c['label'] if hidden else c['case_id']}_{c['jobs']}"
        _, run = hisa_commands(row, "cold", None, "", self.cores(row))
        body = "\n".join([f"cd {shlex.quote(d)} || exit 97",
                          "[ -f run_summary.json ] && mv -f run_summary.json run_summary.prev.json",
                          f"bash {shlex.quote(HERE)}/salvage.sh ." if lost else ":",
                          run(row)]) + "\n"
        if hidden:
            os.makedirs(f"{self.hid}/jobs", mode=0o700, exist_ok=True)
            write_atomic(f"{self.hid}/jobs/{job}.sh", body)
            body = f"bash {self.hid}/jobs/{job}.sh > {self.hid}/jobs/{job}.log 2>&1\n"
        for e in ("done", "tsp", "pid", "log"):
            if os.path.exists(f"{LOGS}/{job}.{e}"):
                os.remove(f"{LOGS}/{job}.{e}")
        c.update(phase="submitting", boot=boot_id(), submitted_utc=now(), lost=False)
        self.save(c["vis"])
        self.fix_slots()
        p = subprocess.run([M6Q, "submit", job, str(self.cores(row))], input=body, text=True, capture_output=True, timeout=300)
        if p.returncode:                          # not the fault of the case: keep trying
            c.update(phase="submit", lost=lost)
            self.save(c["vis"])
            self.log(f"{self.name(c)}: the queue refused the job ({(p.stderr or p.stdout).strip()[:200]}); next try in 2 minutes")
            time.sleep(120)
            return
        c["phase"] = "wait"
        self.save(c["vis"])
        self.log(f"{self.name(c)}: queued as {job}, {self.cores(row)} cores, limits {row['max_iter']} iterations / {row['max_seconds']} s")

    def fix_slots(self):
        """After a machine restart task-spooler comes back with 1 slot; the project's queue has one slot per core."""
        try:
            n = int(subprocess.run(["tsp", "-S"], capture_output=True, text=True, timeout=30).stdout)
            if n == 1 and os.cpu_count() > 1:
                subprocess.run(["tsp", "-S", str(os.cpu_count())], timeout=30)
                self.log(f"queue had 1 slot (machine restarted?), set to {os.cpu_count()}")
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            self.log(f"cannot check the queue slots: {e}")

    def job_state(self, c):
        """finished, alive or lost (machine restarted, or the job was killed or removed)."""
        f = f"{LOGS}/{c['job']}"
        if os.path.exists(f + ".done"):
            return "finished"
        if c.get("boot") != boot_id():
            return "lost"
        try:
            s = subprocess.run([M6Q, "state", c["job"]], capture_output=True, text=True, timeout=60).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return "alive"                        # the queue does not answer now; ask again later
        ok = s in ("QUEUED", "RUNNING")
        if s == "RUNNING" and os.path.exists(f + ".pid"):
            try:
                os.kill(int(open(f + ".pid").read()), 0)
            except ProcessLookupError:
                ok = False
            except (OSError, ValueError):
                pass
        if not ok:
            time.sleep(3)
            return "finished" if os.path.exists(f + ".done") else "lost"
        return "alive"

    def wait(self, c):
        t = 0
        while True:
            s = self.job_state(c)
            if s != "alive":
                break
            time.sleep(min(POLL, 2 + t))
            t += 1
        if s == "lost":
            c["interruptions"] += 1
            c.update(lost=True, phase="submit", status="interrupted")
            self.log(f"{self.name(c)}: job {c['job']} was cut off (machine restart, or killed by hand); "
                     "it continues from its last saved solution when it is picked again")
            if c["interruptions"] > MAX_INTERRUPTIONS:
                return self.finish(c, "failed", f"interrupted {c['interruptions']} times")
            self.save(c["vis"])
            return
        try:
            rc = int(open(f"{LOGS}/{c['job']}.done").read())
        except (OSError, ValueError):
            rc = -1
        s = read_json(f"{self.folder(c)}/run_summary.json")
        run = dict(job=c["job"], submitted_utc=c.get("submitted_utc"), finished_utc=now(), exit=rc)
        c["runs"].append(run)
        if not s:
            return self.crashed(c, f"run ended with exit {rc} and no run_summary.json")
        w = (s.get("run") or {}).get("wall_time_s")
        run.update(status=s.get("status"), iterations=s.get("iterations"), wall_time_s=w, stop_reason=s.get("stop_reason"))
        c["wall_time_s"] = c.get("wall_time_s", 0) + (w or 0)
        co = s.get("coefficients_last")
        self.log(f"{self.name(c)}: run {len(c['runs'])} ended {s.get('status')} at iteration {s.get('iterations')}, {w or 0:.0f} s")
        if rc or s.get("status") not in USABLE or not finite(co):
            return self.crashed(c, f"solver exit {rc}, status {s.get('status')}, coefficients {'finite' if finite(co) else 'missing or not finite'}")
        self.detail(c, "CL {CL:.5f} CD {CD:.6f} CMy {CMy:.5f}".format(**co))
        if s["status"] == "not_converged" and not c["continued"]:
            c.update(continued=1, phase="submit")
            self.save(c["vis"])
            self.log(f"{self.name(c)}: not converged at its limit ({s.get('stop_reason')}); continued once")
            return
        c.update(phase="post", outcome=s["status"])
        self.save(c["vis"])

    def crashed(self, c, why):
        self.detail(c, f"FAILED RUN: {why}")
        c["notes"].append(why)
        if c["vis"] == "hidden":
            self.log(f"{self.name(c)}: run failed (reason in the private log)")
        if c["cold_retries"]:
            return self.finish(c, "failed", "")
        cfl = ((read_json(f"{self.folder(c)}/conditions.json") or {}).get("numerics") or {}).get("cfl_max")
        if not cfl:
            m = re.search(r"--cfl-max[= ]+([0-9.eE+-]+)", c["row"].get("make_args") or "")
            cfl = float(m.group(1)) if m else CFL_MAX_DEFAULT
        cfl = CFL_MAX_DEFAULT if cfl > CFL_MAX_DEFAULT else cfl / 2        # frozen settings first, if the row had faster ones
        self.set_aside(c, "failed")
        c.update(cold_retries=1, continued=0, made=False, phase="make", retry_cfl_max=cfl, lost=False)
        c["notes"].append(f"retried cold with cfl_max {cfl:g}")
        self.log(f"{self.name(c)}: one retry from a cold start with cfl_max {cfl:g}")
        self.save(c["vis"])

    def post(self, c):
        """m6lab record. A failure here does not change the solver status; it is tried again at the next runner start."""
        cid, d, out = c["case_id"], self.folder(c), self.record(c)
        tmp = f"{out}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        exp = next((p for p in (f"{REPO}/data/exp/agard_ar138_m6.csv", f"{REPO}/data/interim/agard_check/prelim.csv",
                                f"{REPO}/data/raw/exp_nasa_tmr/case_2308.dat") if os.path.exists(p)), None)
        grid = f"{GRIDS}/{c['row']['grid']}/surface.npz"
        try:
            if not exp:
                raise RuntimeError("no tunnel file for the tap positions in the repo folder")
            if not os.path.exists(grid):
                raise RuntimeError(f"{grid} is missing")
            argv = [f"{M6}/venv/bin/m6lab", "case", "--case-dir", d, "--exp", exp, "--grid", grid, "--out", tmp,
                    "--case-id", cid]            # a run folder may carry a suffix that the table does not have
            argv += shlex.split(c["row"].get("post_args") or "")
            py = f"{M6}/venv/bin/python"
            alias = None
            if subprocess.run([py, "-c", "import sys; from m6lab import io; io.parse_case_id(sys.argv[1])", cid],
                              capture_output=True, timeout=300).returncode:
                # m6lab's id pattern has no underscore in the grid name (s35_t1): use an alias and put the real id back
                alias = cid.replace(c["row"]["grid"], c["row"]["grid"].replace("_", ""), 1)
                argv[-1 - len(shlex.split(c["row"].get("post_args") or ""))] = alias
            p = subprocess.run(argv, capture_output=True, text=True, timeout=1800, env=dict(os.environ, OMP_NUM_THREADS="1"))
            if p.returncode:
                raise RuntimeError("m6lab: " + (p.stderr.strip().splitlines() or ["no message"])[-1][:300])
            j = read_json(f"{tmp}/case.json")
            if alias:
                j["case_id"] = cid
                write_atomic(f"{tmp}/case.json", json.dumps(j, indent=1))
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            os.rename(tmp, out)
            sc = j.get("solver_coefficients") or {}
            dif = {k: j["coefficients"][k] - sc[k] for k in ("CL", "CD", "CMy") if sc.get(k) is not None}
            self.detail(c, "record written; integrated minus solver coefficients: " + " ".join(f"{k} {v:+.1e}" for k, v in dif.items()))
            if any(abs(v) > (1e-4 if k == "CD" else 1e-3) for k, v in dif.items()):
                c["notes"].append("CHECK: integrated coefficients differ from the solver's: " + " ".join(f"{k} {v:+.1e}" for k, v in dif.items()))
            return "ok"
        except (RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as e:
            shutil.rmtree(tmp, ignore_errors=True)
            self.detail(c, f"post-processing failed: {e}")
            c["notes"].append(f"post-processing failed: {e}")
            return "failed"

    def clean(self, c):
        """Keep the latest solution, the mesh link, dictionaries, logs, histories and the small surface file."""
        d = self.folder(c)
        for n in os.listdir(d):
            if n.startswith("processor") or n in ("0.bc", "dynamicCode"):
                shutil.rmtree(f"{d}/{n}", ignore_errors=True)
        for t in time_dirs(d)[:-1]:
            shutil.rmtree(f"{d}/{t}", ignore_errors=True)
        for n in os.listdir(f"{d}/0") if os.path.isdir(f"{d}/0") else []:
            if os.path.isfile(f"{d}/0/{n}"):       # 0/uniform stays: monitor.py reads the reference residual there
                os.remove(f"{d}/0/{n}")

    def finish(self, c, status, note=""):
        if note:
            c["notes"].append(note)
        if status in USABLE:
            c["post"] = self.post(c)
            if c["post"] == "ok":
                self.clean(c)
        else:
            c["post"] = "none"
        s = read_json(f"{self.folder(c)}/run_summary.json") or {}
        row, st, conv = c["row"], c.get("start") or {}, s.get("convergence") or {}
        r = {k: row.get(k) for k in ("case_id", "block", "solver", "grid", "mach", "alpha_deg", "re", "re_length")}
        r.update(machine=self.machine, start_planned=row["start"] + (":" + row["start_from"] if row.get("start_from") else ""),
                 start_used=st.get("used"), start_source=st.get("source"), status=status, iterations=s.get("iterations"),
                 wall_time_s=round(c.get("wall_time_s", 0), 1), cores=(s.get("run") or {}).get("cores") or self.cores(row), stop_reason=s.get("stop_reason"),
                 runs=len(c["runs"]), cold_retries=c["cold_retries"], interruptions=c["interruptions"], post=c["post"], finished_utc=now(),
                 residual_drop_orders=conv.get("residual_drop_orders"), notes="; ".join(c["notes"]))
        r.update({k: (s.get("coefficients_last") or {}).get(k) for k in ("CL", "CD", "CMy", "CDp", "CDv")})
        r.update({k + "_window_mean": (s.get("coefficients_window_mean") or {}).get(k) for k in ("CL", "CD", "CMy")})
        r.update({k: conv.get(k) for k in ("CL_window_range", "CD_window_range_counts", "CM_window_range")})
        r.update({"y_plus_" + k: (s.get("y_plus") or {}).get(k) for k in ("mean", "max")})
        if st.get("reason", "").startswith("fallback"):
            r["notes"] = "; ".join(filter(None, [r["notes"], "start " + st["reason"]]))
        c.update(status=status, phase="final", finished_utc=r["finished_utc"], result=r)
        self.save(c["vis"])
        self.write_results(c["vis"])
        self.log(f"{self.name(c)}: DONE, status {status}, record {c['post']}")
        if status == "failed":
            self.set_aside(c, "failed")

    def drive(self, c):
        """Carry one case forward until it is final or interrupted. Every step is saved before the next one."""
        while c["status"] == "running":
            ph = c["phase"]
            if ph == "make":
                self.make(c)
            elif ph == "submit":
                self.submit(c)
            elif ph == "submitting":              # the runner was killed while submitting: did the job arrive?
                time.sleep(3)
                arrived = any(os.path.exists(f"{LOGS}/{c['job']}.{e}") for e in ("tsp", "pid", "done"))
                c["phase"] = "wait" if arrived else "submit"
                self.save(c["vis"])
            elif ph == "wait":
                self.wait(c)
            elif ph == "post":
                self.finish(c, c["outcome"])
            else:
                raise RuntimeError(f"unknown phase {ph}")

    def redo_requests(self):
        for vis, base in (("public", self.home), ("hidden", self.hid)):
            for cid in os.listdir(f"{base}/redo") if os.path.isdir(f"{base}/redo") else []:
                c = self.state[vis]["cases"].pop(cid, None)
                if c:
                    self.log(f"{self.name(c)}: forgotten on request, will run again")
                    self.set_aside(c, "old")
                    self.save(vis)
                    self.write_results(vis)
                os.remove(f"{base}/redo/{cid}")

    def refresh(self, c, rows):
        """New limits from the table also reach a case that is already under way."""
        r = next((r for r in rows or [] if r["case_id"] == c["case_id"]), None)
        if r:
            c["row"].update({k: r[k] for k in ("max_iter", "max_seconds", "cores", "run_args", "post_args") if k in r})

    def run(self, a):
        os.makedirs(self.home, exist_ok=True)
        lock = open(f"{self.home}/runner.lock", "a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("error: a runner is already alive on this machine")
        if self.prefix == "camp" and subprocess.run(
                ["pgrep", "-f", r"^python3 (\S*/)?campaign/prelane\.py"], capture_output=True).returncode == 0:
            sys.exit("error: campaign/prelane.py is still alive here; both would work on the same folders. See campaign/README.md")
        if self.prefix == "camp" and not os.path.isdir(FROZEN):
            sys.exit(f"error: the frozen solver scripts {FROZEN} are missing on this machine (PLAN.md section 5)")
        self.state["public"]["config"] = dict(machine=a.machine, cores=a.cores, lanes=a.lanes, tables=a.tables)
        self.save("public")
        self.log(f"runner started: machine {a.machine}, at most {a.cores} cores per case, {a.lanes} at a time, solver scripts {HISA}, pid {os.getpid()}")
        for c in self.cases():
            if c["status"] in USABLE and c.get("post") == "failed":
                self.log(f"{self.name(c)}: trying the post-processing again")
                c["notes"] = [n for n in c["notes"] if not n.startswith("post-processing failed")]
                self.finish(c, c["status"])
        for v in ("public", "hidden"):
            self.write_results(v)
        lanes = [threading.Thread(target=self.lane, args=(a,)) for _ in range(a.lanes)]
        for t in lanes:
            t.start()
            time.sleep(1)
        for t in lanes:
            t.join()
        self.log("runner ends: " + ("STOP file found" if os.path.exists(self.stop_file) else "nothing left to do for this machine"))

    def pick(self, a):
        """The next case for a lane, or 'wait', or None when nothing is left. Unfinished work comes before new cases."""
        rows = self.read_rows(a.tables)
        with self.lock:
            self.redo_requests()
            c = next((c for c in self.cases() if c["status"] == "running" and c["case_id"] not in self.active), None)
            if c:
                self.log(f"{self.name(c)}: taken up again in phase {c['phase']}")
                self.refresh(c, rows)
            elif rows is None:
                return "wait"
            else:
                todo = self.todo(rows, a.machine)
                # do not start before a planned source that is being computed right now
                row = next((r for r in todo if not (r["start"] in ("warm", "mapped") and r["start_from"] in self.active)), None)
                if row is None:
                    return "wait" if todo or self.active else None
                c = self.begin(row)
            self.active.add(c["case_id"])
            return c

    def lane(self, a):
        while True:
            c = None
            try:
                if os.path.exists(self.stop_file):
                    return
                if shutil.disk_usage(M6).free < MIN_FREE_GB * 1e9:
                    self.once(f"less than {MIN_FREE_GB} GB free disk, waiting")
                    time.sleep(300)
                    continue
                c = self.pick(a)
                if c is None:
                    return
                if c == "wait":
                    c = None
                    time.sleep(3 * POLL)
                    continue
                self.drive(c)
            except Exception as e:                # one bad case must never stop the campaign
                what = type(e).__name__ if c and c["vis"] == "hidden" else f"{type(e).__name__}: {e}"
                self.log(f"runner error{' in ' + self.name(c) if c else ''}: {what}")
                try:
                    if c:
                        self.detail(c, f"runner error {type(e).__name__}: {e}")
                        c["errors"] += 1
                        if c["errors"] >= 4:
                            self.finish(c, "failed", f"runner error {type(e).__name__}: {e}")
                except Exception as e2:
                    self.log(f"runner error while handling it: {type(e2).__name__}")
                time.sleep(3 * POLL)
            finally:
                if c:
                    self.active.discard(c["case_id"])

    # -- reports
    def dry_run(self, a):
        self.quiet = True
        rows = self.read_rows(a.tables)
        for m in sorted(self.said):
            print(m)
        if rows is None:
            sys.exit("error: cannot read the tables")
        pool = {v: self.pool(v) for v in ("public", "hidden")}
        todo = self.todo(rows, a.machine)
        print(f"machine {a.machine}: {len(todo)} cases to run, in this order, if every case before it succeeds")
        h = 0
        for k, r in enumerate(todo, 1):
            typ, src, why = choose_start(r, pool[r["visibility"]])
            if r["visibility"] == "hidden":
                h += 1
                print(f"{k:3d} {r['priority']:>6} {r['block']:<3} hidden case {h}, grid {r['grid']}: {typ}")
            else:
                pool["public"].append(r)
                print(f"{k:3d} {r['priority']:>6} {r['block']:<3} {r['case_id']}: "
                      + ("run folder exists, will be adopted" if not self.find(r["case_id"]) and self.foreign(r) else typ
                      + (f" from {src['case_id']}" if src else "") + ("" if why == "as planned" else f" ({why})")))
            pool["hidden"].append(r)

    def status(self):
        self.quiet = True
        cfg = self.state["public"].get("config")
        if not cfg:
            print("no campaign has been started on this machine")
            return
        try:
            with open(f"{self.home}/runner.lock") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            alive = "NOT running"
        except BlockingIOError:
            alive = "running"
        except OSError:
            alive = "NOT running"
        print(f"machine {cfg['machine']}  {now()}  runner {alive}" + ("  STOP file present" if os.path.exists(self.stop_file) else ""))
        for cur in [c for c in self.cases() if c["status"] == "running"]:
            hidden = cur["vis"] == "hidden"
            print(f"current: {self.name(cur)}  phase {cur['phase']}  job {'(not shown)' if hidden and cur.get('job', '').startswith('pre_') else cur.get('job', '-')}"
                  + (f" ({self.job_state(cur)})" if cur["phase"] == "wait" else ""))
            f = last_forces(self.folder(cur))
            if f:
                print(f"         iteration {f[0]}" + ("  (coefficients not shown)" if hidden else
                      "  CL {CL:.5f}  CD {CD:.6f}  CMy {CMy:.5f}".format(**f[1])))
        self.machine, self.max_cores = cfg["machine"], cfg["cores"]
        rows = self.read_rows(cfg["tables"])
        done = [c for c in self.cases() if c["status"] in FINAL]
        cnt = {}
        for c in done:
            if c["vis"] == "public":
                cnt[c["status"]] = cnt.get(c["status"], 0) + 1
        print("finished public cases:", " ".join(f"{k}={v}" for k, v in cnt.items()) or "none",
              "  hidden finished:", sum(c["vis"] == "hidden" for c in done),
              "  record missing:", sum(c.get("post") == "failed" for c in done))
        if rows is None:
            print("the tables cannot be read")
            return
        todo = self.todo(rows, cfg["machine"])
        blocks = {}
        for r in rows:
            if r["machine"] in (str(cfg["machine"]), "any") and r["solver"] == "hisa":
                b = blocks.setdefault(r["block"], [0, 0, 0])
                b[0] += any(c["case_id"] == r["case_id"] for c in done)
                b[1] += r["on"] or any(c["case_id"] == r["case_id"] for c in done)
                b[2] += not r["on"]
        print("blocks (done/enabled):", "  ".join(f"{k} {v[0]}/{v[1]}" + (f" (+{v[2]} off)" if v[2] else "") for k, v in blocks.items()))
        print("next:")
        for r in todo[:5]:
            print(f"  {r['priority']:>6} {r['block']:<3} " + ("(hidden case)" if r["visibility"] == "hidden" else r["case_id"]))
        t, n = {}, {}
        for c in done:
            if c["status"] != "failed" and c.get("wall_time_s"):
                g = c["row"]["grid"]
                t[g], n[g] = t.get(g, 0) + c["wall_time_s"], n.get(g, 0) + 1
        known = sum(t[r["grid"]] / n[r["grid"]] for r in todo if r["grid"] in t)
        rest = [r for r in todo if r["grid"] not in t]
        print("measured seconds per case:", "  ".join(f"{g} {t[g] / n[g]:.0f} (n={n[g]})" for g in sorted(t)) or "none yet")
        print(f"estimate for the {len(todo)} waiting cases: {known / 3600:.1f} h from measured times"
              + (f", plus at most {2 * sum(float(r['max_seconds']) for r in rest) / 3600:.1f} h for {len(rest)} on grids "
                 "without a measurement (twice their time limit)" if rest else "") + "; solver seconds in sum, "
              f"to be divided by {cfg.get('lanes', 1)} lane(s); queue waiting not included")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default="", help="tests only: put everything below this folder")
    sp = ap.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("run")
    q.add_argument("--machine", required=True, choices=("1", "2"))
    q.add_argument("--cores", type=int, default=8, help="upper limit for the cores of every case")
    q.add_argument("--lanes", type=int, default=1, help="cases side by side")
    q.add_argument("--tables", default=f"{HERE}/cases.csv", help="comma-separated; the first is public, the others private")
    q.add_argument("--dry-run", action="store_true")
    sp.add_parser("status")
    q = sp.add_parser("redo")
    q.add_argument("case_id")
    a = ap.parse_args()
    r = Runner(a.root)
    if a.cmd == "status":
        return r.status()
    if a.cmd == "redo":
        c = r.find(a.case_id)
        if not c or c["status"] not in FINAL:
            sys.exit("error: not a finished case of this machine")
        d = f"{r.hid if c['vis'] == 'hidden' else r.home}/redo"
        os.makedirs(d, exist_ok=True)
        open(f"{d}/{a.case_id}", "w").close()
        print("noted; done before the next case is picked (start the runner if it is not alive)")
        return
    a.tables = [os.path.abspath(os.path.expanduser(t)) for t in a.tables.split(",") if t]
    r.machine, r.max_cores = a.machine, a.cores
    r.dry_run(a) if a.dry_run else r.run(a)


if __name__ == "__main__":
    main()

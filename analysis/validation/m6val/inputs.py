"""Reads everything the report uses. Missing inputs are allowed; each gives a reason for "not evaluated".

A record counts only if it is complete, agrees with its case id, its row in campaign/cases.csv and its grid, was made with
the frozen set-up of its solver and has settled (rules.SELECTION_RULES). Every reason why it does not count is kept.
Nothing below ~/m6/bench/hidden is ever read, and ids of hidden cases are never printed or stored in the output.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import math
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
import pandas as pd
from m6lab import exp, io, post, ref, refdata

from . import rules

MONITOR, ABSOLUTE, V5_ONLY = "monitor", "absolute ranges", "rule for V5"          # what made a run count
RECORD = ("case.json", "taps.csv", "sections.csv", "history.csv", "surface.npz")
OTHER_WING = re.compile(r"[a-z0-9]+_(?:" + "|".join(rules.OTHER_WINGS) + ")")      # ids of runs on a second wing
PATH_ONLY = ("cfl", "relax", "linear_solver")             # settings of the path to the steady state (m6lab.cli._same_setup)
LENGTHS = dict(root=ref.C_ROOT, mac=ref.MAC_EXP)
WORDS = dict(turbulence="turbulence model", variant="variant of the turbulence model", wall_treatment="wall treatment", flux="flux", limiter="limiter",
             limiter_U="limiter of the velocity", grad_limiter_input="gradient for the limiter", grad_default="gradient scheme", grad_U="gradient of the velocity",
             grad_nuTilda="gradient of the turbulence variable", turb_convection="convection of the turbulence variable", nonorth="non-orthogonal correction",
             gradient="gradient scheme", turbulence_advection="convection of the turbulence variable")


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def number(v):
    """A finite number, or None for everything else."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def same_setting(a, b):
    x, y = number(a), number(b)
    return x == y if x is not None and y is not None else str(a).strip() == str(b).strip()


@dataclass
class Case:
    """One record of data/cases with the verdict of the selection rules."""
    path: Path
    js: dict
    ids: dict
    source: str                       # "production" or "development"
    counted: bool = False
    accepted_by: str = ""             # MONITOR, ABSOLUTE or V5_ONLY for a run that counts
    reason: str = ""                  # why it does not count, or a note on a run that does
    row: dict = field(default_factory=dict)      # newest row of the results tables, if any
    used_for: list = field(default_factory=list)
    gaps: dict = field(default_factory=dict)     # file of the record -> what is wrong with it
    run_as: str = ""                  # the id with its suffix, if an admitted early run is the record of this case
    contested: bool = False           # another record of the same case passes the rules too: not even shown for information

    @property
    def id(self):
        return self.js["case_id"]

    @property
    def status(self):
        return self.conv.get("status") or "status not stated"

    @property
    def grid(self):
        return self.ids["grid_id"]

    @property
    def solver(self):
        return self.ids["solver"]

    @property
    def cond(self):
        return self.js.get("condition") or {}

    @property
    def mach(self):
        v = number(self.cond.get("mach"))
        return self.ids["mach"] if v is None else v

    @property
    def alpha(self):
        v = number(self.cond.get("alpha_deg"))
        return self.ids["alpha_deg"] if v is None else v

    @property
    def cells(self):
        return self.js.get("n_cells")

    @property
    def conv(self):
        return self.js.get("convergence") or {}

    @property
    def words(self):
        """The status in words, for texts and figure labels."""
        return self.status.replace("_", " ")

    @property
    def near_zero_lift(self):
        return abs(self.alpha) < rules.NEAR_ZERO["alpha_deg"]

    # ------------------------------------------------------------------ the end of the run
    @property
    def window(self):
        """Iterations of the window of the convergence rule, or None if the record does not state it."""
        n = number((self.conv.get("criteria") or {}).get("window") or self.conv.get("window_iterations"))
        return None if n is None else int(n)

    @cached_property
    def ranges(self):
        """Range over the window: CL, CD and CMy as coefficients, CD in counts, CL and CMy in percent. None where the record has no value."""
        v = self.conv
        out = dict(CL=number(v.get("CL_window_range")), CD_counts=number(v.get("CD_window_range_counts")), CMy=number(v.get("CM_window_range")),
                   CL_pct=number(v.get("CL_window_range_pct")), CMy_pct=number(v.get("CM_window_range_pct")))
        for q in ("CL", "CMy"):                             # the SU2 records give no percentages
            x = self.raw(q)
            if out[q + "_pct"] is None and out[q] is not None and x:
                out[q + "_pct"] = 100 * out[q] / abs(x)
        out["CD"] = None if out["CD_counts"] is None else out["CD_counts"] / 1e4
        return out

    def window_text(self):
        """Range of the coefficients over the window, as far as the record holds it: in percent, near zero lift as they are."""
        r, out = self.ranges, []
        for q in ("CL", "CMy"):
            if not self.near_zero_lift and r[q + "_pct"] is not None:
                out.append(f"{q} {r[q + '_pct']:.2g} %")
            elif r[q] is not None:
                out.append(f"{q} {r[q]:.2g}")
        if r["CD_counts"] is not None:
            out.insert(min(1, len(out)), f"CD {r['CD_counts']:.2g} counts")
        return "" if not out else "range " + ", ".join(out) + (f" over the last {self.window} iterations" if self.window else " over the last window")

    def residual_path(self):
        """Orders of magnitude by which the norm of the five flow residuals lies below that of a uniform start, at the first iteration (`start`) and at
        the end of the run (`end`, from the monitor). None where the record does not allow it. A run that starts from another solution starts low."""
        h, end = self.history, number(self.conv.get("residual_drop_orders"))
        names = ["res_rho", "res_rhoUx", "res_rhoUy", "res_rhoUz", "res_rhoE"]
        if end is None or h is None or any(n not in h for n in names):
            return dict(start=None, end=end)
        with np.errstate(divide="ignore", invalid="ignore"):
            x = np.log10(np.sqrt((h[names].apply(pd.to_numeric, errors="coerce") ** 2).sum(axis=1, min_count=5).to_numpy(float)))
        x = x[np.isfinite(x)]
        if len(x) < 20:
            return dict(start=None, end=end)
        n = max(10, min(len(x), self.window or rules.SETTLED["window"]) // 10)            # the monitor averages the last tenth of the window
        return dict(start=float(end + x[-n:].mean() - x[0]), end=end)

    # ------------------------------------------------------------------ numbers of the record
    def raw(self, q):
        return number((self.js.get("coefficients") or {}).get(q))

    def coeff(self, q):
        """Value for tables: the last iteration of a run that counts; the window mean of an SU2 run that counts by the rule for V5 and,
        for information, of a limit cycle that does not count."""
        v = self.raw(q)
        if self.accepted_by == V5_ONLY:
            return None if v is None else v + self.shift_to_mean(q)
        m = number((self.conv.get("window_mean") or {}).get(q))
        return m if self.status == "limit_cycle" and not self.counted and m is not None else v

    def shift_to_mean(self, q):
        """Mean over the window minus the last iteration, from the history of the solver. Zero for the parts of the drag: they have no history."""
        h = self.history
        if h is None or q not in h:
            return 0.0
        x = h[q][h.iteration > h.iteration.iloc[-1] - (self.window or rules.SETTLED["window"])].to_numpy(float)
        return float(x.mean() - x[-1])

    def solver_coeff(self, q):
        """The same value as the solver itself prints it (the records hold the integral of m6lab over the surface)."""
        v = number((self.js.get("solver_coefficients") or {}).get(q))
        if v is None or self.accepted_by != V5_ONLY:
            return v
        last = number(self.history[q].iloc[-1]) if self.history is not None and q in self.history else None
        return None if last is None else last + self.shift_to_mean(q)

    def u_it(self, q):
        v = number((self.conv.get("U_it") or {}).get(q))
        if self.accepted_by == V5_ONLY:                      # a limit cycle does not decay: half its range is the uncertainty of the mean
            half = [x for x in (v, None if self.ranges.get(q) is None else self.ranges[q] / 2) if x is not None]
            return max(half, default=None)
        return v

    def _read(self, name, columns):
        """A table of the record, or None. What is wrong with it goes to `gaps`."""
        p = self.path / name
        if not p.exists():
            self.gaps[name] = f"{name} is missing"
            return None
        try:
            d = pd.read_csv(p)
        except (ValueError, OSError):
            self.gaps[name] = f"{name} cannot be read"
            return None
        lack = [c for c in columns if c not in d.columns]
        for c in columns:
            if c not in lack and c != "surface":
                d[c] = pd.to_numeric(d[c], errors="coerce")
        if lack or not len(d):
            self.gaps[name] = f"{name} has no column {', '.join(lack)}" if lack else f"{name} is empty"
            return None
        return d

    @cached_property
    def taps(self):
        d = self._read("taps.csv", ("section", "tap", "cp"))
        if d is None:
            return None
        blank = int((~np.isfinite(d[["section", "tap", "cp"]].to_numpy(float)).all(axis=1)).sum())
        if d.duplicated(["section", "tap"]).any():
            self.gaps["taps.csv"] = "taps.csv lists a tap twice"
        elif len(d) != rules.N_TAPS:
            self.gaps["taps.csv"] = f"taps.csv has {len(d)} taps instead of {rules.N_TAPS}"
        elif blank:
            self.gaps["taps.csv"] = f"taps.csv has no Cp at {blank} tap(s)"
        return None if "taps.csv" in self.gaps else d

    @cached_property
    def sections(self):
        d = self._read("sections.csv", ("eta", "x_c", "surface", "cp"))
        if d is None:
            return None
        d["section"] = d.eta.map({v: k for k, v in ref.STATIONS.items()})
        n = d.dropna(subset=["section", "x_c", "cp"]).groupby(["section", "surface"]).size()
        short = [k for k in ref.STATIONS if any(n.get((k, sf), 0) < 10 for sf in ("upper", "lower"))]
        if short:
            self.gaps["sections.csv"] = f"sections.csv has no curve at station {', '.join(map(str, short))}"
            return None
        return d

    @cached_property
    def history(self):
        d = self._read("history.csv", ("iteration", *rules.WITH_HISTORY))
        if d is None:
            return None
        if not np.isfinite(d[["iteration", *rules.WITH_HISTORY]].tail(rules.SETTLED["window"]).to_numpy(float)).all():
            self.gaps["history.csv"] = "history.csv has gaps in its last iterations"
            return None
        return d

    @cached_property
    def surface(self):
        p = self.path / "surface.npz"
        return np.load(p) if p.exists() else None

    def shocks(self):
        """Upper-surface shock position per station from the dense cut; stations without a position are left out."""
        out = {}
        for r in self.js.get("shocks") or []:
            if r.get("surface") == "upper" and number(r.get("x_c")) is not None:
                out[int(r["section"])] = r
        return out

    def compression_near(self, station, x0, width=0.1):
        """Steepest compression of the upper surface within `width` chord of x0, or None. m6lab.vv uses the same rule for
        the compression that is steepest in the measurement."""
        s = self.sections
        d = None if s is None else s[(s.section == station) & (s.surface == "upper")]
        lo, hi = max(post.SHOCK_RANGE[0], x0 - width), min(post.SHOCK_RANGE[1], x0 + width)
        return None if d is None or len(d) < 10 or hi <= lo else post.shock_position(d.x_c, d.cp, self.mach, x_range=(lo, hi))

    def tap_cp(self, taps: pd.DataFrame, column="cp"):
        """Cp at the taps of `taps` (same order), or None if the record does not cover them."""
        t = self.taps
        if t is None:
            return None
        m = taps[["section", "tap"]].merge(t[["section", "tap", column]], on=["section", "tap"], how="left",
                                           validate="many_to_one")
        v = m[column].to_numpy(float)
        return v if np.isfinite(v).all() else None


class Inputs:
    """Everything found on disk, with a file register for the provenance table."""

    def __init__(self, root, cfg, development=None, check_plan=True):
        self.root = Path(root)
        self.cfg = cfg
        self.development = development
        self.files, self.problems, self.notes, self.unusable = {}, [], [], {}
        self.plan = self._plan(check_plan)
        self.versions = self._versions()
        self._table()
        self.results = self._results()
        self.evidence = self._evidence()
        self.free_stream = self._free_stream()
        self.frozen = (self.evidence.get("frozen_setup") or {}).get("solvers") or {}
        self.grids = self._grids()
        self.cases = self._cases()
        self._set_scenarios_apart()
        self._tunnel()
        self._nasa()
        self._flat_plate()

    # ------------------------------------------------------------------ helpers
    def p(self, rel):
        q = Path(rel).expanduser()
        return q if q.is_absolute() else self.root / q

    def rel(self, path):
        """Path for the outputs: relative to the repository, or to the home folder (its name is not printed)."""
        path = Path(path).resolve()
        for base, head in ((self.root.resolve(), ""), (Path.home().resolve(), "~/")):
            if path.is_relative_to(base):
                return head + path.relative_to(base).as_posix()
        return path.as_posix()

    def reg(self, path, role):
        key = self.rel(path)
        if key not in self.files:
            self.files[key] = dict(path=key, sha256=sha256(path), bytes=Path(path).stat().st_size, roles=[])
        if role not in self.files[key]["roles"]:
            self.files[key]["roles"].append(role)
        return key

    def problem(self, text):
        if text not in self.problems:
            self.problems.append(text)

    # ------------------------------------------------------------------ plan, versions, tables
    def _plan(self, check):
        p = self.p(rules.PLAN)
        if not p.exists():
            self.problem(f"{rules.PLAN} is missing: the targets cannot be checked against the plan")
            return dict(path=rules.PLAN, sha256=None, expected_sha256=rules.PLAN_SHA256, unchanged=None, recorded_utc=None, text=None)
        h = sha256(p)
        if check and h != rules.PLAN_SHA256:
            raise SystemExit(f"{rules.PLAN} has changed (sha256 {h}, recorded {rules.PLAN_SHA256}). The targets are "
                             "fixed; stop and find out who changed the plan.")
        self.reg(p, "plan")
        text, rec, when = p.read_text(encoding="utf-8"), self.p(rules.PLAN_RECORD), None
        if rec.exists():
            m = re.search(r"([0-9a-f]{64}).*?recorded\s+(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)", rec.read_text(encoding="utf-8"), re.S)
            if m and m[1] == h:
                when = m[2]
                self.reg(rec, "plan")
        if when is None:
            self.problem(f"{rules.PLAN_RECORD} is missing or does not hold the hash of the plan: the time of the plan is not known")
        said = re.search(r"Written (\d{4}-\d\d-\d\d), about (\d\d:\d\d) IST", text)
        if when and said:
            ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
            t = dt.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(ist)
            if abs(dt.datetime.fromisoformat(f"{said[1]}T{said[2]}:00").replace(tzinfo=ist) - t) > dt.timedelta(minutes=10):
                self.problem(f"{rules.PLAN} says it was written at about {said[2]} IST, but its sha256 was already recorded at {t:%H:%M} IST "
                             "of that day. The clock time in the text is wrong. It was left as it is, because the file is fixed.")
        return dict(path=rules.PLAN, sha256=h, expected_sha256=rules.PLAN_SHA256, unchanged=h == rules.PLAN_SHA256, recorded_utc=when, text=text)

    def _versions(self):
        p = self.p(self.cfg.get("versions", "env/VM_VERSIONS.md"))
        if not p.exists():
            self.problem("env/VM_VERSIONS.md is missing: solver versions are not known")
            return {}
        out = {}
        for line in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$", line)
            if m and m[1] not in ("tool", "---") and not set(m[1]) <= {"-"}:
                out[m[1]] = re.sub(r",?\s*see [\w./-]+\.md", "", m[2])
        self.reg(p, "software versions")
        return out

    def solver_version(self, case):
        v = case.js.get("solver_version")
        if v:
            return v if case.solver != "su2" or str(v).lower().startswith("v") else f"v{v}"
        name = {"hisa": "HiSA", "su2": "SU2"}.get(case.solver)
        return self.versions.get(name)

    def _table(self):
        """The public rows of the case table, each with `_bad`: why it cannot be used, or None. An id that is hidden in any row is hidden."""
        p = self.p(self.cfg.get("case_table", "campaign/cases.csv"))
        self.public, self.hidden = {}, set()
        if not p.exists():
            self.problem("campaign/cases.csv is missing: no case can be recognised as public")
            return
        with open(p, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if (r.get("case_id") or "").strip()]
        known = {r["case_id"].strip() for r in rows}
        rows += [dict(v, case_id=k) for k, v in (self.cfg.get("scenario_runs_outside_the_table") or {}).items() if not k.startswith("_") and k not in known]
        self.hidden = {r["case_id"].strip() for r in rows if (r.get("visibility") or "").strip().lower() != "public"}   # hidden, or not stated
        others = 0
        for r in rows:
            cid = r["case_id"].strip()
            if cid in self.hidden:
                continue
            if OTHER_WING.match(cid):
                others += 1
                continue
            r["_bad"] = self._row_problem(cid, r)
            old = self.public.get(cid)
            if old and any(r.get(k) != old.get(k) for k in ("solver", "grid", "mach", "alpha_deg", "re", "re_length", "t_inf", "tag", "enabled")):
                r["_bad"] = "it is listed twice with different values"
            self.public[cid] = r
            if r["_bad"]:
                self.problem(f"campaign/cases.csv, row {cid}: {r['_bad']}. The row is not used")
        if others:
            self.notes.append(f"{others} row(s) of campaign/cases.csv belong to another wing. They are not part of this report.")
        self.reg(p, "case table")

    @staticmethod
    def _row_problem(cid, r):
        lost = [k for k in ("mach", "alpha_deg", "re", "t_inf") if number(r.get(k)) is None]
        if lost:
            return f"no number for {', '.join(lost)}"
        if (r.get("re_length") or "").strip() not in LENGTHS and not number(r.get("re_length")):
            return "the length of the Reynolds number is not known"
        try:
            i = io.parse_case_id(cid)
        except ValueError:
            return "the id cannot be read"
        tag = i["tag"] + (f"_{i['extra']}" if i["tag"] == "scn" and i["extra"] else "")          # a scenario run names its variant: scn_gl
        if (i["solver"], i["grid_id"], tag) != tuple((r.get(k) or "").strip() for k in ("solver", "grid", "tag")) or \
                abs(i["mach"] - float(r["mach"])) > 5.1e-5 or abs(i["alpha_deg"] - float(r["alpha_deg"])) > 5.1e-3:
            return "its values do not agree with its id"
        return None

    def _set_scenarios_apart(self):
        """Scenario runs leave every list that the rest of the report works with. Only m6val/scenarios.py looks at them."""
        scn = lambda tag: str(tag or "").strip().startswith("scn")
        self.scenario_cases = [c for c in self.cases if scn(c.ids["tag"])]
        self.scenario_rows = {k: r for k, r in self.public.items() if scn(r.get("tag")) and not r["_bad"]}
        ids = set(self.scenario_rows) | {c.id for c in self.scenario_cases} | {k for k, r in self.public.items() if scn(r.get("tag"))}
        self.cases = [c for c in self.cases if c.id not in ids]
        self.public = {k: r for k, r in self.public.items() if k not in ids}
        self.scenario_attempts = [r for r in self.attempts if r["case_id"] in ids]
        self.attempts = [r for r in self.attempts if r["case_id"] not in ids]
        self.scenario_free_stream = [r for r in self.free_stream if r["case_id"] in ids]
        self.free_stream = [r for r in self.free_stream if r["case_id"] not in ids]

    def rows(self, **want):
        """Usable public rows of the case table with the given values, for example rows(solver="hisa", tag="tun")."""
        return [r for r in self.public.values() if not r["_bad"] and all((r.get(k) or "").strip() == v for k, v in want.items())]

    def _results(self):
        """The newest entry per case of the campaign tables, and in `attempts` every run that broke down or was interrupted."""
        out, self.attempts, seen = {}, [], set()
        for rel in self.cfg.get("results", []):
            p = self.p(rel)
            if not p.exists() or p.stat().st_size == 0:
                continue
            with open(p, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    r = {k: (v or "").strip() if isinstance(v, (str, type(None))) else v for k, v in r.items() if k}
                    cid = r.get("case_id", "")
                    if not cid or cid in self.hidden or cid not in self.public:
                        continue
                    r["notes"] = re.sub(r"\s+", " ", r.get("notes") or "").replace(str(Path.home()), "~")[:200]
                    r["status"] = (r.get("status") or "").lower()
                    k = (cid, r["status"], r.get("finished_utc"), r.get("iterations"))
                    if k in seen:
                        continue
                    seen.add(k)
                    if r["status"] in ("failed", "interrupted"):
                        self.attempts.append(r)
                    when = lambda q: q.get("finished_utc") or "9999"             # an entry without an end is a run that is still going
                    old = out.get(cid)
                    if old and (old["status"], old.get("iterations")) == (r["status"], r.get("iterations")):      # copied to the other machine, where only its last job is known
                        r["wall_time_s"] = old["wall_time_s"] = max((q.get("wall_time_s") or "0" for q in (old, r)), key=float)
                    if not old or when(r) >= when(old):
                        out[cid] = r
            self.reg(p, "campaign results")
        self.attempts.sort(key=lambda r: (r["case_id"], r.get("finished_utc") or ""))
        return out

    def no_record(self, cid):
        """Why there is no record of a case, in words, from the campaign tables."""
        r, t = self.results.get(cid), self.public.get(cid) or self.scenario_rows.get(cid)
        if r:
            s, n = r["status"], r["notes"]
            if s == "failed":
                return "the run failed" + (f" ({n})" if n else "")
            if s in ("running", "interrupted"):
                return "the run has not finished" if s == "running" else "the run was interrupted" + (f" ({n})" if n else "")
            return f"the run has ended ({s.replace('_', ' ') or 'status not stated'}), but {self.unusable.get(cid, 'its record is not in the case folder')}"
        if t is None:
            return "no such run in campaign/cases.csv"
        if cid in self.unusable:
            return self.unusable[cid]
        if str(t.get("enabled", "1")).strip() == "0":
            return "no run; switched off in campaign/cases.csv" + (f" ({t['note'].strip()})" if (t.get("note") or "").strip() else "")
        return "no run yet"

    # ------------------------------------------------------------------ facts from outside the case records
    def _evidence(self):
        out = {}
        for key, (rel, role) in ((k, v) for k, v in (self.cfg.get("evidence") or {}).items() if not k.startswith("_")):
            p = self.p(rel)
            if not p.is_file():
                self.problem(f"{rel} is missing ({role})")
                continue
            try:
                out[key] = io.read_json(p)
                self.reg(p, role)
            except ValueError:
                self.problem(f"{rel} cannot be read ({role})")
        return out

    def _free_stream(self):
        """Free stream read back from the stored solutions by campaign/far_field.py: one row for each finished public OpenFOAM run."""
        p = self.p(self.cfg.get("free_stream", "campaign/far_field.csv"))
        if not p.is_file():
            return []
        rows = []
        with open(p, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    if r["case_id"] in self.public:
                        rows.append(dict(case_id=r["case_id"], ok=r["ok"] == "yes", mach=abs(float(r["d_mach"])), alpha_deg=abs(float(r["d_alpha_deg"])),
                                         p_percent=100 * abs(float(r["d_p_rel"])),
                                         **(dict(coldest=float(r["t_min_rel"]), hottest=float(r["t_max_rel"]), cold=int(r["cells_cold"]), hot=int(r["cells_hot"])) if r.get("cells_cold") else {})))
                except (KeyError, TypeError, ValueError):
                    self.problem(f"{self.rel(p)}: a row cannot be read")
        self.reg(p, "free stream read back from the stored solutions")
        for r in rows:
            if not r["ok"]:
                self.problem(f"{r['case_id']}: the free stream in its stored solution is not that of its condition")
            if r.get("cold"):
                self.problem(f"{r['case_id']}: {r['cold']} cells of its stored solution are impossibly cold")
        return rows

    # ------------------------------------------------------------------ cases
    def _cases(self):
        admit = {k: v for k, v in (self.cfg.get("admit_development_cases") or {}).items() if not k.startswith("_")}
        found, stray, ignored, unread, unnamed = {}, [], 0, 0, 0
        for d in self.cfg.get("cases", []):
            for p in sorted(self.p(d).glob("*/case.json")):
                name = p.parent.name
                if name in self.hidden or OTHER_WING.match(name):
                    ignored += 1
                    continue
                try:
                    js = io.read_json(p)
                    cid = js["case_id"]
                    if cid in self.hidden or OTHER_WING.match(cid):
                        ignored += 1
                        continue
                    ids = io.parse_case_id(cid)
                except (ValueError, KeyError, TypeError, AttributeError) as e:
                    if name in self.public:
                        self.problem(f"{name}: unreadable record ({type(e).__name__}: {e})")
                        self.unusable[name] = "its record cannot be read"
                    else:                                  # the name could be that of a hidden case, so it is not printed
                        unread += 1
                    continue
                run_as = ""
                if cid in admit and cid == f"{name}_{ids['extra']}" and name in self.public:
                    # a run that was started under a longer name and was made the run of this case later (reason in config.json)
                    run_as, cid = cid, name
                    js, ids = dict(js, case_id=cid), io.parse_case_id(cid)
                if cid in self.public:
                    source = "production"
                elif cid in admit or self.development:
                    source = "development"
                else:
                    if name in self.public:                # the folder of a public case; the id is printed only if it is that of the case with a suffix
                        self.problem(f"{name}: the record in this folder is that of {cid if cid.startswith(name + '_') else 'another case'}. It is not used"
                                     + (", because config.json does not admit it" if cid.startswith(name + "_") else ""))
                        self.unusable[name] = "the record in its folder is that of another run"
                    else:
                        ignored += 1
                    continue
                if name != cid:                            # a copy: never used, and it cannot push the real record aside
                    if re.search(r"m\d{4,5}_a-?\d{3,4}", name) and name not in self.public:
                        unnamed += 1
                    else:
                        stray.append(self.rel(p.parent))
                    continue
                c = Case(p.parent, js, ids, source, row=self.results.get(cid, {}), run_as=run_as)
                self._judge(c, admit)
                found.setdefault(cid, []).append(c)
        if ignored:
            self.notes.append(f"{ignored} record(s) in the case folder belong to hidden or unknown cases or to another wing "
                              "and were ignored; their ids are not printed.")
        if unread:
            self.problem(f"{unread} record(s) in the case folder cannot be read and are not in the public case table; their names are not printed")
        if stray or unnamed:
            self.problem(f"{len(stray) + unnamed} folder(s) hold a record whose case id is not the name of the folder; they are not used"
                         + (": " + ", ".join(stray) if stray else "") + (f" ({unnamed} not named here)" if unnamed else ""))
        return [g[0] if len(g) == 1 else self._one_of(g) for g in found.values()]

    def _one_of(self, group):
        """The record to use if one case lies in several case folders. Two different records that both pass the rules cancel each other."""
        where = " and ".join(self.rel(c.path) for c in group)
        content = {tuple(sha256(c.path / f) if (c.path / f).exists() else None for f in RECORD) for c in group}
        if len(content) == 1:
            self.notes.append(f"{group[0].id} is there more than once with the same content: {where}.")
            return group[0]
        good = [c for c in group if c.counted]
        if len(good) == 1:
            self.problem(f"{group[0].id}: there are different records of this case ({where}). Only {self.rel(good[0].path)} passes the rules; it is used")
            return good[0]
        if good:
            good[0].counted, good[0].accepted_by, good[0].contested = False, "", True
            good[0].reason = f"different records of this case pass the rules ({where}), and nothing says which one is right"
        self.problem(f"{group[0].id}: there are different records of this case ({where}). None is used")
        return (good or group)[0]

    # ------------------------------------------------------------------ does a record count?
    def _judge(self, c, admit):
        bad = self._incomplete(c)
        if bad and c.status != "converged":
            bad.insert(0, c.words)
        if not bad:
            bad = self._contradicts(c) + self._other_setup(c)
            c.accepted_by, open_ = self._settled(c)
            bad += [open_] if open_ else []
        c.counted = not bad
        if bad:
            c.accepted_by = ""
            c.reason = "; ".join(bad) + (", development run" if c.source == "development" else "")
            return
        note = {ABSOLUTE: f"counts by the absolute ranges for runs near zero lift ({c.window_text()}); the monitor says '{c.words}'",
                V5_ONLY: f"counts for V5 only, as an SU2 run that ended as a limit cycle within the limits of the HiSA runs ({c.window_text()})"}.get(c.accepted_by, "")
        dev = "development run, admitted: " + (admit.get(c.id) or "development mode of run.py") if c.source == "development" else \
            f"started as {c.run_as}: {admit[c.run_as]}" if c.run_as else ""
        c.reason = "; ".join(x for x in (dev, note) if x)

    @staticmethod
    def _incomplete(c):
        """What is missing in the record. An incomplete record never counts: a later step could take a gap for a value."""
        q, out = c.cond, []
        if number(q.get("mach")) is None or number(q.get("alpha_deg")) is None:
            return ["the record has no condition"]
        lost = [k for k in rules.COEFFS if c.raw(k) is None]
        if lost:
            out.append(f"case.json has no number for {', '.join(lost)}")
        for t in ("taps", "sections", "history"):             # reading a table fills `gaps`
            getattr(c, t)
        return out + list(c.gaps.values())

    def planned(self, c):
        """The row of the case table a record has to agree with. A development run is held against the case it is a variant of."""
        r = self.public.get(c.id) or self.public.get(c.id.removesuffix("_" + c.ids["extra"]) if c.ids["extra"] else "")
        if r is None and c.ids["tag"] == "nasa":
            r = dict(rules.NASA_CASE, t_inf=ref.T_INF, _bad=None)
        return r

    def _contradicts(self, c):
        """Where the record disagrees with its own id, with its row in the case table or with its grid."""
        q, out = c.cond, []
        if abs(q["mach"] - c.ids["mach"]) > 5.1e-5 or abs(q["alpha_deg"] - c.ids["alpha_deg"]) > 5.1e-3:
            out.append("the condition in the record does not agree with the case id")
        if (c.js.get("grid_id") or c.grid) != c.grid:
            out.append("the grid in the record does not agree with the case id")
        if (c.js.get("solver") or c.solver) != c.solver:
            out.append("the solver in the record does not agree with the case id")
        r = self.planned(c)
        if r is None:
            self.notes.append(f"{c.id}: no row of campaign/cases.csv to compare its Reynolds number and temperature with.")
        elif r["_bad"]:
            out.append(f"its row in campaign/cases.csv cannot be used ({r['_bad']})")
        else:
            re_, length, t = number(q.get("re")), number(q.get("re_length_m")), number(q.get("T_inf"))
            want = float(r["re"]) / (LENGTHS.get(str(r["re_length"]).strip()) or float(r["re_length"]))
            if not re_ or not length:
                out.append("the record does not state its Reynolds number")
            elif abs(re_ / length / want - 1) > rules.RE_PERCENT / 100:
                out.append(f"the Reynolds number per metre is {100 * (re_ / length / want - 1):+.1f} % off the planned one")
            if t is None or abs(t - float(r["t_inf"])) > rules.T_INF_K:
                out.append("the record does not state the free-stream temperature" if t is None else f"free-stream temperature {t:g} K instead of {float(r['t_inf']):g} K")
        n, g = number(c.cells), (self.grids.get(c.grid) or {}).get("cells")
        if not n:
            out.append("the record does not state its number of cells")
        elif g is None:
            self.problem(f"data/grids/{c.grid}/grid.json is missing: the number of cells of the runs on {c.grid.upper()} cannot be checked")
        elif int(n) != int(g):
            out.append(f"{int(n):,d} cells, but {c.grid.upper()} has {int(g):,d}")
        return out

    def _other_setup(self, c):
        """Where turbulence model, schemes or template differ from the frozen set-up of the solver. Scenario runs may differ."""
        if c.ids["tag"].startswith("scn"):
            return []
        if not self.frozen.get(c.solver):
            self.problem(f"the frozen set-up of {c.solver} is not known: model and schemes of its runs are only compared with each other")
            return []
        out = list(self.setup_differences(c).values())
        return ["not the frozen set-up: " + ", ".join(out)] if out else []

    def setup_differences(self, c):
        """{setting: what differs from the frozen set-up of the solver}, in words. None if that set-up is not known."""
        f = self.frozen.get(c.solver)
        if not f:
            return None
        out = {}
        for have, want in ((c.js.get("model") or {}, f["model"]), (c.js.get("numerics") or {}, f["numerics"])):
            for k, v in want.items():
                if k not in have or have[k] is None:
                    out[k] = f"{WORDS.get(k, k)} not stated"
                elif not same_setting(have[k], v):
                    out[k] = f"{WORDS.get(k, k)} {'not stated' if have[k] == '' else have[k]} instead of {v}"
            out.update({k: f"{WORDS.get(k, k)} {v} is not part of the frozen set-up" for k, v in have.items() if k not in want and not k.startswith(PATH_ONLY)})
        h = (c.js.get("provenance") or {}).get("template_hash")
        if h != f["template_hash"]:
            out["template"] = "template not stated" if not h else f"another template ({h[:8]} instead of {f['template_hash'][:8]})"
        return out

    def _settled(self, c):
        """What makes the run count, or why it has not settled: (accepted_by, None) or ("", reason). See rules.SELECTION_RULES."""
        S, Z, r, k, w = rules.SETTLED, rules.NEAR_ZERO, c.ranges, c.conv.get("criteria") or {}, c.window_text()
        state = c.words + (f" ({w})" if w else "")
        if c.status not in ("converged", "limit_cycle", "not_converged"):
            return "", state
        small = lambda lim: all(r[q] is not None and r[q] <= x * (1 + 1e-9) for q, x in lim.items())
        narrow = small(dict(CL_pct=S["cl_tol_pct"], CD_counts=S["cd_tol_counts"], CMy_pct=S["cm_tol_pct"]))
        if c.solver == "hisa" and c.near_zero_lift:
            n = number((c.js.get("run") or {}).get("iterations"))
            if c.conv.get("residual_ok") is not True:
                return "", f"{state}; near zero lift the residual has to meet its condition, and it does not"
            if n is None or n < (c.window or S["window"]):
                return "", f"{state}; the run is shorter than the window of the rule"
            if not small(dict(CL=Z["CL"], CMy=Z["CMy"], CD_counts=Z["CD_counts"])):
                return "", f"{state}; the absolute ranges that decide near zero lift are not met"
            wide = self._history_too_wide(c, dict(CL=Z["CL"], CD=Z["CD_counts"] / 1e4, CMy=Z["CMy"]))
            return ("", wide) if wide else (ABSOLUTE, None)
        for_v5 = c.solver == "su2" and c.status == "limit_cycle" and c.ids["tag"] == "nasa" and narrow
        if c.status != "converged" and not for_v5:
            return "", state
        if c.solver == "hisa":
            weak = [q for q in S if number(k.get(q)) is None or (number(k[q]) < S[q] if q in ("window", "residual_orders") else number(k[q]) > S[q])]
            if weak:
                return "", "the monitor says converged, but by a weaker rule than that of the campaign (" + ", ".join(f"{q} {k.get(q, 'not stated')}" for q in weak) + ")"
            if c.conv.get("forces_ok") is not True or c.conv.get("residual_ok") is not True:
                return "", "the monitor says converged, but the record does not say that the forces and the residual met their conditions"
        if not narrow:
            return "", f"the monitor says converged, but the ranges in the record are wider than the rule allows ({w or 'not stated'})"
        wide = self._history_too_wide(c, dict(CL=S["cl_tol_pct"] / 100 * abs(c.raw("CL")), CD=S["cd_tol_counts"] / 1e4, CMy=S["cm_tol_pct"] / 100 * abs(c.raw("CMy"))))
        return ("", wide) if wide else (V5_ONLY if for_v5 else MONITOR, None)

    @staticmethod
    def _history_too_wide(c, limits):
        """The ranges once more, from the iteration history of the record: a stated range that the history contradicts is worth nothing. 5 % are allowed for rounding."""
        h = c.history
        x = h[h.iteration > h.iteration.iloc[-1] - (c.window or rules.SETTLED["window"])]
        size = {q: float(x[q].max() - x[q].min()) for q in limits}
        out = [f"{q} {1e4 * size[q]:.2g} counts" if q == "CD" else f"{q} {size[q]:.2g}" for q in limits if size[q] > 1.05 * limits[q]]
        return f"the ranges stated in the record are small enough, but its iteration history shows a range of {', '.join(out)} over the window" if out else None

    # ------------------------------------------------------------------ experiment
    def _tunnel(self):
        cfg = self.cfg
        p = self.p(cfg["tunnel_table"])
        self.exp_label, self.exp_preliminary = "tunnel table", False
        if not p.exists():
            q = self.p(cfg.get("tunnel_table_preliminary", ""))
            if cfg.get("tunnel_table_preliminary") and q.exists():
                p, self.exp_label, self.exp_preliminary = q, "preliminary table", True
            else:
                p = None
        self.exp, self.exp_file = None, None
        if p is None:
            self.problem("no tunnel table: no validation target can be evaluated")
        else:
            try:
                d = exp.load_csv(p)
                self.exp_file = self.reg(p, "tunnel data")
                blank = ~np.isfinite(d[["mach", "alpha_deg", "re_million", "x_c", "z_c", "cp"]].to_numpy(float)).all(axis=1)
                if blank.any():
                    names = [f"test {r.test} section {r.section} tap {r.tap}" for r in d[blank].itertuples()]
                    self.problem(f"{self.exp_file}: {len(names)} row(s) have a gap and are left out: {', '.join(names[:5])}{' and more' if len(names) > 5 else ''}")
                self.exp = d[~blank].reset_index(drop=True)
            except ValueError as e:
                self.problem(f"the tunnel table cannot be read: {e}")
        self.exp_info = self._tunnel_info(cfg)
        self.digital = {}
        for t, rel in (cfg.get("tunnel_digital") or {}).items():
            q = self.p(rel)
            if q.exists():
                self.digital[int(t)] = exp.load_tmr_dat(q)
                self.reg(q, "NASA digital copy of the tunnel data")

    def _tunnel_info(self, cfg):
        """How the tunnel table was made and whether it is the recorded one. Every entry may be missing (None)."""
        d = dict(status_counts={}, source_counts={}, readers_differ=None, checked=None, check_wrong=None, recorded_utc=None,
                 recorded_unchanged=None)
        if self.exp is None:
            return d
        d["status_counts"] = {k: int(v) for k, v in self.exp.status.value_counts().items()}
        d["source_counts"] = {k: int(v) for k, v in self.exp.source.value_counts().items()}
        p = self.p(cfg.get("tunnel_report", ""))
        if cfg.get("tunnel_report") and p.is_file() and not self.exp_preliminary:
            try:
                r = io.read_json(p)
                acc = r.get("accuracy_vs_nasa_digital") or {}
                d.update(readers_differ=(r.get("totals") or {}).get("readers_differ"),
                         checked=sum(v["final"]["of"] for v in acc.values()) or None,
                         check_wrong=sum(v["final"]["wrong"] for v in acc.values()) if acc else None)
                self.reg(p, "transcription report of the tunnel data")
            except (ValueError, KeyError) as e:
                self.problem(f"the transcription report cannot be read: {e}")
        p = self.p(cfg.get("recorded_hashes", ""))
        if cfg.get("recorded_hashes") and p.is_file() and not self.exp_preliminary:
            rec = [m for line in p.read_text(encoding="utf-8").splitlines()
                   if (m := re.match(r"([0-9a-f]{64})\s+(\S+)\s+\S+\s+(\d{4}-\d\d-\d\dT[\d:]+Z)", line)) and m[2] == self.exp_file]
            if rec:
                now = self.files[self.exp_file]["sha256"]
                hit = rec[-1][1] == now                     # the newest entry decides: a corrected table has to be recorded again
                d.update(recorded_utc=rec[-1][3], recorded_unchanged=hit)
                if not hit:
                    self.problem(f"{self.exp_file} is not the table whose sha256 was recorded in {cfg['recorded_hashes']} on {rec[-1][3]}")
        return d

    def tests(self):
        """Condition of every test of the tunnel table, in the order of the numbers."""
        if self.exp is None:
            return pd.DataFrame(columns=["test", "mach", "alpha_deg", "re_million", "taps"])
        g = self.exp.groupby("test")
        d = g[["mach", "alpha_deg", "re_million"]].first()
        d["taps"] = g.size()
        return d.reset_index()

    def test_taps(self, test):
        return self.exp[self.exp.test == test].reset_index(drop=True)

    def no_verdict(self, test):
        """Why the tunnel table allows no verdict for a test, or None."""
        n = 0 if self.exp is None else int((self.exp.test == test).sum())
        if not n:
            return f"no tunnel data for test {test}"
        if n != rules.N_TAPS:
            return f"only {n} of {rules.N_TAPS} taps of test {test} are in the tunnel table"
        if self.exp_info["recorded_unchanged"] is False:
            return f"the tunnel table is not the one whose sha256 was recorded on {self.exp_info['recorded_utc']}"
        return None

    # ------------------------------------------------------------------ NASA
    def _nasa(self):
        d = self.p(self.cfg["nasa_dir"])
        self.nasa_forces, self.nasa_curves = None, {}
        f = d / "combined_forces_pitchmom_maxmut.dat"
        if f.exists():
            self.nasa_forces = nasa_forces(f)
            self.reg(f, "NASA forces against grid size")
        else:
            self.problem(f"NASA's table of forces is not in {self.cfg['nasa_dir']}: V3 and V4 are judged with the numbers of the plan, and the values of the single codes are left out. tools/fetch_nasa.sh gets the file")
        curves = [d / f"{code}_OM6_A3p06_CP.dat" for code in ("CFL3D", "FUN3D", "USM3D")]
        if gone := [f.name for f in curves if not f.exists()]:
            self.problem(f"NASA's pressure files are not in {self.cfg['nasa_dir']} ({', '.join(gone)}): the comparisons of the pressure with these codes are left out. tools/fetch_nasa.sh gets the files")
        for code, f in zip(("CFL3D", "FUN3D", "USM3D"), curves):
            if f.exists():
                self.reg(f, "NASA Cp curves")
                for lv in ("L1", "L3"):
                    try:
                        self.nasa_curves[(code, lv)] = refdata.load_cp_curves(f, lv)
                    except ValueError as e:
                        self.problem(str(e))

    # ------------------------------------------------------------------ flat plate, grids
    def _flat_plate(self):
        self.flat = None
        for rel in self.cfg.get("flat_plate", []):
            p = self.p(rel)
            if p.exists():
                try:
                    self.flat = io.read_json(p)
                    self.flat_file = self.reg(p, "flat-plate verification")
                except ValueError as e:
                    self.problem(f"{rel}: {e}")
                break

    def _grids(self):
        out = {}
        for p in sorted(self.p(self.cfg.get("grids_dir", "data/grids")).glob("g?/grid.json")):
            try:
                g = io.read_json(p)
            except ValueError:
                self.problem(f"{self.rel(p)} cannot be read")
                continue
            out[g.get("grid_id", p.parent.name)] = dict(g, _dir=p.parent)
            self.reg(p, "grid properties")
        return out

    # ------------------------------------------------------------------ selection
    def find(self, solver=None, grid=None, mach=None, alpha=None, tag=None, counted=None, m_tol=5.1e-5, a_tol=5.1e-3):
        out = []
        for c in self.cases:
            if solver and c.solver != solver or grid and c.grid != grid or tag and c.ids["tag"] != tag:
                continue
            # by the id: a record that contradicts its own id must be found under the id, so that the reason can be given
            if mach is not None and abs(c.ids["mach"] - mach) > m_tol or alpha is not None and abs(c.ids["alpha_deg"] - alpha) > a_tol:
                continue
            if counted is not None and c.counted != counted:
                continue
            out.append(c)
        # counted runs first, then production records, then ids without a suffix
        return sorted(out, key=lambda c: (not c.counted, c.source != "production", c.ids["extra"] != "", c.id))

    def one(self, **kw):
        c = self.find(**kw)
        return c[0] if c else None


def nasa_forces(path) -> pd.DataFrame:
    """The NASA table of forces against grid size. Columns code, n, CL, CD, CDp, CDv, CMy (superseded rows left out)."""
    rows, code = [], None
    for line in Path(path).read_text().splitlines():
        s = line.strip()
        m = re.search(r't="([^"]+)"', s)
        if s.lower().startswith("zone") and m:
            code = m[1]
            continue
        if not s or s.startswith("#") or code is None or s.lower().startswith("variables"):
            continue
        v = [float(x) for x in s.split()]
        if len(v) != 9:
            raise ValueError(f"{path}: row with {len(v)} columns: {s[:60]}")
        rows.append((code, int(v[0]), *v[3:8]))
    d = pd.DataFrame(rows, columns=["code", "n", "CL", "CD", "CDp", "CDv", "CMy"])
    names = {"USM3D SA-neg, FO turb, Prism_Hex": "USM3D prism/hex", "USM3D SA-neg, FO turb, Tetrahedral": "USM3D tetrahedra"}
    d["code"] = d.code.replace(names)
    d["count"] = np.where(d.code.str.startswith("FUN3D"), "nodes", "cells")
    return d.sort_values(["code", "n"], ascending=[True, False], ignore_index=True)

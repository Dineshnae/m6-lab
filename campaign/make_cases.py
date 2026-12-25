#!/usr/bin/env python3
"""Write the campaign table(s) from campaign/PLAN.md. Python standard library only; runs on the machines.

Public table (campaign/cases.csv):
    python3 campaign/make_cases.py [--force]
Private table of the hidden sweep points (block D), kept outside the repository:
    python3 campaign/make_cases.py --hidden ~/m6/bench/hidden/design_hidden.csv \
        --hidden-out ~/m6/bench/hidden/cases_hidden.csv [--hidden-only]

An existing table that differs is only replaced with --force, because it is edited by hand.
Columns are described in campaign/README.md.
"""
import argparse
import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
COLUMNS = ["case_id", "block", "priority", "machine", "solver", "grid", "mach", "alpha_deg", "re", "re_length",
           "t_inf", "tag", "cores", "start", "start_from", "max_iter", "max_seconds", "make_args", "run_args",
           "post_args", "visibility", "enabled", "note"]
LIMITS = {**dict.fromkeys(("g0", "g1"), (4000, 1500)), "g2": (5000, 4500),
          "g3": (6000, 21600), "g4": (6000, 43200)}
# priority = base + 10 x position in the block, so there is room to insert rows
BASE = dict(A=1000, F=2000, B=3000, I=4000, C=5000, E=6000, D=7000, J1=8000, G=9000, H=10000, J2=11000)
# who runs what: PLAN.md section 5, amendments of 2026-12-23 19:17 and 19:34 IST (two cases side by side on 4 cores each;
# training points 1 to 12 on machine 2, 13 to 40 on machine 1)
MACHINE = dict(A=2, B=2, I=2, C=1, F=2, D=1, E=1, J1=1, G=1, H=1, J2=1)
CORES = 4
RE_TUN = dict(re=11.72e6, re_length="mac")          # mac = 0.64607 m


def case_id(solver, grid, mach, alpha, tag):
    a = round(alpha * 100)
    return f"{solver}_{grid}_m{round(mach * 10000):05d}_a{'-' if a < 0 else ''}{abs(a):04d}_{tag}"


class Table:
    def __init__(self):
        self.rows, self.n = [], {}

    def add(self, block, grid, mach, alpha, tag, re, re_length, start="cold", start_from="", solver="hisa", machine=0,
            visibility="public", enabled=1, note="", make_args="", run_args=""):
        k = self.n[block] = self.n.get(block, 0) + 1
        it, sec = LIMITS[grid]
        cid = case_id(solver, grid, mach, alpha, tag)
        self.rows.append(dict(
            case_id=cid, block=block, priority=BASE[block] + 10 * k, machine=machine or MACHINE[block], solver=solver, grid=grid,
            mach=f"{mach:.4f}", alpha_deg=f"{alpha:.2f}", re=f"{re:.6g}", re_length=re_length, t_inf=300, tag=tag, cores=CORES,
            start=start, start_from=start_from, max_iter=it, max_seconds=sec, make_args=make_args, run_args=run_args,
            # the sheared wing is not our planform: taps keep their distance from its own leading edge
            post_args="",
            visibility=visibility, enabled=enabled, note=note))
        return cid


def read_tests(path):
    seen = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            seen.setdefault(int(r["test"]), (float(r["mach"]), float(r["alpha_deg"]), float(r["re_million"])))
    return seen


def public_table(train, tests):
    t = Table()
    nasa = dict(mach=0.84, alpha=3.06, tag="nasa", re=14.6e6, re_length="root")
    # A
    t.add("A", "g0", **nasa)
    n = {"g1": t.add("A", "g1", **nasa)}
    n["g2"] = t.add("A", "g2", **nasa, start="mapped", start_from=n["g1"])
    n["g3"] = t.add("A", "g3", **nasa, start="mapped", start_from=n["g2"])
    for g in ("g1", "g2"):
        t.add("A", g, **nasa, solver="su2", note="second solver; run with cfd/su2 (NOTES.md there)")
    # B
    m, a, r = tests[2308]
    anchor = {g: t.add("B", g, m, a, "tun", r * 1e6, "mac", "warm", n[g], note="test 2308") for g in ("g2", "g3")}
    # I
    t.add("I", "g4", **nasa, start="mapped", start_from=n["g3"])
    # C
    with open(train, newline="") as f:
        for r in csv.DictReader(f):
            t.add("C", "g2", float(r["mach"]), float(r["alpha_deg"]), "swp", **RE_TUN, start="nearest",
                  machine=2 if int(r["order"]) <= 12 else 1, note=f"training point {r['order']}")
    # E: groups 0.84, 0.88, 0.92, 0.70; inside a group outwards from alpha 3.06, so each run has a near neighbour
    group = lambda m: min((0.84, 0.88, 0.92, 0.70), key=lambda g: abs(g - m))
    order = [0.84, 0.88, 0.92, 0.70]
    for k, (m, a, r) in sorted(tests.items(), key=lambda q: (order.index(group(q[1][0])), abs(q[1][1] - 3.06), q[0])):
        if k != 2308:
            t.add("E", "g2", m, a, "tun", r * 1e6, "mac", "nearest", note=f"test {k}")
    # J1
    m, a, r = tests[2308]
    for dm, da in ((0.002, 0), (-0.002, 0), (0, 0.05), (0, -0.05)):
        t.add("J1", "g2", m + dm, a + da, "sens", r * 1e6, "mac", "warm", anchor["g2"],
              note="test 2308 with " + (f"Mach {dm:+.3f}" if dm else f"alpha {da:+.2f} deg"))
    # H
    t.add("H", "g3", **nasa, solver="su2", note="second solver; run with cfd/su2 (NOTES.md there)")
    # J2. The first corner is training point 1, so a g2 case exists in block C; the second has its own (PLAN.md, 24 December 07:51 IST).
    t.add("J2", "g1", 0.695, 0.0, "swp", **RE_TUN, note="grid ladder, corner 1")
    t.add("J2", "g3", 0.695, 0.0, "swp", **RE_TUN, start="mapped", start_from=case_id("hisa", "g2", 0.695, 0.0, "swp"),
          note="grid ladder, corner 1")
    p = t.add("J2", "g1", 0.88, 4.0, "swp", **RE_TUN, note="grid ladder, corner 2")
    p = t.add("J2", "g2", 0.88, 4.0, "swp", **RE_TUN, start="mapped", start_from=p, note="grid ladder, corner 2")
    t.add("J2", "g3", 0.88, 4.0, "swp", **RE_TUN, start="mapped", start_from=p, note="grid ladder, corner 2")
    return t.rows


def hidden_table(path):
    t = Table()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            t.add("D", "g2", float(r["mach"]), float(r["alpha_deg"]), "swp", **RE_TUN, start="nearest",
                  visibility="hidden", note=f"hidden point {r['order']} ({r['kind']})")
    return t.rows


def write(path, rows, force, private=False):
    ids = [r["case_id"] for r in rows]
    if len(set(ids)) != len(ids):
        sys.exit("error: duplicate case_id" + ("" if private else ": " + ", ".join(sorted({i for i in ids if ids.count(i) > 1}))))
    b = io.StringIO()
    w = csv.DictWriter(b, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    text = b.getvalue()
    if os.path.exists(path) and not force:
        if open(path, newline="").read() == text:
            print("unchanged:", path)
            return
        sys.exit(f"error: {path} exists and differs (edited by hand?); use --force to replace it")
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    with os.fdopen(fd, "w", newline="") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    count = {}
    for r in rows:
        k = (r["block"], "on" if r["enabled"] else "off")
        count[k] = count.get(k, 0) + 1
    print(f"wrote {len(rows)} rows to {path}:", " ".join(f"{b}={n}{'' if s == 'on' else '(off)'}" for (b, s), n in count.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--train", default=os.path.join(HERE, "design_train.csv"))
    ap.add_argument("--tests", help="tunnel data; default data/exp/agard_ar138_m6.csv, else the preliminary file")
    ap.add_argument("--out", default=os.path.join(HERE, "cases.csv"))
    ap.add_argument("--hidden", help="private design file: order, kind, mach, alpha_deg")
    ap.add_argument("--hidden-out", help="private table to write, outside the repository")
    ap.add_argument("--hidden-only", action="store_true", help="do not touch the public table")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if bool(a.hidden) != bool(a.hidden_out) or (a.hidden_only and not a.hidden):
        ap.error("--hidden and --hidden-out go together")
    if not a.hidden_only:
        cand = [a.tests] if a.tests else [os.path.join(REPO, p) for p in ("data/exp/agard_ar138_m6.csv",
                                                                          "data/interim/agard_check/prelim.csv")]
        tests = next((p for p in cand if os.path.exists(p)), None)
        if not tests:
            sys.exit("error: no tunnel test list, tried " + ", ".join(cand))
        print("tunnel tests from", tests)
        d = read_tests(tests)
        if len(d) != 30:
            print(f"warning: {len(d)} tunnel tests found, 30 expected", file=sys.stderr)
        write(a.out, public_table(a.train, d), a.force)
    if a.hidden:
        out = os.path.realpath(os.path.expanduser(a.hidden_out))
        if out.startswith(os.path.realpath(REPO) + os.sep):
            sys.exit("error: the private table must stay outside the repository")
        write(out, hidden_table(os.path.expanduser(a.hidden)), a.force, private=True)


if __name__ == "__main__":
    main()

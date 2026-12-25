"""Follow-up of verify_m6_hidden.py. Prints counts, yes/no and JSON paths, never a value.

    python verify_m6_hidden2.py which FILE [FILE ..]     which hidden conditions does a file name: only the two outside points, or others?
    python verify_m6_hidden2.py where FILE.json          JSON path of numbers that agree with two loads of one hidden run
    python verify_m6_hidden2.py standin HIDDEN OUT..     a finished chain with a stand-in hidden set: conditions, loads, ids and per-run scores outside HIDDEN?
"""
import csv
import json
import re
import sys
from pathlib import Path

import numpy as np

import verify_m6_hidden as V


def which(*files):
    cond, *_ = V.secrets()
    keys = list(cond)
    hull = (0.695, 0.93, 0.0, 6.1)
    out = [not (hull[0] <= m <= hull[1] and hull[2] <= a <= hull[3]) for m, a in keys]
    print("hidden conditions:", len(keys), "| outside the training rectangle:", sum(out))
    for f in files:
        t = Path(f).expanduser().read_text(errors="ignore")
        hit = [bool(re.search(rf"m{round(1e4 * m):05d}_a{round(100 * a):04d}|(?<![\d.]){m:g}0*(?!\d)[^\n]{{0,120}}?(?<![\d.]){a:g}(?:\.?0*)(?!\d)", t)) for m, a in keys]
        print(f"  {Path(f).name}: outside points named {sum(h and o for h, o in zip(hit, out))}, other hidden points named {sum(h and not o for h, o in zip(hit, out))}")


def where(file):
    _, loads, *_ = V.secrets()
    near = []

    def walk(o, p):
        if isinstance(o, dict):
            [walk(v, f"{p}.{k}") for k, v in o.items()]
        elif isinstance(o, list):
            [walk(v, f"{p}[]") for v in o]
        elif isinstance(o, float):
            near.append((p, abs(o)))
    walk(json.loads(Path(file).expanduser().read_text()), "")
    for i, (p, v) in enumerate(near):
        for r in loads:
            for j, x in enumerate(r):
                if x > 1e-3 and v == round(x, len(str(v).split(".")[1])) and len(str(v)) >= 6:
                    for q, w in near[i + 1:i + 12]:
                        for k, y in enumerate(r):
                            if k != j and y > 1e-3 and w == round(y, len(str(w).split(".")[1])) and len(str(w)) >= 5:
                                print("  numbers agree at", p, "and", q, "with", len(str(v)) - 2, "and", len(str(w)) - 2, "decimals")


def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def standin(hidden, *outs):
    h = Path(hidden)
    c, l, s = rows(h / "cases.csv"), rows(h / "loads.csv"), rows(h / "scores/runs.csv")
    ids = [r["case_id"] for r in c]
    vals = {}
    for r in l:
        for k in ("CL", "CD", "CMy"):
            vals[f"load {r['case_id']} {k}"] = float(r[k])
    for r in s:
        for k in ("rmse", "mse", "mae", "max_abs", "cov90", "z_max"):
            if r.get(k) and float(r[k]) not in (0.0, 1.0):
                vals[f"score {r['model']} {r['case_id']} {k}"] = float(r[k])
    secs = rows(h / "scores/sections.csv")
    for r in secs:
        vals[f"section {r['model']} {r['case_id']} {r['eta']}"] = float(r["section_rmse"])
    for r in rows(h / "scores/loads.csv"):
        if float(r["error"]):
            vals[f"load error {r['model']} {r['case_id']} {r['load']}"] = float(r["error"])
    arr = np.sort(np.abs(np.array(list(vals.values()))))
    number = re.compile(r"-?\d+\.\d{5,}(?:e-?\d+)?|-?\d\.\d+e-\d+")
    idre = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, ids)) + r")(?![\w-])")
    print("stand-in hidden runs", len(ids), "| values of single runs searched:", len(vals))
    n = chance = 0
    for o in outs:
        for f in Path(o).rglob("*"):
            if not f.is_file() or f.suffix not in (".json", ".csv", ".md", ".log", ".txt"):
                continue
            t = f.read_text(errors="ignore")
            n += 1
            if idre.search(t):
                print("  id of a hidden run in", f.name)
            for r in c:
                if re.search(rf"(?<![\d.]){float(r['mach']):g}0*(?!\d)[^\n]{{0,60}}?(?<![\d.]){float(r['alpha_deg']):g}0*(?!\d)", t):
                    print("  a hidden condition in", f.name)
            x = np.abs(np.array([float(q) for q in number.findall(t)]))
            x = x[x > 1e-9]
            if len(x):
                i = np.clip(np.searchsorted(arr, x), 1, len(arr) - 1)
                d = np.minimum(np.abs(arr[i] - x), np.abs(arr[i - 1] - x)) / x
                k = int((d < 1e-6).sum())
                if k:
                    print(f"  {k} numbers of {len(x)} in {f.name} agree with a value of a single hidden run to 1e-6")
                chance += len(x)
    # the whole aggregate, key by key: does any entry equal a single run's value?
    print("files searched", n, "numbers", chance)


if __name__ == "__main__":
    {"which": which, "where": where, "standin": standin}[sys.argv[1]](*sys.argv[2:])

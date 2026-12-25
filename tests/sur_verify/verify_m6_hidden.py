"""Does hidden material lie outside ~/m6/bench/hidden? Runs on a machine, reads the hidden tables there, prints file names and counts only.

    python verify_m6_hidden.py FOLDER [FOLDER ..]

Looks for: names m....._a.... of hidden conditions, Mach and alpha of a hidden run within 120 characters of each other, loads of a hidden
run with five or more digits, the salt, copies of hidden surface files. A path that itself holds a hidden condition is not printed.
Conditions that also belong to a public run are left out of the search.
"""
import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path

H = Path("~/m6/bench/hidden").expanduser()
TEXT = {".json", ".csv", ".md", ".txt", ".log", ".sh", ".py", ".html", ".js", ".mjs", ".dat", ".yaml", ".yml", ".toml", ".cfg", ".tsv", ".done", ".pid", ".tsp", "", ".svg",
        ".jsonl", ".release", ".holders", ".inp", ".nml", ".sha256", ".patch", ".diff"}


def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def public():
    out = set()
    for f in (Path(__file__).parent / "code/campaign/cases.csv",):
        out |= {(round(float(r["mach"]), 4), round(float(r["alpha_deg"]), 2)) for r in rows(f)}
    for r in rows(Path(__file__).parent / "code/data/exp/agard_ar138_m6.csv"):
        out.add((round(float(r["mach"]), 4), round(float(r["alpha_deg"]), 2)))
    return out


def secrets():
    pub, cond, loads, src = public(), {}, [], []
    for f in sorted(H.glob("cases_*.csv")):
        for r in rows(f):
            if "mach" in r and "alpha_deg" in r and r["mach"]:
                c = (round(float(r["mach"]), 4), round(float(r["alpha_deg"]), 2))
                if c not in pub:
                    cond.setdefault(c, f.name)
        src.append((f.name, len(rows(f))))
    for f in H.rglob("run_summary.json"):
        try:
            s = json.loads(f.read_text())
            loads.append([abs(float(s["coefficients_last"][k])) for k in ("CL", "CD", "CMy")])
        except (ValueError, KeyError, TypeError):
            pass
    salts = [t for f in H.rglob("*salt*") if f.is_file() and f.stat().st_size < 4096 for t in [f.read_text(errors="ignore").strip()] if len(t) >= 8]
    vtp = {hashlib.sha256(f.read_bytes()).hexdigest() for f in H.rglob("wing.vtp")}
    return cond, loads, salts, vtp, src


def others(cond):
    """Conditions of the benchmark cases: from every table and every folder name below the hidden folder, without the public ones and the twelve points."""
    pub, out = public(), set()
    for f in H.rglob("*.csv"):
        try:
            for r in rows(f):
                if r.get("mach") and r.get("alpha_deg"):
                    out.add((round(float(r["mach"]), 4), round(float(r["alpha_deg"]), 2)))
        except (ValueError, UnicodeDecodeError, csv.Error):
            pass
    for f in H.rglob("*"):
        for m, a in re.findall(r"m(\d{5})_a(-?\d{3,4})(?!\d)", f.name):
            out.add((int(m) / 1e4, int(a) / 100))
    return {c for c in out if c not in pub and c not in cond}


def blocks(folders):
    """Copies of the campaign table outside the hidden folder that still hold rows of blocks F and G."""
    for folder in folders:
        for f in Path(folder).expanduser().rglob("cases*.csv"):
            if H in f.parents or f.is_symlink():
                continue
            try:
                r = rows(f)
            except (UnicodeDecodeError, csv.Error, OSError):
                continue
            n = sum(q.get("block") in ("F", "G") for q in r)
            if n:
                print("  ", str(f).replace(str(Path.home()), "~"), "rows of blocks F and G:", n)


def num(v, digits):
    s = f"{v:.{digits}f}"
    return {s, s.rstrip("0").rstrip(".")}


def main(folders):
    cond, loads, salts, vtp, src = secrets()
    print("hidden tables read:", len(src), "| conditions that are not public:", len(cond), "| loads:", len(loads), "| salts:", len(salts), "| surface files:", len(vtp))
    more = others(cond)
    print("benchmark conditions besides these:", len(more))
    blocks(folders)
    both = [*cond, *more]
    names = re.compile("|".join(f"m{round(1e4 * m):05d}_a{'-' if a < 0 else ''}{abs(round(100 * a)):0{3 if a < 0 else 4}d}" for m, a in both) or "$^")
    near = [re.compile(rf"(?<![\d.]){re.escape(f'{m:g}')}0*(?![\d.]*\d)[^\n\d]{{0,30}}?(?<![\d.]){re.escape(f'{a:g}')}(?:\.?0*)(?![\d.]*\d)") for m, a in more]
    pair = []
    for k, (m, a) in enumerate(cond):
        ma = "|".join(re.escape(x) for x in sorted(num(m, 4) | num(m, 3) if round(m, 3) == m else num(m, 4), key=len, reverse=True))
        al = "|".join(re.escape(x) for x in sorted(num(a, 2) | {f"{a:.1f}"} if round(a, 1) == a else num(a, 2), key=len, reverse=True))
        pair.append((k, re.compile(rf"(?<![\d.])(?:{ma})0*(?![\d.]*\d)[^\n]{{0,120}}?(?<![\d.])(?:{al})0*(?!\d)(?!\.\d)")))
    mach = re.compile("|".join(sorted({re.escape(f"{m:g}") for m, _ in cond}, key=len, reverse=True)) or "$^")
    # a hit needs two loads of the same hidden run, each with four or more digits, at most 200 characters apart: a single number can agree by chance
    forms = lambda v: {s for d in (4, 5, 6, 7, 8, 9) for s in (f"{v:.{d}g}", f"{v:.{d}f}") if "e" not in s and len(s.replace("0.", "", 1).lstrip("0")) >= 4}
    own = {}
    for k, r in enumerate(loads):
        for j, v in enumerate(r):
            for s in forms(v) if v >= 1e-3 else ():
                own.setdefault(s, set()).add((k, j))
    number = re.compile(r"(?<![\d.])0\.\d{4,}")
    n = 0
    hits = {}
    for folder in folders:
        for root, dirs, files in os.walk(Path(folder).expanduser()):
            root = Path(root)
            if root == H or H in root.parents:
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "node_modules", "site-packages", "processor0", "polyMesh")]
            for f in files:
                p = root / f
                try:
                    size = p.stat().st_size
                except OSError:
                    continue
                if f == "wing.vtp":
                    n += 1
                    if hashlib.sha256(p.read_bytes()).hexdigest() in vtp:
                        hits.setdefault(p, {})["copy of a hidden surface"] = 1
                    continue
                if p.suffix.lower() not in TEXT or size > 6e6 or p.is_symlink():
                    continue
                n += 1
                t = p.read_text(errors="ignore")
                q = {}
                if (k := len(names.findall(t))):
                    q["condition in a case name"] = k
                if names.search(str(p)):
                    q["condition in the path"] = 1
                if mach.search(t):
                    found = [k for k, r in pair if r.search(t)]
                    if found:
                        q["Mach and alpha together, different conditions"] = len(found)
                if (k := sum(bool(x.search(t)) for x in near)):
                    q["benchmark condition, Mach next to alpha"] = k
                if any(s in t for s in salts):
                    q["salt"] = 1
                if len(t) < 3e6:
                    at = [(m.start(), own[m[0]]) for m in number.finditer(t) if m[0] in own]
                    lv = {k for i, (a, x) in enumerate(at) for b, y in at[i + 1:i + 12] if b - a <= 200 for k, j in x for k2, j2 in y if k == k2 and j != j2}
                    if lv:
                        q["two loads of one hidden run"] = len(lv)
                if q:
                    hits[p] = q
    print("files searched:", n, "| files with a hit:", len(hits))
    for p, q in sorted(hits.items(), key=lambda t: str(t[0])):
        print("  ", str(p).replace(str(Path.home()), "~") if not names.search(str(p)) else f"<name withheld> in {names.sub('<condition>', str(p.parent))}", q)


if __name__ == "__main__":
    main(sys.argv[1:])

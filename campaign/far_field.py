#!/usr/bin/env python3
"""Was every run really made at the condition in its name, and is every cell of it possible? Reads both from the last stored solution of each run.

    far_field.py [<folder with run folders> ...] [--csv <file>]        public runs, one line each
    far_field.py --hidden                                              hidden runs: only the number of runs and the largest differences

Many runs start from the solution of a neighbouring condition. A tool that copies the boundary values too would leave the old free stream in place,
and the forces of such a run look plausible. So nothing here is taken from the case folder's own notes: the expected free stream is computed from
Mach number, angle and Reynolds number in the design table, and it is compared with the far-field entries and face values in the stored fields U, p and T.
Written after two trial runs outside this campaign were caught with the free stream of their start solution.

The second check looks at the temperature of every cell, relative to the stagnation temperature. A few broken cells show neither in the forces nor in the
residuals: in another trial run outside this campaign four cells close to zero kelvin stayed unnoticed until a run that started from it broke down.
Exit code 1 if a free stream differs or a cell is colder than a local Mach number of 3 would make it. Cells that are too hot are only counted.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

import numpy as np

HOME = Path.home() / "m6"
GAMMA, R, AS, TS = 1.4, 287.05, 1.4584e-06, 110.33                       # air; Sutherland's law
LENGTH = {"root": 0.810491484086, "mac": 0.64607}                        # metres
LIMIT = dict(mach=1e-3, alpha_deg=0.01, p=1e-3, T=1e-3)                  # differences of the medians; p and T relative
SIZE = dict(scalar=1, sphericalTensor=1, vector=3, symmTensor=6, tensor=9)
COLD, HOT = 0.357, 1.05                                                  # cell temperature over stagnation temperature: a local Mach number of 3; 5 % above what this flow can reach
ENTRY_LIMIT = 1e-5                                                       # relative difference of the free stream that the boundary condition itself is given


def expected(mach, alpha, re_, length, T):
    a, mu = np.sqrt(GAMMA * R * T), AS * T**1.5 / (T + TS)
    return dict(U=mach * a * np.array([np.cos(np.radians(alpha)), 0.0, np.sin(np.radians(alpha))]), p=re_ * mu / (mach * a * length) * R * T, T=T)


def patch(path, name=b"farfield"):
    """Entries of one patch of a stored field: text entries as text, lists as arrays."""
    s = path.read_bytes()
    k = s.rindex(b"boundaryField")
    k = s.index(b"{", s.index(b"\n    " + name + b"\n", k)) + 1
    binary = re.search(rb"format\s+binary", s[:2000]) is not None
    out = {}
    while m := re.compile(rb"\s*(\w+)\s+").match(s, k):
        key, k = m[1].decode(), m.end()
        if v := re.compile(rb"nonuniform List<(\w+)>\s*(\d+)\s*\(").match(s, k):
            c, n = SIZE[v[1].decode()], int(v[2])
            if binary:
                end = v.end() + 8 * n * c
                x = np.frombuffer(s, "<f8", n * c, v.end())
            else:
                end = re.compile(rb"\)\s*;").search(s, v.end()).start()
                x = np.array(s[v.end():end].replace(b"(", b" ").replace(b")", b" ").split(), float)
            out[key] = x.reshape(n, c)
            k = s.index(b";", end) + 1
        else:
            e = s.index(b";", k)
            out[key] = s[k:e].decode().strip()
            k = e + 1
    return out


def numbers(v):
    """A text entry as numbers: '119553.9', 'uniform 300', '( 241.3 0 0 )'."""
    return np.array([float(x) for x in re.findall(r"[-+]?\d[\d.]*(?:[eE][-+]?\d+)?", v)])


def values(e):
    return e["value"] if isinstance(e["value"], np.ndarray) else numbers(e["value"])[None, :]


def cells(path, mach, T):
    """Coldest and hottest cell relative to the stagnation temperature, and how many cells lie beyond the two limits."""
    s = path.read_bytes()
    m = re.compile(rb"internalField\s+nonuniform\s+List<scalar>\s*(\d+)\s*\(").search(s)
    if re.search(rb"format\s+binary", s[:2000]):
        x = np.frombuffer(s, "<f8", int(m[1]), m.end())
    else:
        x = np.array(s[m.end():s.index(b")", m.end())].split(), float)
    x = x / (T * (1 + (GAMMA - 1) / 2 * mach**2))
    return dict(coldest=float(x.min()), hottest=float(x.max()), n_cold=int((x < COLD).sum()), n_hot=int((x > HOT).sum()))


def last_state(d):
    t = [x for x in d.iterdir() if x.is_dir() and re.fullmatch(r"\d+(\.\d+)?", x.name) and x.name != "0" and all((x / f).is_file() for f in "UpT")]
    return max(t, key=lambda x: float(x.name)) if t else None


def compare(d, row):
    t = last_state(d)
    if t is None:
        return None
    e = {f: patch(t / f) for f in "UpT"}
    x = expected(float(row["mach"]), float(row["alpha_deg"]), float(row["re"]), LENGTH[row["re_length"]] if row["re_length"] in LENGTH else float(row["re_length"]), float(row["t_inf"]))
    U, p, T = values(e["U"]), values(e["p"])[:, 0], values(e["T"])[:, 0]
    out = dict(mach=np.median(np.linalg.norm(U, axis=1) / np.sqrt(GAMMA * R * T)) - float(row["mach"]),
               alpha_deg=np.degrees(np.median(np.arctan2(U[:, 2], U[:, 0]))) - float(row["alpha_deg"]), p=np.median(p) / x["p"] - 1, T=np.median(T) / x["T"] - 1)
    given = [np.abs(numbers(e[f][k]) - x[k]).max() / np.abs(x[k]).max() for f in "UpT" for k in "UpT" if isinstance(e[f].get(k), str) and numbers(e[f][k]).size]
    out.update(entry=max(given) if given else np.nan, entries=len(given), state=t.name)
    out["ok"] = bool(all(abs(out[k]) <= LIMIT[k] for k in LIMIT) and not out["entry"] > ENTRY_LIMIT)
    out.update(cells(t / "T", float(row["mach"]), float(row["t_inf"])))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="*", type=Path)
    ap.add_argument("--hidden", action="store_true")
    ap.add_argument("--csv", type=Path)
    a = ap.parse_args()
    if a.hidden:
        with open(HOME / "bench/hidden/cases_hidden.csv", newline="") as f:
            rows = {f"h{k:02d}": r for k, r in enumerate(csv.DictReader(f), 1)}
        folders = [HOME / "bench/hidden/runs"]
    else:
        with open(Path(__file__).resolve().parent / "cases.csv", newline="") as f:
            rows = {r["case_id"]: r for r in csv.DictReader(f)}
        folders = a.folders or [HOME / "runs/campaign"]
    done, skipped = {}, []
    for d in sorted(d for f in folders for d in f.iterdir() if d.is_dir() and not d.name.startswith(("_", ".", "su2_"))):
        r = compare(d, rows[d.name]) if d.name in rows else None
        if r is None:
            skipped.append(d.name)
        else:
            done[d.name] = r
    bad = [n for n, r in done.items() if not r["ok"]]
    broken = [n for n, r in done.items() if r["n_cold"]]
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["case_id", "iteration", "d_mach", "d_alpha_deg", "d_p_rel", "d_T_rel", "d_given_rel", "ok", "t_min_rel", "t_max_rel", "cells_cold", "cells_hot"])
            w.writerows([n, r["state"], *(f"{r[k]:.2e}" for k in ("mach", "alpha_deg", "p", "T", "entry")), "yes" if r["ok"] else "no",
                         f"{r['coldest']:.4f}", f"{r['hottest']:.4f}", r["n_cold"], r["n_hot"]] for n, r in done.items())
    if done:
        big = {k: max(abs(r[k]) for r in done.values()) for k in LIMIT}
        entry = [r["entry"] for r in done.values() if r["entries"]]
        print(f"{len(done)} runs read, {len(done) - len(bad)} at their condition; largest differences: Mach {big['mach']:.1e}, angle {big['alpha_deg']:.1e} deg, "
              f"pressure {big['p']:.1e}, temperature {big['T']:.1e}; given free stream found in {len(entry)} runs, largest difference {max(entry) if entry else float('nan'):.1e}")
        print(f"cells colder than {COLD} of the stagnation temperature in {len(broken)} runs" + ("" if a.hidden else
              f"; coldest cell {min(r['coldest'] for r in done.values()):.3f}, hottest {max(r['hottest'] for r in done.values()):.3f}, "
              f"at most {max(r['n_hot'] for r in done.values())} cells of a run above {HOT}"))
    else:
        print("no finished run found")
    print("not read (still running, or not in the table):", len(skipped), "" if a.hidden else " ".join(skipped))
    if bad:
        print("DIFFERENT:", len(bad), "" if a.hidden else " ".join(bad))
    if broken:
        print("BROKEN CELLS:", len(broken), "" if a.hidden else " ".join(broken))
    sys.exit(bool(bad or broken))


if __name__ == "__main__":
    main()

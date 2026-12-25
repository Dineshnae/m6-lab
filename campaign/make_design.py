#!/usr/bin/env python3
"""Sweep design of campaign/PLAN.md section 3 (numpy + scipy).

Training design (public):
    python campaign/make_design.py --train campaign/design_train.csv

Hidden design (private, never in the repository): the Sobol seed comes from a private salt file, so the
hidden points cannot be regenerated from anything that is published.
    python campaign/make_design.py --train campaign/design_train.csv \
        --salt ~/m6/bench/hidden/salt.txt --hidden ~/m6/bench/hidden/design_hidden.csv \
        --hidden-hash campaign/design_hidden.sha256

Rules (fixed before any sweep run):
  * rectangle Mach 0.70 to 0.92, alpha 0 to 6 deg; Mach rounded to 4 decimals, alpha to 2
  * training: scrambled Sobol, seed 2308, 64 points drawn, the first 40 used in order; the first 8 are replaced
    by the hull: the four corners and the four edge mid-points of the slightly larger rectangle Mach 0.695 to 0.93,
    alpha 0 to 6.1 deg, so that all 30 tunnel conditions lie inside the training range (PLAN.md section 5)
  * hidden: scrambled Sobol with a seed derived from the private salt; points are taken in order and a point is
    skipped when it is closer than 0.012 in Mach AND closer than 0.35 deg in alpha to a training point or to an
    earlier hidden point; the first 10 kept points are used; two fixed points outside the range are appended;
    they come from a private file as well.
    They were drawn while the hull was still the rectangle itself (HULL_FIRST). The hull points have only moved
    outwards since, away from every hidden point, so the distance rule still holds and the hidden points are unchanged
"""
import argparse
import csv
import hashlib
import os

import numpy as np
from scipy.stats import qmc

M_LO, M_HI, A_LO, A_HI = 0.70, 0.92, 0.0, 6.0
N_TRAIN, N_HIDDEN_INSIDE, BATCH = 40, 10, 8
D_MACH, D_ALPHA = 0.012, 0.35
HULL_FIRST = [(0.70, 0.0), (0.92, 0.0), (0.70, 6.0), (0.92, 6.0), (0.81, 0.0), (0.81, 6.0), (0.70, 3.0), (0.92, 3.0)]
HULL = [(0.695, 0.0), (0.93, 0.0), (0.695, 6.1), (0.93, 6.1), (0.81, 0.0), (0.81, 6.1), (0.695, 3.0), (0.93, 3.0)]


def scale(u):
    m = np.round(M_LO + (M_HI - M_LO) * u[:, 0], 4)
    a = np.round(A_LO + (A_HI - A_LO) * u[:, 1], 2)
    return list(zip(m.tolist(), a.tolist()))


def too_close(p, others):
    return any(abs(p[0] - q[0]) < D_MACH and abs(p[1] - q[1]) < D_ALPHA for q in others)


def train_design(hull=HULL):
    pts = scale(qmc.Sobol(d=2, scramble=True, seed=2308).random(64))[:N_TRAIN]
    pts[: len(hull)] = hull
    assert len(set(pts)) == N_TRAIN, "duplicate training points"
    return pts


def hidden_design(train, salt, outside):
    seed = int.from_bytes(hashlib.sha256(b"m6lab-hidden-design|" + salt).digest()[:4], "big")
    cand = scale(qmc.Sobol(d=2, scramble=True, seed=seed).random(256))
    kept = []
    for p in cand:
        if too_close(p, train) or too_close(p, kept):
            continue
        kept.append(p)
        if len(kept) == N_HIDDEN_INSIDE:
            break
    assert len(kept) == N_HIDDEN_INSIDE, "not enough hidden points"
    return kept + outside


def write(path, rows, header):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--train", required=True, help="output csv of the 40 training points")
    ap.add_argument("--salt", help="private salt file; needed for the hidden design")
    ap.add_argument("--outside", help="private csv (mach, alpha_deg) with the two points outside the range")
    ap.add_argument("--hidden", help="output csv of the 12 hidden points (keep it out of the repository)")
    ap.add_argument("--hidden-hash", help="output file with the salted sha256 of the hidden csv (publishable)")
    a = ap.parse_args()

    train = train_design()
    rows = [(i + 1, i // BATCH + 1, "hull" if i < len(HULL) else "sobol", "%.4f" % m, "%.2f" % al)
            for i, (m, al) in enumerate(train)]
    write(a.train, rows, ["order", "batch", "kind", "mach", "alpha_deg"])
    print("training points:", len(train), "->", a.train)

    if a.hidden:
        if not (a.salt and a.outside):
            raise SystemExit("--hidden needs --salt and --outside")
        outside = [(float(r["mach"]), float(r["alpha_deg"])) for r in csv.DictReader(open(os.path.expanduser(a.outside), newline=""))]
        salt = open(os.path.expanduser(a.salt), "rb").read().strip()
        if len(salt) < 32:
            raise SystemExit("salt file is too short")
        hid = hidden_design(train_design(HULL_FIRST), salt, outside)
        rows = [(i + 1, "inside" if i < N_HIDDEN_INSIDE else "outside", "%.4f" % m, "%.2f" % al)
                for i, (m, al) in enumerate(hid)]
        write(os.path.expanduser(a.hidden), rows, ["order", "kind", "mach", "alpha_deg"])
        print("hidden points:", len(hid), "-> (private file)")
        if a.hidden_hash:
            body = open(os.path.expanduser(a.hidden), "rb").read()
            digest = hashlib.sha256(salt + b"|" + body).hexdigest()
            with open(a.hidden_hash, "w", newline="") as fh:
                fh.write("sha256(salt | design_hidden.csv) = %s\n" % digest)
            print("salted hash ->", a.hidden_hash)
        # distances are printed, the points are not
        dm = min(max(abs(p[0] - q[0]) / D_MACH, abs(p[1] - q[1]) / D_ALPHA) for p in hid[:N_HIDDEN_INSIDE] for q in train)
        print("smallest scaled distance of an inside hidden point to a training point: %.2f (must be >= 1)" % dm)


if __name__ == "__main__":
    main()

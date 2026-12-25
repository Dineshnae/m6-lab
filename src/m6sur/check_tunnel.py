"""Plausibility check: the run nearest to a tunnel condition against the measured pressures. Not a validation.

    python -m m6sur.check_tunnel <dataset folder> <case_2308.dat> [mach alpha]
"""
import sys

import numpy as np

from .data import Dataset

ETA = dict(zip(range(1, 8), (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99)))


def read_taps(path):
    rows = [ln.split() for ln in open(path)]
    return np.array([[float(v) for v in r] for r in rows if len(r) == 5 and r[0][0].isdigit()])


def compare(ds, i, taps, section):
    """Cp of run i at the taps of one section. Returns x/c, upper flag, Cp measured, Cp computed."""
    s = ds.section(ds.Y[i], ETA[section])
    t = taps[taps[:, 0] == section]
    up = t[:, 3] > 0
    sim = np.empty(len(t))
    for side in (True, False):
        m = s["upper"] == side
        # the leading-edge node (z = 0) belongs to both sides
        m |= np.abs(s["z"]) < 1e-9
        o = np.argsort(s["x_c"][m])
        sim[up == side] = np.interp(t[up == side, 2], s["x_c"][m][o], s["value"][m][o])
    return t[:, 2], up, t[:, 4], sim


def shock(x, cp, lo=0.15, hi=0.9):
    """x/c at the middle of the steepest compression between neighbouring points in (lo, hi)."""
    o = np.argsort(x)
    x, cp = x[o], cp[o]
    k = (x > lo) & (x < hi)
    x, cp = x[k], cp[k]
    j = int(np.argmax(np.diff(cp) / np.maximum(np.diff(x), 1e-6)))
    return 0.5 * (x[j] + x[j + 1])


def main(folder, dat, mach=0.8395, alpha=3.06):
    ds = Dataset(folder)
    taps = read_taps(dat)
    span = np.ptp(ds.X, axis=0)
    d = np.sqrt((((ds.X - [mach, alpha]) / span) ** 2).sum(1))
    print(f"{len(taps)} taps; target M {mach} alpha {alpha}")
    for i in np.argsort(d)[:2]:
        print(f"{ds.case_ids[i]} M {ds.X[i,0]} alpha {ds.X[i,1]} scaled distance {d[i]:.3f}")
        for sec in (2, 3):
            x, up, e, s = compare(ds, i, taps, sec)
            r = s - e
            rms = lambda m: np.sqrt(np.mean(r[m] ** 2))
            f = ds.section(ds.Y[i], ETA[sec])
            u = f["upper"]
            print(f"  eta {ETA[sec]:.2f} n {len(e)} rms {rms(up | ~up):.4f} upper {rms(up):.4f} lower {rms(~up):.4f} "
                  f"bias {r.mean():+.4f} max|E| {np.abs(r).max():.3f} at x/c {x[np.abs(r).argmax()]:.3f}; "
                  f"steepest rise x/c: run {shock(f['x_c'][u], f['value'][u]):.3f}, taps {shock(x[up], e[up]):.3f}; "
                  f"min Cp run {f['value'].min():.3f}, taps {e.min():.3f}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], *map(float, a[2:]))

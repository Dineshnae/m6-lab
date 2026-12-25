"""Stand-in data for the dry runs of the pipeline. Nothing written here is a result.

    python surrogate/m6/standin.py ext OUT [--source ~/m6/data/ext_immordino]
    python surrogate/m6/standin.py own OUT --source DATASET        DATASET: a folder made by m6sur.own_dataset public

ext   58 runs of the published sweep of Immordino et al. (CC-BY-4.0), moved to the faces of grid g2: 40 training runs, 6 "tunnel"
      runs, 12 "hidden" runs (10 inside the training hull, 2 outside). Its 12 test runs are not touched: that set stays closed.
own   the finished training runs of our own sweep; two of them play the tunnel tests. The real tunnel rows are left out, so the
      tunnel set stays closed as well.
Both write OUT/dataset in the format of own_dataset.py; ext also writes OUT/hidden. A stand-in tunnel run carries the number of the
nearest tunnel test, only to exercise the comparison with the taps. Splits use the conditions alone.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.spatial import ConvexHull

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from m6lab import exp, io  # noqa: E402
from m6sur import own_dataset as own  # noqa: E402
from m6sur.data import Dataset, hull_vertices  # noqa: E402

N_TRAIN, N_INSIDE = 40, 10


def unit(X):
    return (X - X.min(0)) / np.ptp(X, axis=0)


def farthest(D, chosen, pool, n):
    """Append n members of pool, each the farthest from all chosen so far."""
    chosen = list(chosen)
    for _ in range(n):
        left = [i for i in pool if i not in chosen]
        chosen.append(max(left, key=lambda i: (D[i, chosen].min(), -i)))
    return chosen


def split(X):
    """(training in design order, tunnel stand-in, hidden stand-in). Hull first, then space-filling, as in the campaign design."""
    U = unit(X)
    D, rest, out = np.linalg.norm(U[:, None] - U[None], axis=2), list(range(len(X))), []
    for _ in range(2):                                     # the two hull points whose loss shrinks the hull least become "outside"
        v = [rest[i] for i in np.flatnonzero(hull_vertices(X[rest]))]
        out.append(max(v, key=lambda i: ConvexHull(U[[k for k in rest if k != i]]).volume))
        rest.remove(out[-1])
    hull = [rest[i] for i in np.flatnonzero(hull_vertices(X[rest]))]
    train = farthest(D, hull[:1], hull, len(hull) - 1)
    train = farthest(D, train, rest, N_TRAIN - len(train))
    inside = farthest(D, train, rest, N_INSIDE)[N_TRAIN:]
    return train, [i for i in rest if i not in train + inside], inside + out


def mapper(ds, centres):
    """Sparse matrix from the nodes of ext_immordino to the face centres: linear in x/c on each side, then linear along the span."""
    P, G = np.asarray(ds.mesh["points"]), np.asarray(ds.mesh["grid_index"])     # (chordwise i, span j); j = 0 at the tip, i = 0 at the nose
    G = G[:, np.argsort(P[G[0], 1])]
    y, half = P[G[0], 1], (len(G) + 1) // 2
    side = {1: G[:half], -1: np.r_[G[:1], G[half:]]}
    row, col, val = [], [], []
    for f, c in enumerate(centres):
        g = side[1 if c[2] >= 0 else -1]
        j = int(np.clip(np.searchsorted(y, c[1]) - 1, 0, len(y) - 2))
        wy = np.clip((c[1] - y[j]) / (y[j + 1] - y[j]), 0, 1)
        lo, hi = P[g[0, j], 0] * (1 - wy) + P[g[0, j + 1], 0] * wy, P[g[-1, j], 0] * (1 - wy) + P[g[-1, j + 1], 0] * wy
        t = np.clip((c[0] - lo) / (hi - lo), 0, 1)
        for k, w in ((j, 1 - wy), (j + 1, wy)):
            x = P[g[:, k], 0]
            x = (x - x[0]) / (x[-1] - x[0])
            i = int(np.clip(np.searchsorted(x, t) - 1, 0, len(x) - 2))
            wx = np.clip((t - x[i]) / (x[i + 1] - x[i]), 0, 1)
            row += [f, f]
            col += [g[i, k], g[i + 1, k]]
            val += [w * (1 - wx), w * wx]
    return sparse.csr_matrix((val, (row, col)), (len(centres), len(P)))


def nearest_tests(X, table):
    """A different tunnel test for every run, the nearest free one."""
    t = exp.load_csv(table).groupby("test")[["mach", "alpha_deg"]].first()
    free, out = dict(zip(t.index, t.to_numpy() / [0.2, 6.0])), []
    for x in X:
        k = min(free, key=lambda n: np.linalg.norm(free[n] - x / [0.2, 6.0]))
        out.append(int(k))
        del free[k]
    return out


def rows(ids, X, split_name, order=(), tests=()):
    base = {"status": "stand-in", "accepted_by": "stand-in", "machine": "", "split": split_name}
    return [{**base, "case_id": n, "mach": f"{x[0]:.4f}", "alpha_deg": f"{x[1]:.3f}", "design_order": order[i] if len(order) else "",
             "test": tests[i] if len(tests) else ""} for i, (n, x) in enumerate(zip(ids, X))]


def write(out, table, fields, shear, loads, grid, what):
    runs = [{"cp": a.astype(np.float32), "cf": b.astype(np.float32), "loads": c, "shift": 0.0, "above": 0.0, "diff": dict.fromkeys(own.COEFFS, 0.0),
             "template_hash": None} for a, b, c in zip(fields, shear, loads)]
    info = own.write_dataset(out, list(zip(table, runs)), [], [], grid, None if len(table) > 12 else 3, {
        "stand_in": what, "planned": {s: sum(r["split"] == s for r in table) for s in ("train", "tunnel", "test")}})
    print(f"{out}: {info['accepted']}, {info['folds']} folds ({what})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=("ext", "own"))
    ap.add_argument("out")
    ap.add_argument("--source", default="~/m6/data/ext_immordino")
    ap.add_argument("--grid", default="~/m6/data/grids/g2/surface.npz")
    ap.add_argument("--tunnel", default="~/m6/runs/sur_m6/inputs/agard_ar138_m6.csv")
    a = ap.parse_args()
    out, table = Path(a.out).expanduser(), Path(a.tunnel).expanduser()
    if "dry" not in str(out):
        raise SystemExit("stand-in data go into a folder with 'dry' in its path")
    grid, src = io.read_grid_surface(Path(a.grid).expanduser()), Dataset(a.source)
    L = {r["case_id"]: {k: float(r[k]) for k in own.LOAD_COLUMNS[1:]} for r in own._rows(src.folder / "loads.csv")}
    use, X = src.train_index, src.X[src.train_index]
    if a.kind == "ext":
        train, tunnel, hidden = split(X)
        W = mapper(src, own.corner_mean(grid.points, grid.faces))
        F = lambda k: (W @ np.asarray(src.Y[use[k]], float).T).T
        C = lambda k: np.stack([W @ np.asarray(src.cf[use[i]], float) for i in k])
        what = "external CFD runs on the faces of grid g2, not our CFD"
    else:
        k = [i for i in range(len(use)) if src.rows[use[i]]["hull_vertex"] != "1"][:2]
        train, tunnel, hidden = [i for i in range(len(use)) if i not in k], k, []
        F, C = (lambda k: np.asarray(src.Y[use[k]])), (lambda k: np.asarray(src.cf[use[k]]))
        what = "finished training runs of our sweep, two of them as tunnel stand-ins"
    names = lambda k: [src.case_ids[use[i]] for i in k]
    order = range(1, len(train) + 1) if a.kind == "ext" else [src.rows[use[i]]["design_order"] for i in train]
    k = [*train, *tunnel]
    write(out / "dataset", rows(names(train), X[train], "train", order) + rows(names(tunnel), X[tunnel], "tunnel", tests=nearest_tests(X[tunnel], table)),
          F(k), C(k), [L[n] for n in names(k)], grid, what)
    if hidden:
        write(out / "hidden", rows([f"h{i:02d}" for i in range(1, len(hidden) + 1)], X[hidden], "test"), F(hidden), C(hidden),
              [L[n] for n in names(hidden)], grid, what)


if __name__ == "__main__":
    main()

"""Where the boundary layer of the stored solutions becomes turbulent. Runs on machine 2, needs numpy.

    python3 - <case id> ...  < boundary_layer.py  > boundary_layer.json        (see collect.sh boundary)

For every column of cells on a wing face the script takes the largest ratio of eddy viscosity to laminar viscosity within DEPTH of the local chord
from the wall. HiSA stores its fields in the cells; SU2 stores them at the grid points, so a cell gets the mean of its faces' corner means. The free
stream carries 0.21 (nuTilda = 3 nu). A layer that produces no turbulence stays at that level, a turbulent one reaches values far above 1.

Only runs that have ended are read (`status` is the word of the run's own monitor). For HiSA runs the line grad(U) of system/fvSchemes is copied too: it
shows which gradient scheme a scenario run really used.

`onset`: the position behind which the ratio stays above the threshold, up to END of the chord. None: it never does. The first face behind the leading
edge has no smaller position to compare with; `first` gives its x/c, and an onset at that value means "from the nose on".
"""
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

M6 = Path(os.path.expanduser("~/m6"))
sys.path.insert(0, str(M6 / "repo/campaign"))
sys.path.insert(0, str(M6 / "repo/src"))
import index_map as im  # noqa: E402
from m6lab import ref  # noqa: E402

RUNS, GRIDS = M6 / "runs/campaign", M6 / "data/grids"
DEPTH, END, KEEP = 0.03, 0.50, 0.15                       # share of the local chord: depth of the layer, end of the search, end of the curves that are kept
THRESHOLDS = (1.0, 10.0)
SPAN = (0.20, 0.95)                                       # part of the span for the values over all strips
STATIONS = {k: v for k, v in ref.STATIONS.items() if k <= 5}


def of_field(path, n):
    """A binary cell field of OpenFOAM."""
    raw = Path(path).read_bytes()
    a = raw.index(b"internalField")
    head = raw[a:a + 200]
    if b"nonuniform" not in head or b"binary" not in raw[:2000]:
        raise SystemExit(f"{path}: not a binary field with one value per cell")
    m = re.compile(rb"List<scalar>\s*(\d+)\s*\(").search(raw, a)
    if int(m[1]) != n:
        raise SystemExit(f"{path}: {int(m[1])} values, the grid has {n} cells")
    return np.frombuffer(raw, "<f8", n, m.end())


def su2_nodes(path, pts, names):
    """Fields of a binary SU2 restart file at the points of the OpenFOAM grid. SU2 keeps lengths in root chords; the points must be the same ones in
    the same order."""
    raw = Path(path).read_bytes()
    magic, nvar, npts = np.frombuffer(raw, "<i4", 3)
    if magic != 535532 or npts != len(pts):
        raise SystemExit(f"{path}: not a restart file for this grid")
    name = [raw[20 + 33 * k:20 + 33 * (k + 1)].split(b"\0")[0].decode() for k in range(nvar)]
    d = np.frombuffer(raw, "<f8", nvar * npts, 20 + 33 * nvar).reshape(npts, nvar)
    if np.abs(d[:, [name.index(q) for q in "xyz"]] * ref.C_ROOT - pts).max() > 1e-6:
        raise SystemExit(f"{path}: the points are not those of the grid")
    return [d[:, name.index(q)] for q in names]


def to_cells(g, v):
    """Point values to cells: the mean over the faces of the cell of the mean over the corners of the face."""
    f, nc = g["faces"], g["cell"].size
    m = f >= 0
    fv = (v[np.where(m, f, 0)] * m).sum(1) / m.sum(1)
    n = len(g["neigh"])
    return (np.bincount(g["owner"], fv, nc) + np.bincount(g["neigh"], fv[:n], nc)) / (np.bincount(g["owner"], minlength=nc) + np.bincount(g["neigh"], minlength=nc))


_grid = {}


def grid(name):
    """The grid in index order with what every run on it needs: position of each wing face and which cells lie in the layer."""
    if name not in _grid:
        _grid.clear()                                                 # one grid at a time in memory
        g = im.grid_index(GRIDS / name / "foam/constant/polyMesh")
        c, (ni, nj, nk) = im.centres(g), g["shape"]
        wf = g["faces"][wing_faces(GRIDS / name / "foam/constant/polyMesh/boundary")]
        m = wf >= 0
        w = ((g["pts"][np.where(m, wf, 0)] * m[..., None]).sum(1) / m.sum(1)[:, None])[g["wing"]]          # [i, j, xyz]
        x, y = w[..., 0], w[..., 1]
        chord = ref.chord(y)
        near = np.linalg.norm(c[g["cell"]] - w[:, :, None, :], axis=-1) <= DEPTH * chord[..., None]
        _grid[name] = dict(g=g, xc=ref.x_over_c(x, y), eta=y / ref.B_SEMI, near=near, ni=ni, nj=nj, nk=nk, z=w[..., 2])
    return _grid[name]


def wing_faces(boundary):
    """Slice of the wing faces in the list of all faces."""
    b = re.search(r"\bwing\s*\{([^}]*)\}", boundary.read_text())[1]
    n, start = (int(re.search(rf"{q}\s+(\d+)", b)[1]) for q in ("nFaces", "startFace"))
    return slice(start, start + n)


def onset(x, r, limit):
    """x ascending from the leading edge. Position behind which r stays above the limit up to END; straight line in log(r) between two faces."""
    k = x <= END
    x, r = x[k], r[k]
    low = np.flatnonzero(r <= limit)
    if not len(low):
        return float(x[0])
    i = low[-1]
    if i == len(x) - 1:
        return None
    a, b = np.log(r[i]), np.log(r[i + 1])
    return float(x[i] + (np.log(limit) - a) / (b - a) * (x[i + 1] - x[i]))


def ended(cid):
    """What the monitor said at the end of the run, or None if the run is still going or was never started."""
    p = RUNS / cid / "run_summary.json"
    return json.loads(p.read_text()).get("status") if p.is_file() else None


def grad_u(folder):
    """The scheme for the gradient of the velocity as it stands in the case folder."""
    p = folder / "system/fvSchemes"
    m = re.search(r"^\s*grad\(U\)\s+([^;]+);", re.sub(r"//.*", "", p.read_text()), re.M) if p.is_file() else None
    return " ".join(m[1].split()) if m else None


def one(cid):
    solver, name = cid.split("_")[:2]
    d = RUNS / cid
    G = grid(name)
    g, n = G["g"], G["g"]["cell"].size
    if solver == "hisa":
        t = max((p for p in d.iterdir() if re.fullmatch(r"\d+(\.\d+)?", p.name) and float(p.name) > 0 and (p / "nut").exists()), key=lambda p: float(p.name))
        T = of_field(t / "T", n)
        ratio = of_field(t / "nut", n) * of_field(t / "rho", n) / (ref.SUTH_AS * T**1.5 / (T + ref.SUTH_TS))
        source = t.name
    else:
        mu, mut = su2_nodes(d / "restart_flow.dat", g["pts"], ("Laminar_Viscosity", "Eddy_Viscosity"))
        ratio, source = to_cells(g, mut / mu), "restart_flow.dat"
    top = np.where(G["near"], ratio[g["cell"]], 0.0).max(2)            # [i, j]
    ni, nj, half = G["ni"], G["nj"], G["ni"] // 2
    side = dict(upper=slice(half, None), lower=slice(half - 1, None, -1))          # from the nose to the trailing edge
    out = dict(case_id=cid, solver=solver, grid=name, status=ended(cid), grad_U=grad_u(d) if solver == "hisa" else None, fields=source, free_stream=float(np.median(ratio[g["cell"][:, :, -1]])), stations={}, strips={})
    for sf, s in side.items():
        X, E, R = G["xc"][s], G["eta"][s], top[s]
        inner = (E[0] >= SPAN[0]) & (E[0] <= SPAN[1])
        for lim in THRESHOLDS:
            v = [onset(X[:, j], R[:, j], lim) for j in np.flatnonzero(inner)]
            q = [e for e in v if e is not None]
            out["strips"].setdefault(sf, {})[f"{lim:g}"] = dict(n=len(v), never=len(v) - len(q), min=min(q), median=float(np.median(q)), max=max(q)) if q else dict(n=len(v), never=len(v))
        for k, e in STATIONS.items():
            j = np.array([np.searchsorted(E[i], e) for i in range(len(E))]).clip(1, nj - 1)        # strips on both sides of the station
            i = np.arange(len(E))
            w = (e - E[i, j - 1]) / (E[i, j] - E[i, j - 1])
            x = (1 - w) * X[i, j - 1] + w * X[i, j]
            r = np.exp((1 - w) * np.log(R[i, j - 1]) + w * np.log(R[i, j]))
            o = np.argsort(x, kind="stable") if (np.diff(x) <= 0).any() else i
            x, r = x[o], r[o]
            keep = x <= KEEP
            out["stations"].setdefault(str(k), {})[sf] = dict(first=float(x[0]), onset={f"{lim:g}": onset(x, r, lim) for lim in THRESHOLDS},
                                                              x_c=[round(float(q), 6) for q in x[keep]], ratio=[float(f"{q:.4g}") for q in r[keep]])
    return out


if __name__ == "__main__":
    ids = sorted(sys.argv[1:], key=lambda c: c.split("_")[1])          # grid by grid, so that each is read once
    res = [one(c) for c in ids if ended(c)]
    print(json.dumps(dict(_doc="Largest ratio of eddy to laminar viscosity in the layer next to the wing; made by evidence/boundary_layer.py on machine 2.",
                          depth_chord=DEPTH, end_chord=END, span=SPAN, thresholds=THRESHOLDS, missing=[c for c in ids if not ended(c)], runs=res)))

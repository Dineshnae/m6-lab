"""Readers and writers: solver surface output, histories and the per-grid and per-case files.

Conventions inside the package, whatever the solver wrote:
  * coordinates in metres, x downstream, y span, z up;
  * unit normals point OUT of the wing, into the fluid;
  * `cf` is the wall shear force per unit area acting ON the wing, divided by q_inf (positive
    downstream in attached flow). OpenFOAM's wallShearStress field has the opposite sign and is
    negated by `read_openfoam_surface`;
  * faces are an (n, 4) int array; a triangle has -1 in the last column.
"""
from __future__ import annotations

import json
import re
import warnings
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import ref

# rows give our x, y, z in terms of the file's axes
AXES = {
    "xyz": np.eye(3),                                                     # already ours
    "mirror_y": np.diag([1.0, -1.0, 1.0]),                               # file: z up, span along -y
    "y_up": np.array([[1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]]),            # file: y lift, +z span
    "y_up_neg_span": np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]]),  # file: y lift, -z span
}


# ---------------------------------------------------------------- surface object
@dataclass
class Surface:
    points: np.ndarray
    faces: np.ndarray
    cell_data: dict = field(default_factory=dict)    # one value per face
    point_data: dict = field(default_factory=dict)   # one value per point
    centres: np.ndarray = None
    normals: np.ndarray = None
    areas: np.ndarray = None

    def __post_init__(self):
        self.points = np.asarray(self.points, float)
        self.faces = np.asarray(self.faces, np.int64)
        if self.centres is None:
            self.centres, self.normals, self.areas = face_geometry(self.points, self.faces)

    @property
    def n_faces(self):
        return len(self.faces)

    def face_values(self, name):
        """Face data; node data are averaged over the face corners."""
        if name in self.cell_data:
            return self.cell_data[name]
        if name not in self.point_data:
            raise KeyError(f"no field {name!r}; have {sorted(self.cell_data) + sorted(self.point_data)}")
        v = np.asarray(self.point_data[name], float)
        tri = self.faces[:, 3] < 0
        c = np.where(self.faces < 0, 0, self.faces)
        w = np.ones(self.faces.shape)
        w[tri, 3] = 0.0
        w = w / w.sum(1, keepdims=True)
        return np.einsum("ij,ij...->i...", w, v[c])


def face_geometry(points, faces):
    """Centres, unit normals and areas. Area vector 0.5 d1 x d2, exact also for warped quads."""
    p = np.asarray(points, float)
    f = np.asarray(faces)
    tri = f[:, 3] < 0
    f = np.where(f < 0, f[:, [2]], f)
    a, b, c, d = (p[f[:, i]] for i in range(4))
    av = 0.5 * np.cross(c - a, d - b)
    # for a triangle d == c, so d - b == c - b and the formula still gives 0.5 (c-a) x (c-b)
    area = np.linalg.norm(av, axis=1)
    n = av / np.where(area > 0, area, 1.0)[:, None]
    a1 = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    a2 = np.where(tri, 0.0, 0.5 * np.linalg.norm(np.cross(c - a, d - a), axis=1))
    s = np.where(a1 + a2 > 0, a1 + a2, 1.0)
    ctr = ((a + b + c) / 3 * a1[:, None] + (a + c + d) / 3 * a2[:, None]) / s[:, None]
    zero = a1 + a2 <= 0
    ctr[zero] = ((a + b + c + d) / 4)[zero]
    return ctr, n, area


def face_edges(faces):
    """Directed edges of every face: arrays (face, i, j)."""
    f = np.asarray(faces)
    tri = f[:, 3] < 0
    nxt = np.stack([f[:, 1], f[:, 2], np.where(tri, f[:, 0], f[:, 3]), f[:, 0]], 1)
    own = np.repeat(np.arange(len(f)), 4).reshape(-1, 4)
    ok = f >= 0
    i, j, o = f[ok], nxt[ok], own[ok]
    keep = i != j
    return o[keep], i[keep], j[keep]


def face_pairs(faces, n_points):
    """Pairs of faces sharing an edge, and whether the pair is consistently oriented."""
    o, i, j = face_edges(faces)
    key = np.minimum(i, j) * np.int64(n_points) + np.maximum(i, j)
    order = np.argsort(key, kind="stable")
    k, o, fwd = key[order], o[order], (i < j)[order]
    same = np.flatnonzero(k[1:] == k[:-1])
    return o[same], o[same + 1], fwd[same] != fwd[same + 1]


def merge_points(points, faces, point_data=None, tol=1e-9):
    """Merge coincident points and drop unused ones and faces that collapse."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    pairs = cKDTree(points).query_pairs(tol, output_type="ndarray")
    n = len(points)
    lab = np.arange(n)
    if len(pairs):
        g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
        lab = connected_components(g, directed=False)[1]
    f = np.where(faces < 0, -1, lab[np.where(faces < 0, 0, faces)])
    keep = np.ones(len(f), bool)
    for row, q in enumerate(f):          # collapsed quads become triangles
        u = [v for k, v in enumerate(q) if v >= 0 and v not in q[:k]]
        if len(u) != (q >= 0).sum():
            if len(u) < 3:
                keep[row] = False
            else:
                f[row] = u + [-1] * (4 - len(u))
    used = np.unique(f[keep][f[keep] >= 0])
    first = np.full(lab.max() + 1, -1)
    first[lab[::-1]] = np.arange(n)[::-1]
    new = np.full(lab.max() + 1, -1)
    new[used] = np.arange(len(used))
    out = np.where(f < 0, -1, new[np.where(f < 0, 0, f)])
    src = first[used]
    pd_ = {k: np.asarray(v)[src] for k, v in (point_data or {}).items()}
    return points[src], out[keep], pd_, keep


def orient_outward(points, faces):
    """Make face orientation consistent and outward (the root plane y=0 may be open)."""
    faces = np.array(faces)
    a, b, ok = face_pairs(faces, len(points))
    n = len(faces)
    flip = np.zeros(n, bool)
    if not ok.all():
        nb = [[] for _ in range(n)]
        for i, j, k in zip(a, b, ok):
            nb[i].append((j, k))
            nb[j].append((i, k))
        seen = np.zeros(n, bool)
        for s in range(n):
            if seen[s]:
                continue
            seen[s] = True
            todo = deque([s])
            while todo:
                i = todo.popleft()
                for j, k in nb[i]:
                    if not seen[j]:
                        seen[j] = True
                        flip[j] = flip[i] if k else not flip[i]
                        todo.append(j)
        faces[flip] = _reverse(faces[flip])
    ctr, nrm, area = face_geometry(points, faces)
    c0 = np.array([ctr[:, 0].mean(), 0.0, ctr[:, 2].mean()])
    volume = np.einsum("i,ij,ij->", area, nrm, ctr - c0) / 3
    if volume < 0:
        faces = _reverse(faces)
    return faces


def _reverse(f):
    tri = f[:, 3] < 0
    r = f[:, ::-1].copy()
    r[tri] = f[tri][:, [2, 1, 0, 3]]
    return r


def make_surface(points, faces, cell_data=None, point_data=None, axes="xyz", scale=1.0) -> Surface:
    """Build a Surface in our axes from raw arrays. `axes` is a key of AXES or a 3x3 matrix."""
    A = AXES[axes] if isinstance(axes, str) else np.asarray(axes, float)
    pts = np.asarray(points, float) @ A.T * scale

    def rot(d):
        return {k: (np.asarray(v, float) @ A.T if np.ndim(v) == 2 and np.shape(v)[1] == 3
                    else np.asarray(v)) for k, v in (d or {}).items()}

    size = np.ptp(pts, axis=0).max()
    pts, fc, pdat, keep = merge_points(pts, np.asarray(faces, np.int64), rot(point_data), 1e-9 * size)
    fc = orient_outward(pts, fc)
    return Surface(pts, fc, {k: v[keep] for k, v in rot(cell_data).items()}, pdat)


# ---------------------------------------------------------------- VTK
def _vtk_arrays(path):
    import pyvista as pv

    m = pv.read(str(path))
    if isinstance(m, pv.MultiBlock):
        m = m.combine() if m.n_blocks > 1 else m[0]
    if isinstance(m, pv.PolyData):
        if m.n_lines or m.n_verts or m.n_strips:
            raise ValueError(f"{path}: expected polygons only")
        cells = _split_padded(m.faces)
        ids = np.arange(len(cells))
    else:
        cells, ids = [], []
        cd, typ = m.cell_connectivity, m.celltypes
        off = m.cell_offsets if hasattr(m, "cell_offsets") else m.offset
        for i, t in enumerate(typ):
            if t in (5, 7, 9):            # triangle, polygon, quad; lines and vertices are skipped
                cells.append(cd[off[i]:off[i + 1]])
                ids.append(i)
        ids = np.asarray(ids, int)
    f = np.full((len(cells), 4), -1, np.int64)
    for i, c in enumerate(cells):
        if len(c) > 4 or len(c) < 3:
            raise ValueError(f"{path}: face with {len(c)} corners; only triangles and quads supported")
        f[i, : len(c)] = c
    cdat = {k: np.asarray(v)[ids] for k, v in m.cell_data.items()}
    return np.asarray(m.points, float), f, cdat, {k: np.asarray(v) for k, v in m.point_data.items()}


def _split_padded(a):
    out, i = [], 0
    a = np.asarray(a)
    while i < len(a):
        n = a[i]
        out.append(a[i + 1:i + 1 + n])
        i += n + 1
    return out


def read_openfoam_surface(path, fs: ref.FreeStream, axes="xyz", scale=1.0) -> Surface:
    """Wing patch written by OpenFOAM (foamToVTK boundary/<patch>.vtp or a `surfaces` sample).

    Needs p; uses wallShearStress and yPlus when present. Adds cp, cf and y_plus.
    Face data are preferred; node data are used when the file has no face data for p.
    `path` may be a list: sampled fields are sometimes written one per file.
    """
    paths = [path] if isinstance(path, (str, Path)) else list(path)
    pts, faces, cdat, pdat = _vtk_arrays(paths[0])
    for q in paths[1:]:
        p2, f2, c2, d2 = _vtk_arrays(q)
        if p2.shape != pts.shape or not np.array_equal(f2, faces):
            raise ValueError(f"{q}: different mesh from {paths[0]}")
        cdat.update(c2)
        pdat.update(d2)
    s = make_surface(pts, faces, cdat, pdat, axes, scale)
    data = s.cell_data if "p" in s.cell_data else s.point_data
    if "p" not in data:
        raise ValueError(f"{paths}: no field 'p'")
    data["cp"] = (data["p"].astype(float) - fs.p_inf) / fs.q_inf
    if "wallShearStress" in data:
        data["cf"] = -data["wallShearStress"].astype(float) / fs.q_inf
    if "yPlus" in data:
        data["y_plus"] = data["yPlus"].astype(float)
    return s


def read_su2_surface(path, axes="xyz", scale=1.0) -> Surface:
    """SU2 surface_flow.vtu (node data). SU2's Cp and Cf are taken as written."""
    pts, faces, cdat, pdat = _vtk_arrays(path)
    s = make_surface(pts, faces, cdat, pdat, axes, scale)
    _su2_names(s.point_data, path)
    return s


def read_su2_csv(path, grid: Surface, tol=1e-6, scale=1.0) -> Surface:
    """SU2 surface_flow.csv (nodes without connectivity) placed on a known wing surface.

    SU2 needs WRT_RESTART_COMPACT= NO, otherwise the CSV has no pressure coefficient.
    """
    from scipy.spatial import cKDTree

    df = pd.read_csv(path, skipinitialspace=True)
    df.columns = [c.strip().strip('"') for c in df.columns]
    xyz = df[["x", "y", "z"]].to_numpy(float) * scale
    d, i = cKDTree(xyz).query(grid.points)
    if d.max() > tol:
        raise ValueError(f"{path}: grid point {d.max():.2e} m from the nearest CSV point")
    data = {c: df[c].to_numpy()[i] for c in df.columns if c not in ("x", "y", "z", "PointID")}
    for base in ("Skin_Friction_Coefficient",):
        if f"{base}_x" in data:
            data[base] = np.column_stack([data[f"{base}_{k}"] for k in "xyz"])
    s = Surface(grid.points, grid.faces, {}, data, grid.centres, grid.normals, grid.areas)
    _su2_names(s.point_data, path)
    return s


def read_su2_nodes(path) -> Surface:
    """surface_nodes.npz written by cfd/su2/su2_to_case.py (metres, node data)."""
    with np.load(path) as z:
        pdat = {k: z[k].astype(float) for k in ("cp", "cf", "y_plus") if k in z.files}
        return make_surface(z["points"], z["faces"], None, pdat)


def _su2_names(d, path):
    if "Pressure_Coefficient" not in d:
        raise ValueError(f"{path}: no Pressure_Coefficient (set WRT_RESTART_COMPACT= NO)")
    d["cp"] = d["Pressure_Coefficient"].astype(float)
    if "Skin_Friction_Coefficient" in d:
        d["cf"] = d["Skin_Friction_Coefficient"].astype(float)
    if "Y_Plus" in d:
        d["y_plus"] = d["Y_Plus"].astype(float)


# ---------------------------------------------------------------- SPEC 8.1 files
def write_grid_surface(path, s: Surface):
    """data/grids/<grid_id>/surface.npz: points, faces, centres, normals (outward), areas."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, points=s.points, faces=s.faces.astype(np.int32), centres=s.centres,
                        normals=s.normals, areas=s.areas)


def read_grid_surface(path) -> Surface:
    with np.load(path) as z:
        return Surface(z["points"], z["faces"], {}, {}, z["centres"], z["normals"], z["areas"])


def _corner_mean(s):
    k = s.faces >= 0
    p = s.points[np.where(k, s.faces, 0)] * k[..., None]
    return p.sum(1) / k.sum(1)[:, None]


def match_faces(s: Surface, grid: Surface, tol=None):
    """Index i with s.faces[i] = grid.faces, matched by face centre. Raises if not one to one."""
    from scipy.spatial import cKDTree

    if s.n_faces != grid.n_faces:
        raise ValueError(f"face counts differ: {s.n_faces} and {grid.n_faces}")
    if tol is None:
        tol = 1e-6 * np.ptp(grid.points, axis=0).max()
    # Corner means, not the stored centres: those depend on how a warped quad is split.
    d, i = cKDTree(_corner_mean(s)).query(_corner_mean(grid))
    if d.max() > tol or len(np.unique(i)) != len(i):
        raise ValueError(f"surfaces do not match (largest centre distance {d.max():.3e} m)")
    return i


def write_case_surface(path, cp, cf=None, y_plus=None):
    """Per-case surface.npz, float32, in the face order of the grid file. Missing fields are NaN."""
    n = len(cp)
    cf = np.full((n, 3), np.nan) if cf is None else cf
    y_plus = np.full(n, np.nan) if y_plus is None else y_plus
    np.savez_compressed(path, cp=np.asarray(cp, np.float32), cf=np.asarray(cf, np.float32),
                        y_plus=np.asarray(y_plus, np.float32))


def read_case_surface(path, grid: Surface) -> Surface:
    """A case surface placed on its grid, ready for post.*"""
    with np.load(path) as z:
        d = {k: z[k].astype(float) for k in ("cp", "cf", "y_plus")}
    if len(d["cp"]) != grid.n_faces:
        raise ValueError(f"{path}: {len(d['cp'])} faces, grid has {grid.n_faces}")
    return Surface(grid.points, grid.faces, d, {}, grid.centres, grid.normals, grid.areas)


_ID = re.compile(r"^(?P<solver>[a-z0-9]+)_(?P<grid>[a-z0-9]+)_m(?P<m>\d{5})_a(?P<s>-?)(?P<a>\d{3,4})"
                 r"_(?P<tag>nasa|tun|swp|sens|scn)(?:_(?P<extra>[A-Za-z0-9_-]+))?$")


def case_id(solver, grid, mach, alpha_deg, tag):
    """hisa_g2_m08395_a0306_tun. Negative incidence: a-030 (sign plus three digits)."""
    a = round(alpha_deg * 100)
    cid = f"{solver}_{grid}_m{round(mach * 10000):05d}_a{a:04d}_{tag}"
    if not _ID.match(cid):
        raise ValueError(f"invalid case id {cid}")
    return cid


def parse_case_id(cid):
    m = _ID.match(cid)
    if not m:
        raise ValueError(f"not a case id: {cid}")
    a = int(m["a"]) / 100 * (-1 if m["s"] else 1)
    return dict(solver=m["solver"], grid_id=m["grid"], mach=int(m["m"]) / 1e4, alpha_deg=a,
                tag=m["tag"], extra=m["extra"] or "")


def _plain(o):
    if isinstance(o, dict):
        return {str(k): _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    if isinstance(o, np.ndarray):
        return _plain(o.tolist())
    if isinstance(o, np.generic):
        o = o.item()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return o


def write_json(path, obj):
    Path(path).write_text(json.dumps(_plain(obj), indent=2) + "\n", encoding="utf-8", newline="\n")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- histories
def read_openfoam_coeffs(paths) -> pd.DataFrame:
    """forceCoeffs `coefficient.dat` (one file per restart; later files replace overlapping steps)."""
    paths = [paths] if isinstance(paths, (str, Path)) else list(paths)
    parts = []
    for p in sorted(paths, key=lambda q: float(Path(q).parent.name) if _isnum(Path(q).parent.name) else 0):
        names = None
        rows = []
        for line in Path(p).read_text().splitlines():
            if line.startswith("#"):
                t = line[1:].split()
                if t and t[0] == "Time":
                    names = t
            elif line.strip():
                rows.append([float(v) for v in line.split()])
        if names is None:
            raise ValueError(f"{p}: no '# Time ...' header")
        parts.append(pd.DataFrame(rows, columns=names))
    df = pd.concat(parts).drop_duplicates("Time", keep="last").sort_values("Time")
    return df.rename(columns={"Time": "iteration", "Cl": "CL", "Cd": "CD", "CmPitch": "CMy"}
                     ).reset_index(drop=True)


def _isnum(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


_RES0 = re.compile(r"GMRES iteration: 0\s+Residual:\s*(\S+)\s*\((\S+) (\S+) (\S+)\)\s*(\S+)")
_NUT = re.compile(r"Solving for (nuTilda|k|omega), Initial residual = (\S+),")


def read_hisa_log(path) -> pd.DataFrame:
    """Initial residuals per pseudo-time step from a HiSA log: rho, rhoU (3 components), rhoE."""
    rows, cur = [], None
    with open(path, errors="replace") as fh:
        for line in fh:
            if line.startswith("Time = "):
                if cur:
                    rows.append(cur)
                cur = {"iteration": float(line.split("=")[1])}
            elif cur is not None:
                m = _RES0.search(line)
                if m and "res_rho" not in cur:
                    cur.update(zip(("res_rho", "res_rhoUx", "res_rhoUy", "res_rhoUz", "res_rhoE"),
                                   map(float, m.groups())))
                m = _NUT.search(line)
                if m and f"res_{m[1]}" not in cur:
                    cur[f"res_{m[1]}"] = float(m[2])
    if cur:
        rows.append(cur)
    return pd.DataFrame(rows)


def read_su2_history(path) -> pd.DataFrame:
    """SU2 history.csv; renames the coefficients, keeps rms columns (log10) as they are."""
    df = pd.read_csv(path, skipinitialspace=True)
    df.columns = [c.strip().strip('"').strip() for c in df.columns]
    df = df.rename(columns={"Inner_Iter": "iteration"})
    if "CL" not in df:
        warnings.warn(f"{path}: no CL column", stacklevel=2)
    return df


def write_history(path, df):
    lead = [c for c in ("iteration", "CL", "CD", "CMy") if c in df]
    df[lead + [c for c in df if c not in lead]].to_csv(path, index=False, lineterminator="\n")

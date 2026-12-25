"""One finished HiSA case as arrays on the structured block of its grid.

Every wing grid of the project is one O-type block. Index i runs round the section (lower trailing edge, nose, upper
trailing edge), j along the span from the root to the pole of the rounded tip, k from the wall to the far field.
The polyMesh is renumbered, so campaign/index_map.py recovers (i, j, k) by walking from face to face.

Signs: `tau` is the wall shear force per area on the wing divided by q_inf, positive downstream in attached flow.
OpenFOAM's wallShearStress has the opposite sign in this solver; the sign is not assumed but taken from the velocity
in the first cell, and the agreement is reported.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
for p in ("campaign", "cfd/mesh"):
    sys.path.insert(0, str(REPO / p))

GAMMA, R_GAS = 1.4, 287.05
C_ROOT, SEMISPAN, C_REF = 0.810491484086, 1.196300000084, 0.6497491058962824     # metres, SPEC section 5
APEX = (1.5787, 2.7345)                                                          # x and y where both edges meet


def x_le(y):
    return np.asarray(y, float) * APEX[0] / APEX[1]


def chord(y):
    return C_ROOT * (1.0 - np.asarray(y, float) / APEX[1])


def x_over_c(x, y):
    """Position on the local chord; outboard of the straight wing the chord of the tip section is used."""
    y = np.minimum(y, SEMISPAN)
    return (np.asarray(x, float) - x_le(y)) / chord(y)


def total_ratio(mach):
    """p0/p for isentropic flow."""
    return (1.0 + 0.5 * (GAMMA - 1.0) * np.asarray(mach) ** 2) ** (GAMMA / (GAMMA - 1.0))


def cp_critical(mach):
    """Pressure coefficient at local Mach 1 for flow without loss of total pressure."""
    return 2.0 / (GAMMA * mach**2) * (float(total_ratio(mach) / total_ratio(1.0)) - 1.0)


@dataclass
class Case:
    case_id: str
    cond: dict                 # the "condition" block of conditions.json
    grid: str
    n_cells: int
    status: str
    iteration: str
    X: np.ndarray              # (ni, nj, nk, 3) cell centres, m
    U: np.ndarray              # (ni, nj, nk, 3) velocity / U_inf
    M: np.ndarray              # (ni, nj, nk) local Mach number
    cp: np.ndarray             # (ni, nj, nk)
    p0r: np.ndarray            # (ni, nj, nk) local total pressure over free-stream total pressure
    node: np.ndarray           # (ni + 1, nj + 1, 3) corners of the wing faces; j = nj is the tip pole
    wall: np.ndarray           # (ni, nj, 3) centres of the wing faces
    tau: np.ndarray            # (ni, nj, 3) wall shear on the wing over q_inf
    rho_w: np.ndarray          # (ni, nj) density at the wall over rho_inf
    checks: dict = field(default_factory=dict)

    @property
    def shape(self):
        return self.M.shape

    @property
    def j_tip(self):
        """Number of face rows on the straight wing. Rows from here on belong to the rounded tip."""
        return int(np.searchsorted(self.node[self.shape[0] // 2, :, 1], SEMISPAN + 1e-6) - 1)

    @property
    def height(self):
        """Distance of each cell centre from its wall face centre, along the grid line."""
        return np.linalg.norm(self.X - self.wall[:, :, None], axis=-1)


# ---------------------------------------------------------------- reading
def last_time(folder: Path) -> str:
    t = [d.name for d in folder.iterdir() if d.is_dir() and re.fullmatch(r"\d+(\.\d+)?", d.name) and float(d.name) > 0]
    if not t:
        raise SystemExit(f"{folder}: no solution folder")
    return max(t, key=float)


def read_internal(path: Path, n_cells: int):
    """Cell values of a binary OpenFOAM field."""
    from index_map import LIST, read_list

    s = path.read_bytes()
    i = s.index(b"internalField")
    if b"binary" not in s[:i]:
        raise SystemExit(f"{path}: expected a binary field")
    m = LIST.search(s, i)
    if not m or m.start() > i + 60:
        raise SystemExit(f"{path}: the internal field is uniform, this is not a solution")
    v, _ = read_list(s, m.start(), True)
    if len(v) != n_cells:
        raise SystemExit(f"{path}: {len(v)} values for {n_cells} cells")
    return v


def read_wing(path: Path, n_faces: int):
    """Values of the entry `value` on the patch `wing`."""
    from index_map import LIST, read_list

    s = path.read_bytes()
    p = s.index(b"    wing\n", s.rindex(b"boundaryField"))
    m = LIST.search(s, p)
    if not m or s[p:m.start()].split()[-1] != b"value":
        raise SystemExit(f"{path}: no list of values on the wing")
    v, _ = read_list(s, m.start(), True)
    if len(v) != n_faces:
        raise SystemExit(f"{path}: {len(v)} values for {n_faces} wing faces")
    return v


def surface_nodes(face, pts):
    """Corner points (ni + 1, nj + 1, 3) of the structured wing surface from the corner ids face[i, j, 4]."""
    ni, nj = face.shape[:2]

    def has(ids, f):                                 # is each id of `ids` a corner of the face at the same position
        return (ids[..., :, None] == f[..., None, :]).any(-1) & (ids >= 0)

    node = np.full((ni + 1, nj + 1), -1, np.int64)
    pole = np.intersect1d(face[0, -1][face[0, -1] >= 0], face[ni // 2, -1])
    if len(pole) != 1:
        raise SystemExit("the last row of wing faces does not meet in one point")
    node[:, nj] = pole[0]
    for side, own, inner in ((0, 0, 1), (ni, ni - 1, ni - 2)):          # the two sides of the trailing edge
        a = face[own, 1:]
        ok = has(a, face[own, :-1]) & ~has(a, face[inner, 1:]) & ~has(a, face[inner, :-1])
        node[side, 1:nj] = _pick(a, ok)
        a = face[own, 0]
        node[side, 0] = _pick(a, ~has(a, face[inner, 0]) & ~has(a, face[own, 1]))
    a = face[1:, 1:]
    node[1:ni, 1:nj] = _pick(a, has(a, face[:-1, 1:]) & has(a, face[1:, :-1]) & has(a, face[:-1, :-1]))
    a = face[1:, 0]
    node[1:ni, 0] = _pick(a, has(a, face[:-1, 0]) & ~has(a, face[1:, 1]))
    if not (node[0] == node[ni]).all():
        raise SystemExit("the trailing edge is not closed")
    return pts[node]


def _pick(ids, ok):
    if not (ok.sum(-1) == 1).all():
        raise SystemExit("the wing faces are not a structured patch")
    return np.take_along_axis(ids, ok.argmax(-1)[..., None], -1)[..., 0]


def load(folder, any_status=False) -> Case:
    """Read a case folder. Refuses hidden benchmark runs, other wings and runs that have not converged."""
    import index_map
    from quality_map import cell_centres

    folder = Path(folder).expanduser()
    if "hidden" in folder.resolve().parts:
        raise SystemExit("refused: this folder belongs to the hidden part of the benchmark")
    meta = json.loads((folder / "conditions.json").read_text())
    if not re.fullmatch(r"g\d", meta["grid_id"]):
        raise SystemExit(f"refused: grid {meta['grid_id']} is not a grid of the ONERA M6 wing")
    summary = json.loads((folder / "run_summary.json").read_text()) if (folder / "run_summary.json").exists() else {}
    status = summary.get("status", "running")
    if status != "converged" and not any_status:
        raise SystemExit(f"refused: {folder.name} has the status '{status}', not 'converged'")
    c = meta["condition"]
    g = index_map.grid_index(str(folder / "constant" / "polyMesh"))
    ni, nj, nk = g["shape"]
    cell, wing, n = g["cell"], g["wing"], g["cell"].size
    fc, area, centre = cell_centres(g["pts"], g["faces"], g["owner"], g["neigh"])
    wing_ids = len(g["neigh"]) + wing                                     # the wing is the first patch
    face, wall, normal = g["faces"][wing_ids], fc[wing_ids], area[wing_ids]
    t = folder / last_time(folder)
    p = read_internal(t / "p", n)[cell][..., 0]
    T = read_internal(t / "T", n)[cell][..., 0]
    U = read_internal(t / "U", n)[cell]
    M = np.linalg.norm(U, axis=-1) / np.sqrt(GAMMA * R_GAS * T)
    p0_inf = c["p_inf"] * float(total_ratio(c["mach"]))

    # wall shear: direction from the velocity in the first cell, taken relative to the wall and along it
    w = read_wing(t / "wallShearStress", wing.size)[wing] / c["q_inf"]
    first = U[:, :, 0]
    along = np.einsum("ijk,ijk->ij", w, first)
    size = np.linalg.norm(w, axis=-1) * np.linalg.norm(first, axis=-1)
    sign = 1.0 if along.sum() > 0 else -1.0
    cos = sign * along / np.maximum(size, 1e-300)
    y1 = np.abs(np.einsum("ijk,ijk->ij", centre[cell[:, :, 0]] - wall, normal)) / np.linalg.norm(normal, axis=-1)
    mu = 1.4584e-6 * T[:, :, 0] ** 1.5 / (T[:, :, 0] + 110.33)
    ratio = mu * np.linalg.norm(first, axis=-1) / y1 / c["q_inf"] / np.maximum(np.linalg.norm(w, axis=-1), 1e-300)
    checks = {"wall_shear_sign": sign, "cos_shear_to_first_cell_velocity": _spread(cos),
              "first_cell_shear_over_wall_shear": _spread(ratio)}
    return Case(folder.name, c, meta["grid_id"], n, status, t.name, centre[cell], U / c["U_inf"], M,
                (p - c["p_inf"]) / c["q_inf"], p * total_ratio(M) / p0_inf, surface_nodes(face, g["pts"]), wall, sign * w,
                p[:, :, 0] / (R_GAS * T[:, :, 0]) / c["rho_inf"], checks)


def _spread(a):
    q = np.percentile(a, [0, 1, 50, 99, 100])
    return {k: round(float(v), 5) for k, v in zip(("min", "p1", "median", "p99", "max"), q)}


# ---------------------------------------------------------------- the block as one closed index space
def pad(a, odd_y=False):
    """Extend cell data (ni, nj, nk[, 3]) to (ni + 1, nj + 2, nk[, 3]).

    i: the first column is repeated behind the last one (the block closes in the wake).
    j: a mirror row in front (symmetry plane; `odd_y` flips the y component of vectors) and a pole row behind, the mean
    of the last ring, which closes the block over the tip axis.
    """
    front, back = a[:, :1].copy(), np.repeat(a[:, -1:].mean(0, keepdims=True), a.shape[0], 0)
    if odd_y:
        front[..., 1] *= -1.0
    b = np.concatenate([front, a, back], 1)
    return np.concatenate([b, b[:1]], 0)


def pad_points(X):
    """The same for positions. The row in front lies as far behind the symmetry plane as the first row lies before it,
    but on the straight continuation of the grid lines: the wing is swept, and a mirror image would bend them at y = 0.
    """
    b = pad(X)
    one, two = X[:, 0], X[:, 1]
    b[:-1, 0] = one - (two - one) * (2 * one[..., 1:2] / (two - one)[..., 1:2])
    b[-1, 0] = b[0, 0]
    return b


def closed(q, shape):
    """Index positions brought back into a padded block: over the tip axis to its other side, and round the wake."""
    q = np.array(q, float)
    ni, last = shape[0] - 1, shape[1] - 1
    over = q[:, 1] > last
    q[over, 0], q[over, 1] = q[over, 0] + ni / 2, 2 * last - q[over, 1]
    out = (q[:, 0] < 0) | (q[:, 0] > ni)
    q[out, 0] %= ni
    return q


def sample(a, q, order=1):
    """Values of a padded array at index positions q (n, 3) = (i, j + 1, k): order 1 linear, order 3 cubic.

    Cubic means Catmull-Rom, which passes through the data and uses the four nearest values in each direction.
    """
    q = closed(q, a.shape)
    n = a.shape[:3]
    base, weight = [], []
    for d in range(3):
        x = np.clip(q[:, d], 0, n[d] - 1)
        lo = np.minimum(np.floor(x).astype(int), n[d] - 2)
        t = x - lo
        if order == 1:
            base.append(np.stack([lo, lo + 1], 1))
            weight.append(np.stack([1 - t, t], 1))
        else:
            idx = lo[:, None] + np.arange(-1, 3)
            w = 0.5 * np.stack([-t + 2 * t**2 - t**3, 2 - 5 * t**2 + 3 * t**3, t + 4 * t**2 - 3 * t**3, -t**2 + t**3], 1)
            # beyond an end the value is continued linearly: f(-1) = 2 f(0) - f(1); index i closes on itself
            if d == 0:
                idx = np.where(idx < 0, idx + n[0] - 1, np.where(idx > n[0] - 1, idx - n[0] + 1, idx))
            else:
                low, high = idx[:, 0] < 0, idx[:, 3] > n[d] - 1
                w[low, 1] += 2 * w[low, 0]
                w[low, 2] -= w[low, 0]
                w[low, 0] = 0
                w[high, 2] += 2 * w[high, 3]
                w[high, 1] -= w[high, 3]
                w[high, 3] = 0
                idx = np.clip(idx, 0, n[d] - 1)
            base.append(idx)
            weight.append(w)
    m = base[0].shape[1]
    out = np.zeros((len(q),) + a.shape[3:])
    for r in range(m):
        for s in range(m):
            wrs = weight[0][:, r] * weight[1][:, s]
            for u in range(m):
                w = wrs * weight[2][:, u]
                v = a[base[0][:, r], base[1][:, s], base[2][:, u]]
                out += (w[:, None] if v.ndim > 1 else w) * v
    return out

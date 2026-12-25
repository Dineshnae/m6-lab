"""Shared pieces of the TMR flat plate verification case: conditions, grid reader, OpenFOAM field reader and writer.

Axes follow docs/plan/SPEC.md: x downstream, y span (one cell, empty), z normal to the plate.
NASA's 2D grid is (x, y); its y becomes our z. One grid unit is one metre.
Cell numbering: cell = j + nz * i, with i along x and j away from the plate.
"""
import gzip
import re
from pathlib import Path

import numpy as np

# NASA case: flatplate.html (M, Re, length), cfl3d_typical.inp (T 540 R, PTOT, TTOT, nuTilda = 3 nu, SREF = 2)
MACH = 0.2
RE_PER_M = 5.0e6
T_INF = 300.0
GAMMA, R_GAS = 1.4, 287.05            # SPEC section 5
AS, TS = 1.4584e-6, 110.33
PLATE_LENGTH = 2.0
SPAN = 0.1                            # thickness of the single cell, any value gives the same 2D result
PT_RATIO, TT_RATIO = 1.02828, 1.008   # values printed on NASA's boundary condition figure
X_REF = 0.970084071                   # station in cf_convergence.dat


def conditions():
    mu = AS * T_INF**1.5 / (T_INF + TS)
    U = float(MACH * np.sqrt(GAMMA * R_GAS * T_INF))
    rho = RE_PER_M * mu / U
    return dict(mu=mu, U=U, rho=rho, p=rho * R_GAS * T_INF, T=T_INF, nu=mu / rho, q=0.5 * rho * U * U)


def read_p2d(path):
    op = gzip.open if str(path).endswith(".gz") else open
    with op(path, "rt") as f:
        v = np.array(f.read().split(), dtype=float)
    assert int(v[0]) == 1
    ni, nj = int(v[1]), int(v[2])
    assert v.size == 3 + 2 * ni * nj
    x = v[3:3 + ni * nj].reshape(nj, ni).T
    y = v[3 + ni * nj:].reshape(nj, ni).T
    return x, y                       # indexed [i, j]


def cell_centres(x, z):
    """Area centroids of the quads."""
    ax, az = x[:-1, :-1], z[:-1, :-1]
    bx, bz = x[1:, :-1], z[1:, :-1]
    cx, cz = x[1:, 1:], z[1:, 1:]
    dx, dz = x[:-1, 1:], z[:-1, 1:]
    a1 = 0.5 * ((bx - ax) * (cz - az) - (cx - ax) * (bz - az))
    a2 = 0.5 * ((cx - ax) * (dz - az) - (dx - ax) * (cz - az))
    xc = (a1 * (ax + bx + cx) + a2 * (ax + cx + dx)) / 3 / (a1 + a2)
    zc = (a1 * (az + bz + cz) + a2 * (az + cz + dz)) / 3 / (a1 + a2)
    return xc, zc, a1 + a2


def _parse(buf, pos, n_comp, binary):
    u = re.compile(rb"\s*uniform\s+([^;]+);").match(buf, pos)
    if u:                             # broadcastable constant
        a = np.array(u.group(1).replace(b"(", b" ").replace(b")", b" ").split(), dtype=float)
        return a if n_comp > 1 else a[0]
    m = re.compile(rb"nonuniform\s+List<\w+>\s*(\d+)\s*\(").search(buf, pos)
    n = int(m.group(1))
    if binary:
        a = np.frombuffer(buf, dtype="<f8", count=n * n_comp, offset=m.end())
    else:
        end = buf.index(b"\n)", m.end())
        a = np.array(buf[m.end():end].replace(b"(", b" ").replace(b")", b" ").split(), dtype=float)
    return a.reshape(n, n_comp) if n_comp > 1 else a


def read_field(path, patch=None):
    """Internal field, or the 'value' entry of a patch, of an OpenFOAM field file."""
    buf = Path(path).read_bytes()
    binary = re.search(rb"format\s+binary", buf[:2000]) is not None
    n_comp = 3 if re.search(rb"class\s+volVectorField", buf[:2000]) else 1
    if patch is None:
        return _parse(buf, buf.index(b"internalField") + 13, n_comp, binary)
    b = buf.index(b"boundaryField")
    p = re.compile(rb"\n\s*" + patch.encode() + rb"\s*\{").search(buf, b).end()
    v = re.compile(rb"\n\s*value\s+").search(buf, p).end()
    return _parse(buf, v, n_comp, binary)


def last_time(case):
    t = [d for d in Path(case).iterdir() if d.is_dir() and re.fullmatch(r"[0-9.]+", d.name) and d.name != "0"]
    return max(t, key=lambda d: float(d.name))

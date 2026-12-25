"""Synthetic geometry with known answers. No project data needed."""
import os

# The VM is shared: many BLAS threads on a busy machine make small solves very slow.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
import pytest

from m6lab import io, ref


def thickness(t):
    """Symmetric section with a round nose and a sharp trailing edge, half thickness / chord."""
    return 0.17 * (np.sqrt(t) - t) * (1 - 0.45 * t)


def cp_field(x_c, y, side):
    """Smooth Cp with an upper-surface shock at x/c = 0.65 - 0.25 eta. side is +1 or -1."""
    eta = y / ref.B_SEMI
    up = -0.9 + 0.35 * (1 + np.tanh((x_c - (0.65 - 0.25 * eta)) / 0.012)) + 0.2 * x_c
    lo = -0.1 - 0.3 * x_c * (1 - x_c) + 0.1 * eta
    return np.where(side > 0, up, lo)


def wing_arrays(ni=160, nj=60):
    """Points and quads of a wing on the sharp planform, closed at the tip, open at the root."""
    t = 0.5 * (1 - np.cos(np.linspace(0, np.pi, ni + 1)))
    loop = np.r_[t[::-1], t[1:-1]]                       # TE -> LE on the lower side -> TE upper
    sgn = np.r_[-np.ones(ni + 1), np.ones(ni - 1)]
    n = len(loop)
    ys = np.linspace(0, ref.B_TIP, nj + 1)
    P = np.concatenate([np.column_stack([ref.x_from_xc(loop, y), np.full(n, y),
                                         sgn * thickness(loop) * ref.chord(y)]) for y in ys])
    i = np.arange(n)
    k = (i + 1) % n
    F = [np.column_stack([j * n + i, j * n + k, (j + 1) * n + k, (j + 1) * n + i]) for j in range(nj)]
    b = nj * n
    lo, up = np.arange(1, ni), (n - np.arange(1, ni))    # cap: lower node m faces upper node n-m
    cap = [[b, b + 1, b + n - 1, -1], [b + ni, b + ni - 1, b + ni + 1, -1]]
    cap += [[b + lo[m], b + lo[m + 1], b + up[m + 1], b + up[m]] for m in range(ni - 2)]
    return P, np.concatenate(F + [np.array(cap)])


@pytest.fixture(scope="session")
def wing():
    P, F = wing_arrays()
    s = io.make_surface(P, F)
    c = s.centres
    s.cell_data["cp"] = cp_field(ref.x_over_c(c[:, 0], c[:, 1]), c[:, 1], np.sign(c[:, 2]))
    return s


def sphere(n=60, half=False):
    th = np.linspace(0, np.pi, n + 1)
    ph = np.linspace(0, np.pi if half else 2 * np.pi, (n if half else 2 * n) + 1)
    T, H = np.meshgrid(th, ph, indexing="ij")
    P = np.column_stack([a.ravel() for a in (np.sin(T) * np.cos(H), np.sin(T) * np.sin(H), np.cos(T))])
    m = len(ph)
    a = (np.arange(n)[:, None] * m + np.arange(m - 1)[None]).ravel()
    tri = np.concatenate([np.column_stack([a, a + 1, a + m]), np.column_stack([a + 1, a + m + 1, a + m])])
    return io.make_surface(P, np.column_stack([tri, np.full(len(tri), -1)]))


@pytest.fixture(scope="session")
def taps():
    """A made-up tap layout like AR-138 (34 and 45 taps), Cp from cp_field."""
    import pandas as pd

    from m6lab import exp
    rows = []
    for k, eta in ref.STATIONS.items():
        nu, nl = (22, 11) if k < 5 else (30, 14)
        xu = np.r_[0.0003, np.linspace(0.005, 0.985, nu)]
        xl = np.linspace(0.006, 0.95, nl)
        for j, x in enumerate(np.r_[xu[:1], xl, xu[1:]]):
            side = 1 if j == 0 or j > nl else -1
            rows.append((2308, 0.8395, 3.06, 11.72, k, eta, j + 1, x, side * thickness(x),
                         "upper" if side > 0 else "lower", 0.0, "nasa_tmr_digital", "agreed", ""))
    d = exp.add_positions(pd.DataFrame(rows, columns=exp.COLUMNS))
    d["cp"] = cp_field(d.x_c_sharp.to_numpy(), d.y_m.to_numpy(), np.where(d.surface == "upper", 1, -1))
    return d

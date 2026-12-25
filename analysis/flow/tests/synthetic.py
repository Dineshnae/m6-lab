"""An O-type block round a simple wing with the planform of the M6 and a rounded tip, filled with fields whose answers are
known. The topology is that of the real grids: closed trailing edge, mirror at the root, pole on the rounded tip.
"""
import numpy as np

from m6flow.case import SEMISPAN, Case, chord, cp_critical, total_ratio, x_le

MACH, CAP, THICKNESS = 0.84, 0.02, 0.10


def wing(ni=96, straight=16, cap=8):
    """Corners of the wing faces (ni + 1, nj + 1, 3) and the outward directions there."""
    t = 2 * np.pi * np.arange(ni + 1) / ni                              # 0 trailing edge, lower side, nose, upper side
    y = SEMISPAN * (1 - (1 - np.arange(straight + 1) / straight) ** 1.4)
    phi = 0.5 * np.pi * np.arange(1, cap + 1) / cap
    P, N = [], []
    for yy, f in [(v, 0.0) for v in y] + [(SEMISPAN, f) for f in phi]:
        c, mid = float(chord(yy)), float(x_le(yy) + 0.5 * chord(yy))
        P.append(np.stack([mid + 0.5 * c * np.cos(t) * np.cos(f), np.full(ni + 1, yy + CAP * np.sin(f)),
                           -0.5 * THICKNESS * c * np.sin(t) * np.cos(f)], 1))
        N.append(np.stack([np.cos(t) * np.cos(f), np.full(ni + 1, np.sin(f)), -np.sin(t) * np.cos(f)], 1))
    P, N = np.stack(P, 1), np.stack(N, 1)
    P[ni], N[ni] = P[0], N[0]
    return P, N


def case(outer, nk=64, first=1e-5, far=6.0, layer=0.0015, shear=None, velocity=None, **kw):
    """`outer(x)` gives the Mach number outside the boundary layer of thickness about `layer` (m)."""
    node, dirs = wing(**kw)
    ni, nj = node.shape[0] - 1, node.shape[1] - 1
    mean = lambda a: 0.25 * (a[1:, 1:] + a[1:, :-1] + a[:-1, 1:] + a[:-1, :-1])
    wall, n = mean(node), mean(dirs)
    n = n / np.linalg.norm(n, axis=-1, keepdims=True)
    h = np.r_[0.5 * first, np.geomspace(first, far, nk - 1)]
    X = wall[:, :, None] + h[None, None, :, None] * n[:, :, None]
    M0 = outer(X.reshape(-1, 3)).reshape(X.shape[:3])
    p = total_ratio(MACH) / total_ratio(M0)                              # p / p_inf without loss of total pressure
    M = M0 * np.tanh(2.6 * h / layer)[None, None]
    U = np.stack([M, 0 * M, 0 * M], -1) if velocity is None else velocity(X.reshape(-1, 3)).reshape(X.shape)
    tau = np.zeros((ni, nj, 3)) if shear is None else shear(wall.reshape(-1, 3)).reshape(ni, nj, 3)
    cond = {"mach": MACH, "alpha_deg": 3.0}
    return Case("synthetic", cond, "g9", M.size, "converged", "1", X, U, M, (p - 1) / (0.7 * MACH**2),
                p * total_ratio(M) / total_ratio(MACH), node, wall, tau, np.ones((ni, nj)))


def smooth_step(a):
    return 0.5 * (1 + np.tanh(a))


def pocket(shock=0.55, sweep=0.35, width=0.004):
    """Supersonic flow over the upper side, closed by a shock of `width` metres in the plane x = shock + sweep y.

    Returns the Mach number as a function of the position. Local Mach 1 at the shock is where the step has fallen to the
    share given by the strength of the flow ahead of it; `exact_shock` gives that place.
    """
    def mach(x):
        dome = 0.55 * np.exp(-((x[:, 2] / 0.28) ** 2)) * smooth_step((x[:, 2] + 0.004) / 0.02)
        ahead = smooth_step((x[:, 0] - x_le(np.abs(x[:, 1])) - 0.05) / 0.03)
        rear = smooth_step((shock + sweep * np.abs(x[:, 1]) - x[:, 0]) / width)
        side = smooth_step((1.12 - np.abs(x[:, 1])) / 0.05)
        return 0.75 + dome * ahead * rear * side
    return mach


__all__ = ["MACH", "case", "cp_critical", "pocket", "smooth_step", "wing"]

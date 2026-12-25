# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Shock position: the steepest compression along one surface, or "no shock"."""
from __future__ import annotations

import numpy as np

GAMMA = 1.4


def cp_critical(mach, gamma=GAMMA):
    """Isentropic Cp at local Mach number 1."""
    g = gamma
    return 2 / (g * mach**2) * (((2 + (g - 1) * mach**2) / (g + 1)) ** (g / (g - 1)) - 1)


def shock_position(x_c, cp, mach, window=0.02, x_range=(0.05, 0.95), min_jump=0.1) -> dict:
    """Largest rise of Cp over a sliding chordwise `window` inside `x_range`.

    It is a shock when Cp ahead of the rise is below the critical value and the rise is at least min_jump.
    Otherwise shock is False and x_c is None. x_steepest is always given.
    """
    x, c = np.asarray(x_c, float), np.asarray(cp, float)
    o = np.argsort(x, kind="stable")
    x, c = x[o], c[o]
    keep = np.r_[True, np.diff(x) > 1e-9]
    x, c = x[keep], c[keep]
    lo, hi = max(x_range[0], x[0] + window / 2), min(x_range[1], x[-1] - window / 2)
    s = np.arange(lo, hi, 5e-4)
    if len(s) == 0:
        return dict(shock=False, x_c=None, x_steepest=None, jump=0.0, cp_ahead=None)
    a, b = np.interp(s - window / 2, x, c), np.interp(s + window / 2, x, c)
    i = int(np.argmax(b - a))
    jump = float(b[i] - a[i])
    is_shock = bool(jump >= min_jump and a[i] < cp_critical(mach))
    return dict(shock=is_shock, x_c=float(s[i]) if is_shock else None, x_steepest=float(s[i]), jump=jump,
                cp_ahead=float(a[i]))

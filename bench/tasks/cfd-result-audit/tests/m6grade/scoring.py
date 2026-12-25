# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Turning errors into scores."""
from __future__ import annotations

import math


def band_score(error, band) -> float:
    """1 for |error| <= band, falling linearly to 0 at twice the band. Not finite gives 0."""
    if not band > 0:
        raise ValueError("band must be positive")
    e = abs(float(error))
    if not math.isfinite(e):
        return 0.0
    return min(1.0, max(0.0, 2.0 - e / band)) if e > band * (1 + 1e-12) else 1.0


def interval_score(value, u95, truth, cap) -> float:
    """DESIGN.md section 3, "uncertainty". 0 when truth is outside value +/- u95.

    Covered: 1 when u95 <= cap, falling linearly to 0 at twice the cap. A negative or non-finite u95 gives 0.
    """
    v, u = float(value), float(u95)
    if not (math.isfinite(v) and math.isfinite(u)) or u < 0:
        return 0.0
    if abs(truth - v) > u:
        return 0.0
    return band_score(u, cap)

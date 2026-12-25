# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Iterative-convergence statistics of a force history."""
from __future__ import annotations

import numpy as np


def history_stats(x, window=0.2) -> dict:
    """Statistics of one coefficient over the last `window` of its iterations.

    mean, last, range (max - min) over the window; drift = |mean of its second half - mean of its first half|;
    crossings = how often the window crosses its own mean (an oscillation crosses often, a drift once).
    """
    x = np.asarray(x, float)
    if x.ndim != 1 or len(x) < 20:
        raise ValueError("history too short: at least 20 iterations are needed")
    m = max(10, int(round(window * len(x))))
    w = x[-m:]
    h = m // 2
    s = np.sign(w - w.mean())
    s = s[s != 0]
    return dict(n=len(x), window=m, mean=float(w.mean()), last=float(x[-1]), range=float(np.ptp(w)),
                drift=float(abs(w[-h:].mean() - w[:h].mean())), crossings=int((s[1:] != s[:-1]).sum()))

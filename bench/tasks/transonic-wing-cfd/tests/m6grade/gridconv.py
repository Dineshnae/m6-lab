# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Grid convergence. Lists are ordered finest grid first. Method: docs/research/vv-method.md sections 3 and 11."""
from __future__ import annotations

import math

import numpy as np


def grid_h(n_cells):
    """Cell size relative to the finest grid, h ~ N^(-1/3)."""
    return [(n_cells[0] / n) ** (1.0 / 3.0) for n in n_cells]


def _check(f, h, n):
    f, h = [float(v) for v in f], [float(v) for v in h]
    if len(f) != len(h) or len(f) < n:
        raise ValueError(f"need {n} or more grids, with one h per value")
    if not all(map(math.isfinite, f + h)) or h[0] <= 0 or any(b <= a for a, b in zip(h, h[1:])):
        raise ValueError("values must be finite and h must increase from the finest grid")
    return f, h


def order3(f, h, maxit=500):
    """Celik et al. 2008, observed order for unequal ratios. p is None when undefined. R = e21/e32."""
    (f1, f2, f3), (h1, h2, h3) = _check(f, h, 3)
    r21, r32, e21, e32 = h2 / h1, h3 / h2, f2 - f1, f3 - f2
    out = dict(p=None, R=None, r21=r21, r32=r32, e21=e21, e32=e32)
    if e21 == 0 or e32 == 0:
        return out
    out["R"] = e21 / e32
    s = 1.0 if e32 / e21 > 0 else -1.0
    L = math.log(abs(e32 / e21))
    p = abs(L) / math.log(r21)
    for _ in range(maxit):
        try:
            a, b = r21**p - s, r32**p - s
        except OverflowError:
            break
        if a * b <= 0:
            break
        new = abs(L + math.log(a / b)) / math.log(r21)
        if abs(new - p) < 1e-10:
            out["p"] = new
            break
        p = 0.5 * (p + new)
    return out


def celik_gci(f, h):
    """Plain Celik procedure with safety factor 1.25 whatever the order is."""
    o = order3(f, h)
    out = dict(p=o["p"], R=o["R"], f_ext=None, U=None, gci=None)
    if o["p"]:
        q = o["r21"] ** o["p"] - 1
        out.update(f_ext=f[0] + (f[0] - f[1]) / q, U=1.25 * abs(f[0] - f[1]) / q)
        if f[0]:
            out["gci"] = out["U"] / abs(f[0])
    return out


def monotone_order(f, h, lo=1e-3, hi=20.0):
    """Root p > 0 of (f3-f2)/(f2-f1) = r21^p (r32^p-1)/(r21^p-1). None when there is none."""
    (f1, f2, f3), (h1, h2, h3) = _check(f, h, 3)
    r21, r32 = h2 / h1, h3 / h2
    if f2 == f1 or (f3 - f2) / (f2 - f1) <= 0:
        return None
    q = (f3 - f2) / (f2 - f1)

    def g(p):
        return r21**p * (r32**p - 1) / (r21**p - 1) - q

    if g(lo) * g(hi) > 0:
        return None
    for _ in range(200):
        m = 0.5 * (lo + hi)
        if g(lo) * g(m) <= 0:
            hi = m
        else:
            lo = m
    return 0.5 * (lo + hi)


def gci3(f, h, pf=2.0):
    """95 % uncertainty of f[0], absolute, with the bounded-order rule (vv-method.md 3.3).

    Order within 10 % of pf: Fs 1.25, p = min(p, pf). Other order: Fs 3, p limited to 0.5 .. pf.
    No order (oscillation or divergence): U = 3 x (max - min), a precautionary value.
    """
    f, h = _check(f, h, 3)
    if len(f) != 3:
        raise ValueError("gci3 takes three grids")
    p = monotone_order(f, h)
    if p is None:
        return dict(p=None, p_used=None, Fs=3.0, U=3.0 * (max(f) - min(f)))
    Fs, pu = (1.25, min(p, pf)) if abs(p - pf) / pf <= 0.1 else (3.0, min(max(0.5, p), pf))
    return dict(p=p, p_used=pu, Fs=Fs, U=Fs * abs(f[1] - f[0]) / ((h[1] / h[0]) ** pu - 1))


def _fit(f, h, w, exps, dof):
    B = np.column_stack([np.ones_like(h)] + [h**e for e in exps])
    sw = np.sqrt(w)
    c = np.linalg.lstsq(B * sw[:, None], f * sw, rcond=None)[0]
    fit = B @ c
    nw = w * len(f) / w.sum()
    return math.sqrt(float((nw * (f - fit) ** 2).sum()) / (len(f) - dof)), c, fit


def eca_hoekstra(f, h):
    """Eca & Hoekstra 2014 least-squares procedure, four or more grids. U is given for every grid."""
    f, h = map(np.array, _check(f, h, 4))
    n = len(f)
    h = h / h[0]
    if np.ptp(f) == 0:
        return dict(p=None, est="constant", f0=float(f[0]), sigma=0.0, Delta=0.0, Fs=3.0, U=np.zeros(n))
    weights = [np.ones(n), (1 / h) / (1 / h).sum()]
    free = []
    for w in weights:
        def obj(p, w=w):
            return _fit(f, h, w, [p], 3)[0]

        p0 = min((k * 0.02 for k in range(-400, 501) if k), key=obj)
        a, b = p0 - 0.02, p0 + 0.02
        for _ in range(60):
            m1, m2 = a + 0.382 * (b - a), a + 0.618 * (b - a)
            if obj(m1) < obj(m2):
                b = m2
            else:
                a = m1
        p = 0.5 * (a + b)
        free.append((*_fit(f, h, w, [p], 3), [p], p))
    pos = [r for r in free if r[4] > 0]
    good = [r for r in pos if 0.5 <= r[4] <= 2.0 + 1e-6]
    if good:
        s, c, fit, e, p = min(good, key=lambda r: r[0])
        est = "RE"
    else:
        p = min(pos, key=lambda r: r[0])[4] if pos else None
        opts = [[1], [2]] + ([[1, 2]] if p is None or p < 0.5 else [])
        s, c, fit, e = min(((*_fit(f, h, w, q, len(q) + 1), q) for w in weights for q in opts), key=lambda r: r[0])
        est = "+".join(map(str, e))
    D = float(np.ptp(f)) / (n - 1)
    Fs = 1.25 if p is not None and 0.5 <= p < 2.1 and s < D else 3.0
    eps = np.abs(sum(c[k + 1] * h**e[k] for k in range(len(e))))
    dev = np.abs(f - fit)
    U = Fs * eps + s + dev if s < D else 3 * (s / D) * (eps + s + dev)
    return dict(p=p, est=est, f0=float(c[0]), sigma=s, Delta=D, Fs=Fs, U=U)

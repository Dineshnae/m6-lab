"""Verification and validation (docs/research/vv-method.md sections 3, 5, 6 and 11).

Grid arguments: f[0], h[0], N[0] belong to the FINEST grid everywhere in this module.
"""
from __future__ import annotations

import math

import numpy as np

RELIABLE_SCATTER = 0.3   # our rule: sigma/Delta above this is not a clean order (the method itself allows 1)
K_NUM = 1.15        # coverage factor turning U_h into a standard uncertainty (our rule; 2.0 = sensitivity)


def grid_size(n_cells):
    """h relative to the finest grid from cell counts, h ~ N^(-1/3)."""
    n = np.asarray(n_cells, float)
    return (n[0] / n) ** (1.0 / 3.0)


def _grid_args(f, h, nmin):
    f, h = np.asarray(f, float), np.asarray(h, float)
    if f.shape != h.shape or f.ndim != 1 or len(f) < nmin:
        raise ValueError(f"need equal-length f and h with at least {nmin} grids")
    if np.any(np.diff(h) <= 0):
        raise ValueError("h must increase: finest grid first")
    return f, h


# ---------------------------------------------------------------- three grids
def order3(f, h, maxit=500):
    """Observed order after Celik et al. 2008, eq. 3, for non-constant r. p is None when undefined.

    Always look at R = e21/e32 as well: the formula returns a positive p for oscillation and divergence.
    """
    (f1, f2, f3), (h1, h2, h3) = map(lambda a: a.tolist(), _grid_args(f, h, 3))
    r21, r32 = h2 / h1, h3 / h2
    e21, e32 = f2 - f1, f3 - f2
    if e21 == 0 or e32 == 0:
        return dict(p=None, R=None, r21=r21, r32=r32, e21=e21, e32=e32)
    s = 1.0 if e32 / e21 > 0 else -1.0
    L = math.log(abs(e32 / e21))
    p, ok = abs(L) / math.log(r21), False
    for _ in range(maxit):
        a, b = r21**p - s, r32**p - s
        if a * b <= 0:
            break
        new = abs(L + math.log(a / b)) / math.log(r21)
        if abs(new - p) < 1e-10:
            p, ok = new, True
            break
        p = 0.5 * (p + new)
    return dict(p=p if ok else None, R=e21 / e32, r21=r21, r32=r32, e21=e21, e32=e32)


def triplet_status(f, h):
    """'monotone', 'oscillatory', 'divergent' or 'undefined' for three grids (vv-method.md 3.2).

    R = e21/e32. R < -1: divergent (growing oscillation); -1 <= R < 0: oscillatory. For R > 0 the
    power law f0 + a h^p with p > 0 needs e32/e21 > ln(r32)/ln(r21), the limit p -> 0; otherwise the
    series is divergent. For constant r this is the usual R < 1. A zero difference is 'undefined'.
    """
    o = order3(f, h)
    if o["R"] is None:
        return "undefined"
    if o["R"] < 0:
        return "divergent" if o["R"] < -1 else "oscillatory"
    return "monotone" if o["e32"] / o["e21"] > math.log(o["r32"]) / math.log(o["r21"]) else "divergent"


def celik_gci(f, h):
    """Plain Celik procedure (Fs 1.25 whatever p is), for comparability only.

    The formula also returns a p and a GCI for oscillation and divergence. Quote them only when
    `valid` is True: a monotone triplet whose p is a root of the power law. `status` says why not.
    `valid` does not judge the size of p; use gci3 for the uncertainty.
    """
    o = order3(f, h)
    root, st = monotone_order(f, h), triplet_status(f, h)
    ok = st == "monotone" and None not in (root, o["p"]) and abs(o["p"] - root) <= 1e-3 * root
    out = dict(status=st, valid=ok, p=o["p"], R=o["R"], f_ext=None, e_a=None, e_ext=None, gci=None, U=None)
    if o["p"]:
        q = o["r21"] ** o["p"] - 1.0
        out["f_ext"] = f[0] + (f[0] - f[1]) / q
        out["U"] = 1.25 * abs(f[0] - f[1]) / q
        if f[0] != 0:
            out["e_a"] = abs((f[0] - f[1]) / f[0])
            out["gci"] = out["U"] / abs(f[0])
        if out["f_ext"] != 0:
            out["e_ext"] = abs((out["f_ext"] - f[0]) / out["f_ext"])
    return out


def monotone_order(f, h, lo=1e-3, hi=20.0):
    """Root p > 0 of (f3-f2)/(f2-f1) = r21^p (r32^p-1)/(r21^p-1); None when there is none."""
    (f1, f2, f3), (h1, h2, h3) = map(lambda a: a.tolist(), _grid_args(f, h, 3))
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
    """Absolute U on the fine grid with the bounded-order rule (vv-method.md 3.3)."""
    p = monotone_order(f, h)
    r21 = h[1] / h[0]
    if p is None:
        return dict(p=None, p_used=None, Fs=3.0, U=3.0 * float(max(f) - min(f)), is_95=False,
                    status="no order; U = 3 x range, a precautionary bound")
    if abs(p - pf) / pf <= 0.1:
        Fs, pu, st = 1.25, min(p, pf), "near formal order"
    else:
        Fs, pu, st = 3.0, min(max(0.5, p), pf), "order outside 10 % band"
    return dict(p=p, p_used=pu, Fs=Fs, U=Fs * abs(f[1] - f[0]) / (r21**pu - 1), is_95=True, status=st)


# ---------------------------------------------------------------- four or more grids
def _linfit(f, h, w, exps, dof):
    B = np.column_stack([np.ones_like(h)] + [h**e for e in exps])
    sw = np.sqrt(w)
    c = np.linalg.lstsq(B * sw[:, None], f * sw, rcond=None)[0]
    fit = B @ c
    n = len(f)
    nw = w * n / w.sum()                     # 1 for the unweighted fit
    return math.sqrt(float((nw * (f - fit) ** 2).sum()) / (n - dof)), c, fit


def eca_hoekstra(f, h):
    """Eca & Hoekstra 2014 least-squares estimate. Needs four or more grids.

    Returns p (None if no positive order), est (branch: 'RE' or the exponents of the fixed fit),
    f0, sigma, Delta, Fs, U for every grid, eps, fit, `monotone` (all successive differences have one
    sign) and `reliable_order`. U follows the published method. The flag is OUR RULE and stricter: RE
    branch, Fs 1.25, monotone, and sigma <= RELIABLE_SCATTER * Delta. When it is False the report must
    not claim an observed order, whatever p and Fs are.
    """
    f, h = _grid_args(f, h, 4)
    n = len(f)
    h = h / h[0]
    mono = bool((np.diff(f) > 0).all() or (np.diff(f) < 0).all())
    if np.ptp(f) == 0:
        z = np.zeros(n)
        return dict(p=None, est="constant", weighted=False, f0=float(f[0]), sigma=0.0, Delta=0.0, Fs=3.0,
                    U=z, eps=z, fit=f.copy(), monotone=False, reliable_order=False)
    weights = [np.ones(n), (1 / h) / (1 / h).sum()]
    re = []
    for iw, w in enumerate(weights):
        def obj(p):
            return _linfit(f, h, w, [p], 3)[0]

        grid = [k * 0.02 for k in range(-400, 501) if k != 0]
        p0 = min(grid, key=obj)
        a, b = p0 - 0.02, p0 + 0.02
        for _ in range(60):
            m1, m2 = a + 0.382 * (b - a), a + 0.618 * (b - a)
            if obj(m1) < obj(m2):
                b = m2
            else:
                a = m1
        p = 0.5 * (a + b)
        re.append((*_linfit(f, h, w, [p], 3), [p], iw, p))
    pos = [r for r in re if r[5] > 0]
    good = [r for r in pos if 0.5 <= r[5] <= 2.0 + 1e-6]     # tolerance: an exact p = 2 is found to ~1e-8
    p = min(pos, key=lambda r: r[0])[5] if pos else None
    if good:
        best, kind = min(good, key=lambda r: r[0]), "RE"
        p = best[5]
    else:
        opts = [[1], [2]] + ([[1, 2]] if p is None or p < 0.5 else [])
        cand = [(*_linfit(f, h, w, e, 3 if len(e) == 2 else 2), e, iw) for iw, w in enumerate(weights)
                for e in opts]
        best = min(cand, key=lambda r: r[0])
        kind = "+".join(map(str, best[3]))
    s, c, fit, e, iw = best[:5]
    D = float(np.ptp(f)) / (n - 1)
    Fs = 1.25 if (p is not None and 0.5 <= p < 2.1 and s < D) else 3.0
    eps = np.abs(sum(c[k + 1] * h**e[k] for k in range(len(e))))
    dev = np.abs(f - fit)
    U = Fs * eps + s + dev if s < D else 3 * (s / D) * (eps + s + dev)
    return dict(p=p, est=kind, weighted=bool(iw), f0=float(c[0]), coeffs=[float(x) for x in c[1:]],
                exps=[float(x) for x in e], sigma=s, Delta=D, Fs=Fs, U=U, eps=eps, fit=fit,
                monotone=mono,
                reliable_order=bool(kind == "RE" and Fs == 1.25 and mono and s <= RELIABLE_SCATTER * D))


def dpw_extrapolate(f, n_cells):
    """Straight line in X = N^(-2/3) (Drag Prediction Workshop practice).

    line: least squares over all grids; two_grid: finest two grids only. These assume second order.
    `residual_std` is the scatter about the line (divisor n-2; None with two grids).
    """
    f, n = np.asarray(f, float), np.asarray(n_cells, float)
    if len(f) < 2 or np.any(np.diff(n) >= 0):
        raise ValueError("need at least two grids, finest first")
    X = n ** (-2.0 / 3.0)
    b, a = np.polyfit(X, f, 1)
    res = f - (a + b * X)
    return dict(line=float(a), slope=float(b),
                residual_std=float(np.sqrt((res**2).sum() / (len(f) - 2))) if len(f) > 2 else None,
                two_grid=float((X[1] * f[0] - X[0] * f[1]) / (X[1] - X[0])), X=X)


# ---------------------------------------------------------------- iterative error
def iterative_uncertainty(history, rel_tol=1e-3, window=0.2) -> dict:
    """Iterative uncertainty from a coefficient history (vv-method.md 3.6, our rule).

    U_it = max( Ferziger estimate |df| / |lambda - 1|,
                half the peak-to-peak over the last `window` of the iterations,
                |mean(last 10 %) - mean(previous 10 %)| ).
    The Ferziger term is skipped (None) when lambda >= 1 or the history turns within the window.

    status: 'limit_cycle' if the detrended signal over the last 2*window oscillates (four or more
    sign changes), does not decay (second-half amplitude at least half of the first half), and its
    half amplitude exceeds rel_tol*|mean|; else 'converged' if U_it <= rel_tol*|mean|;
    else 'not_converged'. rel_tol is a labelling threshold only. The requirement on U_it is relative
    to the grid uncertainty (U_it <= 0.1 U_h) and must be checked separately.
    """
    x = np.asarray(history, float)
    n = len(x)
    if n < 50:
        raise ValueError("history too short (need 50 iterations)")
    if not np.isfinite(x[-max(10, int(window * n)):]).all():
        return dict(U_it=np.nan, status="failed", mean=np.nan, last=float(x[-1]), window_range=np.nan,
                    ferziger=None, drift=np.nan, half_range=np.nan)
    m = max(10, int(round(window * n)))
    w = x[-m:]
    half_range = float(np.ptp(w)) / 2
    k = max(5, int(round(0.1 * n)))
    drift = float(abs(x[-k:].mean() - x[-2 * k:-k].mean()))
    scale = abs(float(w.mean()))

    d = np.diff(w)
    ferz = None
    nz = d[d != 0]
    turning = int((np.sign(nz[1:]) != np.sign(nz[:-1])).sum()) if len(nz) > 1 else 0
    if len(nz) == 0:
        ferz = 0.0
    elif turning == 0 and d[0] != 0 and d[-1] != 0:
        lam = (abs(d[-1]) / abs(d[0])) ** (1.0 / (len(d) - 1))
        if lam < 1.0:
            ferz = float(abs(d[-1]) / (1.0 - lam))

    z = x[-min(2 * m, n):]
    t = np.linspace(-1, 1, len(z))
    y = z - np.polyval(np.polyfit(t, z, 1), t)
    amp = np.ptp(y) / 2
    dead = 0.1 * amp                                     # ignore noise around zero
    sg = np.sign(y[np.abs(y) > dead])
    crossings = int((sg[1:] != sg[:-1]).sum())
    first, second = np.ptp(y[: len(y) // 2]), np.ptp(y[len(y) // 2:])
    cycle = crossings >= 4 and second >= 0.5 * first and np.ptp(y[-m:]) / 2 > rel_tol * scale

    U = max(half_range, drift, ferz or 0.0)
    status = "limit_cycle" if cycle else ("converged" if U <= rel_tol * scale else "not_converged")
    return dict(U_it=float(U), status=status, mean=float(w.mean()), last=float(x[-1]),
                window_range=2 * half_range, half_range=half_range, drift=drift, ferziger=ferz,
                crossings=crossings, window_iterations=m)


def numerical_uncertainty(U_h, U_it=0.0, k=K_NUM):
    """Standard numerical uncertainty: u_h = U_h/k plus iterative, straight sum (not independent)."""
    return np.asarray(U_h, float) / k + np.asarray(U_it, float)


# ---------------------------------------------------------------- inputs and validation
def central_sensitivity(f_plus, f_minus, delta):
    """df/dX from runs at X + delta and X - delta."""
    return (np.asarray(f_plus, float) - np.asarray(f_minus, float)) / (2.0 * delta)


def input_uncertainty(sensitivities, u_x):
    """Root sum square of (df/dX_k) u_k. Lists: one sensitivity array and one u per input."""
    if len(sensitivities) != len(u_x):
        raise ValueError("one u_x per sensitivity")
    return np.sqrt(sum((np.asarray(s, float) * u) ** 2 for s, u in zip(sensitivities, u_x)))


def envelope(nominal, runs):
    """Smallest and largest value over the nominal and the end-point runs, and the largest distance
    from the nominal. Near shocks compare it with the linear estimate; it is a range, not a sigma."""
    a = np.vstack([np.asarray(nominal, float)] + [np.asarray(r, float) for r in runs])
    return a.min(0), a.max(0), np.abs(a - a[0]).max(0)


def validation_uncertainty(u_num, u_input, u_d):
    """u_val = sqrt(u_num^2 + u_input^2 + u_D^2), standard uncertainties, independent errors."""
    return np.sqrt(np.asarray(u_num, float) ** 2 + np.asarray(u_input, float) ** 2
                   + np.asarray(u_d, float) ** 2)


def covariance(n, u_num, u_d, sensitivities=(), u_x=(), rho=0.0):
    """V = V_num + V_D + X V_x X^T. Numerical errors uncorrelated between taps, experimental errors
    with a common correlation rho, input errors fully shared by all taps."""
    V = np.diag(np.broadcast_to(np.asarray(u_num, float), n) ** 2)
    ud = np.broadcast_to(np.asarray(u_d, float), n)
    V = V + np.outer(ud, ud) * (rho + (1.0 - rho) * np.eye(n))
    for s, u in zip(sensitivities, u_x, strict=True):
        v = np.asarray(s, float) * u
        V = V + np.outer(v, v)
    return V


def metrics(sim, exp, u_num=0.0, u_d=0.01, sensitivities=(), u_x=(), rhos=(0.0, 0.9)) -> dict:
    """Validation metrics over a set of taps (vv-method.md 5.3, 5.4).

    E = sim - exp. The multivariate R is given for each assumed tap correlation; a high rho hides a
    uniform bias, so never quote R alone, and never the rho = 0.9 value over all 271 taps.
    """
    S, D = np.asarray(sim, float), np.asarray(exp, float)
    if S.shape != D.shape or S.ndim != 1 or len(S) == 0:
        raise ValueError("sim and exp must be equal-length vectors")
    if not (np.isfinite(S).all() and np.isfinite(D).all()):
        raise ValueError("non-finite values: taps are never dropped silently")
    n, E = len(S), S - D
    uv = np.sqrt(np.diag(covariance(n, u_num, u_d, sensitivities, u_x)))
    out = dict(n=n, bias=float(E.mean()), mae=float(np.abs(E).mean()), rms=float(np.sqrt((E**2).mean())),
               max_abs=float(np.abs(E).max()), rms_norm=float(np.sqrt(((E / uv) ** 2).mean())),
               f95=float((np.abs(E) <= 2 * uv).mean()), u_val_rms=float(np.sqrt((uv**2).mean())), R={})
    for rho in rhos:
        V = covariance(n, u_num, u_d, sensitivities, u_x, rho)
        chi2 = float(E @ np.linalg.solve(V, E))
        out["R"][f"rho={rho:g}"] = math.sqrt(chi2 / (n + math.sqrt(2.0 * n)))
    return out


def area_between(x_c, sim, exp):
    """Integral of |Cp_sim - Cp_exp| d(x/c) on the tap grid of ONE surface (trapezoid).

    Area between two curves; not the Ferson-Oberkampf area validation metric.
    """
    x = np.asarray(x_c, float)
    o = np.argsort(x)
    return float(np.trapezoid(np.abs(np.asarray(sim, float) - np.asarray(exp, float))[o], x[o]))


def compare_taps(taps, cp_sim, mach, u_num=0.0, u_d=0.01, sensitivities=(), u_x=()) -> dict:
    """Everything the validation report needs for one test.

    `taps` is one test from exp.* with column cp. Groups: all taps; `plan_A2` = outside the shock
    region and without the two flagged taps; `no_flagged`; `extended` = without the nose taps and the
    three suspect taps of the fact-check; `shock_region`; and each section.
    """
    from . import exp as ex
    from . import post

    if taps.test.nunique() != 1:
        raise ValueError("pass the taps of one test")
    taps = taps.reset_index(drop=True)
    sim = np.asarray(cp_sim, float)
    cpx = taps.cp.to_numpy(float)
    n = len(taps)
    un = np.broadcast_to(np.asarray(u_num, float), n)
    ud = np.broadcast_to(np.asarray(u_d, float), n)

    def sub(k):
        k = np.asarray(k)
        if not k.any():
            return None
        return metrics(sim[k], cpx[k], un[k], ud[k], [np.asarray(s)[k] for s in sensitivities], u_x)

    shock = post.shock_region(taps, cpx, mach)
    flag = (taps.flag == "suspect_tap").to_numpy()
    ext = np.array([(s, t) in ex.SUSPECT_TAPS_EXTENDED or t == 1 for s, t in zip(taps.section, taps.tap)])
    out = dict(all=sub(np.ones(n, bool)), plan_A2=sub(~shock & ~flag), no_flagged=sub(~flag),
               extended=sub(~ext), shock_region=sub(shock), n_shock_taps=int(shock.sum()), sections={})
    cs, ce = post.section_cn(taps, sim), post.section_cn(taps, cpx)
    ts, te = post.shock_table_taps(taps, sim, mach), post.shock_table_taps(taps, cpx, mach)
    for k in sorted(taps.section.unique()):
        i = (taps.section == k).to_numpy()
        m = sub(i)
        m["area"] = 0.0
        for sf in ("upper", "lower"):
            j = i & (taps.surface == sf).to_numpy()
            m[f"area_{sf}"] = area_between(taps.x_c_sharp.to_numpy()[j], sim[j], cpx[j])
            m["area"] += m[f"area_{sf}"]
        m["cn_sim_taps"] = float(cs.cn[cs.section == k].iloc[0])
        m["cn_exp_taps"] = float(ce.cn[ce.section == k].iloc[0])
        a, b = (t[(t.section == k) & (t.surface == "upper")].iloc[0] for t in (ts, te))
        m["shock_exp"] = dict(x_c=b.x_c, half_width=b.half_width, is_shock=bool(b.is_shock),
                              second_x_c=b.second_x_c, second_ratio=b.second_ratio)
        m["shock_sim_at_taps"] = dict(x_c=a.x_c, half_width=a.half_width, is_shock=bool(a.is_shock))
        # A lambda shock has two steep branches. If the two curves disagree on which is the steepest,
        # the plain difference is a branch switch, not a distance; so the error on the data's own
        # branch (steepest compression of the simulation within 0.1 c of the measured shock) is added.
        g = taps[i & (taps.surface == "upper").to_numpy()]
        near = post.shock_position(g.x_c_sharp, sim[g.index.to_numpy()], mach, dense=False,
                                   x_range=(max(post.SHOCK_RANGE[0], b.x_c - 0.1), min(post.SHOCK_RANGE[1], b.x_c + 0.1)))
        m["shock_error"] = float(a.x_c - b.x_c)
        m["shock_error_same_branch"] = float(near["x_c"] - b.x_c)
        m["shock_branch_switch"] = bool(abs(a.x_c - b.x_c) > 0.1)
        out["sections"][int(k)] = m
    out["worst_section"] = max(out["sections"], key=lambda k: out["sections"][k]["rms"])
    return out

"""Grid-study numbers for one quantity, on top of m6lab.vv. Values are given finest grid first.

Four or more grids: Eca and Hoekstra 2014 (vv.eca_hoekstra), which gives an uncertainty for every grid.
Three grids: the bounded-order rule of vv.gci3; vv has no value for the coarser grids of a triplet, so it is added
here with the same factor and order: U_i = Fs |f_i - f_ext|, where f_ext follows from p_used. Without an order the
bound is three times the range for every grid. Fewer grids: no uncertainty.
"""
from __future__ import annotations

import numpy as np
from m6lab import vv

# the short status strings of vv.gci3 in plain words
RULE3 = {"near formal order": "order within 10 % of 2", "order outside 10 % band": "order more than 10 % from 2",
         "no order; U = 3 x range, a precautionary bound": "no order; 3 x range, a precautionary bound"}


def three_grid(f, h):
    """gci3 with an uncertainty for each of the three grids."""
    f, h = np.asarray(f, float), np.asarray(h, float)
    g = vv.gci3(f, h)
    if g["p_used"] is None:
        return dict(g, U_all=np.full(3, g["U"]), f_ext=None)
    f_ext = f[0] + (f[0] - f[1]) / ((h[1] / h[0]) ** g["p_used"] - 1.0)
    return dict(g, U_all=g["Fs"] * np.abs(f - f_ext), f_ext=float(f_ext))


def scalar(values, cells) -> dict:
    """Everything the report shows for one quantity on a ladder, finest first. U95 and u95_percent per grid."""
    f, n = np.asarray(values, float), np.asarray(cells, float)
    h = vv.grid_size(n)
    out = dict(values=f.tolist(), h=h.tolist(), n_grids=len(f))
    if len(f) >= 3 and np.isfinite(f[:3]).all():
        c = vv.celik_gci(f[:3], h[:3])
        out["celik"] = {k: (v if k != "valid" else bool(v)) for k, v in c.items()}
        if not c["valid"]:                                 # vv returns numbers here too; they mean nothing
            for k in ("p", "f_ext", "e_ext", "gci", "U"):
                out["celik"][k] = None
    if len(f) >= 4:
        e = vv.eca_hoekstra(f, h)
        U = np.asarray(e["U"], float)
        out.update(method="Eca-Hoekstra least squares", branch=_branch(e["est"]), est=e["est"], p=e["p"],
                   reliable_order=bool(e["reliable_order"]), Fs=e["Fs"], sigma=e["sigma"], Delta=e["Delta"],
                   weighted=bool(e["weighted"]), extrapolated=e["f0"], monotone=bool(e["monotone"]), exps=e.get("exps"),
                   coeffs=e.get("coeffs"))
    elif len(f) == 3:
        g = three_grid(f, h)
        U = np.asarray(g["U_all"], float)
        out.update(method="grid convergence index, three grids, bounded order" if g["p_used"] is not None else "three times the range of the three grids, which give no order: a bound, no 95 % value",
                   branch=RULE3.get(g["status"], g["status"]), est=None, p=g["p"], p_used=g["p_used"], Fs=g["Fs"], extrapolated=g["f_ext"],
                   reliable_order=False, monotone=g["p"] is not None, sigma=None, Delta=None)
    else:
        out.update(method="fewer than three grids", branch=None, p=None, extrapolated=None, reliable_order=False)
        return dict(out, U95=[None] * len(f), U95_percent=[None] * len(f))
    out["U95"] = U.tolist()
    out["U95_percent"] = [100 * u / abs(v) if abs(v) > 1e-12 else None for u, v in zip(U, f)]
    return out


def _branch(est):
    return {"RE": "power law with fitted order", "constant": "no change between grids", "1": "fixed first order",
            "2": "fixed second order", "1+2": "fixed first plus second order"}.get(est, est)


def rule_text(r):
    """The rule behind U95 with its safety factor. A bound without an order has no factor of its own."""
    b, Fs = r.get("branch"), r.get("Fs")
    return b if not b or Fs is None or "bound" in b or r.get("est") == "constant" else f"{b}, factor {Fs:g}"


def order_text(r):
    """How the observed order may be described in the report."""
    if r.get("p") is None:
        return "none found"
    if r["n_grids"] >= 4 and not r["reliable_order"]:
        return "none reliable"
    if r["n_grids"] == 3:
        return f"{r['p']:.2f} (three grids)"
    return f"{r['p']:.2f}"


def taps(cp_by_grid, cells) -> dict:
    """Per-tap uncertainty of a ladder. cp_by_grid: list of equal-length arrays, finest first.

    Returns U (n_grids x n_taps) and counts of how many taps have an order that may be claimed.
    """
    A = np.vstack([np.asarray(v, float) for v in cp_by_grid])
    h = vv.grid_size(cells)
    U = np.full(A.shape, np.nan)
    p, reliable, branch = np.full(A.shape[1], np.nan), np.zeros(A.shape[1], bool), []
    for j in range(A.shape[1]):
        f = A[:, j]
        if len(f) >= 4:
            e = vv.eca_hoekstra(f, h)
            U[:, j], branch = e["U"], branch + [e["est"]]
            p[j] = np.nan if e["p"] is None else e["p"]
            reliable[j] = e["reliable_order"]
        elif len(f) == 3:
            g = three_grid(f, h)
            U[:, j], branch = g["U_all"], branch + ["gci3" if g["p"] else "3 x range"]
            p[j] = np.nan if g["p"] is None else g["p"]
        else:
            branch.append("none")
    count = {b: branch.count(b) for b in sorted(set(branch), key=str)}
    return dict(U=U, p=p, reliable=reliable, branch=branch, branch_count=count, n_reliable=int(reliable.sum()),
                rms=[float(np.sqrt(np.nanmean(u**2))) if np.isfinite(u).any() else None for u in U],
                median=[float(np.nanmedian(u)) if np.isfinite(u).any() else None for u in U],
                max=[float(np.nanmax(u)) if np.isfinite(u).any() else None for u in U])

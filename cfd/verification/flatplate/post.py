"""Skin friction, drag and the x = 0.97 profile of one finished case. Usage: python post.py <case_dir>
Writes <case_dir>/post.json and <case_dir>/post.npz.

Skin friction is taken two ways:
  cf_wss   from OpenFOAM's wallShearStress function object (what the wing uses)
  cf_grad  directly from the solution: (mu + mu_t,wall) u_1 / z_1 with the Sutherland viscosity at the wall
Drag: integral over the plate / (q S), S = 2 m x span. The solver's own force monitor is kept as CD_monitor.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

import fp_lib as fp


def monitor(case):
    """Iteration history of Cd from all segments; a later segment replaces overlapping iterations."""
    d = {}
    for f in sorted((case / "postProcessing/forceCoeffs").glob("*/coefficient*.dat"), key=lambda p: float(p.parent.name)):
        for ln in f.read_text().splitlines():
            if ln and ln[0] != "#":
                v = ln.split()
                d[float(v[0])] = float(v[1])
    k = np.array(sorted(d))
    return k, np.array([d[i] for i in k])


def residuals(case):
    """Density, x-momentum and energy residual printed at GMRES iteration 0, and the nuTilda residual."""
    r, nt = [], []
    for f in sorted(case.glob("log.hisa.*")):
        s = f.read_text(errors="replace")
        r += [[float(x) for x in m] for m in re.findall(r"GMRES iteration: 0\s+Residual: (\S+) \((\S+) \S+ (\S+)\) (\S+)", s)]
        nt += [float(x) for x in re.findall(r"Solving for nuTilda, Initial residual = ([^,]+),", s)]
    return np.array(r), np.array(nt)


def main(case):
    case = Path(case)
    c = fp.conditions()
    g = np.load(case / "grid.npz")
    x, z, ile = g["x"], g["z"], int(g["i_le"])
    n = (x.shape[0] - 1, x.shape[1] - 1)
    xc, zc, _ = fp.cell_centres(x, z)
    t = fp.last_time(case)
    rd = lambda k: fp.read_field(t / k)
    U = rd("U").reshape(*n, 3)
    T, p, nut = (rd(k).reshape(n) for k in ("T", "p", "nut"))
    rho = p / (fp.R_GAS * T)
    mu = lambda T: fp.AS * T**1.5 / (T + fp.TS)

    xf = xc[ile:, 0]
    dx = np.diff(x[ile:, 0])
    wss = fp.read_field(t / "wallShearStress", "plate")
    tau_w = -wss[:, 0] * 1.0                       # OpenFOAM: traction on the fluid side, opposite to the plate drag
    Tw = fp.read_field(t / "T", "plate")
    nutw = fp.read_field(t / "nut", "plate")
    pw = p[ile:, 0]
    rhow = pw / (fp.R_GAS * Tw)
    if np.max(np.abs(wss)) < 50 and abs(np.median(wss[:, 0])) < 1e-12:
        raise SystemExit("wall shear stress is zero")
    tau_g = (mu(Tw) + rhow * nutw) * U[ile:, 0, 0] / zc[ile:, 0]
    ratio = np.median(tau_w / tau_g)
    if abs(ratio - 1) > 0.5:                       # kinematic or differently signed output would show up here
        raise SystemExit(f"unexpected wallShearStress convention, ratio {ratio}")
    at = lambda v: float(np.interp(fp.X_REF, xf, v))
    cf_w, cf_g = tau_w / c["q"], tau_g / c["q"]

    # profile at x = 0.97008: cell columns interpolated linearly in x (the grid columns are vertical)
    X = xc[:, 0]
    i = int(np.searchsorted(X, fp.X_REF)) - 1
    w = (fp.X_REF - X[i]) / (X[i + 1] - X[i])
    col = lambda f: (1 - w) * f[i] + w * f[i + 1]
    utau = np.sqrt(at(cf_w) * c["q"] / at(rhow))
    nuw = at(mu(Tw)) / at(rhow)
    zp = col(zc)
    yplus = zp * utau / nuw
    uplus = col(U[..., 0]) / utau
    mut = col(rho * nut) / c["mu"]

    yp1 = zc[ile:, 0] * np.sqrt(tau_w / rhow) / (mu(Tw) / rhow)
    it, cd = monitor(case)
    win = it > it[-1] - 1000
    res, nt = residuals(case)
    out = dict(
        case=case.name, grid=f"{x.shape[0]}x{x.shape[1]}", cells=int(n[0] * n[1]), iterations=float(it[-1]),
        cf_wss=at(cf_w), cf_grad=at(cf_g), CD=float(np.sum(cf_w * dx) / fp.PLATE_LENGTH),
        CD_grad=float(np.sum(cf_g * dx) / fp.PLATE_LENGTH), CD_monitor=float(cd[-1]),
        CD_change_last_1000=float(np.ptp(cd[win])), CD_rel_change_last_1000=float(np.ptp(cd[win]) / cd[-1]),
        residual_drop_orders=dict(rho=float(np.log10(res[:, 0].max() / res[-1, 0])), rhoUx=float(np.log10(res[:, 1].max() / res[-1, 1])),
                                  rhoE=float(np.log10(res[:, 3].max() / res[-1, 3])), nuTilda=float(np.log10(nt.max() / nt[-1]))),
        y_plus_first_cell_centre=dict(min=float(yp1.min()), mean=float(np.sum(yp1 * dx) / dx.sum()), max=float(yp1.max())),
        nut_wall_over_nu_max=float(np.max(nutw) / c["nu"]), max_mut_at_station=float(mut.max()),
        Tw_over_Tinf=at(Tw) / fp.T_INF, u_tau=float(utau),
        inflow=dict(p_over_pinf=float(p[0, -1] / c["p"]), U_over_Uinf=float(U[0, -1, 0] / c["U"]), T_over_Tinf=float(T[0, -1] / fp.T_INF)),
        edge_U_at_station=float(col(U[..., 0]).max() / c["U"]))
    (case / "post.json").write_text(json.dumps(out, indent=1))
    np.savez(case / "post.npz", x=xf, dx=dx, cf=cf_w, cf_grad=cf_g, yplus=yplus, uplus=uplus, z=zp, u=uplus * utau / c["U"], mut=mut, it=it, cd=cd,
             res=res, res_nut=nt)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])

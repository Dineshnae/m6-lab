#!/usr/bin/env python3
"""Write an SU2 RANS-SA case for the ONERA M6 wing (standard library only).

  make_case.py --grid g1 --set nasa --tag nasa --out ~/m6/runs/<folder>
  make_case.py --grid g2 --set tun --mach 0.8395 --alpha 3.06 --re 11.72e6 --tag tun --out ...

Writes case.cfg, case_meta.json and a link grid.su2 to the mesh. It stops if the mesh does not look like
our wing: wrong markers, wrong length unit, or span not along +y.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
C_ROOT = 0.810491484086            # m, SPEC section 5
SEMISPAN_ROUNDED = 1.218535        # m, with the rounded tip
S_REF = 1.15315084119231           # in c_root^2
C_REF = 0.801672958512342          # in c_root
MAC_EXP = 0.64607                  # m, Reynolds length of the tunnel tests
GAMMA, R_GAS, AS, TS = 1.4, 287.05, 1.4584e-6, 110.33
FREE_STREAM = {
    "nasa": dict(mach=0.84, alpha=3.06, re=14.6e6, re_length_m=C_ROOT),
    "tun": dict(mach=0.8395, alpha=3.06, re=11.72e6, re_length_m=MAC_EXP),
}


def sutherland(T):
    return AS * math.sqrt(T) / (1.0 + TS / T)


def scan_mesh(path, wall):
    """Counts, marker names and the bounding box of the wall marker, from an ASCII .su2 file."""
    nelem = npoin = None
    markers, wall_nodes = {}, set()
    points = []
    with open(path) as f:
        it = iter(f)
        for line in it:
            s = line.strip()
            if not s or s[0] == "%":
                continue
            key, _, val = s.partition("=")
            key, val = key.strip(), val.strip()
            if key == "NELEM":
                nelem = int(val.split()[0])
                for _ in range(nelem):
                    next(it)
            elif key == "NPOIN":
                npoin = int(val.split()[0])
                for _ in range(npoin):
                    points.append(tuple(map(float, next(it).split()[:3])))
            elif key == "MARKER_TAG":
                tag = val
            elif key == "MARKER_ELEMS":
                n = int(val.split()[0])
                markers[tag] = n
                for _ in range(n):
                    c = next(it).split()
                    if tag == wall:
                        nn = {5: 3, 9: 4}[int(c[0])]
                        wall_nodes.update(int(i) for i in c[1:1 + nn])
    if wall not in markers:
        sys.exit(f"marker {wall} not in mesh; found {sorted(markers)}")
    w = [points[i] for i in wall_nodes]
    box = [[min(p[k] for p in w), max(p[k] for p in w)] for k in range(3)]
    return dict(n_cells=nelem, n_nodes=npoin, markers=markers, wall_nodes=len(w), wall_box=box)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grid", required=True, help="grid id, for example g1")
    ap.add_argument("--mesh", help="default ~/m6/data/grids/<grid>/grid.su2")
    ap.add_argument("--unit-m", type=float, default=C_ROOT, help="mesh length unit in metres (default: root chord)")
    ap.add_argument("--set", dest="fs", choices=FREE_STREAM, default="nasa", help="condition set")
    ap.add_argument("--mach", type=float)
    ap.add_argument("--alpha", type=float)
    ap.add_argument("--re", type=float)
    ap.add_argument("--re-length-m", type=float)
    ap.add_argument("--T-inf", type=float, default=300.0)
    ap.add_argument("--tag", help="last part of the case id: nasa, tun, swp, sens, scn_c1, dev ... (default: same as --set)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--wall", default="WING3D")
    ap.add_argument("--sym", default="SYMMETRY")
    ap.add_argument("--far", default="FARFIELD")
    ap.add_argument("--sa-options", default="NEGATIVE,WITHFT2")
    ap.add_argument("--pr-lam", type=float, default=0.72)
    ap.add_argument("--limiter", default="VAN_ALBADA_EDGE")
    ap.add_argument("--venkat-k", type=float, default=0.05)
    ap.add_argument("--muscl-turb", action="store_true")
    ap.add_argument("--cfl-min", type=float, default=5.0)
    ap.add_argument("--cfl-max", type=float, default=20.0)
    ap.add_argument("--cfl-down", type=float, default=1.0)
    ap.add_argument("--cfl-up", type=float, default=1.02)
    ap.add_argument("--cfl-linres", type=float, default=0.1)
    ap.add_argument("--lin-err", type=float, default=1e-2)
    ap.add_argument("--lin-iter", type=int, default=10)
    ap.add_argument("--iter", type=int, default=20000, help="iteration cap (run_case.sh can lower it)")
    ap.add_argument("--wrt-freq", type=int, default=250)
    ap.add_argument("--no-geometry-check", action="store_true", help="only for meshes that are not the TMR wing")
    a = ap.parse_args()

    a.tag = a.tag or a.fs
    if not re.fullmatch(r"[a-z0-9]+(_[a-z0-9]+)*", a.tag):
        ap.error("--tag: small letters, digits and single underscores only")
    cond = dict(FREE_STREAM[a.fs])
    for k, v in dict(mach=a.mach, alpha=a.alpha, re=a.re, re_length_m=a.re_length_m).items():
        if v is not None:
            cond[k] = v
    mesh = os.path.abspath(os.path.expanduser(a.mesh or f"~/m6/data/grids/{a.grid}/grid.su2"))
    info = scan_mesh(mesh, a.wall)
    for m in (a.sym, a.far):
        if m not in info["markers"]:
            sys.exit(f"marker {m} not in mesh; found {sorted(info['markers'])}")
    (x0, x1), (y0, y1), (z0, z1) = info["wall_box"]
    if not a.no_geometry_check:
        span = y1 * a.unit_m
        bad = []
        if abs(span / SEMISPAN_ROUNDED - 1) > 0.002:
            bad.append(f"wing tip at y = {span:.5f} m, expected {SEMISPAN_ROUNDED}: wrong --unit-m or wrong axes")
        if abs(y0) > 1e-6 or abs(x0) > 1e-3:
            bad.append(f"root/leading edge not at the origin: x0 {x0}, y0 {y0}")
        if max(abs(z0), abs(z1)) * a.unit_m > 0.06:
            bad.append(f"thickness is not along z: z in [{z0}, {z1}]")
        if bad:
            sys.exit("mesh check failed:\n  " + "\n  ".join(bad))

    T, u = a.T_inf, a.unit_m
    mu = sutherland(T)
    U = cond["mach"] * math.sqrt(GAMMA * R_GAS * T)
    rho = cond["re"] * mu / (U * cond["re_length_m"])
    code = f"{round(cond['mach'] * 1e4):05d}"
    al = round(cond["alpha"] * 100)
    astr = f"{al:04d}"          # negative incidence: a-030, as in m6lab.io.case_id
    case_id = f"su2_{a.grid}_m{code}_a{astr}_{a.tag}"
    s_ref = S_REF * C_ROOT**2 / u**2
    c_ref = C_REF * C_ROOT / u
    tok = dict(CASE_ID=case_id, UNIT_M=repr(u), SA_OPTIONS="( " + ", ".join(a.sa_options.split(",")) + " )",
               MACH=repr(cond["mach"]), AOA=repr(cond["alpha"]), T_INF=repr(T), RE=repr(cond["re"]),
               RE_LENGTH=f"{cond['re_length_m'] / u:.12g}", MU_REF=f"{mu:.12e}", PR_LAM=repr(a.pr_lam),
               REF_AREA=f"{s_ref:.14g}", REF_LENGTH=f"{c_ref:.14g}", WALL=a.wall, SYM=a.sym, FAR=a.far,
               LIMITER=a.limiter, CFL_DOWN=repr(a.cfl_down), CFL_UP=repr(a.cfl_up),
               VENKAT_K=repr(a.venkat_k), MUSCL_TURB="YES" if a.muscl_turb else "NO",
               CFL_MIN=repr(a.cfl_min), CFL_MAX=repr(a.cfl_max), CFL_LINRES=repr(a.cfl_linres),
               LIN_ERR=repr(a.lin_err), LIN_ITER=str(a.lin_iter), ITER=str(a.iter), WRT_FREQ=str(a.wrt_freq))
    with open(os.path.join(HERE, "template.cfg")) as f:
        text = f.read()
    template_hash = hashlib.sha256(text.encode()).hexdigest()
    text = re.sub(r"@([A-Z_]+)@", lambda m: tok[m.group(1)], text)

    out = os.path.abspath(os.path.expanduser(a.out))
    os.makedirs(out, exist_ok=True)
    if os.path.exists(os.path.join(out, "history_full.csv")):
        sys.exit(f"{out} already holds a run; choose another folder")
    with open(os.path.join(out, "case.cfg"), "w", newline="\n") as f:
        f.write(text)
    link = os.path.join(out, "grid.su2")
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(mesh, link)
    meta = dict(
        case_id=case_id, solver="su2", grid_id=a.grid, mesh=mesh, unit_m=u, mesh_info=info,
        condition=dict(mach=cond["mach"], alpha_deg=cond["alpha"], re=cond["re"], re_length_m=cond["re_length_m"],
                       T_inf=T, p_inf=rho * R_GAS * T, rho_inf=rho, U_inf=U, mu_inf=mu),
        model=dict(turbulence="SA", variant=f"SU2 SA_OPTIONS {a.sa_options}; free-stream nuTilda = 3 nu; Pr {a.pr_lam}, Prt 0.9",
                   wall_treatment="wall-resolved, adiabatic no-slip"),
        numerics=dict(flux="Roe, MUSCL", limiter=a.limiter + (f" K={a.venkat_k}" if "VENKAT" in a.limiter else ""), cfl_max=a.cfl_max,
                      gradient="Green-Gauss", turbulence_advection="second order" if a.muscl_turb else "first order",
                      linear_solver=f"FGMRES+ILU(0), error {a.lin_err}, max {a.lin_iter}"),
        reference=dict(S_m2=S_REF * C_ROOT**2, c_ref_m=C_REF * C_ROOT, moment_centre_m=[0.0, 0.0, 0.0]),
        markers=dict(wall=a.wall, sym=a.sym, far=a.far), template_hash=template_hash)
    with open(os.path.join(out, "case_meta.json"), "w", newline="\n") as f:
        json.dump(meta, f, indent=1)
    print(f"{case_id}: {info['n_cells']} cells, {info['n_nodes']} nodes, wall box {info['wall_box']} -> {out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Write one HiSA case for the ONERA M6 project grids. Python standard library only; runs on the VM.

Example (NASA numerical case on G1, cold start):
  make_case.py --grid g1 --mach 0.84 --alpha 3.06 --re 14.6e6 --re-length root --tag nasa --cores 4 --out ~/m6/runs/x
Warm start from a finished case on the same grid:
  ... --start warm --from <finished case>
Start mapped from a finished case on a coarser grid (run_case.sh does the mapping):
  ... --start mapped --from <finished case>
The free stream follows SPEC section 5. Every derived value goes to <case>/conditions.json.
"""
import argparse, datetime, hashlib, json, math, os, re, shutil, sys

C_ROOT = 0.810491484086                       # m, NASA TMR root chord
S_REF = 1.15315084119231 * C_ROOT ** 2        # m^2, half wing
C_REF = 0.801672958512342 * C_ROOT            # m
MAC_AR138 = 0.64607                           # m, Reynolds length of the wind-tunnel tests
GAMMA, R_GAS, PRT = 1.4, 287.05, 0.9
AS, TS = 1.4584e-6, 110.33
RU = 8314.46261815324                         # J/(kmol K), as OpenFOAM builds it from N_A and k
CV1 = 7.1
FLUX = "AUSMPlusUp"
MAP_FIELDS = ("p", "T", "U", "nuTilda", "nut", "alphat")
HERE = os.path.dirname(os.path.abspath(__file__))


def free_stream(mach, alpha_deg, re, re_length, t_inf):
    a = math.sqrt(GAMMA * R_GAS * t_inf)
    u = mach * a
    mu = AS * t_inf ** 1.5 / (t_inf + TS)
    rho = re * mu / (u * re_length)
    p = rho * R_GAS * t_inf
    nu = mu / rho
    fv1 = 27.0 / (27.0 + CV1 ** 3)            # chi = 3
    al = math.radians(alpha_deg)
    return dict(mach=mach, alpha_deg=alpha_deg, re=re, re_length_m=re_length, T_inf=t_inf, p_inf=p, rho_inf=rho,
                U_inf=u, a_inf=a, mu_inf=mu, nu_inf=nu, q_inf=0.5 * rho * u * u, nuTilda_inf=3 * nu,
                nut_inf=3 * nu * fv1, alphat_inf=rho * 3 * nu * fv1 / PRT,
                U_vector=[u * math.cos(al), 0.0, u * math.sin(al)],
                re_root_chord=rho * u * C_ROOT / mu, re_mac_064607=rho * u * MAC_AR138 / mu)


def case_id(grid, mach, alpha, tag):
    a = round(alpha * 100)
    return f"hisa_{grid}_m{round(mach * 10000):05d}_a{'-' if a < 0 else ''}{abs(a):04d}_{tag}"


def last_time(case):
    ts = [d for d in os.listdir(case) if re.fullmatch(r"\d+(\.\d+)?", d) and float(d) > 0
          and os.path.exists(os.path.join(case, d, "U"))]
    if not ts:
        sys.exit(f"error: no finished time directory in {case}")
    return max(ts, key=float)


def splice_internal(src, tmpl, dst):
    """Field `src` (binary or ascii) with the header of `tmpl` and the free stream of `tmpl` on the far field.

    Wing and symmetry entries are kept from `src`: resetting them puts the wall temperature back to T_inf and drops the
    stored wall pressure gradient, which kicks the solution in the first iterations (NOTES.md section 6). If the wing
    condition differs from the template (a wall-treatment variant), or farfield is not the last patch, all boundary
    conditions come from the template.
    """
    s, t = open(src, "rb").read(), open(tmpl, "rb").read()
    i, j = s.index(b"internalField"), s.rindex(b"boundaryField")
    k, m = t.index(b"internalField"), t.index(b"boundaryField")
    fmt = re.search(rb"format\s+(\w+)\s*;", s[:i]).group(1)
    arch = re.search(rb'arch\s+"[^"]*"\s*;', s[:i])
    head = re.sub(rb"format\s+\w+\s*;", b"format " + fmt + b"; " + (arch.group(0) if arch else b""), t[:k], count=1)
    wall = lambda x: re.search(rb"wing\s*\{\s*type\s+([\w:]+)", x).group(1)
    far = s.rfind(b"    farfield\n")
    far_t = re.search(rb"    farfield\s*\{[^}]*\}", t[m:]).group(0)
    if wall(s[j:]) == wall(t[m:]) and far > j and b"    symmetry\n" not in s[far:]:
        body = s[i:far] + far_t + b"\n}\n"
    else:
        body = s[i:j] + t[m:]
    with open(dst + ".tmp", "wb") as f:
        f.write(head + body)
    os.replace(dst + ".tmp", dst)


def carry_pseudo_state(src_time_dir, case, cfl):
    """Keep the SER reference residual of the source run; without it the CFL number stays near pseudoCoNum."""
    u = os.path.join(case, "0", "uniform")
    os.makedirs(u, exist_ok=True)
    s = os.path.join(src_time_dir, "uniform", "pseudotimeState")
    ok = os.path.exists(s)
    if ok:
        shutil.copy(s, u)
    with open(os.path.join(u, "pseudoCoNum"), "w", newline="\n") as f:
        f.write("FoamFile { version 2.0; format ascii; class uniformDimensionedScalarField; object pseudoCoNum; }\n"
                f"dimensions [0 0 0 0 0 0 0];\nvalue {cfl};\n")
    return ok


def template_hash(tdir):
    h = hashlib.sha256()
    for root, dirs, files in os.walk(tdir):
        dirs.sort()
        for n in sorted(files):
            p = os.path.join(root, n)
            h.update(os.path.relpath(p, tdir).replace(os.sep, "/").encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.hexdigest()


def find_mesh(a):
    if a.mesh:
        cand = [a.mesh]
    else:
        g = os.path.expanduser(os.path.join(a.grid_root, a.grid))
        cand = [os.path.join(g, x) for x in ("polyMesh", "constant/polyMesh", "foam/constant/polyMesh",
                                            "case/constant/polyMesh")]
    for c in cand:
        c = os.path.abspath(os.path.expanduser(c))
        if any(os.path.exists(os.path.join(c, "owner" + e)) for e in ("", ".gz")):
            return c
    sys.exit("error: no polyMesh found, tried " + ", ".join(cand))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grid", required=True)
    ap.add_argument("--mach", type=float, required=True)
    ap.add_argument("--alpha", type=float, required=True, help="deg")
    ap.add_argument("--re", type=float, required=True)
    ap.add_argument("--re-length", default="root", help="root (0.810491 m), mac (0.64607 m) or a length in m")
    ap.add_argument("--T-inf", type=float, default=300.0)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--cores", type=int, default=4)
    ap.add_argument("--start", choices=("cold", "warm", "mapped"), default="cold")
    ap.add_argument("--from", dest="src", help="finished case for warm or mapped start")
    ap.add_argument("--out", required=True, help="parent folder; the case is <out>/<case_id>[<suffix>]")
    ap.add_argument("--suffix", default="", help="extra text after case_id, for development variants only")
    ap.add_argument("--grid-root", default="~/m6/data/grids")
    ap.add_argument("--mesh", help="polyMesh folder, overrides --grid-root/<grid>")
    ap.add_argument("--max-iter", type=int, default=4000)
    ap.add_argument("--write-interval", type=int, default=50)
    # numerics; the defaults are the project settings, change them only for labelled sensitivity runs
    ap.add_argument("--cfl-init", type=float, default=0.1)
    ap.add_argument("--cfl-max", type=float, default=20)
    ap.add_argument("--cfl-start", type=float, default=1.0, help="first CFL number of a warm or mapped start")
    ap.add_argument("--flux", default=FLUX)
    ap.add_argument("--limiter", default="wVanLeer")
    ap.add_argument("--limiter-u", default="wVanLeer")
    ap.add_argument("--grad-default", default="faceLeastSquares linear")
    ap.add_argument("--grad-u", default="cellLimited faceLeastSquares linear 0.6")
    ap.add_argument("--grad-nut-k", type=float, default=0.1)
    ap.add_argument("--turb-conv", default="upwind phi")
    ap.add_argument("--relax-nut", type=float, default=0.5)
    ap.add_argument("--nonorth", default="corrected", help="laplacian and snGrad correction for the default terms")
    ap.add_argument("--nut-wall", default="boundaryCorrectedNutLowReWallFunction")
    ap.add_argument("--force", action="store_true", help="replace an existing case folder made by this script")
    a = ap.parse_args()

    if (a.start == "cold") != (a.src is None):
        ap.error("--from is needed for warm and mapped starts, and only for those")
    lre = {"root": C_ROOT, "mac": MAC_AR138}.get(a.re_length)
    fs = free_stream(a.mach, a.alpha, a.re, lre if lre else float(a.re_length), a.T_inf)
    cid = case_id(a.grid, a.mach, a.alpha, a.tag)
    case = os.path.abspath(os.path.expanduser(os.path.join(a.out, cid + a.suffix)))
    mesh = find_mesh(a)
    src = os.path.abspath(os.path.expanduser(a.src)) if a.src else None
    if src:
        src_t = os.path.join(src, last_time(src))
        if a.start == "warm" and os.path.realpath(os.path.join(src, "constant/polyMesh")) != os.path.realpath(mesh):
            sys.exit("error: warm start needs a source case on the same polyMesh; use --start mapped")
    if os.path.exists(case):
        if not (a.force and os.path.exists(os.path.join(case, "conditions.json"))):
            sys.exit(f"error: {case} exists (use --force to replace a case made by this script)")
        shutil.rmtree(case)

    al = math.radians(a.alpha)
    num = lambda x: f"{x:.12g}"
    sub = dict(P_INF=num(fs["p_inf"]), T_INF=num(a.T_inf), UX=num(fs["U_vector"][0]), UZ=num(fs["U_vector"][2]),
               NUTILDA_INF=num(fs["nuTilda_inf"]), NUT_INF=num(fs["nut_inf"]), ALPHAT_INF=num(fs["alphat_inf"]),
               RHO_INF=num(fs["rho_inf"]), U_INF=num(fs["U_inf"]), S_REF=num(S_REF), C_REF=num(C_REF),
               COSA=num(math.cos(al)), SINA=num(math.sin(al)), MSINA=num(-math.sin(al)),
               MOLWEIGHT=num(RU / R_GAS), CP=num(GAMMA * R_GAS / (GAMMA - 1)), CORES=a.cores, MAX_ITER=a.max_iter,
               WRITE_INTERVAL=a.write_interval, CFL_INIT=num(a.cfl_init), CFL_MAX=num(a.cfl_max),
               LIMITER=a.limiter, LIMITER_U=a.limiter_u, GRAD_DEFAULT=a.grad_default, GRAD_U=a.grad_u,
               GRAD_NUT_K=num(a.grad_nut_k), TURB_CONV=a.turb_conv, RELAX_NUT=num(a.relax_nut), NONORTH=a.nonorth, NUT_WALL=a.nut_wall)
    tdir = os.path.join(HERE, "template")
    for root, _, files in os.walk(tdir):
        rel = os.path.relpath(root, tdir)
        os.makedirs(os.path.join(case, rel), exist_ok=True)
        for n in files:
            text = open(os.path.join(root, n)).read()
            text = re.sub(r"@(\w+)@", lambda m: str(sub[m.group(1)]), text)
            if n == "fvSchemes" and a.flux != FLUX:       # labelled sensitivity runs; the template itself names the production flux
                text, k = re.subn(rf"(fluxScheme\s+){FLUX};", rf"\g<1>{a.flux};", text)
                assert k == 1, "fluxScheme line not found in the template"
            with open(os.path.join(case, rel, n), "w", newline="\n") as f:
                f.write(text)
    os.symlink(mesh, os.path.join(case, "constant", "polyMesh"))

    start = dict(type=a.start)
    if src:
        start.update({"from": os.path.basename(src), "from_path": src, "from_iteration": float(os.path.basename(src_t)),
                      "cfl_start": a.cfl_start})
        start["pseudotime_state_carried"] = carry_pseudo_state(src_t, case, a.cfl_start)
        # keep plain copies of the boundary conditions: run_case.sh needs them after mapFields
        shutil.copytree(os.path.join(case, "0"), os.path.join(case, "0.bc"), ignore=shutil.ignore_patterns("uniform"))
        if a.start == "warm":
            for n in MAP_FIELDS:
                splice_internal(os.path.join(src_t, n), os.path.join(case, "0.bc", n), os.path.join(case, "0", n))

    nc = None
    m = re.search(rb"nCells:\s*(\d+)", open(os.path.join(mesh, "owner"), "rb").read(2000)) \
        if os.path.exists(os.path.join(mesh, "owner")) else None
    if m:
        nc = int(m.group(1))
    rec = dict(
        case_id=cid, suffix=a.suffix, solver="hisa", grid_id=a.grid, n_cells=nc, mesh=mesh, condition=fs,
        gas=dict(gamma=GAMMA, R=R_GAS, molWeight_used=RU / R_GAS, Cp=GAMMA * R_GAS / (GAMMA - 1), As=AS, Ts=TS, Prt=PRT,
                 Pr_laminar_effective=GAMMA / (1.32 + 1.77 * (GAMMA - 1))),
        reference=dict(S_ref=S_REF, c_ref=C_REF, c_root=C_ROOT, moment_centre=[0, 0, 0],
                       drag_dir=[math.cos(al), 0, math.sin(al)], lift_dir=[-math.sin(al), 0, math.cos(al)]),
        model=dict(turbulence="SpalartAllmaras", variant="ft2 on, Stilda clipped at 0.3 Omega, no negative branch",
                   wall_treatment=a.nut_wall),
        numerics=dict(flux=a.flux, limiter=a.limiter, limiter_U=a.limiter_u, grad_limiter_input="faceLeastSquares linear",
                      grad_default=a.grad_default, grad_U=a.grad_u, grad_nuTilda=f"cellLimited Gauss linear {a.grad_nut_k:g}",
                      turb_convection=a.turb_conv, relax_nuTilda=a.relax_nut, nonorth=a.nonorth, cfl_init=a.cfl_init, cfl_max=a.cfl_max),
        start=start, cores=a.cores, max_iter=a.max_iter,
        provenance=dict(template_hash=template_hash(tdir), command=" ".join(sys.argv),
                        created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")))
    with open(os.path.join(case, "conditions.json"), "w", newline="\n") as f:
        json.dump(rec, f, indent=1)
    print(case)


if __name__ == "__main__":
    main()

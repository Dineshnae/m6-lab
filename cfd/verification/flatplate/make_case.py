"""Build one HiSA flat plate case from the wing template.

Usage: python make_case.py <case_dir> <cfd/hisa dir> [--iters N] [--cores N] [--write N] [--cfl-init X] [--cfl-max X]
                           [--init <coarser_case>] [--set TOKEN=VALUE ...]

The template's schemes, linear solver, gas, turbulence and wall treatment are used unchanged. Only the patch names,
the boundary conditions NASA prescribes for this case and the reference values differ. The numerical settings are read
from the option defaults of the wing's own make_case.py, so the two cases cannot drift apart unnoticed.
The mesh must already be in <case_dir>/constant/polyMesh (p3d_to_foam.py).
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

import fp_lib as fp

# template token -> option of cfd/hisa/make_case.py whose default is the project setting
WING_OPTION = dict(GRAD_DEFAULT="grad-default", GRAD_U="grad-u", GRAD_NUT_K="grad-nut-k", TURB_CONV="turb-conv",
                   LIMITER="limiter", LIMITER_U="limiter-u", NUT_WALL="nut-wall", RELAX_NUT="relax-nut",
                   CFL_INIT="cfl-init", CFL_MAX="cfl-max", NONORTH="nonorth")


def wing_settings(hisa_dir):
    text = (hisa_dir / "make_case.py").read_text()
    found = {t: re.search(rf'"--{o}",.*?default="?([^",)]+)', text) for t, o in WING_OPTION.items()}
    return {t: m.group(1) for t, m in found.items() if m}      # a template token without a value stops the build below


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case", type=Path)
    ap.add_argument("hisa_dir", type=Path)
    ap.add_argument("--iters", type=int, default=2000)
    ap.add_argument("--cores", type=int, default=4)
    ap.add_argument("--write", type=int, default=100)
    ap.add_argument("--cfl-init", type=float)
    ap.add_argument("--cfl-max", type=float)
    ap.add_argument("--init", type=Path)
    ap.add_argument("--cfl-start", type=float, default=5.0, help="first CFL number when started with --init")
    ap.add_argument("--set", nargs="*", default=[])
    a = ap.parse_args()

    c = fp.conditions()
    tok = wing_settings(a.hisa_dir)
    template = a.hisa_dir / "template"
    if a.cfl_init is not None:
        tok["CFL_INIT"] = a.cfl_init
    if a.cfl_max is not None:
        tok["CFL_MAX"] = a.cfl_max
    tok.update(s.split("=", 1) for s in a.set)
    chi = 3.0
    nut = chi * c["nu"] * chi**3 / (chi**3 + 7.1**3)
    tok.update(
        P_INF=c["p"], T_INF=c["T"], UX=c["U"], UZ=0, U_INF=c["U"], RHO_INF=c["rho"],
        NUTILDA_INF=chi * c["nu"], NUT_INF=nut, ALPHAT_INF=c["rho"] * nut / 0.9,
        COSA=1, SINA=0, MSINA=0, S_REF=fp.PLATE_LENGTH * fp.SPAN, C_REF=fp.PLATE_LENGTH,
        MAX_ITER=a.iters, WRITE_INTERVAL=a.write, CORES=a.cores,
        MOLWEIGHT=8314.46261815324 / fp.R_GAS, CP=fp.GAMMA * fp.R_GAS / (fp.GAMMA - 1))
    fmt = lambda v: v if isinstance(v, str) else repr(float(v)) if isinstance(v, (float, np.floating)) else str(v)

    # wing far-field boundary types that this case replaces, field by field
    ref = lambda p, T: f"p {p!r}; U ( {c['U']!r} 0 0 ); T {T!r};"
    tot = ref(float(fp.PT_RATIO * c["p"]), float(fp.TT_RATIO * c["T"]))
    sta = ref(float(c["p"]), float(c["T"]))
    val = {"p": fmt(c["p"]), "T": fmt(c["T"]), "U": f"( {c['U']!r} 0 0 )"}
    kind = {"p": "Pressure", "T": "Temperature", "U": "Velocity"}

    digest = hashlib.sha256()
    for f in sorted(p for p in template.rglob("*") if p.is_file()):
        digest.update(f.relative_to(template).as_posix().encode() + b"\0" + f.read_bytes())
        rel = f.relative_to(template)
        if rel.parts[0] not in ("0", "system", "constant") or rel.name == "surfaceSampling":
            continue
        s = f.read_text()
        s = re.sub(r"@(\w+)@", lambda m: fmt(tok[m.group(1)]), s)
        s = re.sub(r"\bwing\b(?=\s*[{)])", "plate", s)
        if rel.parts[0] == "0":
            far = re.search(r"^\s*farfield\s*\{.*\}\s*$", s, re.M).group(0)
            if f.name in kind:
                k = kind[f.name]
                new = (f"    inflow    {{ type characteristicPressureInletOutlet{k}; {tot} value uniform {val[f.name]}; }}  // total p, T\n"
                       f"    outflow   {{ type characteristicPressureInletOutlet{k}; {sta} value uniform {val[f.name]}; }}  // static p\n"
                       + re.sub(r"\bfarfield\b", "top", far, count=1))
            else:
                new = "\n".join(re.sub(r"\bfarfield\b", n, far, count=1) for n in ("inflow", "outflow", "top"))
            s = s.replace(far, new + "\n    frontAndBack { type empty; }")
        out = a.case / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(s, newline="\n")

    if a.init:
        start_from(a.init, a.case, a.cfl_start)
    meta = dict(tokens={k: fmt(v) for k, v in tok.items()}, template_sha256=digest.hexdigest(),
                init=str(a.init) if a.init else "uniform free stream", conditions={k: float(v) for k, v in c.items()})
    (a.case / "case_settings.json").write_text(json.dumps(meta, indent=1))
    print("built", a.case, "template", digest.hexdigest()[:12])


def start_from(src, dst, cfl):
    """Initial field from a coarser (or equal) nested grid, bilinear in index space."""
    gs, gd = np.load(src / "grid.npz"), np.load(dst / "grid.npz")
    ns = np.array(gs["x"].shape) - 1
    nd = np.array(gd["x"].shape) - 1
    r = nd // ns
    assert (ns * r == nd).all()
    co = np.meshgrid(*[(np.arange(n) + 0.5) / k - 0.5 for n, k in zip(nd, r)], indexing="ij")
    t = fp.last_time(src)
    for name in ("U", "p", "T", "nuTilda", "nut", "alphat"):
        v = fp.read_field(t / name)
        v = v.reshape(ns[0], ns[1], -1)
        w = np.stack([map_coordinates(v[..., k], co, order=1, mode="nearest").ravel() for k in range(v.shape[2])], -1)
        rows = "\n".join("(%.10g %.10g %.10g)" % tuple(q) for q in w) if w.shape[1] == 3 else "\n".join("%.10g" % q for q in w[:, 0])
        typ = "vector" if w.shape[1] == 3 else "scalar"
        f = dst / "0" / name
        s = re.sub(r"internalField[^;]*;", lambda m: f"internalField nonuniform List<{typ}>\n{len(w)}\n(\n{rows}\n)\n;", f.read_text(), count=1)
        f.write_text(s, newline="\n")
    # Reference residual of the CFL ramp: keep the one of the cold-started source run (same reason as in the wing script).
    u = dst / "0" / "uniform"
    u.mkdir(exist_ok=True)
    shutil.copy(t / "uniform" / "pseudotimeState", u)
    (u / "pseudoCoNum").write_text(
        "FoamFile { version 2.0; format ascii; class uniformDimensionedScalarField; object pseudoCoNum; }\n"
        f"dimensions [0 0 0 0 0 0 0];\nvalue {cfl};\n", newline="\n")


if __name__ == "__main__":
    main()

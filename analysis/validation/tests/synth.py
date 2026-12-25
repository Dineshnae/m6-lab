"""A small invented repository: records, tunnel table, NASA files and flat-plate result with known answers."""
from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from m6lab import exp, ref

REPO = Path(__file__).resolve().parents[3]
CELLS = dict(g0=90000, g1=155520, g2=368640, g3=958320, g4=2430000)
H = {g: (CELLS["g4"] / n) ** (1 / 3) for g, n in CELLS.items()}
XS = {1: 0.55, 2: 0.52, 3: 0.48, 4: 0.40, 5: 0.32, 6: 0.25, 7: 0.22}
# the frozen set-up of both solvers; every invented record is made with it
MODEL = dict(hisa=dict(turbulence="SpalartAllmaras", variant="synthetic", wall_treatment="boundaryCorrectedNutLowReWallFunction"),
             su2=dict(turbulence="SA", variant="synthetic negative", wall_treatment="wall-resolved"))
NUM = dict(hisa=dict(flux="AUSMPlusUp", limiter="wVanLeer", limiter_U="wVanLeer", turb_convection="upwind phi", grad_default="faceLeastSquares linear",
                     grad_limiter_input="faceLeastSquares linear", grad_U="cellLimited faceLeastSquares linear 0.6", grad_nuTilda="cellLimited Gauss linear 0.1", nonorth="corrected"),
           su2=dict(flux="Roe, MUSCL", limiter="VAN_ALBADA_EDGE", gradient="Green-Gauss", turbulence_advection="first order"))
PATH = dict(hisa=dict(relax_nuTilda=0.5, cfl_init=0.1, cfl_max=20), su2=dict(cfl_max=25.0, linear_solver="FGMRES"))
FILES = {"system/fvSchemes": "a" * 64, "constant/turbulenceProperties": "b" * 64}
PLATE = ((35, 0.01), (69, 0.004), (137, 0.001))
RES = ("res_rho", "res_rhoUx", "res_rhoUy", "res_rhoUz", "res_rhoE")
FIELDS = "case_id,block,priority,machine,solver,grid,mach,alpha_deg,re,re_length,t_inf,tag,cores,start,start_from,max_iter,max_seconds,make_args,run_args,post_args,visibility,enabled,note".split(",")


def taps():
    """271 taps in the layout of the report: tap numbers, surfaces and the two flagged taps exist."""
    rows = []
    for k, (nu, nl) in {1: (29, 14), 2: (29, 14), 3: (23, 12), 4: (23, 12), 5: (31, 14), 6: (23, 12), 7: (23, 12)}.items():
        xu = np.r_[0.0, 0.5 * (1 - np.cos(np.linspace(0.12, 0.97 * np.pi, nu - 1)))]
        xl = 0.5 * (1 - np.cos(np.linspace(0.15, 0.97 * np.pi, nl)))
        for i, x in enumerate(np.r_[xu, xl]):
            up = i < nu
            rows.append(dict(section=k, eta=ref.STATIONS[k], tap=i + 1, x_c=round(float(x), 5), z_c=0.03 if up else -0.03,
                             surface="upper" if up else "lower"))
    return pd.DataFrame(rows)


def cp_true(section, x_c, surface, mach=0.84, shift=0.0):
    x = np.asarray(x_c, float)
    xs = np.array([XS[int(k)] for k in np.broadcast_to(section, x.shape)]) + shift
    a, b = -1.0 + 0.2 * x, -0.35 + 0.35 * x
    up = a + (b - a) * 0.5 * (1 + np.tanh((x - xs) / 0.012))
    return np.where(np.asarray(surface) == "upper", up, 0.12 - 0.2 * x)


def table(tests, bias=0.01, noise=0.0, seed=1):
    """Tunnel table in the SPEC 8.2 columns: the truth plus a known bias and noise."""
    rng, t0 = np.random.default_rng(seed), taps()
    parts = []
    for n, m, a in tests:
        t = t0.copy()
        cp = cp_true(t.section, 0.99433 * t.x_c, t.surface, m) + bias + noise * rng.standard_normal(len(t))
        t.insert(0, "re_million", 11.72)
        t.insert(0, "alpha_deg", a)
        t.insert(0, "mach", m)
        t.insert(0, "test", n)
        t["cp"], t["source"], t["status"], t["flag"] = np.round(cp, 5), "scan_transcribed", "agreed", ""
        parts.append(t)
    return pd.concat(parts)[exp.COLUMNS]


class Fake:
    def __init__(self, root: Path):
        self.root = Path(root)
        (self.root / "docs/plan").mkdir(parents=True)
        for f in ("validation_plan.md", "validation_plan.sha256"):
            shutil.copy(REPO / "docs/plan" / f, self.root / "docs/plan" / f)
        self.rows = []
        (self.root / "campaign").mkdir()
        shutil.copy(REPO / "campaign/PLAN.md", self.root / "campaign/PLAN.md")                   # the report quotes the rule for the scenario runs from it
        self.evidence()
        self.t = taps()
        self.tests_ = [(2308, 0.8395, 3.06), (2307, 0.8386, 2.06), (2565, 0.8372, 6.06), (2309, 0.6998, 0.04)]

    # ------------------------------------------------------------- files
    def evidence(self):
        d = self.root / "analysis/validation/evidence"
        d.mkdir(parents=True)
        solvers = {s: dict(folder="x", fingerprint="f", template_hash="t0", model=MODEL[s], numerics=NUM[s], not_compared=PATH[s], files=FILES if s == "hisa" else {}) for s in MODEL}
        (d / "frozen_setup.json").write_text(json.dumps(dict(solvers=solvers)))
        (d / "flat_plate_schemes.json").write_text(json.dumps(dict(cases=[dict(case=f"t{n}", flux=NUM["hisa"]["flux"], files=FILES) for n in (*(n for n, _ in PLATE), 273)])))
        for f in ("limiter_spread.json", "runs_before_plan.json"):
            shutil.copy(REPO / "analysis/validation/evidence" / f, d / f)
        self.layer()

    def layer(self, **runs):
        """The file on the boundary layer. runs: case id = (place where the layer becomes turbulent, gradient scheme found in the run folder)."""
        out = []
        for cid, (x, grad) in runs.items():
            solver, grid = cid.split("_")[:2]
            place = {"1": x, "10": 2 * x}
            side = dict(first=0.0004, onset=place, x_c=[0.0004, x, 0.1], ratio=[0.3, 1.0, 40.0])
            strips = {k: dict(n=30, never=0, min=0.9 * v, median=v, max=1.1 * v) for k, v in place.items()}
            out.append(dict(case_id=cid, solver=solver, grid=grid, status="converged", grad_U=grad, fields="2000", free_stream=0.21,
                            stations={str(k): dict(upper=side, lower=side) for k in range(1, 6)}, strips=dict(upper=strips, lower=strips)))
        (self.root / "analysis/validation/evidence/boundary_layer.json").write_text(
            json.dumps(dict(depth_chord=0.03, end_chord=0.5, span=[0.2, 0.95], thresholds=[1, 10], missing=[], runs=out)))

    def results(self, *rows):
        """Rows of a campaign table: (case id, status, iterations, wall time, note, end)."""
        p = self.root / "campaign/results_m1.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["case_id", "status", "iterations", "wall_time_s", "notes", "finished_utc"])
            w.writerows(rows)

    def edit(self, cid, fn, folder="data/cases"):
        """Change case.json of a record: fn gets the dictionary."""
        p = self.root / folder / cid / "case.json"
        js = json.loads(p.read_text())
        fn(js)
        p.write_text(json.dumps(js))

    def edit_csv(self, cid, name, fn, folder="data/cases"):
        p = self.root / folder / cid / name
        fn(pd.read_csv(p)).to_csv(p, index=False)

    def tunnel(self, final=False, **kw):
        p = self.root / ("data/exp/agard_ar138_m6.csv" if final else "data/interim/agard_check/prelim.csv")
        p.parent.mkdir(parents=True, exist_ok=True)
        table(self.tests_, **kw).to_csv(p, index=False, lineterminator="\n")

    def row(self, cid, solver, grid, mach, alpha, tag, visibility="public", enabled=1, re_length="mac"):
        self.rows.append(dict(zip(FIELDS, [cid, "X", 1, 1, solver, grid, mach, alpha, 1.46e7 if tag == "nasa" else 1.172e7,
                                           "root" if tag == "nasa" else re_length, 300, tag, 4, "cold", "", 1, 1, "", "", "", visibility, enabled, ""])))

    def write_table(self):
        p = self.root / "campaign/cases.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            w.writeheader()
            w.writerows(self.rows)

    def case(self, grid, mach=0.84, alpha=3.06, tag="nasa", solver="hisa", *, CL=0.2699, dCL=-0.0015, CD=0.0170, dCD=0.0003, cp_h=0.002,
             shift=0.0, dcp=0.0, status="converged", drop=5.0, u_it=1e-7, public=True, extra="", template="t0", limiter=None, folder="data/cases",
             wobble=None, start=None, own=(0.0, 0.0), name=None):
        """One record. `drop`: orders of the residual below a uniform start at the end; `start`: the same at the first iteration (None: a uniform start);
        `wobble`: amplitudes of a wave in CL, CD and CMy; `own`: what the solver's own CL and CD differ from the surface integral; `name`: another folder name."""
        h = H[grid]
        cid = f"{solver}_{grid}_m{round(mach * 1e4):05d}_a{round(alpha * 100):04d}_{tag}" + (f"_{extra}" if extra else "")
        if public and not extra:
            self.row(cid, solver, grid, mach, alpha, tag)
        d = self.root / folder / (name or cid)
        d.mkdir(parents=True, exist_ok=True)
        nasa = tag == "nasa"
        coeffs = dict(CL=CL + dCL * h**2, CD=CD + dCD * h**2, CMy=-0.19 + 0.0005 * h**2)
        coeffs["CDv"] = 0.005 + 0.00002 * h**2
        coeffs["CDp"] = coeffs["CD"] - coeffs["CDv"]
        x = np.linspace(0, 1, 201)
        sec, sh = [], []
        for k, eta in ref.STATIONS.items():
            for sf in ("upper", "lower"):
                cp = cp_true(np.full(len(x), k), x, np.full(len(x), sf), mach, shift) + cp_h * h**2 + dcp
                sec.append(pd.DataFrame(dict(eta=eta, x_c=x, surface=sf, cp=cp)))
                if sf == "upper":
                    sh.append(dict(section=k, eta=eta, surface=sf, x_c=XS[k] + shift + 0.0004 * h**2, half_width=0.01, is_shock=True, dcp_dx=20.0))
        pd.concat(sec).to_csv(d / "sections.csv", index=False)
        t = self.t[["section", "tap", "eta", "x_c", "surface"]].copy()
        t["cp"] = cp_true(t.section, 0.99433 * t.x_c, t.surface, mach, shift) + cp_h * h**2 + dcp
        t["cp_position"] = t.cp
        t.to_csv(d / "taps.csv", index=False)
        # the history first; the coefficients are its last values and the ranges those of its last 500 iterations, as in a real record
        n = np.arange(1, 1001)
        wave = np.sin(n / 15)
        a = wobble if wobble is not None else (0.0, 0.0, 0.0) if status == "converged" else (0.01 * abs(CL) + 1e-3, 3e-4, 2e-3)
        hist = pd.DataFrame(dict(iteration=n, CL=coeffs["CL"] * (1 - np.exp(-n / 60)) + a[0] * wave, CD=coeffs["CD"] + a[1] * wave, CMy=coeffs["CMy"] + a[2] * wave))
        level = drop + ((start or 0.0) - drop) * np.exp(-(n - 1) / 60)
        for q, w in zip(RES, (1.0, 0.5, 0.1, 0.3, 2.0)):
            hist[q] = w * 10.0**-level
        hist.to_csv(d / "history.csv", index=False)
        last, end = hist.iloc[-1], hist.iloc[-500:]
        rng = {q: float(end[q].max() - end[q].min()) for q in ("CL", "CD", "CMy")}
        pct = {q: 100 * rng[q] / max(abs(float(end[q].mean())), 1e-12) for q in rng}
        coeffs.update({q: float(last[q]) for q in rng})
        coeffs["CDp"] = coeffs["CD"] - coeffs["CDv"]
        conv = dict(status=status, CL_window_range=rng["CL"], CD_window_range_counts=1e4 * rng["CD"], CM_window_range=rng["CMy"],
                    U_it=dict(CL=u_it, CD=u_it, CMy=u_it), window_mean={q: float(hist[q].iloc[-200:].mean()) for q in rng})
        if solver == "hisa":
            crit = dict(window=500, cl_tol_pct=0.1 if abs(alpha) >= 0.5 else 1e12, cd_tol_counts=0.5, cm_tol_pct=0.5, residual_orders=3.0)
            conv.update(CL_window_range_pct=pct["CL"], CM_window_range_pct=pct["CMy"], residual_drop_orders=drop, residual_flat=drop < 3, residual_ok=True, criteria=crit,
                        forces_ok=bool(pct["CL"] <= crit["cl_tol_pct"] and 1e4 * rng["CD"] <= 0.5 and pct["CMy"] <= 0.5))
        else:
            conv.update(window_iterations=500, stop_reason="synthetic")
        js = dict(case_id=cid, solver=solver, grid_id=grid, n_cells=CELLS[grid],
                  condition=dict(mach=mach, alpha_deg=alpha, re=1.46e7 if nasa else 1.172e7, re_length_m=ref.C_ROOT if nasa else ref.MAC_EXP, T_inf=300.0),
                  model=MODEL[solver], numerics=dict(NUM[solver], **PATH[solver], **(dict(limiter=limiter) if limiter else {})),
                  start=dict(type="cold") if start is None else dict(type="mapped", **{"from": "another"}), run=dict(cores=4, iterations=1000, wall_time_s=600.0),
                  convergence=conv, coefficients=dict(coeffs), solver_coefficients=dict(CL=coeffs["CL"] + own[0], CD=coeffs["CD"] + own[1], CMy=coeffs["CMy"]),
                  y_plus=dict(min=0.1, mean=0.6, max=1.2), shocks=sh, provenance=dict(template_hash=template))
        if solver == "su2":
            js["solver_version"] = "8.6.0"
        (d / "case.json").write_text(json.dumps(js))
        return cid

    def flat(self, cf=2.70e-3, unfinished=None):
        """The flat plate on three grids. `unfinished`: the block that holds a finer run which is still changing ("runs" or "unconverged_runs_not_used")."""
        p = self.root / "cfd/verification/flatplate/results.json"
        p.parent.mkdir(parents=True, exist_ok=True)

        def run(n, e, change=2e-5):
            return dict(case=f"t{n}", grid=f"{n}x{n}", cells=n * n, cf_wss=cf * (1 + e), CD=0.00286, iterations=1000, h=1 / n, CD_rel_change_last_1000=change,
                        residual_drop_orders=dict(rho=6.0), nasa_same_grid=dict(CFL3D=dict(cf=2.7e-3 * (1 + 2 * e)), FUN3D=dict(cf=2.7e-3 * (1 + e))),
                        settings=dict(LIMITER="wVanLeer", LIMITER_U="wVanLeer", GRAD_DEFAULT="faceLeastSquares linear", TURB_CONV="upwind phi", RELAX_NUT=0.5, CFL_MAX=20,
                                      GRAD_U="cellLimited faceLeastSquares linear 0.6", GRAD_NUT_K="0.1", NUT_WALL="boundaryCorrectedNutLowReWallFunction"))
        r = dict(case="flat plate", x_station=0.970084, nasa_finest=dict(CFL3D=dict(cf=2.7056e-3), FUN3D=dict(cf=2.7054e-3)), runs=[run(n, e) for n, e in PLATE])
        if unfinished:
            r.setdefault(unfinished, []).append(run(273, 0.5, change=0.87))
        p.write_text(json.dumps(r))

    def nasa(self):
        """Force table and Cp curves in NASA's formats. The curves are the truth, so their score is the tunnel bias."""
        d = self.root / "data/raw/ref_tmr_om6"
        d.mkdir(parents=True, exist_ok=True)
        (d / "combined_forces_pitchmom_maxmut.dat").write_text(
            'variables="N","h","h2","C_L","C_D","C_Dp","C_Dv","C_M" "max_MUT"\n'
            'zone, t="CFL3D"\n# 1 1 1 9 9 9 9 9 1\n 69206016 2.4e-3 1.000 0.26932 0.016956 0.01165 0.0053 -0.1898 1\n'
            ' 1081344 9.7e-3 1.000 0.26603 0.017352 0.0118 0.00554 -0.1866 1\n 135168 1.9e-2 1.0 0.2612 0.01905 0.0128 0.0062 -0.184 1\n'
            'ZONE, t="FUN3D-FV"\n 960225 1.0e-2 1.0e-4 0.265852 0.0172266 0.0118 0.0054 -0.1868 1\n')
        x = np.linspace(0, 1, 101)
        out = ['title="synthetic"', 'variables="x","y","z","cp","x/c"']
        for lv in ("L1", "L3"):
            for k, eta in ref.STATIONS.items():
                out.append(f'zone t="CFL3D SA, {lv} eta={eta:.2f}"')
                for sf, z in (("upper", 0.01), ("lower", -0.01)):
                    for xi, c in zip(x, cp_true(np.full(len(x), k), x, np.full(len(x), sf))):
                        out.append(f"{xi:.6f} 0.1 {z} {c:.6f} {xi:.6f}")
        (d / "CFL3D_OM6_A3p06_CP.dat").write_text("\n".join(out) + "\n")

    def versions(self):
        p = self.root / "env/VM_VERSIONS.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("| tool | version | path |\n|---|---|---|\n| OpenFOAM ESI | v2606 (test) | /x |\n| HiSA | tag test | /y |\n| SU2 | v8.6.0 | /z |\n")

    def grids(self):
        for g, n in CELLS.items():
            p = self.root / f"data/grids/{g}/grid.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(dict(grid_id=g, cells=n, internal_faces=3 * n, first_cell_height_m=2.4e-6, wall_normal_growth=dict(median=1.18),
                                         y_plus_estimate_nasa_condition=dict(cell_centre=0.75), lines_root_chord_units=dict(faces_around_section=96, faces_along_span_incl_tip=40),
                                         checkmesh=dict(max_non_orthogonality_deg=85.0, faces_over_70_deg=int(0.068 * 3 * n)))))

    def app(self):
        for f in ("app/data/report.json",):
            p = self.root / f
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / f, p)

    # ------------------------------------------------------------- whole sets
    def complete(self, **kw):
        """Every run the plan asks for, with numbers that meet every target. kw: changes for the anchor run on G3."""
        self.versions()
        self.nasa()
        self.flat()
        (self.root / "cfd/hisa").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "cfd/hisa/scheme_sensitivity.csv", self.root / "cfd/hisa/scheme_sensitivity.csv")
        self.app()
        self.grids()
        self.tunnel(bias=0.0)
        for g in ("g0", "g1", "g2", "g3", "g4"):
            self.case(g)
        self.case("g3", solver="su2", CL=0.2712, CD=0.0173, shift=0.01)
        anchor = dict(dict(dcp=0.02, cp_h=0.002), **kw)
        self.case("g3", 0.8395, 3.06, "tun", **anchor)
        self.case("g2", 0.8395, 3.06, "tun", dcp=0.02)
        for m, a in ((0.8415, 3.06), (0.8375, 3.06), (0.8395, 3.11), (0.8395, 3.01)):
            self.case("g2", m, a, "sens", dcp=0.02 + 0.5 * (m - 0.8395) + 0.02 * (a - 3.06))
        for n, m, a in self.tests_[1:]:
            self.case("g2", round(m, 4), round(a, 2), "tun", dcp=0.02)
        for g in ("g1", "g2", "g3"):
            self.case(g, 0.70, 0.00, "swp", CL=0.0, dCL=0.0)
        self.case("g1", 0.88, 4.00, "swp")
        self.case("g3", 0.88, 4.00, "swp")
        self.write_table()
        return self

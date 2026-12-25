"""The fixed targets and the rules for which case counts.

The targets were fixed in docs/plan/validation_plan.md before any case of this project had been run. This file only
restates their numbers for the code; tests/test_rules.py checks every one of them against the text of the plan, and run.py
stops if the plan file no longer has the recorded hash. Do not change a number of LIM here.
"""
from __future__ import annotations

from m6lab.cli import ALPHA_TOL, MACH_TOL

PLAN = "docs/plan/validation_plan.md"
PLAN_SHA256 = "f789f0fce88caf305cb83dcd2ef2698f08e3903943aa9397b3f02debd992094c"
PLAN_RECORD = "docs/plan/validation_plan.sha256"      # the hash and the time at which it was recorded

NASA_CASE = dict(mach=0.84, alpha_deg=3.06, re=14.6e6, re_length="root")
ANCHOR_TEST = 2308
SWEEP_GRID, ANCHOR_GRID = "g2", "g3"
PLAN_GRIDS = ("g1", "g2", "g3", "g4")                # V2
FALLBACK_GRIDS = ("g0", "g1", "g2", "g3")            # campaign/PLAN.md section 2, only if g4 cannot be run
OTHER_WINGS = ("s35",)                               # grids of the second wing of the benchmark, never compared here
COEFFS = ("CL", "CD", "CDp", "CDv", "CMy")
WITH_HISTORY = ("CL", "CD", "CMy")                   # the records store no iteration history of CDp and CDv
V6_ROWS = 10                                         # cases in the table of the report; the CSV file has all of them

LIM = dict(
    V1_percent=2.0, V1_x=0.97,
    V3_CL=(0.2606, 0.2762), V3_CD=(0.01624, 0.01864),
    V4_CL=(0.2692, 0.2706), V4_CD=(0.01691, 0.01705),
    V5_CL_percent=2.0, V5_CD_counts=8.0, V5_shock=0.02, V5_stations=(2, 3, 4, 5),
    V6_ratio=0.1,
    V7_CL_percent=3.0, V7_CD_percent=10.0,
    A1_rms=0.060, A2_rms=0.040, A2_shock_half=0.05, A3_shock=0.03, A3_stations=(1, 2, 3, 4, 5),
)
N_TAPS = 271                                         # A1 to A4: "all 271 taps, no tap dropped silently"

# When a run counts. The first two are the stopping rule of the campaign and its reading near zero lift (campaign/PLAN.md, amendment
# of 2026-12-24, 08:49 IST). A record that states a weaker rule does not count by the word of its monitor.
SETTLED = dict(window=500, cl_tol_pct=0.1, cd_tol_counts=0.5, cm_tol_pct=0.5, residual_orders=3.0)
NEAR_ZERO = dict(alpha_deg=0.5, CL=2.7e-4, CMy=9.5e-4, CD_counts=0.5)
V5_RULE = "campaign/PLAN.md, amendment of 2026-12-24, 08:10 IST"      # SU2 runs that end as a limit cycle
RE_PERCENT = 0.1                                     # Reynolds number per metre: a record against its row in campaign/cases.csv
T_INF_K = 0.5                                        # the same for the free-stream temperature
TEST_RE_PERCENT = 2.0                                # Reynolds number per metre: a run against a tunnel test
PLATE_CHANGE = 1e-3                                  # flat plate: relative change of the drag over the last 1000 iterations of a finished run


def _between(r):
    return f"{r[0]} to {r[1]}"


# id, what is compared, target. The numbers come from LIM. The wording is that of the web app (app/data/report.json); the full wording of
# the plan is printed in the appendix of the report, copied from the plan file.
TARGETS = [
    ("V1", f"Flat plate: skin friction at x = {LIM['V1_x']} against the NASA TMR reference, finest grid run", f"within {LIM['V1_percent']:g} %"),
    ("V2", "Grid convergence on four grids, NASA numerical case", "reported with the case of the procedure that applies and its uncertainty; no clean order expected"),
    ("V3", "CL and CD on G3 against NASA codes at about 1 M cells", f"CL {_between(LIM['V3_CL'])}; CD {_between(LIM['V3_CD'])}"),
    ("V4", "NASA finest-grid band inside the continuum estimate ± U95", f"CL {_between(LIM['V4_CL'])}; CD {_between(LIM['V4_CD'])}"),
    ("V5", "SU2 on the same G3 grid (code-to-code, not validation)",
     f"|ΔCL| ≤ {LIM['V5_CL_percent']:g} %; |ΔCD| ≤ {LIM['V5_CD_counts']:g} counts; shock within {LIM['V5_shock']} chord at stations "
     f"{LIM['V5_stations'][0]} to {LIM['V5_stations'][-1]}"),
    ("V6", "Iterative uncertainty of every reported coefficient", f"U_it ≤ {LIM['V6_ratio']} U_h"),
    ("V7", "Numerical uncertainty of the sweep grid G2 at the anchor", f"U95(CL) ≤ {LIM['V7_CL_percent']:g} %; U95(CD) ≤ {LIM['V7_CD_percent']:g} %"),
    ("A1", f"RMS of Cp(CFD) − Cp(tunnel), test {ANCHOR_TEST} on G3, all {N_TAPS} taps", f"≤ {LIM['A1_rms']:.3f}"),
    ("A2", "The same, without the shock region and the two taps flagged as suspect (5 and 45 of section 5)", f"≤ {LIM['A2_rms']:.3f}"),
    ("A3", f"Shock position error at stations {LIM['A3_stations'][0]} to {LIM['A3_stations'][-1]}", f"≤ {LIM['A3_shock']} chord"),
    ("A4", "Bias, MAE, f95, area between curves, worst section", "reported, no pass mark"),
]
NO_PASS_MARK = ("V2", "A4")

# Statuses a target can have. `met` in the JSON is true, false or null (null: every status but the first two).
MET, MISSED, NOT_EVALUATED, REPORTED, PARTLY = "met", "missed", "not evaluated", "reported", "partly evaluated"

SELECTION_RULES = [
    "Only cases that campaign/cases.csv marks public are used. Records of other cases are ignored and only counted. Development runs (a case "
    "id with an extra suffix) are used only if analysis/validation/config.json admits them by name with a reason.",
    "A record must be complete: the five coefficients, the pressure at all "
    f"{N_TAPS} taps (no tap missing or listed twice), the seven sections and the iteration history. It must lie in a folder with the name of its "
    "case. If two different records of one case pass all rules, neither counts.",
    "A record must agree with its case id (Mach number, angle of attack, grid, solver), with its row in campaign/cases.csv (Reynolds number per "
    f"metre within {RE_PERCENT:g} %, free-stream temperature within {T_INF_K:g} K) and with the number of cells of its grid (data/grids).",
    "Turbulence model, schemes and template must be those of the frozen set-up (analysis/validation/evidence/frozen_setup.json, read from the "
    "frozen copy of the solver scripts). Only labelled scenario runs may differ, and they enter no target.",
    f"A HiSA run at an angle of attack of {NEAR_ZERO['alpha_deg']:g} degrees or more counts only if its monitor ended it as `converged` by a rule at "
    f"least as strict as that of the campaign: over the last {SETTLED['window']} iterations a range of at most {SETTLED['cl_tol_pct']:g} % in CL, "
    f"{SETTLED['cd_tol_counts']:g} count in CD and {SETTLED['cm_tol_pct']:g} % in CMy, and a residual that has fallen by {SETTLED['residual_orders']:g} orders or "
    "no longer falls. The word is set by the monitor of the run (cfd/hisa/monitor.py), not by this report. A record that states a weaker rule, or whose own ranges "
    "or iteration history contradict the word, does not count.",
    f"Below {NEAR_ZERO['alpha_deg']:g} degrees a percentage of CL or CMy means nothing, so absolute ranges decide there, whatever the monitor says: at most "
    f"{NEAR_ZERO['CL']:g} in CL, {NEAR_ZERO['CMy']:g} in CMy and {NEAR_ZERO['CD_counts']:g} count in CD, with the condition on the residual met (campaign/PLAN.md, "
    "amendment of 2026-12-24, 08:49 IST, before the runs it concerns).",
    f"An SU2 run counts if its monitor ended it as `converged`. For V5 only, an SU2 run that ended as a limit cycle counts too if its ranges meet the limits of the "
    f"HiSA runs ({SETTLED['cl_tol_pct']:g} % in CL, {SETTLED['cd_tol_counts']:g} count in CD, {SETTLED['cm_tol_pct']:g} % in CMy), because the monitor of SU2 asks for a five times "
    f"smaller range of CD ({V5_RULE}, before any SU2 run on G3). CL, CD and CMy are then the mean over the window, and half the range enters the iterative uncertainty. "
    "The parts of the drag, the shock position and the pressure of such a run are those of its last iteration.",
    "Every other run that limit-cycles, has not converged or broke down is listed in appendix A with the range over its last window. A figure or table that shows it "
    "labels it. It never enters a target, a statistic or an uncertainty.",
    "The dataset asks more of its runs than this report does (surrogate/m6/RULES.md, section 1): it also limits the iterative uncertainty of CL, CD and CMy. A run can "
    "therefore count here and be missing in the dataset.",
    "The grids of one grid study must share solver, turbulence model, schemes and free stream (m6lab.cli._same_setup); only settings of the path to convergence may differ.",
    f"A tunnel test is matched with a case of the tag `tun` whose Mach number is within {MACH_TOL:g}, whose angle of attack is within {ALPHA_TOL:g} degrees and whose Reynolds number per "
    f"metre is within {TEST_RE_PERCENT:g} % of the test. Sweep points and sensitivity runs are never compared with a test.",
    f"No tap is dropped without being counted. A1 to A4 are judged only if the tunnel table holds all {N_TAPS} taps of test {ANCHOR_TEST} and is the table whose sha256 was "
    "recorded. Suspect taps are flagged, and metrics with and without them are given.",
]

EXPECTED_POOR = dict(
    alpha_min=5.0, mach_min=0.84,
    rule="alpha of 5 degrees or more at a nominal Mach number of 0.84 or more",
    note="The nominal Mach number is the nearest of 0.70, 0.84, 0.88 and 0.92, the values AR-138 gives for its groups "
         "of tests. Test 2565 ran at a measured Mach number just below 0.84; it belongs to the 0.84 group and is "
         "marked. This reading was written down on 2026-12-23, when no run of these tests had finished.")
NOMINAL_MACH = (0.70, 0.84, 0.88, 0.92)


def nominal_mach(mach):
    return min(NOMINAL_MACH, key=lambda m: abs(m - mach))


def expected_poor(mach, alpha_deg):
    """Tests the plan expects to be poor for steady RANS (large separation)."""
    return alpha_deg >= EXPECTED_POOR["alpha_min"] and nominal_mach(mach) >= EXPECTED_POOR["mach_min"] - 1e-9


REFERENCES = [
    "V. Schmitt and F. Charpin, Pressure Distributions on the ONERA-M6-Wing at Transonic Mach Numbers, in: Experimental "
    "Data Base for Computer Program Assessment, AGARD AR-138, 1979, chapter B1. The tunnel data.",
    "NASA Turbulence Modeling Resource, ONERA M6 wing, https://tmbwg.github.io/turbmodels/onerawingnumerics_val.html. "
    "Geometry, numerical case, solutions of CFL3D, FUN3D and USM3D, and the digital copy of tests 2308 and 2565.",
    "B. Diskin, W. K. Anderson, M. J. Pandya, C. L. Rumsey, J. L. Thomas, Y. Liu and H. Nishikawa, Grid Convergence for Three "
    "Dimensional Benchmark Turbulent Flows, 2018, https://ntrs.nasa.gov/citations/20190000713. The paper behind NASA's solutions; its table 5 is "
    "the band of the finest grids in V4.",
    "L. Eca and M. Hoekstra, Journal of Computational Physics 262 (2014) 104-130, doi 10.1016/j.jcp.2014.01.006. "
    "Grid uncertainty from four or more grids.",
    "I. B. Celik and others, Journal of Fluids Engineering 130 (2008) 078001, doi 10.1115/1.2960953. "
    "Grid convergence index from three grids.",
    "NIST IR 8298, https://nvlpubs.nist.gov/nistpubs/ir/2020/NIST.IR.8298.pdf. It explains the comparison method of ASME "
    "V&V 20, whose approach is followed here. The text of the standard itself was not available to this project, so no "
    "conformity is claimed.",
    "Summary of the 2020 workshop on the multivariate metric, "
    "http://web.tecnico.ulisboa.pt/ist12278/Workshop_MultivariateMetric_2020/html_files/MultivariateMetric_Summary.pdf. "
    "The measure R per section.",
    "X. Sun, X. Shan, Y. Liu and W. Zhang, Towards a Generalized SA Model: Symbolic Regression-Based Correction for "
    "Separated Flows, 2025, https://arxiv.org/abs/2503.09225. Test 2565 with the same turbulence model in another code.",
    "C. L. Rumsey and V. N. Vatsa, A Comparison of the Predictive Capabilities of Several Turbulence Models Using Upwind "
    "and Central-Difference Computer Codes, AIAA 93-0192, 1993, https://ntrs.nasa.gov/citations/20040129592. The M6 wing "
    "with separated flow.",
    "H. H. Pearcey, J. Osborne and A. B. Haines, The Interaction between Local Effects at the Shock and Rear Separation, in: "
    "Transonic Aerodynamics, AGARD CP-35, 1968, https://apps.dtic.mil/sti/tr/pdf/AD0685270.pdf. The classic source on "
    "trailing-edge divergence, cited for the term; the paper itself was not read for this project.",
]

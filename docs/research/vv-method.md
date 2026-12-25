# Verification and validation method for the M6 report

Checked online 2026-12-23. Confidence: H = read in the primary source; M = secondary source or partial read; L = inference or our own choice.
"OUR RULE" marks a project decision, not something a standard says.

## 0. What matters most

1. **Do not expect a clean observed order.** NASA ran this wing with three codes on nested grids with finest levels of 69 to 363 million cells. No solution converged monotonically for all plotted quantities, so NASA stated no order could be deduced (S1). Our finest grid is 1-3 million cells. Plan for the "no order" branch from the start.
2. **Coarse grids lose the shocks.** In that study the L3 grid (about 1.1 M hexes) and L4 grid (about 0.14 M) missed most of the shock structure; L2 (8.65 M hexes) and L1 resolved it (S1). The 300-600k-cell sweep therefore needs its own, larger, stated numerical uncertainty. (Grid design matters, so this is a warning, not proof for our grids.)
3. **The experiment is less clean than usually said.** AR-138 reports free transition, no wall-interference correction, unknown flow angularity, upwash of about 0.3 degree, and no aeroelastic correction (S2). It gives dCp = +/-0.02 at M = 0.84 **without a confidence level**.
4. **AR-138 has no published force data for these runs.** Only Cp is presented (S2, S3). Forces can be verified (grid, code to code), never validated.
5. V&V 20 produces an interval for the model error. It is not a pass/fail stamp (S4).

## 1. Standards: current status

| Document | Status | What we take | Conf. |
|---|---|---|---|
| ASME V&V 20-2009 (R2021) | ASME's product data: designator year 2009, reaffirmation year 2021. No new edition found. (S5) | E, u_val, model-error interval | H (status), M (content: paywalled, read through NIST and IST documents) |
| ASME VVUQ 20.1-2024 | Supplement to V&V 20-2009, issued 30 Nov 2024 (S6) | Multivariate metric over many points | H (status), M (formula from the committee's 2020 workshop paper) |
| AIAA G-077-1998 (R2002) | Still the listed edition. An update was announced in 2016; no published revision found. (S7, S8) | Definitions | M |
| AIAA S-141-2024, code verification | First AIAA *standard* on this topic, online 24 Mar 2025. Search text says it supersedes R-141-2021. (S9) | Cite for code verification | H (exists), M (supersedes) |
| NASA-STD-7009B | Approved 2024-03-05, active (S10) | Credibility tables | H |
| JFE / Celik et al. 2008 | Journal procedure, ASME-hosted copy read in full (S11) | Three-grid GCI | H |
| Eca & Hoekstra 2014 | JCP 262, 104-130, MARIN-hosted copy read (S12) | Four-or-more-grid method | H |

Definitions (G-077, quoted in S8, paraphrased): verification asks whether the implementation represents the conceptual model and its solution; validation asks how well the model represents the real world for its intended use.

**NASA-STD-7009B changed the credibility scale.** Older papers cite eight factors. 7009B uses two separate assessments, levels 0-4 each (S10):
- Capability (5): Data Pedigree; Verification; Validation; Development Technical Review; Development Process/Product Management.
- Results (6): Use Assessment; Input Pedigree; Uncertainty Characterization; Results Robustness; Use/Analysis Technical Review; Use Process/Product Management.
- All conditions of a level must be met; no partial credit. Factors must **not** be combined into one score. The standard sets no required level, only that levels are determined and reported.
- Without an outside reviewer the two Technical Review factors stay low. Say so. A self-assessment "informed by" 7009B is honest; "compliant with" is not.

## 2. Code verification (before any M6 claim)

GCI only estimates discretisation error of a correct code. Cite the existing verification of OpenFOAM and SU2 for the chosen solver, scheme and turbulence model, and run at least one cheap check of our own (OUR RULE): a NASA TMR verification case (flat plate or bump) with the same solver, schemes and SA variant. State the exact model variant; DPW-V names variant ambiguity as a cause of scatter (S13).

## 3. Grid convergence

### 3.1 Grid family

- h = [(1/N) sum(V_i)]^(1/3) for integral quantities (S11). On a fixed domain h is proportional to N^(-1/3).
- Refinement ratio r = h_coarse/h_fine; Celik recommends r > 1.3, from experience (S11). With r = 1.3 a grid has 2.197 times fewer cells.
- **Use at least four grids** (S12: a triplet gives one p and no check on it). Example with r = 1.3: 3.00 / 1.37 / 0.62 / 0.28 M cells, 5.3 M in total.
- Geometrically similar: refine all three directions and the wall-normal spacing together. With wall functions keep every grid in the log layer; with wall resolution keep every grid resolved. Do not mix (ITTC, S14).
- Same schemes, limiters, domain and convergence level on all grids. NASA ran its reference study without flux limiters (S1). Limiters switch between grids and break the error model (S15).
- snappyHexMesh families are only approximately similar. Report actual N and h, and call the family "nominally similar".

### 3.2 Three grids, non-constant r (Celik, S11)

h1 < h2 < h3; r21 = h2/h1; r32 = h3/h2; e21 = f2 - f1; e32 = f3 - f2.

    p    = |ln|e32/e21| + q(p)| / ln(r21)
    q(p) = ln[(r21^p - s)/(r32^p - s)]          q = 0 if r is constant
    s    = sign(e32/e21)
    f_ext = (r21^p f1 - f2)/(r21^p - 1)
    e_a   = |(f1 - f2)/f1|      e_ext = |(f_ext - f1)/f_ext|
    GCI_fine = 1.25 e_a/(r21^p - 1)

Solve by fixed-point iteration from q = 0. For coefficients that can be near zero (Cp, Cm) use the absolute form U = Fs |f2 - f1|/(r21^p - 1).

Warnings:
- The absolute value returns a positive p even for divergence and oscillation. **Always report R = e21/e32.** For constant r: 0<R<1 monotone convergence; -1<R<0 oscillatory; R>1 or R<-1 divergence (S14, S16).
- For non-constant r the R thresholds shift. Test instead for a root p > 0 of e32/e21 = r21^p (r32^p - 1)/(r21^p - 1) (our derivation from f = f0 + a h^p). No root means no convergent power law.
- If e21 or e32 is very close to zero the method fails; this may mean oscillation or, rarely, an exact answer (S11).

### 3.3 Decision table for three grids

Roache calls it a misapplication to insert an observed p larger than the formal order; if p is unreasonable, use the theoretical p with Fs = 3, or better, add grids (S17). The Oberkampf-Roy version (seen through S18, search-level confirmation elsewhere; M):

| Observed | p used | Fs |
|---|---|---|
| within 10 % of formal order p_f | min(p, p_f) here; the book uses p_f | 1.25 |
| monotone, outside that band | min(max(0.5, p), p_f) | 3.0 |
| oscillatory | none | U = 3 x (max - min over the grids), from the 2008 Eca-Hoekstra rule (S16) |
| divergent or undefined | none | OUR RULE: same value, labelled "not converged", not a 95 % estimate; add a grid |

Celik's own procedure keeps Fs = 1.25 whatever p is. We report plain Celik GCI for comparability and use the bounded value in u_num.

Formal order: schemes are nominally second order, but limited schemes usually drop towards first order at shocks (general knowledge, not sourced here). State p_f = 2 for forces and explain. NPARC: Richardson extrapolation is invalid at a shock, but is still considered applicable to integrated quantities (S19).

"Asymptotic range" check GCI_23 / (r21^p GCI_12) = 1 (S19, constant r): with three grids and the observed p this is nearly automatic, so it is **not** evidence. Evidence is p close to p_f from two or more triplets, or a low-scatter fit on four or more grids.

### 3.4 Four or more grids: Eca & Hoekstra 2014 (S12) - PRIMARY METHOD

1. Fit f_i = f0 + a h_i^p by least squares, unweighted and with w_i = (1/h_i)/sum(1/h_j). Standard deviation: sigma^2 = sum[n w_i (f_i - fit_i)^2]/(n_g - 3), with n w_i = 1 when unweighted.
2. Choose the error estimate eps:
   - 0.5 <= p <= 2: that fit (smaller sigma if both qualify).
   - p > 2: best of a*h and a*h^2 (each weighted and unweighted; divisor n_g - 2).
   - p < 0.5 or no p > 0: best of a*h, a*h^2, a1*h + a2*h^2 (last divisor n_g - 3). Oscillation goes here.
3. D = (f_max - f_min)/(n_g - 1).
4. Fs = 1.25 if 0.5 <= p < 2.1 and sigma < D; otherwise Fs = 3.
5. If sigma < D:  U(f_i) = Fs eps_i + sigma + |f_i - fit_i|
   If sigma >= D: U(f_i) = 3 (sigma/D)(eps_i + sigma + |f_i - fit_i|)

U targets 95 % coverage and can be computed for **any** grid of the family, so it also gives the sweep-grid uncertainty.
The sigma/D factor is lost in text extraction of the paper; confirmed in two independent implementations (S20, S21).
Note: ITTC's KCS example uses Fs = 1.25 although it states p < 0.5, which contradicts its own rule. Do not copy that example.
MARIN also offers a tool with 2014, 2016 and 2023 procedures, version 2024.11.0 (S22). Not downloaded. A useful independent check.

### 3.5 Sweep cases

OUR RULE: run the grid family at three or more corners (for example M 0.84/3.06, M 0.84/6.06, M 0.92/3), compute U on the sweep grid at each, and give every sweep case the largest applicable value. Mark cases with large separation as having no numerical uncertainty estimate if the family does not converge. Those labels must travel into the ML dataset and surrogate.

### 3.6 Iterative error

Celik (S11): residuals down at least three, preferably four, orders, but this does not always suffice; iteration error should be at least ten times smaller than discretisation error.

    lambda_n = ||f(n) - f(n-1)|| / ||f(n-1) - f(n-2)||
    eps_iter = |f(n+1) - f(n)| / |lambda_ave - 1|         (lambda_ave < 1 converging)

This is useless when lambda is near 1 or the history oscillates. OUR RULE for each reported quantity:
- U_it = max( Ferziger estimate, half the peak-to-peak over the last 20 % of iterations, |mean of last 10 % - mean of previous 10 %| ).
- Restart the anchor case once with a tenfold tighter tolerance and quote the change.
- Require U_it <= 0.1 U_h. If not met, add it and say so.
- If a case limit-cycles, call it that. Do not average silently.

### 3.7 Numerical standard uncertainty

    u_h   = U_h / k        k = 2 (Gaussian about the fine grid) or 1.1-1.15 (shifted Gaussian)   (S4)
    u_num = u_h + u_it + u_ro      (straight sum: these are not independent)             (S4, S23)

OUR RULE: k = 1.15, the larger result, since convergence error is one-sided. Report k = 2 as a sensitivity. Round-off is negligible in double precision; say it is assumed.

## 4. Experimental uncertainty for this case

From AR-138 pages B1-1 to B1-6, viewed as page images (S2), all H:

| Item | Value |
|---|---|
| Cp accuracy at M = 0.84 | +/-0.02, confidence level not stated |
| Mach accuracy | +/-0.001; axial gradient +/-3e-3 per metre |
| Angle setting accuracy | 0.03 degree |
| Flow angularity | "unknown"; maximum flow-direction variation: upwash about 0.3 degree, function of model size |
| Wall interference correction | none |
| Aeroelastic correction | none |
| Transition | free, position variable |
| Test section | 1.770 m high x 1.750 m wide; solid vertical, perforated horizontal walls (max 6 %) |
| Semi-span / tunnel width | about 0.7 |
| Side-wall boundary layer | 90-170 mm thick; diverter for half models |
| Fabrication tolerance | 0.15 mm |
| Taps | 271 in 7 sections, y/b = 0.20 0.44 0.65 0.80 0.90 0.96 0.99 |

- Section 6 is **0.96**, not 0.95 as many sites list (S2, S24).
- We parsed NASA's case_2308.dat: 34+34+34+34+45+45+45 = 271 points. Matches.
- Run 2308 was at M = 0.8395; the TMR case uses 0.84 and Re = 14.6e6 on the sharp-edge root chord (S24). The tested wing had a blunt trailing edge. State which geometry and conditions we ran.
- NASA attributes the inboard disagreement to a splitter plate near the root that CFD does not model (S1).
- Boeing authors note the data have been criticised for the mounting, and find early separation in RANS at higher angles (S25).

Reading of +/-0.02 (OUR ASSUMPTION, print it): U95, so u_D = 0.010. Sensitivities: uniform bound gives 0.02/sqrt(3) = 0.0115; one standard deviation gives 0.020. The transducer accuracy of 0.012 psi is only about 0.002 in Cp at our estimate of q near 41 kPa, so +/-0.02 covers more than the transducer; the breakdown is unknown.

Useful check if the full tables are obtained: the wing is symmetric and untwisted, so upper-lower Cp differences at alpha near 0 (runs 2305 and 2396) expose flow angularity, and the two runs give repeatability.

## 5. Validation comparison

### 5.1 V&V 20 at each tap (S4, S26)

    E_i   = S_i - D_i
    u_val = sqrt(u_num^2 + u_input^2 + u_D^2)      (independent errors)
    model error lies in [E - k u_val, E + k u_val]     k = 2 for about 95 % (if Gaussian)

- |E| >> u_val: model error is approximately E; sign and size are known.
- |E| <= u_val: model error is hidden within the uncertainty. This says nothing good about the model if u_val is large. Always print u_val beside E.

    u_input^2 = sum_k (dCp/dX_k)^2 u_Xk^2,   central differences, two extra runs per input

Inputs: M (u = 0.001/sqrt(3)), alpha (u = 0.03/sqrt(3)); uniform distributions are our assumption. Near a shock the sensitivities are large and nonlinear: also run the end points directly and take the envelope. Tap position (0.15 mm tolerance) is negligible except at the leading edge and shocks.

### 5.2 What does not go into u_val

Upwash, walls, splitter plate, free transition, sharp trailing edge and aeroelastics are differences between the simulated and tested problem. Their errors sit inside the computed "model error". Hiding them in u_D would make agreement easier to claim. Show them as separate **scenario runs**: alpha +/-0.3 degree, a second turbulence model, blunt versus sharp edge, and, if affordable, a transition case. Report the Cp envelope as a band, labelled "not a confidence interval".

Never tune alpha and then call it validation. A run at a fitted alpha is a calibration; label it.

### 5.3 Metrics per section and surface

Interpolate CFD to the tap x/c. Never interpolate the experiment across the shock.

    bias = mean(E)      MAE = mean|E|      RMS = sqrt(mean E^2)
    RMS_norm = sqrt(mean (E_i/u_val,i)^2)          about 1 if E is explained by u_val
    f95 = fraction of taps with |E_i| <= 2 u_val,i     (about 0.95 expected if all is well)
    A = integral |Cp_S - Cp_D| d(x/c)      trapezoid on the tap grid, both surfaces
    shock position error at each section = x_s,CFD - x_s,exp  +/- half the local tap spacing

- Report shock-region taps separately (OUR RULE: within +/-0.05 c of the steepest pressure rise) and also **all taps together**. Never drop taps silently.
- A is the *area between two curves*. It is not the Ferson-Oberkampf area validation metric. Do not mix the names.
- Section normal force: integrate CFD sampled at the taps and the data with the same quadrature, then compare. Do not call it measured lift.
- Taps are correlated; do not attach a binomial confidence interval to f95.

### 5.4 Multivariate metric (VVUQ 20.1 idea; formulas from the 2020 committee workshop note, S26)

    chi2 = E^T V^-1 E       V = V_D + V_num + X V_x X^T
    reference = n + sqrt(2 n)      R = sqrt(chi2 / reference)

R well above 1: differences cannot be explained by the stated uncertainty. X holds sensitivities, so shared alpha and Mach errors correlate all taps.
AR-138 gives no random/systematic split, so V_D needs an assumed tap correlation rho. Report rho = 0 and rho = 0.9.
**Trap found in our test:** with rho = 0.9, a uniform bias of 0.05 in Cp (2.5 times the stated accuracy) still gives R = 0.77. R alone can hide a constant bias. Always show E +/- 2u_val beside it.

### 5.5 Oberkampf-Roy area metric: use with care

    d = integral |F_S(y) - F_D(y)| dy        (S23)
    MAVM: d+ where data exceed simulation, d- where below;
          model-form interval [F(y) - Fs d-, F(y) + Fs d+];
          Fs = F1 + 1.2 (F0 - F1)/n^(1/3), F1 = 1.25, F0 = 4      (S27, S28; M)

It compares distributions of a quantity over repeated tests. We have one deterministic run and one reading per tap, so d reduces to |S - D|. It adds nothing at a single tap. Pooling taps as if they were repeats is wrong. V&V 20 authors also show that the metric loses the distribution shape when the CDFs barely overlap (S29). Recommendation: explain why it is not used.

## 6. How the Drag Prediction Workshops report grid convergence

- Plot each coefficient against N^(-2/3); a second-order scheme in the asymptotic range gives a straight line (S30, S31).
- Two-grid continuum estimate, X = N^(-2/3): Y_FM = (X_M Y_F - X_F Y_M)/(X_M - X_F) (S31). DPW-7 used a second-order least-squares line on at least four of six grids, about 5 M to 200 M+ (S32).
- One drag count = 0.0001. DPW runs fix CL; ours fix alpha, so induced drag moves with lift. Report CL beside CD.
- Collective: median, standard deviation and median +/- K sigma limits with K for a uniform distribution, that is sqrt(3) (S30; the root sign is lost in the text extraction).
- Scatter for expert teams: DPW-IV continuum CD about 270 counts, sigma 8.1 (S31); DPW-V about 2.5 counts of 250 on common grids (S13). About 16 % of DPW-V solutions were outliers.
- DPW advice worth copying: check the grids form a family, publish iterative convergence, name the turbulence model variant exactly, verify the model first (S13).

## 7. Second solver and reference values

NASA L1-grid ranges for the sharp-edge wing, SA-neg family, M 0.84, alpha 3.06, Re 14.6e6 on root chord (S1, H):
CL 0.2692-0.2706; CD 0.01691-0.01705; CD pressure 0.01163-0.01174; CD viscous 0.005279-0.005309; Cm -0.1912 to -0.1898.
They hold only for that geometry, conditions, reference area (1.15315 for unit root chord) and model. Compare with our continuum estimate and U.

SU2 agreement is **code-to-code comparison**, not validation: both codes can share the same wrong model. Same grid and same model tests implementation; different grids test the whole process. Judge |S1 - S2| against sqrt(U1^2 + U2^2), an approximate test because errors may be correlated.

## 8. Stating the result honestly

Template: "At M = 0.8395, alpha = 3.06 deg, Re = 11.72e6, the [solver, model] result differs from the ONERA data by a mean of [b] and RMS of [x] in Cp over 271 taps. The validation uncertainty is [U] (95 %, assuming the reported +/-0.02 is a 95 % value). At [f] % of taps the difference is inside this uncertainty. Largest differences are at [sections, shock]. The comparison includes unmodelled free transition, tunnel walls, root splitter plate and about 0.3 deg possible upwash, which we did not correct. Forces were not validated, because the source publishes none."

If grid convergence failed: "The four grids gave no reliable order. We quote three times the spread as a precautionary bound, not a 95 % interval."

## 9. Report checklist

1. Validation purpose, quantities and acceptance limits written **before** looking at results.
2. Exact geometry (sharp/blunt edge), reference area and length, M, alpha, Re and its length, domain size, boundary conditions.
3. Solver versions, schemes, limiters, turbulence model variant, wall treatment, freestream turbulence.
4. Code-verification evidence, cited plus our own case.
5. Grid table: N, h, r, first-cell height, y+ min/mean/max, quality, similarity statement.
6. Iterative histories for residuals and forces; U_it for each quantity.
7. Convergence table with raw values on **all** grids: R, p, Fs, U, method and branch taken, for CL, CD, CDp, CDv, Cm, shock position and Cp at chosen taps.
8. N^(-2/3) plot with grids, extrapolated value and band. Grid-by-grid Cp overlays.
9. Uncertainty budget: u_h, u_it, u_M, u_alpha, u_D, u_val, with the assumed distributions.
10. Cp plots at all seven sections with experimental and numerical bars; error plots E +/- 2u_val.
11. Metric table per section and overall, shock taps shown both ways; the worst section shown, not only the best.
12. Scenario runs from 5.2.
13. SU2 comparison, and comparison with NASA reference values.
14. Known problems of the experiment, with page references.
15. Validation domain stated: only conditions with data comparisons. Separate label for sweep points that are prediction only.
16. 7009B-informed self-assessment, factor by factor, no total.
17. Surrogate error reported against **CFD**, separate from CFD error against experiment; total uncertainty for a surrogate prediction includes both.
18. Data, scripts, raw logs; failed and discarded runs listed.

## 10. Claims we must NOT make

- "Validated solver", "validated model" or "validated for transonic wings". Say: compared at these conditions, with this difference and uncertainty.
- "Grid independent". Say: numerical uncertainty of X on grid Y.
- "In the asymptotic range", from one triplet or the GCI ratio alone.
- "Second-order convergence", unless the fit shows it.
- "Lift/drag validated against experiment" or any "experimental CL/CD" from AR-138.
- "Validated by SU2" or "SU2 confirms the physics".
- "Within experimental error", without stating the level assumed for +/-0.02 and without printing u_val.
- "The model is accurate because |E| < u_val".
- That +/-0.02 applies at Mach numbers other than 0.84; AR-138 states it only there.
- That discrepancies are caused by tunnel effects, unless a run shows it. They are candidates.
- "ASME V&V 20 compliant", "NASA-STD-7009B compliant" or "certified". Say "follows the approach of". We did not read the paid text.
- That 95 % coverage holds for shocked, non-monotone data.
- That the surrogate is "validated against experiment", or that its uncertainty covers turbulence-model error.
- "Best agreement" after tuning alpha, model or grid, without disclosing the tuning.
- That sweep cases with separation (for example alpha 6.06) are as reliable as the anchor.

## 11. Tested reference code (Python standard library)

Tests run 2026-12-23 on Python 3 in WSL:
- order3 reproduces all three Celik Table 1 columns: p = 1.53, 0.75, 1.51; GCI = 2.2, 1.1, 0.5 %.
- eca_hoekstra on ITTC's JBC data: U = 0.36 % and 0.67 % against ITTC's 0.37 % and 0.70 % (small sigma-normalisation and rounding differences).
- Synthetic f = 1 + 0.1 h^2: p = 2.000, U = 0.125 exactly as expected.
- eca_hoekstra on ITTC's KCS data: our Fs = 3 gives 9.6 % and 16.3 %; ITTC prints 4.23 % and 6.75 % using Fs = 1.25 (see 3.4).

```python
"""Stdlib-only reference implementation. h[0] is the finest grid."""
import math

def order3(f, h, maxit=500):
    """Celik 2008 eq. 3 for non-constant r. Returns dict; p is None when undefined."""
    (f1, f2, f3), (h1, h2, h3) = f, h
    r21, r32 = h2/h1, h3/h2
    e21, e32 = f2-f1, f3-f2
    if e21 == 0 or e32 == 0:
        return dict(p=None, R=None, r21=r21, r32=r32, e21=e21, e32=e32)
    s = 1.0 if e32/e21 > 0 else -1.0
    L = math.log(abs(e32/e21))
    p, ok = abs(L)/math.log(r21), False
    for _ in range(maxit):
        a, b = r21**p - s, r32**p - s
        if a*b <= 0: break
        new = abs(L + math.log(a/b))/math.log(r21)
        if abs(new-p) < 1e-10: p, ok = new, True; break
        p = 0.5*(p+new)
    return dict(p=p if ok else None, R=e21/e32, r21=r21, r32=r32, e21=e21, e32=e32)

def monotone_order(f, h, lo=1e-3, hi=20.0):
    """Signed-safe root of (f3-f2)/(f2-f1) = r21^p (r32^p-1)/(r21^p-1). None if no root with p>0."""
    (f1, f2, f3), (h1, h2, h3) = f, h
    r21, r32 = h2/h1, h3/h2
    if f2 == f1 or (f3-f2)/(f2-f1) <= 0: return None
    q = (f3-f2)/(f2-f1)
    g = lambda p: r21**p*(r32**p-1)/(r21**p-1) - q
    if g(lo)*g(hi) > 0: return None
    for _ in range(200):
        m = 0.5*(lo+hi)
        if g(lo)*g(m) <= 0: hi = m
        else: lo = m
    return 0.5*(lo+hi)

def gci3(f, h, pf=2.0):
    """Absolute (dimensional) U95 on the fine grid with the bounded-order rule."""
    p = monotone_order(f, h)
    r21 = h[1]/h[0]
    rng = max(f)-min(f)
    if p is None:                       # oscillatory, divergent or stalled
        return dict(p=None, Fs=3.0, U=3.0*rng, status="no order; U = 3*range")
    if abs(p-pf)/pf <= 0.1: Fs, pu, st = 1.25, min(p, pf), "near formal order"
    else:                   Fs, pu, st = 3.0, min(max(0.5, p), pf), "order outside 10% band"
    return dict(p=p, p_used=pu, Fs=Fs, U=Fs*abs(f[1]-f[0])/(r21**pu-1), status=st)

def solve(A, b):
    n = len(b); M = [r[:]+[v] for r, v in zip(A, b)]
    for i in range(n):
        k = max(range(i, n), key=lambda q: abs(M[q][i])); M[i], M[k] = M[k], M[i]
        for j in range(i+1, n):
            c = M[j][i]/M[i][i]
            for q in range(i, n+1): M[j][q] -= c*M[i][q]
    x = [0.0]*n
    for i in reversed(range(n)):
        x[i] = (M[i][n]-sum(M[i][j]*x[j] for j in range(i+1, n)))/M[i][i]
    return x

def linfit(f, h, w, exps, dof):
    B = [[1.0]+[x**e for e in exps] for x in h]; m = len(exps)+1; n = len(f)
    A = [[sum(w[i]*B[i][a]*B[i][b] for i in range(n)) for b in range(m)] for a in range(m)]
    c = solve(A, [sum(w[i]*B[i][a]*f[i] for i in range(n)) for a in range(m)])
    fit = [sum(c[a]*B[i][a] for a in range(m)) for i in range(n)]
    nw = [1.0]*n if w[0] == 1.0 else [n*v for v in w]
    s = math.sqrt(sum(nw[i]*(f[i]-fit[i])**2 for i in range(n))/(n-dof))
    return s, c, fit

def eca_hoekstra(f, h):
    """Eca & Hoekstra 2014, Appendix A/B. Needs >= 4 grids. Returns U for every grid."""
    n = len(f); assert n >= 4
    h = [x/h[0] for x in h]; t = sum(1/x for x in h)
    W = [[1.0]*n, [(1/x)/t for x in h]]
    re = []
    for w in W:                          # variable-order fit: scan + golden refinement in p
        obj = lambda p: linfit(f, h, w, [p], 3)[0]
        grid = [k*0.02 for k in range(-400, 501) if k != 0]
        p0 = min(grid, key=obj); a, b = p0-0.02, p0+0.02
        for _ in range(80):
            m1, m2 = a+0.382*(b-a), a+0.618*(b-a)
            if obj(m1) < obj(m2): b = m2
            else: a = m1
        p = 0.5*(a+b); s, c, fit = linfit(f, h, w, [p], 3)
        re.append((s, p, c, fit, [p]))
    pos = [r for r in re if r[1] > 0]
    good = [r for r in pos if 0.5 <= r[1] <= 2.0]
    p = min(pos)[1] if pos else None
    if good: best, kind = min(good), "RE"; p = best[1]
    else:
        opts = [[1], [2]] + ([[1, 2]] if p is None or p < 0.5 else [])
        cand = [(*linfit(f, h, w, e, 3 if len(e) == 2 else 2), e) for w in W for e in opts]
        s, c, fit, e = min(cand, key=lambda r: r[0]); best, kind = (s, None, c, fit, e), "+".join(map(str, e))
    s, _, c, fit, e = best
    D = (max(f)-min(f))/(n-1)
    Fs = 1.25 if (p is not None and 0.5 <= p < 2.1 and s < D) else 3.0
    out = []
    for i in range(n):
        eps = abs(sum(c[k+1]*h[i]**e[k] for k in range(len(e))))
        t = eps + s + abs(f[i]-fit[i])
        out.append(Fs*eps + s + abs(f[i]-fit[i]) if s < D else 3*(s/D)*t)
    return dict(p=p, est=kind, f0=c[0], sigma=s, Delta=D, Fs=Fs, U=out)

def cp_metrics(S, D, uS, uD, dSdx, ux, rho_D=0.0):
    """S,D: Cp at the taps; uS: numerical std unc. per tap; uD: experimental std unc. (scalar);
    dSdx: list of per-tap sensitivity vectors dCp/dX_k; ux: std unc. of each input X_k;
    rho_D: assumed tap-to-tap correlation of the experimental error (run 0 and a high value)."""
    n = len(S); E = [a-b for a, b in zip(S, D)]
    V = [[(uS[i]**2 if i == j else 0.0)
          + uD**2*(1.0 if i == j else rho_D)
          + sum((d[i]*u)*(d[j]*u) for d, u in zip(dSdx, ux)) for j in range(n)] for i in range(n)]
    uv = [math.sqrt(V[i][i]) for i in range(n)]
    chi2 = sum(e*x for e, x in zip(E, solve(V, E)))
    return dict(n=n, bias=sum(E)/n, mae=sum(map(abs, E))/n, rms=math.sqrt(sum(e*e for e in E)/n),
                rms_norm=math.sqrt(sum((e/u)**2 for e, u in zip(E, uv))/n),
                frac_in_U95=sum(abs(e) <= 2*u for e, u in zip(E, uv))/n,
                R=math.sqrt(chi2/(n+math.sqrt(2*n))), E=E, u_val=uv)
```

## 12. Sources

- S1 Diskin et al., NASA/AIAA grid convergence study (sections IV, tables 4-6): https://ntrs.nasa.gov/api/citations/20190000713/downloads/20190000713.pdf
- S2 AR-138 scanned pages: https://www.grc.nasa.gov/www/wind/valid/m6wing/page02.pdf (also page01, page03, page04, page056); index https://www.grc.nasa.gov/WWW/wind/valid/m6wing/m6wing.html
- S3 Destarac & Dumont 2016: https://tmbwg.github.io/turbmodels/Onerawingnumerics_val/ONERA_M6_Test_Case_TMR.pdf
- S4 NIST IR 8298 (eqs. 9-18, explains V&V 20): https://nvlpubs.nist.gov/nistpubs/ir/2020/NIST.IR.8298.pdf ; not pass/fail: abstract of Eca, Dowding & Roache 2022, https://doi.org/10.1115/1.4053854
- S5 https://www.asme.org/codes-standards/find-codes-standards/standard-for-verification-and-validation-in-computational-fluid-dynamics-and-heat-transfer
- S6 https://www.asme.org/getmedia/71addc6f-5939-4948-aed8-283a8fd0228a/c-t_vvuq_20_1_2024.pdf
- S7 https://webstore.ansi.org/Standards/AIAA/AIAA0771998R2002 (search listing)
- S8 Lee et al., AIAA 2016-3811: https://www3.nd.edu/~powers/paper.list/aiaa.aviation.2016.pdf
- S9 https://doi.org/10.2514/4.107467.001 (Crossref record read; page itself returned 403)
- S10 https://standards.nasa.gov/sites/default/files/standards/NASA/B/1/NASA-STD-7009B-Final-3-5-2024.pdf (Appendix E)
- S11 https://www.asme.org/wwwasmeorg/media/ResourceFiles/Shop/Journals/JFENumAccuracy.pdf ; DOI 10.1115/1.2960953
- S12 https://www.marin.nl/en/publications/a-procedure-for-the-estimation-of-the-numerical-uncertainty-of-cfd-calculations-based-on-grid-refinement-studies ; DOI 10.1016/j.jcp.2014.01.006
- S13 Morrison, DPW-V statistics: https://ntrs.nasa.gov/api/citations/20130003238/downloads/20130003238.pdf
- S14 ITTC 7.5-03-01-01 (2024): https://www.ittc.info/media/11950/75-03-01-01.pdf
- S15 Klaij, Vaz & Eca 2014: https://congress.cimne.com/iacm-eccomas2014/admin/files/filePaper/p1132.pdf
- S16 Eca & Hoekstra 2008 workshop: https://maretec.tecnico.ulisboa.pt/~maretec.daemon/html_files/CFD_workshops/html_files_2008/papers/paper_istmarin.pdf
- S17 Roache 2011 discussion: http://ftp.demec.ufpr.br/CFD/bibliografia/erros_numericos/Roache_2011.pdf
- S18 Oler et al. 2020 (states the 10 % / 1.25 / 3 rule): https://www.osti.gov/servlets/purl/1850473
- S19 NPARC tutorial: https://www.grc.nasa.gov/WWW/wind/valid/tutorial/spatconv.html
- S20 https://github.com/alpztel/combusta/pull/35
- S21 https://arxiv.org/pdf/2611.18763
- S22 https://www.marin.nl/en/research/free-resources/verification-and-validation/verification-tools
- S23 Roy & Oberkampf 2011: http://ftp.demec.ufpr.br/disciplinas/TM798/Artigos_seminarios/roy_oberkampf_2011-verification.pdf ; DOI 10.1016/j.cma.2011.03.016
- S24 https://tmbwg.github.io/turbmodels/onerawingnumerics_val.html ; data https://tmbwg.github.io/turbmodels/Onerawingnumerics_val/case_2308.dat
- S25 Young & Kamenetskiy (Boeing): https://judithcurry.com/wp-content/uploads/2022/12/onera.pdf
- S26 http://web.tecnico.ulisboa.pt/ist12278/Workshop_MultivariateMetric_2020/html_files/MultivariateMetric_Summary.pdf
- S27 Virginia Tech thesis: https://vtechworks.lib.vt.edu/server/api/core/bitstreams/b67ee438-96ca-4907-aa1f-77ff35a22aea/content
- S28 https://github.com/TUMFTM/VVUQ-Python_Framework/blob/main/src/variants/metrics/area_metrics.py
- S29 Eca, Dowding & Roache: https://www.osti.gov/servlets/purl/2001761
- S30 Morrison, DPW-IV statistics: https://ntrs.nasa.gov/api/citations/20100025032/downloads/20100025032.pdf
- S31 Vassberg et al., DPW-IV summary: https://ntrs.nasa.gov/api/citations/20100025833/downloads/20100025833.pdf
- S32 DPW-7 summary: https://elib.dlr.de/189006/1/DPW7%20Summary-ReAS-silent%20copy.pdf

Not reached: V&V 20-2009 and VVUQ 20.1 full text (paid); G-077 text (preview returned HTML); full AR-138 at sto.nato.int (returned HTML); AIAA 2015-1745 and 2016-1357 (paywalled).

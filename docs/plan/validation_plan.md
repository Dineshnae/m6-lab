# Validation plan (written before any M6 result existed)

Written 2026-12-23, about 13:15 IST. At this time no M6 simulation of this project had been run or post-processed;
only solver timing tests on shipped examples existed. Targets below are fixed here and are not changed afterwards.
Every target is reported as met or missed, with the number.

## 1. Purpose and intended use

Quantify how well steady RANS with the Spalart-Allmaras model (HiSA in OpenFOAM v2606) predicts surface pressure on the
ONERA M6 wing at the AGARD AR-138 test conditions, and quantify the numerical uncertainty of the grid used for the sweep.
Intended use of the model: generating a Mach and angle-of-attack dataset of surface pressure for surrogate modelling.
It is not intended for drag prediction to design accuracy, for buffet, or for certification work.

## 2. What can and cannot be validated

- Validation data: surface pressure coefficients at 271 taps in 7 sections, 30 tests (AR-138). Stated accuracy
  +/-0.02 in Cp at M = 0.84, no confidence level given. We assume it is a 95 % value (u_D = 0.010) and show the result
  for two other readings (uniform bound, one standard deviation).
- No forces were published. CL, CD and CM are verified (grid convergence, second solver, NASA code-to-code values), never validated.
- Known differences between the tunnel and the simulation, none of which we correct for: no wall-interference correction,
  root splitter plate, free transition, possible upwash of about 0.3 deg, blunt trailing edge on the model (sharp in the CFD),
  no aeroelastic correction. These sit inside the reported model error. Their size is explored with labelled scenario runs.

## 3. Verification targets (numerics)

V1. Code verification: one NASA TMR verification case (2D zero-pressure-gradient flat plate or bump) with the same solver,
    schemes and SA settings. Target: skin friction at x = 0.97 within 2 % of the TMR reference band on the finest grid run.
V2. Grid convergence at the NASA numerical case (M 0.84, alpha 3.06, Re 14.6e6) on four grids G1 to G4. Report raw values on
    every grid, the Eca-Hoekstra (2014) least-squares estimate with its branch, and the three-grid Celik values for comparison.
    Expectation stated in advance: NASA found no clean order on this wing even at 69 M cells, so a "no reliable order"
    outcome is plausible and will be reported as such, with the precautionary bound.
V3. Code-to-code on our grids at about 1 M cells (G3): CL within 2 % and CD within 5 % of the range of NASA's codes at their
    1 M-cell level (CL 0.2659 to 0.2708, CD 0.01709 to 0.01775). So CL must lie in [0.2606, 0.2762], CD in [0.01624, 0.01864].
V4. Continuum estimate: NASA's finest-grid band (CL 0.2692 to 0.2706, CD 0.01691 to 0.01705) lies within our estimate
    plus or minus our U95.
V5. Second solver: SU2 v8.6.0 on the same G2 and G3 grids, SA model. Targets on G3: |dCL| <= 2 %, |dCD| <= 8 counts,
    shock position at stations 2 to 5 within 0.02 chord. This is a code-to-code comparison, not validation.
V6. Iterative convergence: for every reported coefficient, iterative uncertainty U_it <= 0.1 x grid uncertainty U_h.
    Cases that limit-cycle are labelled and reported with mean and range.
V7. Sweep-grid uncertainty (G2), from the grid family at the anchor and two more corners: reported for CL, CD, CM, and for
    Cp at the taps. Targets: U95(CL) <= 3 %, U95(CD) <= 10 % at the anchor. Missing them does not stop the project; it changes
    what the dataset card may claim.

## 4. Validation targets (against the tunnel)

For test 2308 (M 0.8395, alpha 3.06 deg, attached flow), HiSA on G3, all 271 taps, no tap dropped silently:

A1. RMS of E = Cp_sim - Cp_exp over all taps <= 0.060.
A2. RMS over taps outside the shock region (more than 0.05 chord from the steepest pressure rise in the data) and excluding
    the two taps flagged as suspect in section 5 of the experiment notes <= 0.040.
A3. Shock position error at stations 1 to 5 <= 0.03 chord (tap spacing limits resolution to about +/-0.025).
A4. Reported without a pass mark: bias, MAE, f95 (fraction of taps with |E| <= 2 u_val), RMS normalised by u_val,
    the area between curves per section, the multivariate metric for rho = 0 and rho = 0.9, and the worst section.

For the other tests: the same metrics, reported per test, with no target. Tests with large separation (alpha >= 5 deg at
M >= 0.84) are expected to be poor for steady RANS; this is stated in advance.

Validation uncertainty at each tap: u_val = sqrt(u_num^2 + u_input^2 + u_D^2). u_num from the grid study (k = 1.15) plus
iterative. u_input from central differences in Mach (u = 0.001/sqrt 3) and alpha (u = 0.03/sqrt 3), with end-point runs
near shocks. Interpretation follows ASME V&V 20: the result is an interval for the model error, not a pass or fail stamp.

## 5. Scenario runs (labelled, never used to claim agreement)

alpha + 0.3 deg and alpha - 0.3 deg; k-omega SST; and, if time allows, the NPARC/CFL3D pinched-edge grid as an
independent-grid check. The Cp envelope is shown as a band labelled "scenario range, not a confidence interval".

## 6. Surrogate selection rule (fixed in advance)

Candidates: nearest-neighbour and linear interpolation (controls), POD + Gaussian process, conditional neural field ensemble.
Same folds for all. The neural field is the headline model only if it beats POD + GP on both field RMSE and shock-position
error in cross-validation. Otherwise POD + GP is shipped and the negative result is reported.
Uncertainty: empirical coverage on held-out runs is reported with counts. The word "guaranteed" is not used.
Test runs and tunnel-condition runs are never used for training or tuning.

## 7. Benchmark grader rule (fixed in advance)

Each tolerance band = the larger of the numerical U95 of the reference and the code-to-code difference, and its origin is
printed in the task card. Before any model is scored: the reference solution must pass, an empty submission must fail,
each planted wrong analysis must fail, and an independent correct solution (second solver) must pass.

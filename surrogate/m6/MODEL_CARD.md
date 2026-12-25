# Model card: surrogate for the pressure and loads of the ONERA M6 wing

Written by `surrogate/m6/make_cards.py` from `results.json` (2026-12-25T05:25:01+00:00). The rules were fixed while the runs were still being computed:
`surrogate/m6/RULES.md`.

## In short

- **What it does.** Input: Mach number and angle of attack. Output: the pressure coefficient Cp on the 3,840 wing faces of grid g2 and the loads CL,
  CD and CMy, each with an uncertainty band.
- **What the band holds.** The 90 % band holds its level on average over the wing, not at every place. At the hidden points it holds 90 % of
  the wing area, but 70 % within 0.05 chord of a shock.
  Near the nose, on the upper side in front of 10 % chord, between 0.50 and 0.95 of the semispan, it holds 76 % in the 9 training runs
  that separate behind the leading edge and 93 % in the other 31.
- **What it imitates.** Our own steady RANS runs on grid g2, not a real wing. An error below is surrogate minus CFD unless another difference is named.
- **Model.** Neural-field ensemble. The neural field has the lower field RMSE and the lower shock-position error, so it is selected.
- **Against the other models.** On every set scored so far no other model, simple controls included, has a lower Cp RMSE or shock-position error.
- **Error at conditions it has not seen** (40 training runs, each predicted by a model fitted without it): Cp RMSE 0.0239, shock
  position 1.37 % chord, CL 0.00513, CD 5.38 counts, CMy 0.00493. Loads are mean absolute errors.
- **Worst of these runs.** `hisa_g2_m09300_a0610_swp` (Mach 0.9300, alpha 6.10 deg), Cp RMSE 0.0617.
- **Weakest places, from the same runs.** From Mach 0.91 on, over the whole wing: Cp RMSE 0.055 in the 4 runs there, 0.017 in the other 36.
  And near the nose where the flow separates, from 4.4 deg on: 0.092 in the 9 runs that do, 0.012 in the others
  (the same part of the wing as above). On the whole wing in front of 10 % chord: 0.047 and 0.010.
  What both have in common is separated flow: the rank correlation between the error of a run and the area on which its flow runs backwards is 0.92. That is a relation, not a proof of the cause.
- **Tunnel conditions** (30 of 30 runs, never used for training or tuning): Cp RMSE 0.0177, shock position
  0.66 % chord, CL 0.00315, CD 4.35 counts. Worst: test 2593 (Mach
  0.8868, alpha 6.07 deg), Cp RMSE 0.0362.
- **Hidden points** (10 of 12 runs, conditions not published): Cp RMSE 0.0305, shock position
  1.00 % chord, CL 0.00494, CD 6.54 counts.
  The 8 blind conditions alone: Cp RMSE 0.0315, CL 0.00602, CD 6.88 counts. The 2 announced ones: Cp RMSE
  0.0257, CL 0.00060, CD 5.20 counts.
  2 of the planned points lie outside the envelope. Their conditions stood in the project's plan while the surrogate was built,
  so they were announced, not hidden. The others were drawn with a private seed.
  The blind test is the row "inside the hull" of the hidden points under "Test sets".
  The 2 missing runs did not settle. Leaving them out may flatter these numbers: see "Test sets".
- **Error of the CFD itself, not contained in these numbers.** At the NASA condition grid g2 gives CD 14.3 counts above and CL 1.34 % below the finer grid
  g3. For CD this is 2.7 times the mean error of the surrogate, for CL 0.7 times.
  Against the finest grid g4: CD 20.8 counts above, CL 1.66 % below it.

## Use

- Meant for: a quick look at how pressure, shock position and loads change with Mach number and angle of attack inside the envelope; teaching; a test case for
  surrogate methods and for agents.
- Not for design decisions. Not for another wing, another Reynolds number, roughness, transition, unsteady flow, buffet or aeroelastic effects.
- Envelope: the convex hull of the training conditions, corners (Mach, alpha in degrees) (0.6950, 0.00), (0.9300, 0.00), (0.9300, 6.10), (0.6950, 6.10).
  It covers 100.0 % of the area that was planned.
- Outside the hull the model extrapolates and its band is not calibrated. Errors there are in the second table of "Test sets".

## Selection

The rule was fixed in `docs/plan/validation_plan.md`, section 6: "The neural field is the headline model only if it beats POD + GP on both field RMSE and shock-position error in cross-validation. Otherwise POD + GP is shipped and the negative result is reported."

| Model | Cp RMSE | Worst run | Shock-position error, % chord | Matched shocks only | Missed / false shocks | CL error | CD error, counts | CMy error |
|---|---|---|---|---|---|---|---|---|
| Nearest run | 0.0736 | 0.1598 | 3.33 | 2.04 | 45 / 57 of 278 | 0.03176 | 36.60 | 0.02567 |
| Linear interpolation | 0.0611 | 0.1710 | 3.17 | 1.59 | 52 / 57 of 278 | 0.00918 | 28.29 | 0.00897 |
| Inverse distance | 0.0663 | 0.1940 | 3.11 | 1.60 | 50 / 50 of 278 | 0.02592 | 33.47 | 0.02092 |
| Thin-plate spline | 0.0498 | 0.1255 | 2.74 | 1.63 | 37 / 57 of 278 | 0.00624 | 9.31 | 0.00706 |
| POD + Gaussian process | 0.0505 | 0.1194 | 3.34 | 1.66 | 56 / 51 of 278 | 0.00513 | 5.38 | 0.00493 |
| Neural-field ensemble **(selected)** | 0.0239 | 0.0617 | 1.37 | 0.91 | 14 / 15 of 278 | 0.00513 | 5.38 | 0.00493 |

- All models use the same 10 folds. Cp RMSE is weighted by area and pooled over all runs. Load errors are mean absolute errors.
- Shock position: mean distance to the shocks of the CFD at seven span stations. A missed shock counts as 10 % chord, a false shock
  does not count and is listed. "Matched shocks only" leaves missed shocks out and so favours a model that misses them.
- Inverse distance and thin-plate spline are extra controls. They could not be selected.
- A run counts as outside the hull if it lies outside the convex hull of the runs its model was fitted to.
- The neural field predicts Cp only. Its loads come from the Gaussian process on CL, CD and CMy that is also used with POD.

Differences on the same runs. The intervals are information and did not enter the decision:

| Selected model minus | Quantity | Difference | 95 % bootstrap interval over runs |
|---|---|---|---|
| Nearest run | Cp RMSE | -0.0497 | -0.0596 to -0.0392 |
| Linear interpolation | Cp RMSE | -0.0372 | -0.0492 to -0.0257 |
| Inverse distance | Cp RMSE | -0.0424 | -0.0554 to -0.0299 |
| Thin-plate spline | Cp RMSE | -0.0259 | -0.0331 to -0.0187 |
| POD + Gaussian process | Cp RMSE | -0.0266 | -0.0333 to -0.0202 |
| Nearest run | shock-position error, % chord | -1.96 | -2.65 to -1.26 |
| Linear interpolation | shock-position error, % chord | -1.80 | -2.38 to -1.25 |
| Inverse distance | shock-position error, % chord | -1.74 | -2.41 to -1.06 |
| Thin-plate spline | shock-position error, % chord | -1.37 | -2.04 to -0.75 |
| POD + Gaussian process | shock-position error, % chord | -1.97 | -2.62 to -1.38 |

## Test sets

A set may be opened once. `LOCK.json` was written before the first look and holds every opening.

| Set | Opened (UTC) | Runs | Reason | Model hash | Code hash |
|---|---|---|---|---|---|
| Hidden points | 2026-12-24T12:43:16+00:00 | 10 | first opening | ac4947d96524 | 27bd7ecd607d |
| Tunnel-condition runs | 2026-12-25T04:35:20+00:00 | 30 | first opening | ac4947d96524 | 27bd7ecd607d |

| Set | Model | Runs | Cp RMSE | Worst run | Shock-position error, % chord | Missed / false shocks | CL error | CD error, counts | CMy error |
|---|---|---|---|---|---|---|---|---|---|
| Tunnel-condition runs | Nearest run | 30 | 0.0635 | 0.1488 | 2.53 | 20 / 29 of 216 | 0.02268 | 33.84 | 0.01882 |
| Tunnel-condition runs | Linear interpolation | 30 | 0.0466 | 0.1398 | 2.40 | 30 / 29 of 216 | 0.00389 | 17.68 | 0.00427 |
| Tunnel-condition runs | Inverse distance | 30 | 0.0481 | 0.1038 | 2.50 | 30 / 20 of 216 | 0.01705 | 23.58 | 0.01416 |
| Tunnel-condition runs | Thin-plate spline | 30 | 0.0358 | 0.0908 | 1.99 | 19 / 25 of 216 | 0.00353 | 5.96 | 0.00400 |
| Tunnel-condition runs | POD + Gaussian process | 30 | 0.0390 | 0.0757 | 2.71 | 30 / 29 of 216 | 0.00315 | 4.35 | 0.00368 |
| Tunnel-condition runs | Neural-field ensemble | 30 | 0.0177 | 0.0362 | 0.66 | 1 / 6 of 216 | 0.00315 | 4.35 | 0.00368 |
| Hidden points | Nearest run | 10 | 0.0868 | not published | 3.21 | 10 / 7 of 92 | 0.02949 | 54.37 | 0.02604 |
| Hidden points | Linear interpolation | 10 | 0.0479 | not published | 4.15 | 21 / 9 of 92 | 0.00446 | 12.13 | 0.00545 |
| Hidden points | Inverse distance | 10 | 0.0647 | not published | 3.81 | 20 / 9 of 92 | 0.01633 | 34.51 | 0.01594 |
| Hidden points | Thin-plate spline | 10 | 0.0538 | not published | 3.14 | 11 / 7 of 92 | 0.00565 | 10.81 | 0.00576 |
| Hidden points | POD + Gaussian process | 10 | 0.0497 | not published | 4.43 | 26 / 17 of 92 | 0.00494 | 6.54 | 0.00400 |
| Hidden points | Neural-field ensemble | 10 | 0.0305 | not published | 1.00 | 4 / 4 of 92 | 0.00494 | 6.54 | 0.00400 |

The tunnel conditions are the easier set. 13 of the 30 lie closer to a training run than the hidden points were allowed to: less than 0.012 in Mach number and less than 0.35 degrees apart.
The Cp error is 0.011 there and 0.021 at the other 17.

The solver runs of both sets start from the stored solution of a run at a nearby condition, like most training runs. Such a start changes the path to the steady state, not the equations; what was tested about it is in the
[data card](../../data/dataset/README.md), "Known errors and limits".

Of the hidden points only totals are published, no value of a single run. Shock values inside and outside the hull are left out if they would show the value of
a single run.

2 of the 12 hidden runs are missing; they are blind conditions. They were left out by the convergence rule that holds for every run (`RULES.md`, section 1). The error of
the surrogate in them has not been computed. One ended as a limit cycle. The other was called converged, but its iterative uncertainty was still above the limit. Other runs in this state had been given another pass. This one had not: the test started by itself as soon as no run was waiting, and a set that has been opened is not changed any more. A steady solution is least certain where a run does not settle, so the numbers above may be better than they would be with these runs.

Selected model, runs inside and outside the training hull:

| Set | Runs relative to the training hull | Runs | Cp RMSE | Worst run | Shock-position error, % chord | CL error | CD error, counts | CMy error |
|---|---|---|---|---|---|---|---|---|
| Cross-validation | all | 40 | 0.0239 | 0.0617 (`hisa_g2_m09300_a0610_swp`) | 1.37 | 0.00513 | 5.38 | 0.00493 |
| Cross-validation | inside the hull | 36 | 0.0210 | 0.0599 (`hisa_g2_m09108_a0593_swp`) | 1.27 | 0.00417 | 3.60 | 0.00345 |
| Cross-validation | outside the hull | 4 | 0.0418 | 0.0617 (`hisa_g2_m09300_a0610_swp`) | 2.50 | 0.01376 | 21.37 | 0.01819 |
| Tunnel-condition runs | all | 30 | 0.0177 | 0.0362 (`hisa_g2_m08868_a0607_tun`) | 0.66 | 0.00315 | 4.35 | 0.00368 |
| Hidden points | all | 10 | 0.0305 | not published | 1.00 | 0.00494 | 6.54 | 0.00400 |
| Hidden points | inside the hull, blind | 8 | 0.0315 | not published | 0.86 | 0.00602 | 6.88 | 0.00480 |
| Hidden points | outside the hull, announced | 2 | 0.0257 | not published | 1.61 | 0.00060 | 5.20 | 0.00081 |

## Where the error sits

Cp RMSE of the selected model by region:

| Region | Cross-validation | Tunnel-condition runs | Hidden points |
|---|---|---|---|
| whole wing | 0.0239 (worst 0.0617, `hisa_g2_m09300_a0610_swp`) | 0.0177 (worst 0.0362, `hisa_g2_m08868_a0607_tun`) | 0.0305 |
| upper side | 0.0263 (worst 0.0554, `hisa_g2_m08569_a0543_swp`) | 0.0202 (worst 0.0495, `hisa_g2_m08868_a0607_tun`) | 0.0377 |
| lower side | 0.0213 (worst 0.0749, `hisa_g2_m09300_a0610_swp`) | 0.0147 (worst 0.0427, `hisa_g2_m09181_a0506_tun`) | 0.0209 |
| x/c below 0.10 | 0.0238 (worst 0.0859, `hisa_g2_m06950_a0610_swp`) | 0.0143 (worst 0.0494, `hisa_g2_m08447_a0506_tun`) | 0.0373 |
| x/c 0.10 to 0.70 | 0.0204 (worst 0.0414, `hisa_g2_m09300_a0000_swp`) | 0.0164 (worst 0.0411, `hisa_g2_m08868_a0607_tun`) | 0.0279 |
| x/c above 0.70 | 0.0300 (worst 0.1032, `hisa_g2_m09300_a0610_swp`) | 0.0210 (worst 0.0553, `hisa_g2_m09181_a0506_tun`) | 0.0327 |
| eta below 0.50 | 0.0146 (worst 0.0396, `hisa_g2_m09300_a0610_swp`) | 0.0100 (worst 0.0270, `hisa_g2_m08868_a0607_tun`) | 0.0140 |
| eta 0.50 to 0.95 | 0.0312 (worst 0.0840, `hisa_g2_m09300_a0610_swp`) | 0.0237 (worst 0.0490, `hisa_g2_m09262_a0408_tun`) | 0.0449 |
| eta above 0.95 | 0.0397 (worst 0.0900, `hisa_g2_m09300_a0000_swp`) | 0.0286 (worst 0.0612, `hisa_g2_m08447_a0506_tun`) | 0.0318 |
| within 0.05 chord of a shock | 0.0728 | 0.0511 | 0.0656 |
| away from shocks | 0.0226 | 0.0172 | 0.0345 |

"Near a shock" means within 0.05 chord of a shock of the CFD on the upper surface at the seven stations. By station, upper surface:

| Station (y / semispan) | Cell at the shock, % chord | Cross-validation: Cp RMSE (worst run) | Cross-validation: shock error, % chord | Cross-validation: missed / false | Tunnel-condition runs: Cp RMSE (worst run) | Tunnel-condition runs: shock error, % chord | Tunnel-condition runs: missed / false |
|---|---|---|---|---|---|---|---|
| 1 (0.20) | 1.9 | 0.0101 (0.0315) | 0.48 | 1 / 0 of 47 | 0.0067 (0.0239) | 0.53 | 1 / 0 of 40 |
| 2 (0.44) | 2.6 | 0.0218 (0.0631) | 0.78 | 1 / 0 of 48 | 0.0108 (0.0303) | 0.30 | 0 / 0 of 38 |
| 3 (0.65) | 2.6 | 0.0217 (0.0531) | 1.38 | 3 / 1 of 44 | 0.0183 (0.0467) | 0.46 | 0 / 0 of 35 |
| 4 (0.80) | 2.3 | 0.0300 (0.0745) | 1.11 | 1 / 1 of 40 | 0.0276 (0.0866) | 0.94 | 0 / 2 of 31 |
| 5 (0.90) | 2.1 | 0.0416 (0.1209) | 1.40 | 1 / 3 of 36 | 0.0294 (0.0989) | 0.80 | 0 / 1 of 29 |
| 6 (0.96) | 2.1 | 0.0418 (0.0936) | 2.52 | 2 / 4 of 31 | 0.0281 (0.0892) | 0.79 | 0 / 1 of 23 |
| 7 (0.99) | 1.9 | 0.0405 (0.0887) | 2.70 | 5 / 6 of 32 | 0.0302 (0.0752) | 1.18 | 0 / 2 of 20 |

At the stations 0.96 and 0.99 the CFD itself is affected by the strongly skewed cells of the rounded tip, so agreement there says little about the wing.

## Where it is weakest

Two places, and what they have in common, all found in cross-validation: each run is predicted by a model that has not seen it. An earlier version of this card named only the second one and did not
say on which part of the wing its error is measured.

**From Mach 0.91 on, over the whole wing.** The 4 training runs there have a Cp RMSE of 0.055, the other 36 one of 0.017.
They are the 4 runs with the largest errors, at angles from 0.0 to 6.1 deg, and hold 52 % of the squared error of all runs.
2 of them lie outside the hull of the runs they were predicted from, so the model extrapolates to them.
The limit was drawn after the errors were known. It describes these runs and is no test.
In all of them the simulated flow separates, on 20 to 54 % of the upper side of the outer wing (see below).

![Cp RMSE of every training run, predicted without it, over Mach number and angle of attack](figures/error_map.png)

**Near the nose, where the flow separates.** In 9 of the 40 training runs the flow over the outer wing separates behind the leading edge: the wall shear points
upstream on at least 5 % of the upper surface between 2 and 25 % chord and between 0.50 and 0.95 of the semispan. These runs lie at Mach
0.695 to 0.911 and at 4.4 deg or more.

| In front of 10 % chord | 9 runs that separate | 31 other runs |
|---|---|---|
| Cp RMSE, upper side between 0.50 and 0.95 of the semispan | 0.092 | 0.012 |
| Cp RMSE, whole wing, both sides | 0.047 | 0.010 |
| Share inside the 90 % band, upper side between 0.50 and 0.95 of the semispan | 76 % | 93 % |

![Left: the training runs over Mach number and angle of attack, those with separation behind the leading edge marked. Right: error near the nose against the share of reversed flow](figures/regimes.png)

The CFD is in doubt in these runs too: in the tunnel tests near the Mach number of the NASA case its separated flow is far from the measured pressures
([validation report](../../report/VALIDATION_REPORT.md)). What was tested about the start and the grid is in the [data card](../../data/dataset/README.md), "Known errors and limits".

**The error follows the separated area.** The rank correlation between the error of a training run and the share of the outer wing on which the simulated flow runs backwards, over the whole chord, is 0.92.
With the area right behind the nose alone it is 0.57. The three kinds of runs (`kind` in [regimes.csv](../../data/dataset/regimes.csv)), Cp RMSE over the whole wing:

- separated behind the shock: 0.039 (7 runs, 20 to 50 % of the outer wing)
- separated behind the nose: 0.033 (9 runs)
- neither: 0.010 (24 runs, at most 9 %)

The limit of 10 % between the first and the last kind was drawn after the errors were known. So the more of the simulated flow is separated, the less the surrogate should be trusted. Area and error both grow with the angle of
attack and the Mach number, so this is a relation, not a proof of the cause.

**At the hidden points** inside the hull the error is 0.0315, against 0.0210 in cross-validation inside the hull. On the whole wing in front of 10 % chord it is
0.041 against 0.020, between 0.50 and 0.95 of the semispan 0.047 against 0.027, and near shocks 0.070 against 0.067.

## Loads

| Set | Load | Mean absolute error | Largest error | Runs inside the 90 % band |
|---|---|---|---|---|
| Cross-validation | CL | 0.00513 | 0.03268 (`hisa_g2_m09300_a0000_swp`) | calibrated on these |
| Cross-validation | CD, counts | 5.38 | 45.65 (`hisa_g2_m09300_a0000_swp`) | calibrated on these |
| Cross-validation | CMy | 0.00493 | 0.05235 (`hisa_g2_m09300_a0000_swp`) | calibrated on these |
| Tunnel-condition runs | CL | 0.00315 | 0.00991 (`hisa_g2_m09181_a0506_tun`) | 29 of 30 |
| Tunnel-condition runs | CD, counts | 4.35 | 21.40 (`hisa_g2_m09181_a0506_tun`) | 23 of 30 |
| Tunnel-condition runs | CMy | 0.00368 | 0.02110 (`hisa_g2_m08868_a0607_tun`) | 27 of 30 |
| Hidden points | CL | 0.00494 | not published | 9 of 10 |
| Hidden points | CD, counts | 6.54 | not published | 8 of 10 |
| Hidden points | CMy | 0.00400 | not published | 9 of 10 |

CD is given in counts. The loads are predicted directly, not by integrating the predicted pressure.

## Uncertainty

The bands are scaled with the errors of the 40 training runs in cross-validation. They cover the difference between surrogate and CFD on grid g2.
They do not cover grid error, turbulence model or the difference from a real flow. They assume that new conditions are spread like the training
points; the tunnel conditions were not chosen that way.

How many training runs lie inside the whole-field band in cross-validation is no evidence and is not given here. The band is scaled with the ranks of the same errors, so
the share comes out at the stated level for every model. `results.json` holds these counts under `calibration`. Evidence comes from runs that took no part in the scaling.

| Set | Runs | Number | Nominal level | Wing area inside the band | Worst run | Steepest 5 % of the area | Within 0.05 chord of a shock | Whole wing inside the whole-field band | Mean width of the band, Cp |
|---|---|---|---|---|---|---|---|---|---|
| Tunnel-condition runs | all | 30 | 68 % | 71.8 % | 42.6 % | 53.8 % | 33.2 % (19 runs) | 22 of 30 | 0.0107 |
| Tunnel-condition runs | all | 30 | 90 % | 92.9 % | 79.3 % | 92.4 % | 69.1 % (19 runs) | 28 of 30 | 0.0288 |
| Tunnel-condition runs | all | 30 | 95 % | 97.5 % | 89.8 % | 98.1 % | 87.1 % (19 runs) | 30 of 30 | 0.0529 |
| Hidden points | all | 10 | 68 % | 65.8 % | not published | 50.4 % | 27.1 % (8 runs) | 8 of 10 | 0.0120 |
| Hidden points | all | 10 | 90 % | 89.7 % | not published | 90.5 % | 70.5 % (8 runs) | 9 of 10 | 0.0323 |
| Hidden points | all | 10 | 95 % | 95.8 % | not published | 96.8 % | 86.5 % (8 runs) | 9 of 10 | 0.0593 |
| Hidden points | inside the hull | 8 | 68 % | 64.6 % | not published | 52.2 % | not published | 7 of 8 | 0.0120 |
| Hidden points | inside the hull | 8 | 90 % | 88.9 % | not published | 91.1 % | not published | 8 of 8 | 0.0322 |
| Hidden points | inside the hull | 8 | 95 % | 95.5 % | not published | 97.5 % | not published | 8 of 8 | 0.0591 |
| Hidden points | outside the hull | 2 | 68 % | 70.8 % | not published | 43.0 % | not published | 1 of 2 | 0.0121 |
| Hidden points | outside the hull | 2 | 90 % | 92.9 % | not published | 88.0 % | not published | 1 of 2 | 0.0326 |
| Hidden points | outside the hull | 2 | 95 % | 97.1 % | not published | 94.1 % | not published | 1 of 2 | 0.0598 |

The band at each point is meant to hold the stated share of the wing area, on average over runs. The whole-field band is meant to hold the entire wing.
The average hides the places where the pressure changes fastest. Do not read the band at a shock without the column
for the surroundings of shocks: it gives the share that the same band holds there, over the runs with a shock behind the nose region.

## Against the tunnel pressures

Extra information, not a score of the surrogate: RMS differences in Cp at the pressure taps of AGARD AR-138. The surrogate cannot be better than the CFD it
imitates except by chance.

| Test | Mach | Alpha, deg | Taps | Surrogate minus CFD | CFD minus tunnel | Surrogate minus tunnel |
|---|---|---|---|---|---|---|
| all |  |  | 8130 | 0.0228 | 0.1098 | 0.1082 |
| 2296 | 0.9207 | 0.03 | 271 | 0.0182 | 0.0651 | 0.0680 |
| 2297 | 0.9208 | 1.07 | 271 | 0.0269 | 0.0795 | 0.0739 |
| 2298 | 0.9180 | 2.05 | 271 | 0.0164 | 0.0862 | 0.0879 |
| 2299 | 0.9190 | 3.07 | 271 | 0.0238 | 0.1134 | 0.1110 |
| 2300 | 0.8840 | 0.03 | 271 | 0.0097 | 0.0697 | 0.0706 |
| 2301 | 0.8833 | 1.08 | 271 | 0.0079 | 0.0734 | 0.0735 |
| 2302 | 0.8803 | 2.05 | 271 | 0.0110 | 0.0702 | 0.0722 |
| 2304 | 0.8809 | 3.06 | 271 | 0.0183 | 0.0719 | 0.0748 |
| 2305 | 0.8399 | 0.04 | 271 | 0.0047 | 0.0583 | 0.0585 |
| 2306 | 0.8398 | 1.07 | 271 | 0.0055 | 0.0683 | 0.0692 |
| 2307 | 0.8386 | 2.06 | 271 | 0.0137 | 0.0636 | 0.0686 |
| 2308 | 0.8395 | 3.06 | 271 | 0.0091 | 0.0680 | 0.0689 |
| 2309 | 0.6998 | 0.04 | 271 | 0.0045 | 0.0537 | 0.0540 |
| 2310 | 0.7003 | 1.08 | 271 | 0.0063 | 0.0599 | 0.0616 |
| 2311 | 0.7001 | 2.06 | 271 | 0.0068 | 0.0697 | 0.0710 |
| 2312 | 0.6990 | 3.06 | 271 | 0.0072 | 0.0802 | 0.0808 |
| 2313 | 0.7009 | 4.08 | 271 | 0.0117 | 0.0746 | 0.0756 |
| 2396 | 0.8371 | 0.03 | 271 | 0.0045 | 0.0626 | 0.0627 |
| 2541 | 0.7019 | 5.06 | 271 | 0.0188 | 0.0807 | 0.0799 |
| 2542 | 0.6971 | 6.09 | 271 | 0.0260 | 0.1416 | 0.1357 |
| 2551 | 0.6977 | 0.06 | 271 | 0.0046 | 0.0536 | 0.0538 |
| 2563 | 0.8359 | 4.08 | 271 | 0.0179 | 0.0750 | 0.0766 |
| 2564 | 0.8447 | 5.06 | 271 | 0.0576 | 0.2436 | 0.2151 |
| 2565 | 0.8372 | 6.06 | 271 | 0.0263 | 0.2859 | 0.2870 |
| 2583 | 0.9262 | 4.08 | 271 | 0.0369 | 0.0902 | 0.0964 |
| 2584 | 0.9181 | 5.06 | 271 | 0.0326 | 0.0928 | 0.0936 |
| 2585 | 0.9298 | 6.07 | 271 | 0.0110 | 0.1110 | 0.1120 |
| 2591 | 0.8831 | 4.07 | 271 | 0.0145 | 0.1325 | 0.1283 |
| 2592 | 0.8808 | 5.07 | 271 | 0.0514 | 0.1327 | 0.1474 |
| 2593 | 0.8868 | 6.07 | 271 | 0.0409 | 0.1608 | 0.1530 |

## Learning curve

Subsets are the first points of the design, so they are nested. In cross-validation the number is the size of the fit.
The neural field has its curve on the test sets only: in cross-validation it would have to be trained again for every fold and size.

| Set | Model | Quantity | Training runs: value |
|---|---|---|---|
| Cross-validation | Nearest run | Cp RMSE | 10: 0.1257; 20: 0.0905; 30: 0.0803; 36: 0.0736 |
| Cross-validation | Nearest run | shock error, % chord | 10: 5.05; 20: 3.68; 30: 3.46; 36: 3.33 |
| Cross-validation | Linear interpolation | Cp RMSE | 10: 0.0840; 20: 0.0711; 30: 0.0618; 36: 0.0611 |
| Cross-validation | Linear interpolation | shock error, % chord | 10: 4.16; 20: 3.40; 30: 3.15; 36: 3.17 |
| Cross-validation | Thin-plate spline | Cp RMSE | 10: 0.0823; 20: 0.0636; 30: 0.0534; 36: 0.0498 |
| Cross-validation | Thin-plate spline | shock error, % chord | 10: 3.91; 20: 3.10; 30: 2.91; 36: 2.74 |
| Cross-validation | POD + Gaussian process | Cp RMSE | 10: 0.0901; 20: 0.0701; 30: 0.0560; 36: 0.0505 |
| Cross-validation | POD + Gaussian process | shock error, % chord | 10: 4.69; 20: 4.16; 30: 3.35; 36: 3.34 |
| Tunnel-condition runs | Nearest run | Cp RMSE | 10: 0.1024; 20: 0.0845; 30: 0.0709; 40: 0.0635 |
| Tunnel-condition runs | Nearest run | shock error, % chord | 10: 4.07; 20: 3.47; 30: 2.95; 40: 2.53 |
| Tunnel-condition runs | Linear interpolation | Cp RMSE | 10: 0.0710; 20: 0.0590; 30: 0.0501; 40: 0.0466 |
| Tunnel-condition runs | Linear interpolation | shock error, % chord | 10: 4.04; 20: 3.51; 30: 2.81; 40: 2.40 |
| Tunnel-condition runs | Thin-plate spline | Cp RMSE | 10: 0.0636; 20: 0.0510; 30: 0.0419; 40: 0.0358 |
| Tunnel-condition runs | Thin-plate spline | shock error, % chord | 10: 3.59; 20: 3.19; 30: 2.41; 40: 1.99 |
| Tunnel-condition runs | POD + Gaussian process | Cp RMSE | 10: 0.0878; 20: 0.0573; 30: 0.0419; 40: 0.0390 |
| Tunnel-condition runs | POD + Gaussian process | shock error, % chord | 10: 5.62; 20: 4.08; 30: 3.14; 40: 2.71 |
| Tunnel-condition runs | Neural-field ensemble | Cp RMSE | 10: 0.0451; 20: 0.0302; 30: 0.0251; 40: 0.0177 |
| Tunnel-condition runs | Neural-field ensemble | shock error, % chord | 10: 2.64; 20: 1.56; 30: 0.99; 40: 0.66 |
| Hidden points | Nearest run | Cp RMSE | 10: 0.1184; 20: 0.1124; 30: 0.1085; 40: 0.0868 |
| Hidden points | Nearest run | shock error, % chord | 10: 5.75; 20: 4.27; 30: 4.28; 40: 3.21 |
| Hidden points | Linear interpolation | Cp RMSE | 10: 0.0596; 20: 0.0578; 30: 0.0524; 40: 0.0479 |
| Hidden points | Linear interpolation | shock error, % chord | 10: 5.00; 20: 4.83; 30: 4.51; 40: 4.15 |
| Hidden points | Thin-plate spline | Cp RMSE | 10: 0.0635; 20: 0.0575; 30: 0.0552; 40: 0.0538 |
| Hidden points | Thin-plate spline | shock error, % chord | 10: 4.54; 20: 4.10; 30: 3.95; 40: 3.14 |
| Hidden points | POD + Gaussian process | Cp RMSE | 10: 0.0843; 20: 0.0626; 30: 0.0525; 40: 0.0497 |
| Hidden points | POD + Gaussian process | shock error, % chord | 10: 6.34; 20: 4.17; 30: 4.12; 40: 4.43 |
| Hidden points | Neural-field ensemble | Cp RMSE | 10: 0.0449; 20: 0.0337; 30: 0.0360; 40: 0.0305 |
| Hidden points | Neural-field ensemble | shock error, % chord | 10: 3.38; 20: 2.42; 30: 1.81; 40: 1.00 |

## Grid error and convergence of the training data

| Condition | Grid | Cells | Status | CL | CD, counts | CMy | g2 minus this grid (CL, CD, CMy) |
|---|---|---|---|---|---|---|---|
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g0 | 90,000 | converged | 0.2535 | 247.9 | -0.1798 |  |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g1 | 155,520 | converged | 0.2594 | 220.8 | -0.1842 |  |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g2 | 368,640 | converged | 0.2664 | 194.3 | -0.1895 |  |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g3 | 958,320 | converged | 0.2700 | 180.0 | -0.1919 | -1.34 %, +14.3 counts, -1.24 % |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g4 | 2,430,000 | converged | 0.2709 | 173.5 | -0.1920 | -1.66 %, +20.8 counts, -1.33 % |
| Tunnel test 2308, Mach 0.8395, alpha 3.06 deg, Re 11.72 million | g2 | 368,640 | converged | 0.2658 | 193.3 | -0.1888 |  |
| Tunnel test 2308, Mach 0.8395, alpha 3.06 deg, Re 11.72 million | g3 | 958,320 | converged | 0.2694 | 179.0 | -0.1911 | -1.31 %, +14.3 counts, -1.22 % |

Reynolds numbers refer to the length 0.64607 m. The change between grids is a difference, not a bound on the error.
One condition is not the whole envelope. The [data card](../../data/dataset/README.md) has the uncertainty of the grid at 3 conditions, under "Known errors and limits".
The loads of every run are steady, but its residual stays high: it levels off 1.8 to 2.3 orders below that of a uniform start. Every run starts from another solution, so its residual ends above its own first value. The rule accepts a run at 3 orders, or when the residual stays level.

## Model details

- POD + Gaussian process: 11 modes, one Gaussian process per mode, fitted on all 40 training runs.
- Neural field: 3 networks with 67,201 parameters each, 64 epochs, width
  128, depth 4. The settings come from `surrogate/ext_immordino_nf/project_g2.json`: they were tuned on an external
  dataset and not on these runs.
- Export for the browser: `app/data_m6`, model `nfield`, compressed copy. Check of the browser code against Python at stored and at random
  conditions: passed, passed.
  The networks are too slow for a slider, so the page runs a compressed copy: their mean and sd at 54 Mach numbers times
  30 angles, reduced to 131 modes for Cp and 243 for sd, with cubic splines
  in between. Every score in this card is that of the networks. At 400 random conditions over the range of the sliders the Cp of the copy differs from
  theirs by 0.0005 RMS, 2.0 % of their RMS error in cross-validation; in the worst condition inside
  the envelope by 0.0008; within 0.05 chord of a shock by
  0.0011. The sd of the copy differs by 3.5 % of the RMS of sd.

## Repeat it

`bash surrogate/m6/run_all.sh surrogate/m6/config.json`. Times on 2 processes:

| Step | Calls | Wall time, s | Processor time, s |
|---|---|---|---|
| build | 20 | 16 | 16 |
| view | 20 | 20 | 20 |
| cv | 20 | 30 | 37 |
| nf | 20 | 1115 | 2065 |
| fit | 18 | 31 | 31 |
| select | 18 | 55 | 55 |
| lock | 18 | 0 | 0 |
| tunnel | 18 | 7 | 7 |
| hidden | 18 | 4 | 4 |
| results | 18 | 47 | 46 |
| export | 17 | 888 | 887 |
| cards | 16 | 4 | 4 |

Hash of the code `27bd7ecd607d5c8ac5e2adfb3d9fecc086fec41d77d58b8708efb9f4a805468d`, of the dataset `fdbfda746c13ecacb32090c7e22f4e3312b2f8f9c3e2c292575b30a47e6d49af`.

## Author, licence, AI assistance

- Author: Dinesh Natarajan, MSc Aerospace Engineering (University of Salford), dn2066671@gmail.com
- Licence of the model and code: MIT
- Use of AI assistance: Dinesh Natarajan set the goal, the budget and the approvals. Planning, code, simulations, checks and texts were carried out by AI agents (Claude Opus 5.6 and Claude Fable 5.2). Each main part was then given to other agents that had to refute it, and repaired. The numbers come from stored solver output and measured data, not from a language model; the scripts that make them are in this repository, except those that fill the web page and those of the private part of the benchmark.

<!-- Written by surrogate/m6/make_cards.py from the template with sha256 93fe66ea59b08e5348653550334891b92ea3f7666a5f5bfe8e6e78bcecacfdf9 -->

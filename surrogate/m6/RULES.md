# Rules for the dataset and the surrogate

Written 2026-12-23T20:50:59Z (2026-12-24 02:20 IST), while the sweep is running. The text above the heading "Changes" is not edited later.
A change is added under that heading with its time and reason.

State when this was written, read from the run folders by script:

- training runs (block C, 40 planned): machine 1 7 finished (7 converged); largest U_it: CL 2.2e-04, CD 0.13 counts, CMy 2.2e-04; machine 2 0 finished
- tunnel-condition runs on g2 (30 planned; test 2308 is on both machines): machine 1 1 finished (1 converged); largest U_it: CL 2.3e-05, CD 0.03 counts, CMy 2.2e-05; machine 2 2 finished (2 converged); largest U_it: CL 2.9e-05, CD 0.03 counts, CMy 2.4e-05
- hidden runs (block D, 12 planned): 0 finished
- runs on g2 at alpha below 0.5 deg: machine 1 none; machine 2 none
- this track has not fitted any model to these runs

This file applies two rules that were fixed earlier: `docs/plan/validation_plan.md` section 6 (selection) and
`campaign/PLAN.md` section 3 (only converged cases enter the dataset).

## 1. Which runs are accepted

One rule for training, tunnel and hidden runs. A run is accepted if all three points hold.

1. **Status.** `cfd/hisa/monitor.py` (sha256 41c0e7b0b4c43b6e...) says `converged`: over the last 500 iterations the range of CL is at
   most 0.1 % of its mean, the range of CD at most 0.5 count, the range of CMy at most 0.5 % of its mean, and the residual is
   down three orders or flat.
2. **Iterative uncertainty.** U_it in `run_summary.json` (largest of half range, drift and Ferziger estimate) is at most

   | Coefficient | Limit |
   |---|---|
   | CL | 3.6e-4, or 0.135 % of CL if that is larger |
   | CD | 1.4 counts |
   | CMy | 2.4e-4, or 0.125 % of CMy if that is larger |

   Origin: one tenth (target V6) of the change from g2 to g3 at the NASA condition: 0.0036 in CL (1.35 %), 14.3 counts in CD,
   0.0024 in CMy (1.26 %); runs hisa_g2_m08400_a0306_nasa and hisa_g3_m08400_a0306_nasa. The limits stay as they are if the
   grid study later gives other values. A missing U_it counts as not met.
3. **Checks.** The data checks of section 2 pass.

**Near zero lift.** The monitor's limits for CL and CMy are percentages of the mean. At alpha 0 the lift is zero, so the
percentage has no meaning and such a run can hardly be labelled `converged`. For runs at alpha below 0.5 deg, and no others,
point 1 is therefore read with absolute ranges for CL (2.7e-4) and CMy (9.5e-4). These are 0.1 % and 0.5 % of the values of the
NASA case on g2. The limits for CD, residual and U_it do not change. `cases.csv` keeps the monitor's own word in `status` and
names the reading used in `accepted_by`. Concerned are training points 1 (Mach 0.6950, alpha 0.00), 2 (Mach 0.9300, alpha 0.00), 5 (Mach 0.8100, alpha 0.00), 12 (Mach 0.7233, alpha 0.12), 22 (Mach 0.8605, alpha 0.31), 36 (Mach 0.7417, alpha 0.42) and tunnel tests 2309, 2551, 2396, 2305, 2300, 2296.

## 2. Checks that stop the build

Same faces in the same order and the same geometry in every case; condition of the case equal to the design; loads integrated from
the faces equal to the solver's loads; no Cp above the isentropic stagnation value; no duplicate; nothing non-finite. Tolerances
and their origin are in `src/m6sur/own_dataset.py`. A failed check is not a reason to drop a run: the build stops until the
cause is known.

## 3. What happens with the other runs

- Status `limit_cycle`, `not_converged` or `failed`, or U_it above the limit: the campaign may continue or restart the run by its
  own rules. The build takes the state it finds.
- What is still not accepted at the build is left out of training, tuning, calibration and test scores, and listed with status,
  iterations, ranges, U_it and reason in `data/dataset/excluded.csv` and in the dataset card.
- It is not replaced: not by the mean over a limit cycle, not by another grid, not by other solver settings.
- Whether a run is redone, kept or left out depends on status, U_it and the checks only. The error of a surrogate is never a reason.
- The stated envelope is the convex hull of the accepted training runs. If a hull point is lost the envelope shrinks, and the
  card says by how much.
- Tunnel tests left out are listed by number and the scores say "n of 30". For hidden runs only the number left out is given.
- After a test set has been opened, no run is added, redone or removed for that result.

## 4. Which runs may be used for what

- Folds, fits, tuning, selection, calibration and the cross-validated learning curve use training runs only. These steps read a
  folder that contains nothing but the training rows.
- Tunnel and hidden runs are read by the opening step only (section 7).

## 5. Folds, candidates, selection

- Ten folds from `m6sur.data.make_folds` (seed 0) on the accepted training runs, by condition only. Five folds if fewer than 20
  runs are accepted. All candidates use the same folds.
- Candidates: nearest neighbour and linear interpolation (controls), POD + Gaussian process, neural-field ensemble. Inverse
  distance and thin-plate spline are printed as additional controls; they cannot be selected.
- The settings of the neural field come from the tuning on the external dataset (`surrogate/ext_immordino_nf/`). They are not
  tuned on our runs.
- Field RMSE: area-weighted Cp error over the whole wing, pooled over all accepted training runs, each predicted by the model that
  had not seen it. Hull points count like all others.
- Shock-position error: `shock_score_pct` of `m6sur.metrics` over the seven stations, in percent chord. A missed shock counts 10 %.
  The paired error and the numbers of missed and false shocks are printed beside it.
- The neural field is selected only if both values are lower than those of POD + GP. In every other case, a tie included,
  POD + GP is selected. Bootstrap intervals are printed as information and do not enter the decision.
- If a control has a lower error than the selected model, the model card says so in its first section.
- Until the neural field has been trained on all folds the selection is open, and any export is marked provisional.

## 6. Uncertainty

Band factors come from the out-of-fold residuals of the selected model (`m6sur.conformal.calibrate`, floor 0.005, levels 68.27, 90
and 95 %). Coverage on the test sets is reported as counts next to the nominal level. It covers the error of the surrogate against
our CFD on grid g2 and nothing else.

## 7. Opening the test sets

- Two sets: `tunnel` (30 public runs) and `hidden` (12 runs). Each is opened once, and may be opened at a different time.
- Before the opening all models are fitted and stored, and the selected model and its calibration are fixed. `LOCK.json` then
  records time, hash of the code, hash of the training data, hash of the test data and hash of the model.
- The opening scores a fixed list: the selected model, the other candidates, the controls and the learning-curve models. Nothing
  is chosen from these scores.
- A second opening is refused unless a reason is given. It is added to `LOCK.json` and printed in the model card.
- Of the hidden set only aggregate values leave the machine: over all accepted runs, over those inside the training hull and over
  those outside it (two points, named in `campaign/PLAN.md`). No value of a single run, no condition, no field, no figure.

## 8. Learning curve

Sizes 10, 20, 30 and all accepted training runs. A subset is the first n accepted points in the order of
`campaign/design_train.csv`, so the subsets are nested. The curve is computed twice: in cross-validation (where a fit has at most
nine tenths of the runs) and on the test sets at the opening.

## 9. What is reported

- Cp RMSE: whole wing; upper and lower side; x/c below 0.10, 0.10 to 0.70, above 0.70; eta below 0.50, 0.50 to 0.95, above 0.95;
  within 0.05 chord of a shock at the seven stations. All, interior and edge runs separately.
- Shock position per station. CL, CD in counts and CMy: mean and largest error, coverage counts.
- The worst run beside every mean (named for the public sets).

## Changes

- 2026-12-24T02:37:27Z. Two clarifications. No test set has been opened. The program has been tried on external runs and, with the fast models only,
  in cross-validation on 24 finished training runs.
  - Section 8: in cross-validation the learning curve is computed for the fast models only. The neural field would need 90 more
    trainings for it (10 folds, 3 sizes, 3 members); its learning curve is computed on the test sets.
  - Sections 7 and 9: for the hidden set no largest error is given, because that is the value of a single run.
- 2026-12-24T07:53:23Z. After an independent check of the program. No test set has been opened. Sections 1 to 6, 8 and 9 are unchanged, and so are all limits,
  folds and settings.
  - Correction. The entry above names the fast models only. After it, between 03:14 and 03:57 UTC, the whole program ran in a dry run on 24 finished
    training runs with the settings of the real run (jobs `sur_m6_dry2` and `sur_m6_dry3`, 39 neural networks). Two other training points stood in for the
    tunnel tests, 12 external runs for the hidden set. In cross-validation the neural field had a Cp RMSE of 0.0327 and a shock-position error of
    1.65 % chord, POD + Gaussian process 0.0525 and 3.14 %. The network settings are of 2026-12-23T22:39:44Z and were not changed afterwards.
  - Section 7, the two points outside the envelope. Their conditions stood in `campaign/PLAN.md` from 2026-12-23T07:49Z to 2026-12-24T07:30Z, while the
    surrogate was built. They are withheld there now. These two points count as announced, not as hidden, and the model card says so. The other
    ten were drawn with a private seed.
  - Section 7, shock values. Not every run has a shock. If the shock values of the hidden set inside or outside the hull would be those of one run, they are left
    out in both groups. Otherwise the promise "no value of a single run" would be broken.
  - Section 7, `LOCK.json`. It also records a hash of the scoring code and one of the network code. If one of the two changes after an opening, the
    program stops until the old code is back or the set is opened again with a reason. Before an opening, changed network code means that all
    networks are trained again.
- 2026-12-24T08:09:02Z. No test set has been opened. Section 9 reports two more numbers beside the coverage of each band: the share held on the steepest 5 % of the
  wing area and the share held within 0.05 chord of a shock. Reason: a separate check of the neural field on external runs showed that a band which holds its
  level on average over the wing holds far less near shocks, and a reader would not see that from the average. The numbers are reported only. They change no band,
  no limit and no selection. For the hidden set the value near shocks is given for all runs together, and only if at least two of them have a shock.
- 2026-12-24T15:54:40Z. After the hidden set was opened (2026-12-24T12:43Z); no limit, model or score is changed. Section 3 said that for hidden runs only the number left out is
  given. The model card and `campaign/PLAN.md` also say why the two runs were left out: neither settled within the limits of section 1. Reason: a reader has to see that the
  convergence rule left them out, and not their error. Their conditions and values stay private.

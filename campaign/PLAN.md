# Simulation campaign plan

Written 2026-12-23 before any production run. Conventions: `docs/plan/SPEC.md`.
Targets: `docs/plan/validation_plan.md`. Benchmark needs: a design note that is not public.

## 1. What limits the plan

One 8-core machine that is memory-bound (8 cores are about 3 times one core). Measured on the shipped HiSA M6 example:
0.64 s per iteration on 295k cells with 8 cores, 8.3 s on 2.36 M cells. Rough cost per case on 8 cores, to be replaced
by measured times: g1 5 min, g2 12 to 25 min, g3 1.5 h, g4 6 h.
About 30 hours of machine time remain. The list below is in priority order and is cut from the bottom.

## 2. Blocks, in order

| Block | Cases | Purpose | Est. 8-core hours |
|---|---|---|---|
| A | NASA numerical case on g1, g2, g3 with HiSA; g1, g2 with SU2 | grid convergence, code-to-code (targets V2 to V6) | 3 |
| B | Test 2308 at tunnel conditions on g3 and g2 | validation anchor (A1 to A4) and sweep-grid error | 2 |
| C | Sweep on g2: 40 training points | dataset and surrogate | 8 to 12 |
| D | Hidden points on g2: 12 | surrogate test set and benchmark task 3 (never published) | 2.5 |
| E | Tunnel conditions on g2: all 30 tests, the M 0.84 group first | validation across the envelope, app presets | 5 |
| F | M6-S35 wing: c1 on t1, t2, t3, r1 with HiSA and t3 with SU2; c2 and c3 on t1, t2, t3 | benchmark tasks 1 and 2 | 4.5 |
| G | Wrong-analysis runs for task 1 on t3 (first order, slip wall, wrong Reynolds number, alternative scheme) | grader calibration | 2 |
| H | SU2 on g3 at the NASA case | second-solver check at 1 M cells (V5) | 2 |
| I | g4 with HiSA at the NASA case | fourth grid for V2 | 6 |
| J | Grid ladder g1, g3 at two more corners; input sensitivity (Mach, alpha) at the anchor on g2; scenario runs | V7, u_input, scenarios | 4 |

If a second machine is approved it takes I, F, G and the benchmark agent trials.

Change to the pre-registered grid study if block I cannot be run: V2 asks for four grids. In that case a coarser fourth
grid `g0` (nr 10, 90,000 cells, same family) is run instead and the report says so: four grids g0 to g3, with g4 listed
as not run. This change is recorded here before any M6 result exists.

## 3. Sweep design (blocks C and D)

- Envelope: Mach 0.70 to 0.92, alpha 0 to 6 deg (widened, see section 5). Tunnel conditions: Re 11.72e6 on 0.64607 m, T 300 K.
- Training points: a scrambled Sobol sequence (seed 2308) in the rectangle, used in order, so that any prefix is
  space-filling. First 8 points are replaced by the four corners and four edge mid-points so the hull is covered early.
  Run in batches of eight; inside a batch the order follows nearest neighbours and each run starts from the nearest
  finished solution.
- Hidden points: ten more from an independent Sobol stream (seed 2565), kept at least 0.012 in Mach or 0.35 deg in alpha
  from every training point, plus two outside the envelope [conditions withheld here since 24 December; the full text is kept with the hidden points]. Their fields stay on the VM
  under `~/m6/bench/hidden/`; only a salted hash is published.
- A case enters the dataset only if it passes the convergence rule. Cases that limit-cycle or fail are listed in the
  dataset card with the reason. If the high-Mach, high-alpha corner does not converge, the stated envelope of the
  surrogate shrinks accordingly; nothing is tuned to rescue it.
- Tunnel-condition runs (block E) are never used for training or tuning.

## 4. Records

Every finished case is post-processed at once into `data/cases/<case_id>/` (SPEC 8.1) by `m6lab`, and one row is added
to `campaign/cases.csv`: case_id, block, grid, mach, alpha, start, status, iterations, wall time, cores, CL, CD, CMy,
window ranges, y+ mean and max, notes. Failed runs keep their row.

## 5. Amendments, each with its time (an entry written after the runs it concerns says so)

- 2026-12-23, before any production run. **Hidden points:** the hidden Sobol stream does not use the public seed 2565.
  Its seed is derived from a private salt that exists only on the project machines (`~/m6/bench/hidden/salt.txt`), so
  the hidden conditions cannot be regenerated from this repository. The rule is otherwise unchanged and is coded in
  `campaign/make_design.py`; hidden points also keep the minimum distance from each other. The salted hash of the
  hidden design is in `campaign/design_hidden.sha256`. The training design is `campaign/design_train.csv`.
- 2026-12-23, before any production run. **Second machine:** a second 8-core machine (`m6-cfd-2`, spot) was
  started at 14:27 IST. As planned in section 2 it takes blocks I, F and G and the benchmark agent trials. Its grids are
  rebuilt there with `cfd/mesh/make_grids.sh` and must match the first machine's files by sha256 before use.
- 2026-12-23, before any production run. **Who runs what** (replaces the sentence under the table in section 2; the
  blocks and their content are unchanged). Machine 1: A, B, I, then D and E. Machine 2: F, then C, J (input
  sensitivity first), G, H. Reason: the grid study stays on one machine (g4 starts from the g3 solution), the benchmark
  references (F) come early because the benchmark tasks wait for them, and the two lists are about equally long.
  Order inside each machine is set by the `priority` column of `campaign/cases.csv` and may be changed while the
  campaign runs; any change of content (conditions, grids, targets) would be recorded here first.
- 2026-12-23. **Early trial runs:** two runs called `early` (NASA case on g2 and g3, development settings, 3 cores) were
  started on machine 2 at 14:44 IST to measure cost and convergence before the solver settings are final. They are
  development runs. They are used as results only if their settings turn out identical to the final ones.
- 2026-12-23, 19:17 IST. **Solver settings frozen** (written down at 19:18 IST, one minute after the first production job
  started). All HiSA production runs use a read-only copy of `cfd/hisa` on each machine (`~/m6/frozen/hisa_v1`). Its
  fingerprint is the sha256 of the sorted `sha256sum` list of its files:
  `9e4533aef5041bac33dd696efcf278704d64a3ebc93ae0bcf59a5cc6c26b6003`, the same on both machines. Basis: variants of the
  limiter, the turbulence scheme, the non-orthogonal correction and the pseudo-time step on g1 changed CL by at most
  0.3 % and CD by about 0.3 count, so none of these choices decides a result. The settings were chosen before any
  comparison with tunnel pressures.
- 2026-12-23, 19:17 IST. **The two early trial runs become results.** Their case maker, templates and run script are
  identical to the frozen copy (the only later change is in how `monitor.py` labels a crashed run). g2 had converged. g3
  stopped at its time limit with a CL range of 0.137 % against the required 0.1 %, so it is continued until it meets the
  rule. Both are recorded with a cold start.
- 2026-12-23, 19:17 IST. **Two cases at a time, new split** (content unchanged). Memory bandwidth limits the machines: two
  cases on 3 cores each processed 475,000 cells per second together, one 8-core case 280,000 to 460,000. So each machine
  now runs two cases side by side on 4 cores each. Machine 2: A, B, I, C, F. Machine 1: D, E, J, G, H. The grid study
  (A, B, I) stays on one machine.
- 2026-12-23, 19:22 IST, before any run of the sweep. **Training range widened to cover the tunnel tests.** 10 of the 30
  tunnel conditions lie just outside Mach 0.70 to 0.92, alpha 0 to 6 deg (up to Mach 0.9298 and alpha 6.09), so the
  surrogate would have had to extrapolate there. Six of the eight hull points move outwards: the hull is now the rectangle
  Mach 0.695 to 0.93, alpha 0 to 6.1 deg. The 32 Sobol training points and all 12 hidden points are unchanged (the hidden
  file was regenerated and has the same salted hash), and the two "outside" points are still outside. Ladder corner 1 of
  block J moves with its hull point to Mach 0.695, alpha 0. The design script contains both hulls.
- 2026-12-23, 19:34 IST, before any run of the sweep. **The sweep is shared between the machines** (content unchanged).
  Training points 1 to 12 of `design_train.csv` (the eight hull points and the first four Sobol points) run on machine 2
  after block F, points 13 to 40 on machine 1, followed there by the 29 other tunnel tests (block E). All start from the
  same converged solution, test 2308 on g2, which is computed once on machine 2 and copied to machine 1.
- 2026-12-23, 19:42 IST, before any run it concerns. **Mapped starts go by grid index.** A case on a finer grid no longer
  starts through OpenFOAM's `mapFields` (20 minutes for g1 to g2, and that run diverged) but through
  `campaign/index_map.py`: every wing grid is one block with the same proportions, so a cell takes its start value from the
  same relative position (around, along the span, layer). Checked on five grid pairs: wall distances inside the boundary
  layer agree within 2 % (median). Tested g1 to g2: lift at the first iteration within 1.4 % of the source, no breakdown.
  If a mapped run breaks down it is repeated with a cold start. The start changes the path to the steady state, not the
  steady state; the convergence rule is the same.
- 2026-12-23, 19:52 IST, before any run it concerns. **Faster pseudo-time stepping, decided by a test.** A warm-started run
  settles at a CFL number near 14, because the ramp is 0.1 times the drop of the residual. Test 2308 on g2 is repeated from
  the same start with a ramp of 1.0 (variant cflA) and of 0.3 (cflB) and a limit of 50 instead of 20. Rule, fixed before the
  results: a variant passes if it converges by the usual rule and agrees with the finished run within 0.1 % in CL, 0.5 count
  in CD and 0.2 % in CMy. The passing variant with the fewest iterations is used for every HiSA case not yet started
  (blocks C, D, E, F, G, I, J) if it needs at most 900 iterations (finished run: 1050). Otherwise nothing changes. A case
  that breaks down is repeated with a cold start and the frozen settings. The step size changes the path to the steady
  state, not the equations that are solved; `campaign/cfl_decide.py` applies the rule.
- 2026-12-23, 21:08 IST. **Result of the pseudo-time test: ramp 1.0, limit 50.** Against the finished run (1050 iterations) the
  variant with ramp 1.0 needed 850 iterations and differs by -0.039 % in CL, -0.04 count in CD and -0.058 % in CMy; ramp 0.3
  needed 900 and differs by -0.026 %, -0.02 count and -0.040 %. Both pass, ramp 1.0 needs the fewest iterations. Applied at
  21:07 IST to 91 rows of the lane tables on both machines. Cases started before that keep the frozen ramp (each case
  records its own settings in `conditions.json`).
- 2026-12-24, 01:25 IST. **Sweep shared by Mach number.** The training points still to run are split so that each case finds a
  close finished solution to start from: Mach below about 0.80 and all hidden points on machine 1, the others on machine 2.
  Training and hidden points come before the tunnel tests (block E) on all four lanes, because surrogate, app and one
  benchmark task wait for them. Block E follows: the eight tests near Mach 0.70 on machine 1, the other 21 on machine 2. Same
  frozen solver and same processor type on both machines, so the split does not enter the results.
- 2026-12-24, 01:25 IST. **NASA case on g4 will be continued.** It met the stopping rule after 750 iterations (CL 0.27085, CD
  0.017352, CMy -0.19203), but CD still creeps upwards: 0.58, 0.44, 0.30 and 0.24 counts in the last four blocks of 75
  iterations, which extrapolates to about 0.7 counts still to come. That is not small against target V6 (iterative error at most
  a tenth of the grid error). The run is therefore continued, after the training points, until the extrapolated remaining drift
  is below 0.1 count or 1500 further iterations are done. For the grid study the iterative uncertainty of every grid is the
  larger of the window estimate and the extrapolated remaining drift. Written before the continued result exists.
- 2026-12-24, 07:51 IST, before any run of block J. **The second ladder corner gets its g2 run.** Target V7 asks for the
  uncertainty of the sweep grid g2, but the ladder at Mach 0.88, alpha 4 had runs on g1 and g3 only, so it could never give one.
  `hisa_g2_m08800_a0400_swp` is added (note "grid ladder, corner 2", tunnel Reynolds number). It is not a training point and does
  not enter the dataset. The g3 run of this corner starts from it.
- 2026-12-24, 07:51 IST. **Hidden points on both machines.** Machine 2 is about a third faster per case, because fewer jobs of the
  build teams run there. Six of the 12 hidden points move to it (those whose nearest training point is there), so that training
  and hidden points finish together. The private table goes from one machine to the other through a pipe; nothing of it is stored
  or shown on the way. Same frozen solver, same processor type.
- 2026-12-24, 07:51 IST. **Lanes read a shared list.** Both lanes of a machine take their next case from one list
  (`campaign/laneq.py`), so that no lane stands idle and the order can change while they run. Case maker, run script and choice
  of the start stay those of `campaign/prelane.py`.
- 2026-12-24, 08:10 IST, before any SU2 run on g3. **SU2 set-up frozen.** All SU2 production runs use a read-only copy of `cfd/su2` on
  each machine (`~/m6/frozen/su2_v1`, fingerprint `19af32c7db8ee44394aaf22e38c3adc5d22a70caa2f143f9ed62652352b46e2a`, made like that of
  HiSA). The limiter stays Van Albada. It was chosen on g1 before the HiSA runs of this case had ended. Since then a second
  limiter (Venkatakrishnan-Wang) was run on g1 and g2; it raises CD by 14.9 and 8.2 counts and lowers CL by 2.3 and 1.4 %. The limiter
  is not changed because of that, although the expected difference to HiSA on g3 (SU2 8 to 12 counts lower) would miss the limit of
  8 counts of target V5 and the other limiter might meet it. This spread is quoted beside every comparison of the two codes.
- 2026-12-24, 08:10 IST, before any SU2 run on g3. **Which SU2 runs count for V5.** The stopping rule of the SU2 scripts asks for a CD
  range of 0.1 count, five times tighter than that of the HiSA runs. A run counts if it ends `converged`, or if it ends as
  `limit_cycle` and its ranges over the last window meet the limits of the HiSA runs (CL 0.1 %, CD 0.5 count, CMy 0.5 %). In the second
  case the mean over the window is used, and half the range enters the iterative uncertainty.
- 2026-12-24, 08:49 IST, before the runs it concerns. **Stopping rule near zero lift.** The rule limits the ranges of CL and CMy to a
  percentage of their mean, which a run at zero lift can never meet: `hisa_g2_m07233_a0012_swp` met the absolute reading of
  `surrogate/m6/RULES.md` (written before any run near zero lift had finished) after about 1070 iterations and went on to 2400. From now on, for alpha below 0.5 deg and no other case, a
  run stops when CD and the residual meet their limits and at least 1200 iterations are done; the lane then checks the absolute ranges
  (CL 2.7e-4, CMy 9.5e-4, CD 0.5 count) and continues the run once if they are not met. The same reading holds in the dataset, in the
  report and in the grid ladder at alpha 0. Settings of the solver do not change. Found by the independent check of the solver notes.
- 2026-12-24, 08:50 IST. **Correction: the drag drift of the g4 run was given ten times too large, and the continuation is dropped.** The
  amendment of 01:25 IST says 0.58, 0.44, 0.30 and 0.24 counts per block of 75 iterations and 0.7 counts to come. That was a unit error. The history of
  the run gives 0.058, 0.044, 0.030 and 0.024 counts, so about 0.07 counts are still to come (0.004 % of CD), and -3e-5 in CL. The
  condition set there, less than 0.1 count to come, was therefore met already after 750 iterations, and the run is not continued.
  Found independently by the check of the solver notes and by the check of the report; computed again to confirm it. The larger of window
  estimate and remaining drift is still used as iterative uncertainty of every grid.
- 24 December 2026, 12:31 IST. **Continuing runs that do not count yet.** The lanes took `converged` and `limit_cycle` as the end of a run. The rule of the
  data set (surrogate/m6/RULES.md, section 1) also limits the iterative uncertainty, and a limit cycle does not count. From now on the lanes ask that
  one rule (`campaign/accepted.py`) and continue a g2 run that does not meet it once more, up to 4,500 s each time. At this time 37 of 40 training runs and
  8 of 12 hidden runs are finished; continued are m09300_a0000 (CL still drifting towards zero), m08349_a0565 (iterative uncertainty of CL and CMy above
  the limit) and one hidden run (limit cycle). The decision uses status, ranges and iterative uncertainty only. Correction, 13:00 IST: models had
  been trained on 24 finished runs in a dry run of the pipeline at 09:26 IST, with stand-ins for both test sets. The decision here did not use its scores.
- 24 December 2026, 13:14 IST. **Two details of the entry above.** Its count was wrong: at 12:31 IST 36 training runs were finished and one was in its second
  pass; of the 12 hidden runs 6 were finished and 2 were running. And a run that the monitor calls converged while its iterative uncertainty is still
  above the limit now goes on for at least 1,000 more iterations, because that estimate looks at the last fifth of the run. Concerned so far:
  m08569_a0543 and m08349_a0565, whose lift drifted by about 10 % over 3,000 iterations and settled late. Solver settings and limits do not change.
- 24 December 2026, 15:41 IST. **One check more: the free stream is read back from every stored solution** (`campaign/far_field.py`). Two trial runs outside this
  campaign, made for a benchmark task, had silently kept the free stream of the solution they were started from; their forces looked plausible. Our case
  maker writes the free stream anew, but nothing had proved it for the finished runs. Result: all 57 solutions stored so far (10 hidden ones included) are at their
  condition, with differences of at most 5e-7 in Mach number, 7e-6 degrees and 2e-6 in relative pressure. No run changes. `campaign/collect_runs.sh` repeats the
  check with every collection and stops if a run fails it.
- 24 December 2026, 18:15 IST. **The hidden set was opened at 18:12 IST with 10 of 12 runs.** One run ended as a limit cycle. Another was called converged after 3,850 iterations, but its iterative uncertainty was still above the limit. Three training runs
  and one hidden run in the same state had been given a third pass, and it could have had one too; the test started by itself as soon as no job was waiting. Since a set that has been opened is not changed any more (surrogate/m6/RULES.md, section 3), the run
  stays out. Nobody had looked at its error.
- 24 December 2026, 13:38 IST. **Scenario runs, block S, after the fact.** A reviewer found that in the production runs the eddy viscosity stays at its free-stream level over the first 2 to 3 % of the chord on the upper side, while SU2 on the same grid is
  turbulent from the nose. The likely cause is the frozen gradient scheme of the velocity (`cellLimited faceLeastSquares linear 0.6`): with `Gauss linear` the friction of HiSA agrees with SU2, as we had seen on the wing of the benchmark task. So the
  failure at test 2565 may come from the set-up and not from the turbulence model. Runs on g2: test 2565 with `Gauss linear` and once more with the frozen settings, both started from the attached flow of test 2563 (4.08 degrees); test 2565 with SU2 from
  the free stream; tests 2308 and 2564 with `Gauss linear`. They are labelled. None of them replaces a result, enters a target, the data set or the surrogate, and the frozen settings stay for all other runs. How they will be read, written down
  before they start: if the flow at 2565 stays attached with `Gauss linear` and with SU2 and separates with the frozen settings, the failure comes from the set-up; if it separates in all three, from the model or from the steady method; if the frozen
  settings stay attached from the attached start, the solution at this condition depends on the start; anything else is reported as it is.
- 24 December 2026, 13:38 IST. **Expectation for tests 2541 and 2542** (Mach 0.70, 5.06 and 6.09 degrees), which have not started: neighbouring sweep runs separate behind the nose and are 0.09 and 0.14 away from their taps, so these two are likely
  to be poor. The validation plan had not marked them.
- 24 December 2026, 19:18 IST. **Clock time of the two entries above.** They were written at 19:08 IST. The 13:38 in them is the time in UTC.
- 24 December 2026, 19:18 IST, before any run of block S has a result (the SU2 run started at 19:17 IST, the others wait). **When a flow counts as separated in the reading of block S.** The definition is the one of `surrogate/m6/regimes.py`, which was made for the training runs: the
  skin friction points upstream on at least 5 % of the area of the upper side between 0.02 and 0.25 of the chord and 0.50 and 0.95 of the semispan. Below that the flow counts as attached there. The finished runs with the frozen settings give 0.3 %
  at test 2563, 30 % at test 2564 and 64 % at test 2565. These runs start from an attached flow or from the free stream, so one that is still on its way could look attached. The rule above is therefore applied only if the three runs of test 2565 have settled: status `converged`,
  or `limit_cycle` with forces within the ranges of the usual rule. If one of them has not settled or has broken down, the runs are shown with their state and the cause stays open. The case file of a run says which gradient scheme it really used: a run that
  breaks down is repeated without its option and is then no variant.
- 24 December 2026, 19:18 IST. **Correction: the reason given for freezing the solver settings was wrong** (entry of 23 December, 19:17 IST). It says that variants of the limiter, among others, had changed CL by at most 0.3 % and CD by about 0.3 count, so that none of
  these choices decides a result. Until then only the wall function, the convection scheme of the turbulence model, the non-orthogonal correction and the pseudo-time step had been varied. The one run with another limiter (`wVanLeerV`) had broken down
  at its start. Limiter and flux were tested after the freeze, from 20:09 IST of the same evening (`cfd/hisa/SCHEME_SENSITIVITY.md`): the limiter wMUSCL lowers CD by 18.6 counts (8.4 %) on g1 and by 9.7 counts (5.0 %) on g2, the flux HLLC by 12.6 and
  7.3 counts. On g2 this choice therefore moves the drag by as much as target V3 allows in total. The settings were not changed after these results, and they stay. The report quotes this spread beside V3.
- 24 December 2026, 19:18 IST. **Correction: what the start changes** (entry of 23 December, 19:42 IST). "The start changes the path to the steady state, not the steady state" was tested in attached flow only: at 3.06 and 4.06 degrees on g1 and at 3.06 degrees on g2. For the
  runs that separate behind the nose it is an assumption: 9 of the 40 training runs and tests 2564 and 2565, and both tests were started from the solution of a separated training run. Block S tests it for test 2565.
- 24 December 2026, 20:00 IST. **Correction: the four HiSA runs of block S were not waiting at 19:18 IST.** The entry of that time says so. The lanes had taken them from their list at 19:17 and 19:18 IST and passed them over, because the
  table which the lanes of machine 2 read does not hold these cases. None of them has started. Only the SU2 run is under way. The four have to be added to that table and to the list again. Their settings and the rule for reading them do not change.
- 24 December 2026, 20:13 IST, before any of them has started. **The four HiSA runs of block S are queued again**, since 20:12 IST. All four use the ramp of the pseudo-time step of most production runs, CFL number 1 to 50. The runs of tests 2564 and
  2565 that they are compared with used the same ramp, the one of test 2308 used 0.1 to 20. The ramp is the way to the steady state and not part of the equations; in attached flow on g1 it changed CL by at most 0.05 % and CD by at most
  0.04 counts (`cfd/hisa/SCHEME_SENSITIVITY.md`, section 2). The report names every scenario run whose ramp differs from that of the run beside it.
- 24 December 2026, 23:41 IST. **One check more: the temperature of every cell** (`campaign/far_field.py`, the script that also reads back the free stream). In a run outside this campaign, made for a benchmark task, four cells at the trailing
  edge were close to zero kelvin. Neither its forces nor its residuals showed it; it was noticed because another run that started from this solution broke down. The check calls a cell broken if it is colder than a local Mach number of 3 would make
  it. Result: none in the 65 public runs stored so far, scenario runs included, and none in the 12 hidden ones. No run changes. A few cells, most of them at the sharp trailing edge, are more than 5 % hotter than the stagnation temperature: 39 in
  the run with the most of them, out of 368,640. They are counted in `campaign/far_field.csv` and not limited. `campaign/collect_runs.sh` repeats the check with every collection and stops if a run has a broken cell.
- 25 December 2026, 01:19 IST. **What the four broken cells had done.** The run of the benchmark task was repeated from a solution without such cells. Its lift is 1.3 % lower and its pitching moment 2.3 % smaller, on a grid of 155,520
  cells. In the first run both had moved by less than 0.1 % over the last 160 of 800 iterations. So flat forces and falling residuals do not show such a fault, and the temperature check stays in place for every collection.
- 25 December 2026, 01:44 IST. **The run of test 2565 from the attached start goes on with the same settings** (`hisa_g2_m08372_a0606_scn_st`). It separated, and then its forces swing slowly, with a period of about 950 iterations. The swing gets
  smaller. Over the last 500 iterations CL moves by 0.157 % after 6,200 iterations and by 0.098 % after 6,750, CD by 0.94 and 0.65 counts; the usual rule allows 0.1 % and 0.5 counts. So it has not settled yet, and the rule of block S cannot be
  applied yet. A run gets up to three passes each time it is put on the list; this is the second time. Neither the settings nor the settling rule change. If it does not settle in these passes either, the report says so and the cause stays open.
- 25 December 2026, 02:28 IST. **Block S, the rule of 24 December applied.** The run of test 2565 with the frozen settings from the attached start has settled after 7,300 iterations, inside the usual rule, on CL 0.4186 and CD 573.5 counts. The run of the report, which had
  started from a separated flow, has 0.4185 and 573.4. The wall shear points upstream on 64.5 % of the area behind the nose in this run, on 69.3 % with `Gauss linear` and on 66.2 % with SU2. The flow separates in all three, so by the rule the failure
  comes from the model or from the steady method.
- 25 December 2026, 02:28 IST, before it has started. **One more run of block S: test 2565 on grid g3** (`hisa_g3_m08372_a0606_scn`, 958,320 cells, frozen settings, started from the separated solution on g2). The rule did not name the grid. All runs of this
  test are on g2, so they cannot exclude it as a cause. How the run will be read, with the same definition of a separated flow and the same rule for a settled run: if it separates, a grid with 2.6 times as many cells does not remove the
  separation; if it is attached, the failure comes from the grid and the statement above is withdrawn; if it has not settled when the report is closed, it is shown with its state and the grid stays an open cause. It starts from a separated flow
  because an attached start took 7,300 iterations on g2 and would take most of a day here. On g2 both starts ended in the same solution. It enters no target, no data set and no surrogate.
- 25 December 2026, 04:14 IST. **The two conditions withheld in section 3 can be found by guessing.** Older versions of this plan named them, and the hashes of those versions are public and carry no salt (`docs/plan/plans_recorded.txt`):
  whoever puts the right numbers back gets a recorded hash. They are the two points outside the envelope, which `surrogate/m6/RULES.md` calls announced and not hidden, and the hidden set has been open since 24 December. So they count as known,
  and no later task may use them as hidden conditions.
- 25 December 2026, 04:50 IST, before either has started. **Two more runs of block S with another turbulence model: SU2 with SST** (`su2_g2_m08372_a0606_scn_sst` at test 2565 and `su2_g2_m08395_a0306_scn_sst` at test 2308, grid g2,
  uniform start). Every run so far uses Spalart-Allmaras, so they cannot tell a fault of this model from a fault of the steady method. Everything except the model is as in the SU2 run of block S; `cfd/su2/sst_variant.py` holds the changed lines. How the run
  at test 2565 will be read, with the same definition of a separated flow and the same rule for a settled run: if it separates, the failure is not special to Spalart-Allmaras; if it is attached, the failure comes from that model; if it has not settled
  when the report is closed, it is shown with its state and says nothing about the model. The run at test 2308 shows how SST does where Spalart-Allmaras comes close to the tunnel; it decides nothing. No setting is tuned to a result. Neither run enters a
  target, the data set or the surrogate.
- 25 December 2026, 04:54 IST, before either has started. **The two runs with another angle of attack that `docs/plan/validation_plan.md`, section 5, had foreseen are made after all**: test 2308 with 0.3 degrees more and
  0.3 degrees less (`hisa_g2_m08395_a0336_scn_ap`, `hisa_g2_m08395_a0276_scn_am`, grid g2, frozen settings, started from the run at test 2308). 0.3 degrees is the upwash that the plan names as possible in the tunnel. The runs show how much such an
  error of the angle moves the pressure. The report gives the change of Cp and the difference from the readings of test 2308 for both. No angle is chosen from them, and they are not used to claim agreement. Together with the run with SST at the same test
  this completes the scenario runs of that section, except the grid of NASA's codes, which was marked "if time allows" there.
- 25 December 2026, 09:29 IST, before the pass has started. **A third pass for the run of test 2593** (`hisa_g2_m08868_a0607_tun`, Mach 0.89, 6.1 degrees). The monitor calls it converged after 5,350 iterations. Its loads still drift slowly to one side, so the
  iterative uncertainty is above the limit of `surrogate/m6/RULES.md`: 0.00064 in CL against 0.00060, and 0.00064 in CMy against 0.00042. Runs of the training set in the same state had got a third pass, so this one gets it too, with the same settings.
  The set of the tunnel tests has not been opened, and nobody has looked at the error of this run. If it is still above the limit after the pass, it stays out and the scores say "29 of 30".
- 25 December 2026, 10:10 IST. **Block S, the four runs added at 04:50 and 04:54 IST, read by the rules written down there.** SST at test 2565 has settled after 10,249 iterations. The wall shear points upstream on
  71.6 % of the area behind the nose, so the flow separates and the failure is not special to Spalart-Allmaras. The RMS difference from the readings is 0.289, that of the run of the report 0.286. SST at test 2308 has 0.063 against
  0.068; it decides nothing. With 0.3 degrees more and less at test 2308 the pressure at the taps changes by 0.033 and 0.034 (RMS of Cp), and the difference from the readings is 0.079 and 0.074, against 0.068 at the
  angle of the test. So an error of this size in the angle does little there.
- 25 December 2026, 10:10 IST. **Test 2593 is accepted, and the set of the tunnel tests has been opened.** The third pass ended after 6,400 iterations; its iterative uncertainty is now 0.00019 in CL and 0.00019 in CMy, below the limits of 0.00060 and 0.00042. So all 30 runs count.
  The surrogate was scored on them once, at 10:05 IST, with the network and the settings that `surrogate/m6/LOCK.json` had fixed on 24 December.
- 25 December 2026, 10:10 IST, after all tunnel runs were known. **One evaluation added: the pressure near the trailing edge of the outer wing over the angle of attack** (`analysis/validation/m6val/trailing.py`). It came from the look at test 2299, whose
  RMS of 0.113 nobody had expected. For all 30 tests the mean Cp of the upper taps from 0.85 chord on at stations 4 to 6 is compared between tunnel and simulation. The report gives the angle at which it falls below zero, the same
  angle with two other limits, and what each station alone shows. No target belongs to it, no run was made for it, and no setting was changed after it.
- 25 December 2026, 21:32 IST. **Block S, the run of test 2565 on grid g3 has not settled.** It ended after 10,650 iterations. Over the last 500 of them CL still moves by 0.13 % and CD by 1.4 counts;
  the limits are 0.1 % and 0.5 counts. In its last solution the wall shear points upstream on 76.8 % of the area behind the nose, on g2 on 64.5 %, and the RMS difference from the readings is 0.274, on g2 0.286.
  By the rule of 02:28 IST it is shown with its state, and the grid stays an open cause.

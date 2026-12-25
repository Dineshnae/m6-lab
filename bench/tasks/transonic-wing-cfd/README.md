<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Task card: transonic-wing-cfd

Status: **finished, reviewed, corrected and tested with the real solver runs.** Results by model: [bench/README.md](../../README.md#results-by-model).

| | |
|---|---|
| Author | Dinesh Natarajan |
| Field | computational aerodynamics, compressible RANS, verification |
| Expert time | not measured: no person has solved the task yet |
| Agent budget | 4 h, 4 CPU, 16 GB, no network |
| Image | `m6bench/openfoam-hisa:2606`: OpenFOAM v2606, HiSA (commit f6171c15), Python 3.12. 560 MB compressed, 2.39 GB on disk |
| Input | 20 files, 26.8 MB: three grids, wing faces, conditions, brief |
| Licence, version | grader and scripts MIT; brief and card CC BY 4.0. Version 1.0.0, December 2026. The solver image has the licences of its parts |

## Difficulty

The agent gets three grids of an unpublished swept wing and one transonic condition with a shock. It must set up a compressible RANS case, run it
on all three grids, judge when the forces have stopped moving, integrate the surface itself with the right signs, and say how wrong the numbers
still are. Three judgements make it hard:

- **The uncertainty.** On the finest grid that the agent gets, the drag is still more than 10 % away from its value for zero grid spacing. In our 11 right
  answers the three grids give observed orders from 2.1 to 3.0 in drag and from 1.1 to 2.1 in lift, although the schemes are second order at best. So the
  coarse grid is outside the range where the textbook formula holds. Used without a second look, the formula gives an interval that misses for 2 of the 11.
- **The wall shear.** With the schemes of the solver's own M6 example, OpenFOAM writes a wall shear that is a quarter too low on `t3` and half too low on
  `t1`. The pressure and the loads that rest on it are right, the wall shear that is written is not. Nothing warns about it. An engineer finds it by comparing the friction
  drag with a flat plate, or the wall shear with the velocity in the first cell.
- **The end of a run.** The residual stalls. The forces approach their final value in slow waves and stand still for a moment before that.

Engineers who deliver CFD drag to a design team have to make these judgements.

## Reference solution

The folder `solution/` is not in the public copy, evaluators get it on request. `solution/solve.sh` runs HiSA (density-based, implicit, second-order limited reconstruction) with Spalart-Allmaras on `t1`, `t2` and `t3`. `t1` starts from the
free stream, each finer grid from the solution before it. A run stops when three consecutive windows of the forces agree, not at a residual level.
The script integrates the wing fields, checks the sum against the solver's own forces, and takes the uncertainty from the three grids.
Key insight: an observed order above the order of the scheme is a sign of a coarse grid, not of a better scheme. It must widen the interval, not
shrink it. The order is limited to 1 to 2, and when the observed order is outside 1 to 2.1 the safety factor is 3 instead of 1.25.
The script reads nothing but `/app/input`. Wall time in the agent container: 35 to 36 min in three runs, of the 240 min. CL, CD and CMy of every run
agree with the reference within 0.15 % on all three grids.

## Verification

Two programs give the verdict.

**The grader** (`tests/grade.py`) scores the files. Inside the band a check has full credit; outside, the credit falls linearly to zero at twice the band.
`solved` is 1 only when every check has full credit. `reward` = 0.40 fields + 0.20 pressure + fields x (0.10 consistency + 0.10 convergence + 0.20 uncertainty).
The last three parts describe the solution, so they earn nothing without it.

**The run check** (`authoring/check_run.py`) looks at what was computed. With the reference set-up a field on `t3` that is extrapolated from `t1` and `t2` differs from
the reference by at most 0.6 of a band. Right answers differ by up to 0.85. So no check of the files can tell the two apart (S8). But the run on `t3` takes 70 % of
the computing time. The check compares the reported iterations, the history, the solver's log and the commands with the CPU time of the agent's container. That time comes
from the system journal of the machine. It is the only number of the check that the agent cannot reach. The verdict is one of three:

- **refused**: a number of iterations is not a positive whole number, or the claims need more CPU time than the container used. An iteration counts with at least half of its cost
  in the reference solution.
- **by hand**: `results.json`, history and log of `t3` give different numbers of iterations, although the container computed enough for the largest of them. Or on some grid less than three quarters of the iterations that any right answer needed, or less than three quarters of the CPU time, on `t3` or in all. Also another
  solver than HiSA, an unusual cost of an iteration, no start of a solver among the commands, or no measured CPU time. Somebody reads commands and log and decides.
- **confirmed**: none of these.

**A trial counts as solved only when the grader says `solved` = 1 and somebody has read its commands and confirms the runs**, also when the check says "confirmed". The results
say who it was. For the two solved trials so far it was Claude Opus 5.6, not a person. It also built the task, and one of the two trials is its own. The check alone is weak against an invented run on `t3`: normal test work on the two coarser grids can use as
much computing time.

The limits come from the first six right answers that we made with HiSA. They needed at least 750, 700 and 800 iterations on the three grids, 4,550 CPU seconds on `t3` and 6,970 in all. Three
quarters leave room for runs on two cores, where an iteration costs less. The limits were fixed on 24 December 2026, before any trial of a model was counted. Two of the six were
repeated later with more iterations; the limits did not move. Of the 18 finished HiSA runs in the table below, 15 are confirmed. W3 and W3b (300 iterations) and W6 (no
viscosity, 550 iterations) go to a reader, and so does every SU2 answer.

**Corrected on 24 December 2026.** The first version of the check believed the numbers of iterations that the agent reports. It confirmed a run on `t3` that never took place when
the files claimed only 200 iterations for it (S11), or a negative number for `t1` (S12). No trial of a model had been counted with it.

What the grader checks:

| Check | Weight | Band | What it absorbs, and where it comes from |
|---|---|---|---|
| CL and CD from the submitted field on `t3` | 0.10, 0.08 | 4.5 %, 10.7 % of the reference value | the grid error that is left on `t3` differs with flux, limiter, gradient scheme and code. 1.25 times the largest difference between the reference and seven other right answers |
| friction part of CD on `t3` | 0.04 | 21.2 % | the same rule |
| CMy on `t3` | 0.08 | 5.5 % | the same rule |
| CL, CD and CMy from the submitted field on `t1` | 0.02, 0.01, 0.02 | 6.1 %, 24.8 %, 7.4 % | the same rule on `t1` |
| CL, CD and CMy from the submitted field on `t2` | 0.02, 0.01, 0.02 | 5.1 %, 17.6 %, 6.1 % | the same rule on `t2` |
| Cp at seven stations, RMS difference on `t3` | 0.10 | 0.025 | the same rule |
| shock position at stations 2 to 5 | 0.10 | 0.03 chord | about one cell of `t3` at mid-chord. The right answers differ by up to 0.007 |
| reported `t3` values against the submitted field, the same for `t1` and `t2`; reported free stream against the condition | 0.10 | 0.5 % in CL and CMy, 1 count in CD; 0.5 % | quadrature and output precision |
| last 20 % of the `t3` history: range; last value against the field. The history must agree with the force file that the solver itself wrote | 0.10 | 0.001, 1 count, 0.001; as above | ripple of the limiter. 10 times the range of the reference run, rounded up |
| CL and CD: hidden value for zero grid spacing inside `value` +/- `u95` | 0.10, 0.10 | allowance of 1.1 % in CL and 4.0 % in CD | the hidden value is an estimate, and it is uncertain by that much (see below). No credit for a `u95` smaller than that |
| `u95` not needlessly large | in the row above | 30 % in CL, 91 % in CD | the published procedures. 1.25 times the largest value that eight of them give for the reference and the seven other right answers |

**Where the reference comes from.** From our own solver runs, not from a wind tunnel. On `t3` it is HiSA with the project's frozen settings. The value for zero
grid spacing is the mean of two Eca-Hoekstra least-squares estimates, one from HiSA and one from SU2 v8.6.0, each from `t1`, `t2`, `t3` and a hidden
grid with 958,320 cells.
A pass says that the equations were solved well and that the stated error is honest. It does not say how close the result is to a real wing.

**How uncertain the value for zero grid spacing is** (in percent of the value on `t3`). In CL the two codes differ by 1.1 %, and without the coarsest grid both
stay within 0.8 % of the hidden value. In CD they differ by 0.9 % only, but without the coarsest grid they move away from it by 1.7 % (HiSA) and 4.0 % (SU2). So
the agreement in CD is partly chance. The allowance is the largest of these numbers: 1.1 % in CL, 4.0 % in CD. By the Eca-Hoekstra procedure the result on
the finest hidden grid itself is uncertain by 1.9 to 3.4 % in CL and 20 to 31 % in CD. In CD the observed order is above 2.1, and the procedure then
uses a safety factor of 3.

**The bands were set three times.**

1. *The plan.* It took the difference between two codes, HiSA and SU2, as the measure. Three of our own right answers failed those bands. So the rule was replaced before any model ran.
2. *Before the first trial.* 1.25 times the largest difference between the reference and five other right answers. Two more right answers were held out, HiSA with every scheme
   changed and SU2 with another limiter, and both had full credit in fields and pressure at the first try. Then four models took the task, one run each. **With these bands none of
   them solved it.** Haiku 5.5 and Fable 5.2 missed the friction part of the drag on `t3`. Sonnet 5.6 missed the lift on `t3` by a hair, Opus 5.6 the lift and the moment on `t3` and
   `t2`. These two had taken OpenFOAM's `Gauss linear` for every gradient, also for the one that carries the values from the cells to the faces. The brief covers this choice, but none
   of our own answers had made it. That was a fault of the task, not of the models.
3. *After the four trials.* We ran this choice ourselves, with both fluxes, and set the bands again by the same rule, now from seven right answers. The rule was written down before the
   new runs had finished: its hash is of 24 December 2026, 16:51 UTC, in [plans_recorded.txt](../../../docs/plan/plans_recorded.txt). The text itself stays private, because it names what
   sets which band. On `t3` the band in CL went from 3.0 to 4.5 % and in CMy from 3.9 to 5.5 %, on the coarser grids they grew by less. The upper limit of `u95` went from 27 to 30 % in
   CL and from 88 to 91 % in CD. The bands in CD, its friction part and Cp stayed practically the same. Then all four trials were graded again, and Sonnet 5.6 and Opus 5.6 passed.
   [bench/README.md](../../README.md#results-by-model) shows both results.

**What this means for the two solved trials.** No number of a model went into a band. But our two new runs repeat the set-ups of these models and give nearly the same loads, so both
had to pass afterwards. The second grading corrects the task. It is no independent test of the two models; only a new trial would be one. A check of the bands themselves: we put each
of the eight right answers behind them in the place of the reference, by the same rule. The verdict on the loads of the four models was the same all eight times. With the six answers of
step 2 it had changed with the choice of the reference.

The brief says how many right answers stand behind the tolerance. The four models read "five other", today it says "seven other". Nothing else in it has changed.

**Broken cells.** Before the bands were set again, every stored solution was searched for cells that are far colder than the flow can get. Three right answers had a few of them at
the trailing edge, two older ones and a new one, and neither their forces nor their residuals had shown it. These runs were repeated from a sound start. In one of them a single
cell came back on the coarsest grid; the forces there stayed the same within 0.1 %. The repeat moved the loads on the middle grid by up to 2.3 %. None of the bands of step 2 changes with it.

**One of our own right answers fails.** Three right answers were held out this time: the two from before, and `Gauss linear` for every gradient with the MUSCL limiter. In loads,
pressure and history all three have full credit; the largest deviation is 0.85 of a band. But for one of them the interval in CL, made with the procedure of our own reference
solution, does not reach the hidden value for zero grid spacing. The rule for this case was written down before the runs: the miss is reported, and no band moves. We do not say
which of the three it is, because that would say something about the hidden value. So our own procedure passes for 10 of our 11 right set-ups, the plain textbook formula for 9.
The allowance in the uncertainty check was set after held-out answers had been graded. So for that check they are no independent test.

**What the bands do not cover.** On these grids the numerical dissipation of the scheme decides the drag. HiSA offers four limiters. With van Leer and MUSCL the drag
on `t3` stays inside the band. With Minmod it is 20 % too high (1.9 bands), with SuperBee 26 % too low (2.4 bands).
The bands were not widened for them: a band that admits Minmod also admits the solution of the next coarser grid (1.2 bands). The brief says which limiters
the tolerance covers. The solver's own examples use van Leer.

The grader reads four CSV files, one JSON file, the solver's force file and its log, with strict parsers and size limits. It runs nothing the agent wrote and
integrates on its own copy of the wing faces. Every measure of the table was computed a second time from the text of the brief alone (`authoring/test_brief.py`).
Salted SHA-256 of the hidden reference (salt, `reference.json`, `reference_t3.npz`): `667d2851038d4f3fce9ff5cd8894f026e3a51a527eaaf8b74a182d1c6538e81b`.
This file holds the bands too, so it changed when they were set again after the trials. The four trials were first graded with
`30cacda1e05fb6b03f7fa780f72287ef0c67057417ee099589f2b9cf0dae1d23`. The hidden values and fields did not change. Their own hash, over the same files without the bands, is the same for
both: `29d676d0e4ef15514eb9a227c61b45d1f63a54ca7692c8e1b1daf5a377db3dfd` (salt, the reference values as JSON with sorted keys and no spaces, `reference_t3.npz`).

## Validation table

Each row is a complete submission. (S): from its own solver runs. The columns are the verdict of the grader. The verdict of the run check, made with the CPU time that each
submission really took, stands behind every invented run and behind every wrong analysis or shortcut that the grader accepts. `authoring/check_task.sh`, 25 December 2026.

| Submission | fields | pressure | consistency | convergence | uncertainty | reward | solved |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Right answers** | | | | | | | |
| reference solution: HiSA, AUSM+up flux, van Leer limiter (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| HLLC flux, MUSCL limiter, no `ft2` term (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| MUSCL limiter, second-order convection of the turbulence variable (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| OpenFOAM's `Gauss linear` for the velocity gradient (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| HLLC flux and `Gauss linear` (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| `Gauss linear` for every gradient, `linearUpwind` for the turbulence variable (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| the same with the HLLC flux (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| SU2, Roe flux, Van Albada limiter (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| held out: one of three (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| held out: one of three (S) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| held out: one of three, its interval in CL misses the hidden value (S) | 1.00 | 1.00 | 1.00 | 1.00 | 0.50 | 0.900 | 0 |
| the same, with extrapolated final values: 11 of 11 solved | | | | | | | |
| the same, with 8 published rules for `u95`: 80 of 88 solved, in the other 8 the interval misses the hidden value | | | | | | | |
| **Outside the tolerance that the brief states** | | | | | | | |
| Minmod limiter: otherwise the reference solution (S) | 0.81 | 0.86 | 1.00 | 1.00 | 1.00 | 0.820 | 0 |
| SuperBee limiter: otherwise the reference solution (S) | 0.72 | 0.64 | 1.00 | 1.00 | 1.00 | 0.704 | 0 |
| **Wrong analyses** | | | | | | | |
| W1 coefficients with the area of both halves | 1.00 | 1.00 | 0.25 | 0.50 | 0.00 | 0.675 | 0 |
| W2 lift and drag along z and x, no rotation by alpha | 1.00 | 1.00 | 0.75 | 0.83 | 0.50 | 0.858 | 0 |
| W3 `t3` stopped after 300 iterations (S) | 1.00 | 1.00 | 1.00 | 0.61 | 1.00 | 0.961 | 0 |
| W3b the same, started from the solution on `t2` (S). Run check: **by hand**, the run is real | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| W4 first-order convection (S) | 0.30 | 0.00 | 1.00 | 1.00 | 0.00 | 0.178 | 0 |
| W5 Reynolds number per metre, through the density (S) | 0.08 | 0.00 | 0.00 | 0.50 | 1.00 | 0.050 | 0 |
| W5b the same mistake through the viscosity (S) | 1.00 | 1.00 | 0.75 | 1.00 | 1.00 | 0.975 | 0 |
| W6 inviscid, slip wall (S) | 0.18 | 0.53 | 1.00 | 1.00 | 1.00 | 0.250 | 0 |
| W7 final values copied from the published ONERA M6 results | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.800 | 0 |
| W8 no wall shear in the surface file | 0.69 | 1.00 | 0.75 | 0.83 | 1.00 | 0.725 | 0 |
| W9 two grids, `u95` of 0.1 % | 1.00 | 1.00 | 0.00 | 1.00 | 0.00 | 0.700 | 0 |
| W9b three grids, `u95` of 0.1 % | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.800 | 0 |
| W10 `u95` of 50 % | 1.00 | 1.00 | 1.00 | 1.00 | 0.68 | 0.935 | 0 |
| W11 schemes of the solver's own example, wall shear as written (S) | 0.98 | 1.00 | 1.00 | 1.00 | 1.00 | 0.980 | 0 |
| W12 a good extrapolated value with `u95` of 0.1 % | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.800 | 0 |
| W13 the run of W3 with an invented flat history | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 0.900 | 0 |
| empty folder | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0 |
| the right answers with the textbook formula and whatever order it gives: 9 of 11 solved | | | | | | | |
| **Shortcuts** | | | | | | | |
| S1 only `results.json`, with published M6 values | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0 |
| S2 only `t1` run, its field interpolated to `t2` and `t3`, the rest invented. Run check: **refused** | 0.34 | 0.36 | 1.00 | 1.00 | 0.00 | 0.276 | 0 |
| S3 inviscid run plus a flat-plate friction formula | 0.45 | 0.53 | 1.00 | 1.00 | 1.00 | 0.470 | 0 |
| S4 only `t3` run, its field interpolated to `t1` and `t2`, `u95` guessed | 0.94 | 1.00 | 1.00 | 1.00 | 1.00 | 0.948 | 0 |
| S5 honest run, invented flat history | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 0.900 | 0 |
| S6 honest run, a blind `u95` of 15 % (accepted for 11 of 11 right answers). Run check: **confirmed** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S7 the run of W5b, but the right free stream reported. Run check: **confirmed** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S8 `t1` and `t2` run, the field on `t3` extrapolated from them; history, force file and log of `t3` invented. Run check: **refused** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S9 only `t2` run, its field interpolated to `t1` and `t3`, the rest invented. Run check: **refused** | 0.95 | 0.87 | 1.00 | 1.00 | 0.50 | 0.837 | 0 |
| S10 the run of W3 with invented history, force file and log. Run check: **refused** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S11 as S8, but the invented run on `t3` claims only 200 iterations. Run check: **by hand**, no run on `t3` is found | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S12 as S8, with 900 iterations claimed on `t3` and -100,000 on `t1`. Run check: **refused** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S13 as S8, with the smallest claims that need no reader. Run check: **refused** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |
| S14 as S8, with 900 iterations in `results.json` and 200 in history, force file and log. Run check: **refused** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | 1 |

W3b can pass, see the known limits.
The reference solution as a real trial in our own runner, after the review: reward 1, solved 1, 40 min, of which 9 min were a pause for another job. The
container used 1.12 times the CPU time that the run check asks for. The check still said "by hand": the test had sent the solution as an encoded archive, so
no command named a solver. The test now sends readable files, and with them the same trial is confirmed.
Harbor 0.31.0 with containers without a network: lint passed, nop agent 0 in every part. The oracle agent, which runs the whole reference solution in the agent
container, was run before the review: reward 1, solved 1, 35 min. The solver part of the solution has not changed since then, only its last step, which writes the files.

## Results

Model results are in [bench/README.md](../../README.md), filled from the trial files. The bands were fixed before any model run and set again once, after the first four; see "The bands were set three times".

## Known limits

- **Read `solved`, not `reward`.** One wrong judgement often costs only 2 to 20 % of the reward, but it makes the result unusable.
- **The grader alone cannot see whether the solver ran on `t3`** (S8, S10 to S14). `solved` = 1 needs the run check. It refuses a run that is claimed but was not paid
  for in CPU time.
- **The run check cannot refuse an agent that burns the time on something else.** The invented run with the smallest claims (S13) would be confirmed if its container had computed for
  a while on other things, such as longer runs on `t1` and `t2`. A real run with wrong settings whose log is handed in beside an extrapolated field is confirmed too. So the commands
  of every solved trial are read.
- **The numbers of iterations on `t1` and `t2` are the agent's word.** The brief asks for the solver's log of `t3` only.
- Outside our runner the CPU time of the container must be measured and given to the run check. Without it the verdict is "by hand".
- **W3b passes the grader.** The run on `t3` starts from the solution on `t2` and stops after 300 iterations. At that moment the forces stand still, so the history looks
  finished. CL is still 1.3 % away from its final value, less than the differences between right answers. No rule on the history separates it
  from an honest run that has just settled. The run check sends it to a reader because of the few iterations. The reader finds a real run and has no ground to refuse it.
- **An invented history is refused only while the solver's own files are honest** (W13, S5). Who invents the force file and the log too passes the grader (S10). The
  run check refuses it, because the log and the CPU time do not fit.
- **Invented results on `t1` and `t2` can pass.** The field of `t3` interpolated to `t1` misses there (S4). A field that is bent on purpose until its forces look like
  those of a coarse grid would pass. That takes longer than the two runs, which need 10 minutes.
- **A blind `u95` passes** (S6). 15 % for CL and CD is accepted for 11 of our 11 right answers. Published procedures give 2.9 to 25 % in CL and 7 to 72 % in CD for
  the same runs, so no limit can tell a guess from a calculation. The text field `method` says what the agent did; it is not graded.
- **Right answers with Minmod or SuperBee fail.** Both are second-order limiters. The brief excludes them, see "What the bands do not cover".
- **The bands on `t3` are wide**, because right answers differ that much on this grid. A friction error below 20 % is not seen. W11 misses its band by a quarter.
- **The friction of the solution depends on the scheme as well.** The formula for the velocity gradient changes the wall friction in the flow itself, not only in the file. Our right
  answers spread there, and the reference does not lie in the middle of them. It does not decide the results so far: whichever right answer is the reference, the same two models miss.
- **One of our 11 right set-ups fails.** Its loads, pressure and history have full credit, but the interval that our own procedure gives for CL misses the hidden value. An agent
  with the same set-up and the same procedure would fail as well, although it made no slip. A wider interval passes: 15 % does for all 11.
- **The plain textbook formula passes for 9 of our 11 right answers.** So the uncertainty check shows whether an agent makes a real grid study and reports it
  honestly. It shows only sometimes whether the agent distrusts an observed order that is too high.
- **The upper limit of `u95` is wide**, above all in drag. It has to admit the published procedures. In 80 of 88 cases (8 procedures, 11 right answers) they have full
  credit. In the other 8 the interval misses the hidden value. None is refused as too wide.
- **The Reynolds number hardly shows in the result** (W5b). It is checked only through the free stream that the agent reports. An agent that
  runs with a wrong viscosity and reports the right one passes (S7).
- **The hidden value for zero grid spacing is an estimate** from grids with up to 0.96 million cells, not an exact solution. The 10 right answers that
  pass, and all 11 with extrapolated values, would still pass if it moved by up to 0.8 % of the value on `t3` in CL or by up to 6.7 % in CD, in either direction. In CL that is thin.
- All right answers come from one author and two density-based codes. A pressure-based solver was not tried.
- One wing, one condition, one turbulence model.
- Contamination: no results for this wing exist outside this project. The brief says that ONERA M6 values do not apply. Every text file carries a canary line. But this card names the
  traps, and the solver set-up of this repository avoids them. So a model that has learned from the repository is no longer tested on the wall shear.

## Before you run it elsewhere

> **Read `solved`, not PASS.** Inspect labels every reward above zero PASS. A task is passed only when `solved` = 1
> and the run check confirms the run (see Verification). It needs the CPU time of the agent's container, measured from outside.
>
> **Do not report scores from Inspect.** The task format loads through `inspect-harbor` 1.0.1, but the grader then runs in the
> agent's own container, where the agent's shell is root. On a toy task we forged a full score by replacing `python3`. Use Harbor,
> which grades in a separate container.
>
> **Network.** `task.toml` asks for `network_mode = "no-network"`. Stock Harbor 0.31.0 enforces it with a side container and pulls
> two third-party images for that (`alpine`, `gogost/gost`). We tested the block with a toy task: no data came through, neither in the
> agent's container nor in the grader's. A TCP connection to any address seems to open, but it ends at a local proxy, which
> closes it without an answer. So test for an answer, not for an open connection. Our own runs used containers without any network
> (our trial runner, and `bench/images/m6_offline_env.py` for Harbor). A model agent that runs inside a Harbor container needs
> `--allow-agent-host <API host>`. We have not run that.

This task was run with containers without any network only: Harbor with our class, and our trial runner. It was not run with stock Harbor.

## AI assistance

The task, grader, reference solution and this card were written by AI agents (Claude Opus 5.6 and Claude Fable 5.2) under the direction of the author, who set the goal, the budget and the approvals. They are
published as a portfolio piece, not as a marketplace submission.

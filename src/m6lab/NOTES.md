# NOTES: m6lab package

Written 2026-12-23, updated the same day after an independent review (last section). How to use it: README.md in this folder. All numbers below come from runs on the VM.

## What exists

- Package `src/m6lab/`, tests in `tests/`, `pyproject.toml`. Installed editable in the VM venv.
- VM folder `~/m6/runs/dev_post/`:
  - `demo.sh`, `demo/`: the pipeline test below, with a snapshot of its input in `demo/input/`.
  - `nasa_vs_2308.py`, `.txt`: NASA's own curves scored against test 2308.
  - `check_grids.py`: section cuts on the project grids g1 to g4 with a known Cp field.
  - `nparc_geometry.py`: leading-edge offset of the NPARC grid.
  - `agard_digital_two_tests.csv`: tests 2308 and 2565 in the SPEC 8.2 format (542 rows).
  - `defects/`: `defects.py` reproduces the five review findings (`before.txt`, `after.txt`); `recheck.sh`, `recheck.txt`.
  - `raw/`: copy of the NASA files, for `M6LAB_DATA`.

## Tests

`cd ~/m6/repo && OMP_NUM_THREADS=1 M6LAB_DATA=~/m6/runs/dev_post/raw python -m pytest`: 144 passed in 46 s.
74 of them belong to m6lab (`tests/test_*.py`, 16 s on the busy VM); the others are the surrogate task's.
Without the data files the two real-data tests are skipped.

Reference values reproduced: Celik Table 1 (all three columns); ITTC JBC 0.36 % and 0.67 % and KCS 9.6 % and 16.3 %,
as in vv-method.md section 11; the fact-check's RMS of CFL3D against test 2308 (0.063, 0.050 with exclusions, and all
seven sections).

## Independent force check

| Case | Quantity | Solver | m6lab |
|---|---|---|---|
| HiSA, NPARC grid, iteration 650 | CL | 0.2572559 | 0.2572551 |
| | CD | 0.01845936 | 0.01845929 |
| | CMy | -0.1791679 | -0.1791673 |
| SU2 inviscid tutorial (node data) | CL | 0.28527 | 0.28527 |
| | CD | 0.011984 | 0.011985 |

SU2 values are rescaled from its automatic area 0.758602 m2 to ours.

## Pipeline test on the NPARC grid (NOT a project result)

The benchmark folder `~/m6/runs/bench/h_oneraM6` holds no solution: those runs stopped at 60 iterations without field
output. The input is the hisa task's development run on the same grid (295k cells, 650 iterations). It was still NOT
converged (CL range 0.0065 over its last 100 iterations). No solver was run for this task.

RMS of Cp(sim) - Cp(test 2308) over 271 taps:

| Tap placement | All taps | Plan A2 set (254 taps) |
|---|---|---|
| relative to the grid's own leading edge (`--chord aligned`, used in the figure) | 0.0677 | 0.0565 |
| on our planform line (`--chord planform`, now needs `--allow-le-offset`) | 0.1469 | 0.1487 |

The placement was changed after seeing the first number, because the cuts showed the reason: the NPARC wing has the
blunt chord (root 0.80595 m) and its leading edge lies 0.0008 c (station 1) to 0.0060 c (station 7) ahead of the TMR
line. Near the nose this is worth up to 0.8 in Cp. The project grids g1 to g4 lie on the TMR line, so they use the
default `planform`; do not switch a project case to `aligned`.

## Findings the validation report must deal with

1. **NASA's finest-grid solutions miss targets A1 and A2** of validation_plan.md. Over 271 taps with our tap mapping:
   CFL3D 0.0634, FUN3D 0.0647, USM3D 0.0637 (A1 asks 0.060); A2 set 0.0556, 0.0565, 0.0558 (A2 asks 0.040). They were
   run at M 0.84 and Re 14.6e6, not at the tunnel condition. The targets stay as fixed; expect A2 to be missed.
2. **A3 at station 1 is ambiguous.** The tunnel data have two compressions of nearly equal steepness (x/c 0.08 and
   0.57, ratio 0.87). The steepest one differs between tunnel and CFD, which gives an "error" of 0.54 c for CFL3D.
   `compare_taps` therefore reports `shock_error` (literal rule), `shock_error_same_branch` and `shock_branch_switch`.
   Report all three.
3. **The A2 set still contains the nose taps, tap 11 of section 5 and the second shock of a lambda pair**, because the
   plan excludes only taps near the steepest rise and the two flagged taps. The `extended` group leaves out the nose
   taps and section 5 taps 5, 11 and 45 (experiment.verify.md); label it as an addition.

## Decisions

- Shock-region taps: the plan does not say which surface. A surface is excluded near its steepest rise only if that rise
  is a shock (Cp below critical upstream, jump at least 0.1). For test 2308 this removes 15 taps, all upper.
- Shock search range 0.05 < x/c < 0.95, dense window 0.02 c: our choices.
- `iterative_uncertainty`: the Ferziger term is used only if the history does not turn inside the window. The status
  tolerance (0.1 % of the mean) is a label, not the V6 criterion.
- HiSA cases keep the status of the run's own monitor.

## Known problems

- `compare` uses one u_num for all taps. Per-tap u_num and input sensitivities are supported in `vv.compare_taps`.
- `cmd_grid` knows U_it only for CL, CD and CMy, because the histories hold no CDp and CDv. V6 stays open for those two.
- `cmd_grid` does not check that the grids belong to one family.
- `cmd_grid` covers the integral coefficients. For Cp at taps or shock position call `vv.eca_hoekstra` directly.
- SU2 data are at nodes; `surface.npz` then holds face averages, which smear the trailing edge. Use node data for cuts.
- SU2 `history.csv` with 0-based iterations is accepted as is.
- Faces with more than four corners are refused.
- Run on g1 development solutions of HiSA and SU2, both NOT converged. Not yet run on a converged g1 to g4 solution.

## Changes after the independent review

All five findings were reproduced first with `defects.py`, then fixed. The formulas for U, p and GCI did not change.

1. `eca_hoekstra`: `reliable_order` was True for some non-monotone series (second order plus noise 6e-4: 21 of 100;
   noise 1e-3: 17 of 222; now 0). It now also needs `monotone` and sigma <= 0.3 Delta (`RELIABLE_SCATTER`, our rule,
   not part of the published method). Some monotone noisy series lose the flag too (noise 6e-4: 140 of 300, now 81).
   Both ITTC JBC series keep it (sigma/Delta 0.045 and 0.143).
2. `celik_gci` returns `status` (monotone, oscillatory, divergent, undefined) and `valid`. Never quote p or GCI when
   `valid` is False. R < -1 counts as divergent, as in vv-method.md 3.2. For unequal ratios the limit is not R = 1 but
   the existence of a power law with p > 0.
3. `compare` stops when Mach differs by more than 0.002 or alpha by more than 0.05 deg from the test. The override
   `--allow-condition-mismatch` labels the figure. The differences are always in the metrics file and the figure note.
   Reynolds number is reported but does not stop the run.
4. `grid` stops for mixed solver, model, Mach, alpha, Reynolds number, temperature or schemes, and when case.json lacks
   them. CFL, relaxation and linear-solver settings may differ. Unconverged cases are accepted, but with a warning in the
   output, the JSON and the figure title. U_it / U_h per grid is compared with 0.1 (plan V6).
5. `case` always writes `tap_alignment` with the leading-edge offset per station. With `--chord planform` it stops above
   5e-4 c, before writing anything. Largest offset: 6.4e-7 c on g1 to g4, 0.0060 c on the NPARC grid.

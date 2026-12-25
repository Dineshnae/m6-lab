# Dataset: steady RANS runs of the ONERA M6 wing over Mach number and angle of attack

Written by `surrogate/m6/make_cards.py` from the dataset folder and `results.json` (2026-12-25T16:04:16+00:00).

## In short

- 40 of 40 design points and 30 of 30 wind-tunnel conditions on one grid with 368,640 cells. Each run has the pressure
  coefficient and the wall shear stress on 3,840 wing faces, and the loads.
- Computed data, not measurements. The wind-tunnel conditions are those of AGARD AR-138; the measured pressures are not part of this folder.
- The grid is coarse for drag: at the NASA condition CD is 14.3 counts above and CL 1.34 % below the finer grid g3.
- In 14 runs the flow separates behind the leading edge, in 16 more behind the shock. These runs are less certain than the others and marked in `regimes.csv`: see "Known errors and limits".
- Not for design decisions.

## Why it was made

To train and test surrogate models of the surface pressure of a transonic wing, with a test at conditions for which wind-tunnel pressures exist.

## Files

| File | Content |
|---|---|
| `cases.csv` | One row per accepted run: condition, use, convergence, provenance. Row i belongs to row i of the arrays. |
| `loads.csv` | CL, CD, CMy and the pressure and friction parts of CD, from the solver, at the iteration of the stored fields. |
| `excluded.csv` | Runs that were left out or are not finished, with the reason. |
| `regimes.csv` | Which runs separate behind the leading edge or behind the shock (kind), the shares of reversed flow that decide it, and where the skin friction behind the nose has its minimum. |
| `cp.npy` | Pressure coefficient, float32, runs x faces. |
| `cf.npy` | Shear force on the wing per area divided by the dynamic pressure, float32, runs x faces x 3 (x, y, z). |
| `surface_mesh.npz` | points, faces (triangles padded with -1), centres, outward normals and areas of the wing faces, metres. |
| `build.json` | Counts, tolerances and the largest differences found by the checks of the build. |
| `croissant.json` | Machine-readable description (Croissant 1.1, RAI 1.0). |

Axes: x downstream from the leading edge of the root, y along the span, z up. Cp is the static pressure minus the free-stream pressure, divided by the free-stream
dynamic pressure. The shear stress points the way the wall is dragged. Loads refer to the area 0.7575 square metres of the half wing and, for CMy, to the
length 0.6497 m about the leading edge of the root.

| Column of cases.csv | Meaning |
|---|---|
| `case_id` | name of the run |
| `split` | train = design point, tunnel = wind-tunnel condition (never used for training or tuning) |
| `mach` | free-stream Mach number |
| `alpha_deg` | angle of attack, degrees |
| `re_million` | Reynolds number in millions, on the mean aerodynamic chord of the tunnel model |
| `design_order` | place in the design; any prefix covers the range |
| `test` | number of the wind-tunnel test with this condition |
| `fold` | cross-validation fold, training runs only |
| `hull_vertex` | 1 if the run is a corner of the convex hull of the training conditions |
| `in_training_hull` | 1 if a tunnel condition lies inside that hull |
| `status` | verdict of the convergence monitor |
| `accepted_by` | monitor, or absolute ranges (near zero lift, see the rules) |
| `iterations` | pseudo-time iterations |
| `residual_drop_orders` | how far the final residual lies below that of a uniform start, orders of magnitude |
| `range_CL_pct` | range of CL over the last window, percent of its mean |
| `range_CD_counts` | range of CD over the last window, counts |
| `range_CMy_pct` | range of CMy over the last window, percent of its mean |
| `U_it_CL` | iterative uncertainty of CL |
| `U_it_CD` | iterative uncertainty of CD |
| `U_it_CMy` | iterative uncertainty of CMy |
| `start_type` | warm = from a finished run, cold = from the free stream |
| `start_from` | run that gave the start solution |
| `solver_starts` | how often the solver was started for this run |
| `cfl_max` | limit of the pseudo-time CFL number |
| `y_plus_mean` | mean y+ of the wall cells, cell centre |
| `y_plus_max` | largest y+ of the wall cells, cell centre |
| `machine` | machine that computed the run |
| `template_hash` | hash of the solver settings, the same in all runs |

## How the runs were made

- **Shape.** ONERA M6 with sharp trailing edge and rounded tip, half model on a symmetry plane, in the size of the tunnel model.
- **Grid g2.** NASA TMR grid generator, 368,640 cells: 96 faces around the section, 40 along the span with the tip,
  96 layers, first node 2.37 micrometres above the wall, median growth 1.177, far field at
  100 root chords. Details in `cfd/mesh/MESH_REPORT.md`.
- **Solver.** HiSA in OpenFOAM, density based, pseudo-time stepping to a steady state. Flux AUSMPlusUp, limiter wVanLeer, convection of
  the turbulence variable `upwind phi`.
- **Turbulence.** SpalartAllmaras (ft2 on, Stilda clipped at 0.3 Omega, no negative branch), wall resolved. No transition is prescribed. An earlier version of this card said "fully turbulent".
  That is wrong for the nose: see "Known errors and limits".
- **Conditions.** Reynolds number 1.17e+07 on 0.64607 m, temperature 300 K, ratio of specific heats
  1.4. Mach number and angle of attack vary.
- **Start.** Most runs start from a finished run at a nearby condition (`start_type`, `start_from`). The start changes the path to the steady state, not the equations
  that are solved. Some runs were continued or restarted (`solver_starts`).
- **Design.** A hull of corner and edge points first, then a scrambled Sobol sequence: `campaign/PLAN.md`, `campaign/design_train.csv`. Any prefix covers the range.

## Which runs are in

A run is accepted by its convergence only, never by how well a model fits it. The rule was written before the sweep was complete: `surrogate/m6/RULES.md`.

- The solver monitor calls it converged: over the last 500 iterations CL moves by at most 0.1 %, CD by at most
  0.5 counts, CMy by at most 0.5 %.
- Below 0.5 deg the lift is close to zero and a percentage of it has no meaning. There the ranges are read as absolute values:
  0.00027 in CL and 0.00095 in CMy. Such runs are marked in `accepted_by`.
  Accepted this way: hisa_g2_m06950_a0000_swp, hisa_g2_m09300_a0000_swp, hisa_g2_m08100_a0000_swp, hisa_g2_m07233_a0012_swp, hisa_g2_m08605_a0031_swp, hisa_g2_m07417_a0042_swp, hisa_g2_m09207_a0003_tun, hisa_g2_m08840_a0003_tun, hisa_g2_m08399_a0004_tun, hisa_g2_m06998_a0004_tun, hisa_g2_m08371_a0003_tun, hisa_g2_m06977_a0006_tun.
- The iterative uncertainty is small enough:

| Coefficient | Largest iterative uncertainty accepted |
|---|---|
| CL | 0.00036, or 0.135 % of CL if that is larger |
| CD | 1.4 counts |
| CMy | 0.00024, or 0.125 % of CMy if that is larger |

What is steady are the loads. The residual levels off about two orders below that of a uniform start (1.8 to 2.3 orders, column `residual_drop_orders`). Every run starts from another solution, so its residual ends above its own first value.
The monitor accepts 3 orders or a residual that stays level. Every run here was accepted by the second part.

Runs that are not in, with the reason:

None.

They are not replaced by an average over a limit cycle, by another grid or by other settings.

## Checks of the build

The build stops if one of these fails. Largest value found in the accepted runs beside the limit:

- Same faces in the same order: largest shift of a face centre 5.5e-08 m, limit 2e-07 m.
- Loads integrated from the faces against the loads of the solver: CL 2.5e-06, limit 2e-05; CD
  4.9e-07, limit 2e-06; CMy 1.7e-06, limit
  2e-05.
- Largest Cp minus the isentropic stagnation value: -0.214, limit 0.02.
- Condition of the run equal to the design, no condition twice, no value that is not finite, the same solver settings in all runs.
- Free stream of the stored solution equal to the design, read back from the far field of every run. Most runs start from a neighbouring solution, and a leftover free
  stream would not show in the loads. Made by `campaign/far_field.py`, which is separate from the build; one row for each run in `campaign/far_field.csv`.
- No cell of a stored solution colder than a local Mach number of three would make it. A few broken cells would not show in the loads either. Same script and table. The
  other end is counted there, not limited: a few cells, most of them at the sharp trailing edge, are more than five percent hotter than the stagnation temperature.

## Known errors and limits

- **Grid.** One grid for all runs. Change of the loads with the grid:

| Condition | Grid | Cells | Status | CL | CD, counts | CMy | g2 minus this grid (CL, CD, CMy) |
|---|---|---|---|---|---|---|---|
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g0 | 90,000 | converged | 0.2535 | 247.9 | -0.1798 |  |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g1 | 155,520 | converged | 0.2594 | 220.8 | -0.1842 |  |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g2 | 368,640 | converged | 0.2664 | 194.3 | -0.1895 |  |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g3 | 958,320 | converged | 0.2700 | 180.0 | -0.1919 | -1.34 %, +14.3 counts, -1.24 % |
| NASA case, Mach 0.84, alpha 3.06 deg, Re 11.64 million | g4 | 2,430,000 | converged | 0.2709 | 173.5 | -0.1920 | -1.66 %, +20.8 counts, -1.33 % |
| Tunnel test 2308, Mach 0.8395, alpha 3.06 deg, Re 11.72 million | g2 | 368,640 | converged | 0.2658 | 193.3 | -0.1888 |  |
| Tunnel test 2308, Mach 0.8395, alpha 3.06 deg, Re 11.72 million | g3 | 958,320 | converged | 0.2694 | 179.0 | -0.1911 | -1.31 %, +14.3 counts, -1.22 % |

  Reynolds numbers refer to the length 0.64607 m. A change between grids is a difference, not a bound on the error.
  The validation report estimates the uncertainty of this grid at 3 conditions, as an interval of 95 %:

| Condition | CL on g2 | CD on g2, counts | CMy on g2 | CD on g3 minus CD on g2, counts |
|---|---|---|---|---|
| NASA case | 0.2664 ± 0.0248 (9 %) | 194 ± 97 (50 %) | -0.1895 ± 0.0180 (9 %) | -14.3 |
| Mach 0.695, alpha 0 deg | close to zero | 97 ± 103 (105 %) | close to zero | -16.1 |
| Mach 0.88, alpha 4 deg | 0.3453 ± 0.0439 (13 %) | 395 ± 48 (12 %) | -0.2645 ± 0.0480 (18 %) | +1.4 |

  So the loads of a run are values of this grid, not of the wing. That holds most of all for the drag, and its error is no constant offset: from g2 to g3 it changes by
  -16.1 to +1.4 counts, depending on the condition. Carried on to zero cell size, the errors of two conditions differ by about
  37 counts with second order and by about 64 with first order. So a difference in drag below about 40 counts between two conditions is not resolved on this grid, and a larger one may not be either.
- **Shocks** are spread over a few cells. The chordwise cell size at the shock is in the table by station in the model card.
- **Tip.** The grid at the rounded tip is strongly skewed: angles up to 85 degrees, 6.8 % of the
  internal faces severely non-orthogonal by the definition of checkMesh. The stations 0.96 and 0.99 lie next to it. Treat them with care.
- **Separated flow, behind the nose.** In 14 runs the flow over the outer wing separates behind the leading edge: 9 design points and the tunnel tests 2542 and 2564 and 2565 and 2592 and 2593. A run counts if
  the wall shear points upstream on at least 5 % of the upper surface between 2 and 25 % chord and between 0.50 and 0.95 of the semispan.
- **Separated flow, behind the shock.** In 16 more runs the flow stays attached at the nose and separates further aft, right behind the shock. A run counts as this kind if the wall shear points upstream on at least
  10 % of the upper surface over the whole chord, on the same part of the span. They have 13 to 50 %, the next run has 9 %. This limit was drawn after the results were known.

| Run that separates | Use | Mach | Alpha | Where | Reversed flow behind the nose, % of that area | Over the whole chord, % |
|---|---|---|---|---|---|---|
| hisa_g2_m06950_a0610_swp | train 3 | 0.6950 | 6.10 | behind the nose | 45 | 18 |
| hisa_g2_m08100_a0610_swp | train 6 | 0.8100 | 6.10 | behind the nose | 75 | 73 |
| hisa_g2_m08010_a0444_swp | train 9 | 0.8010 | 4.44 | behind the nose | 7 | 3 |
| hisa_g2_m08569_a0543_swp | train 11 | 0.8569 | 5.43 | behind the nose | 30 | 50 |
| hisa_g2_m07199_a0562_swp | train 21 | 0.7199 | 5.62 | behind the nose | 23 | 6 |
| hisa_g2_m07825_a0497_swp | train 25 | 0.7825 | 4.97 | behind the nose | 17 | 5 |
| hisa_g2_m09108_a0593_swp | train 31 | 0.9108 | 5.93 | behind the nose | 6 | 54 |
| hisa_g2_m08349_a0565_swp | train 35 | 0.8349 | 5.65 | behind the nose | 56 | 65 |
| hisa_g2_m07071_a0521_swp | train 37 | 0.7071 | 5.21 | behind the nose | 7 | 2 |
| hisa_g2_m06971_a0609_tun | tunnel (test 2542) | 0.6971 | 6.09 | behind the nose | 46 | 19 |
| hisa_g2_m08447_a0506_tun | tunnel (test 2564) | 0.8447 | 5.06 | behind the nose | 30 | 41 |
| hisa_g2_m08372_a0606_tun | tunnel (test 2565) | 0.8372 | 6.06 | behind the nose | 64 | 75 |
| hisa_g2_m08808_a0507_tun | tunnel (test 2592) | 0.8808 | 5.07 | behind the nose | 6 | 45 |
| hisa_g2_m08868_a0607_tun | tunnel (test 2593) | 0.8868 | 6.07 | behind the nose | 22 | 55 |
| hisa_g2_m09300_a0000_swp | train 2 | 0.9300 | 0.00 | behind the shock | 0 | 20 |
| hisa_g2_m09300_a0610_swp | train 4 | 0.9300 | 6.10 | behind the shock | 4 | 50 |
| hisa_g2_m09300_a0300_swp | train 8 | 0.9300 | 3.00 | behind the shock | 0 | 38 |
| hisa_g2_m08932_a0346_swp | train 15 | 0.8932 | 3.46 | behind the shock | 0 | 33 |
| hisa_g2_m09036_a0284_swp | train 18 | 0.9036 | 2.84 | behind the shock | 0 | 39 |
| hisa_g2_m08823_a0425_swp | train 23 | 0.8823 | 4.25 | behind the shock | 4 | 35 |
| hisa_g2_m09093_a0170_swp | train 34 | 0.9093 | 1.70 | behind the shock | 0 | 26 |
| hisa_g2_m09207_a0003_tun | tunnel (test 2296) | 0.9207 | 0.03 | behind the shock | 0 | 13 |
| hisa_g2_m09208_a0107_tun | tunnel (test 2297) | 0.9208 | 1.07 | behind the shock | 0 | 28 |
| hisa_g2_m09180_a0205_tun | tunnel (test 2298) | 0.9180 | 2.05 | behind the shock | 0 | 35 |
| hisa_g2_m09190_a0307_tun | tunnel (test 2299) | 0.9190 | 3.07 | behind the shock | 0 | 40 |
| hisa_g2_m08809_a0306_tun | tunnel (test 2304) | 0.8809 | 3.06 | behind the shock | 0 | 14 |
| hisa_g2_m09262_a0408_tun | tunnel (test 2583) | 0.9262 | 4.08 | behind the shock | 0 | 44 |
| hisa_g2_m09181_a0506_tun | tunnel (test 2584) | 0.9181 | 5.06 | behind the shock | 2 | 49 |
| hisa_g2_m09298_a0607_tun | tunnel (test 2585) | 0.9298 | 6.07 | behind the shock | 4 | 50 |
| hisa_g2_m08831_a0407_tun | tunnel (test 2591) | 0.8831 | 4.07 | behind the shock | 2 | 33 |

  Each of these solutions was computed on this grid and from one start (`start_from`):
  9 of them, the tunnel tests 2542 and 2564 and 2565 and 2592 and 2593 included, from a run that is separated itself, the other 5 from one that is not (counted for the separation behind the nose). Whether the
  start matters was tested at one condition, the tunnel test at the highest angle near the Mach number of the NASA case: from an attached flow the same settings end in the same separated solution. The section
  "Scenario runs" of the validation report shows it, and also a run of that test on the next finer grid; that run had not settled when it ended, and the flow in its last solution is separated as well. The grid studies above cover flow without this separation only.
  But at the one with the highest angle the reversed flow behind the nose grows from grid to grid, up to just below its limit, while the separated area of the whole wing shrinks, and the pressure on the outer wing moves away from the
  tunnel readings (validation report, section "All other tunnel tests"). So a run near the edge of separation can lie on the other side of it on a finer grid.
- **Nose.** With the settings of this project the boundary layer is not turbulent from the leading edge on. On the upper side it stays laminar over about the first 2.8 % of
  the chord: there the skin friction has a minimum and rises behind it, in all 56 runs that do not separate at the nose. It is not what separates the
  flow at that tunnel test: with another scheme for the gradient of the velocity and with a second solver the layer is turbulent from the first cells on, and the flow separates there as well ("Scenario runs" in the
  validation report). None of these runs is in this dataset.
- **Physics.** One turbulence model. No tunnel walls, no deformation, no unsteady flow, no model for transition.
- **Loads** have no tunnel counterpart: AR-138 has pressures only.

## Splits

- `train`: design points, in 10 folds for cross-validation. Column `fold`. `design_order` gives nested subsets.
- `tunnel`: conditions of the wind-tunnel tests. Never used for training or tuning. A user should do the same, or say so.
- 12 further points with the same settings are kept private as a hidden test.
  2 of them lie outside the envelope; their conditions stood in the project's plan while the surrogate was built.

## Uses

- Meant for: surrogate models of surface pressure and loads, active learning, uncertainty methods, teaching.
- Not meant for: design, statements about a real aircraft, ranking of turbulence models.

## Every run

| Case | Use | Mach | Alpha | Status | Iterations | Solver starts | Start | U_it CL | U_it CD | U_it CMy | CL | CD, counts | CMy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hisa_g2_m06950_a0000_swp | train 1 | 0.6950 | 0.00 | converged, absolute ranges | 1250 | 1 | warm | 1.7e-05 | 6.5e-06 | 1.2e-05 | -0.00000 | 97.4 | 0.00001 |
| hisa_g2_m09300_a0000_swp | train 2 | 0.9300 | 0.00 | converged, absolute ranges | 5000 | 4 | warm | 8.0e-05 | 2.6e-06 | 1.0e-04 | -0.00008 | 372.4 | 0.00011 |
| hisa_g2_m06950_a0610_swp | train 3 | 0.6950 | 6.10 | converged | 3250 | 2 | warm | 9.8e-05 | 1.6e-05 | 6.9e-05 | 0.42733 | 351.3 | -0.29695 |
| hisa_g2_m09300_a0610_swp | train 4 | 0.9300 | 6.10 | converged | 3250 | 2 | warm | 2.8e-04 | 3.7e-05 | 3.4e-04 | 0.40435 | 852.5 | -0.29544 |
| hisa_g2_m08100_a0000_swp | train 5 | 0.8100 | 0.00 | converged, absolute ranges | 1250 | 1 | warm | 2.5e-05 | 3.1e-06 | 2.3e-05 | 0.00005 | 98.8 | -0.00004 |
| hisa_g2_m08100_a0610_swp | train 6 | 0.8100 | 6.10 | converged | 2350 | 1 | warm | 2.0e-04 | 1.8e-05 | 2.1e-04 | 0.42216 | 531.1 | -0.29697 |
| hisa_g2_m06950_a0300_swp | train 7 | 0.6950 | 3.00 | converged | 950 | 1 | warm | 2.0e-05 | 3.9e-06 | 1.2e-05 | 0.21929 | 146.8 | -0.15566 |
| hisa_g2_m09300_a0300_swp | train 8 | 0.9300 | 3.00 | converged | 1900 | 1 | warm | 4.7e-05 | 2.8e-06 | 5.6e-05 | 0.17251 | 470.9 | -0.10169 |
| hisa_g2_m08010_a0444_swp | train 9 | 0.8010 | 4.44 | converged | 1000 | 1 | warm | 3.0e-05 | 4.7e-06 | 2.3e-05 | 0.36072 | 262.5 | -0.25008 |
| hisa_g2_m08857_a0224_swp | train 10 | 0.8857 | 2.24 | converged | 1600 | 1 | warm | 4.6e-05 | 4.5e-06 | 7.8e-05 | 0.20338 | 223.9 | -0.15737 |
| hisa_g2_m08569_a0543_swp | train 11 | 0.8569 | 5.43 | converged | 6450 | 3 | warm | 8.5e-05 | 4.9e-06 | 6.6e-05 | 0.41813 | 534.1 | -0.30523 |
| hisa_g2_m07233_a0012_swp | train 12 | 0.7233 | 0.12 | not_converged, absolute ranges | 2400 | 1 | warm | 1.4e-05 | 5.1e-06 | 9.7e-06 | 0.00905 | 97.3 | -0.00646 |
| hisa_g2_m07308_a0471_swp | train 13 | 0.7308 | 4.71 | converged | 3400 | 2 | warm | 2.2e-04 | 1.3e-05 | 2.2e-04 | 0.34848 | 242.9 | -0.24288 |
| hisa_g2_m08223_a0103_swp | train 14 | 0.8223 | 1.03 | converged | 1850 | 1 | warm | 2.9e-05 | 1.9e-06 | 2.3e-05 | 0.08539 | 107.0 | -0.06028 |
| hisa_g2_m08932_a0346_swp | train 15 | 0.8932 | 3.46 | converged | 2150 | 1 | warm | 1.2e-04 | 3.4e-06 | 1.3e-04 | 0.29028 | 361.3 | -0.22390 |
| hisa_g2_m07664_a0266_swp | train 16 | 0.7664 | 2.66 | converged | 1300 | 1 | warm | 3.6e-05 | 3.2e-06 | 3.2e-05 | 0.20553 | 143.4 | -0.14484 |
| hisa_g2_m07562_a0366_swp | train 17 | 0.7562 | 3.66 | converged | 950 | 1 | warm | 3.3e-05 | 5.1e-06 | 3.1e-05 | 0.27919 | 186.6 | -0.19563 |
| hisa_g2_m09036_a0284_swp | train 18 | 0.9036 | 2.84 | converged | 1950 | 1 | warm | 5.4e-05 | 5.5e-06 | 6.7e-05 | 0.22726 | 331.1 | -0.17370 |
| hisa_g2_m08121_a0453_swp | train 19 | 0.8121 | 4.53 | converged | 1000 | 1 | warm | 3.9e-05 | 3.6e-06 | 2.9e-05 | 0.37495 | 284.4 | -0.26110 |
| hisa_g2_m07412_a0083_swp | train 20 | 0.7412 | 0.83 | converged | 1250 | 1 | warm | 1.6e-05 | 4.1e-06 | 1.2e-05 | 0.06298 | 101.2 | -0.04473 |
| hisa_g2_m07199_a0562_swp | train 21 | 0.7199 | 5.62 | converged | 1400 | 1 | warm | 2.7e-05 | 1.2e-05 | 1.2e-05 | 0.40673 | 311.9 | -0.28138 |
| hisa_g2_m08605_a0031_swp | train 22 | 0.8605 | 0.31 | converged, absolute ranges | 2500 | 2 | warm | 1.8e-05 | 3.0e-06 | 1.1e-05 | 0.02817 | 107.7 | -0.02064 |
| hisa_g2_m08823_a0425_swp | train 23 | 0.8823 | 4.25 | converged | 2300 | 1 | warm | 8.3e-05 | 2.2e-05 | 6.2e-05 | 0.36037 | 434.7 | -0.27636 |
| hisa_g2_m08046_a0206_swp | train 24 | 0.8046 | 2.06 | converged | 1350 | 1 | warm | 3.1e-05 | 3.1e-06 | 2.5e-05 | 0.16638 | 128.6 | -0.11710 |
| hisa_g2_m07825_a0497_swp | train 25 | 0.7825 | 4.97 | converged | 1350 | 1 | warm | 5.3e-05 | 1.2e-05 | 2.2e-05 | 0.39124 | 297.1 | -0.27046 |
| hisa_g2_m08766_a0115_swp | train 26 | 0.8766 | 1.15 | converged | 1300 | 1 | warm | 2.0e-05 | 3.4e-06 | 2.0e-05 | 0.10664 | 146.6 | -0.08142 |
| hisa_g2_m08402_a0322_swp | train 27 | 0.8402 | 3.22 | converged | 950 | 1 | warm | 3.6e-05 | 2.0e-06 | 2.5e-05 | 0.27990 | 205.7 | -0.19894 |
| hisa_g2_m07126_a0252_swp | train 28 | 0.7126 | 2.52 | converged | 1650 | 1 | warm | 3.9e-05 | 5.6e-06 | 3.4e-05 | 0.18662 | 133.0 | -0.13244 |
| hisa_g2_m07467_a0393_swp | train 29 | 0.7467 | 3.93 | converged | 950 | 1 | warm | 3.9e-05 | 3.9e-06 | 4.2e-05 | 0.29654 | 198.9 | -0.20760 |
| hisa_g2_m08339_a0163_swp | train 30 | 0.8339 | 1.63 | converged | 1600 | 1 | warm | 3.4e-05 | 2.2e-06 | 2.4e-05 | 0.13837 | 121.4 | -0.09762 |
| hisa_g2_m09108_a0593_swp | train 31 | 0.9108 | 5.93 | converged | 2700 | 1 | warm | 2.4e-04 | 2.9e-05 | 2.7e-04 | 0.43436 | 763.4 | -0.33572 |
| hisa_g2_m07763_a0075_swp | train 32 | 0.7763 | 0.75 | converged | 1600 | 1 | warm | 1.9e-05 | 3.8e-06 | 1.8e-05 | 0.05876 | 101.1 | -0.04165 |
| hisa_g2_m07809_a0400_swp | train 33 | 0.7809 | 4.00 | converged | 1350 | 1 | warm | 5.6e-05 | 4.5e-06 | 5.1e-05 | 0.31454 | 215.7 | -0.21894 |
| hisa_g2_m09093_a0170_swp | train 34 | 0.9093 | 1.70 | converged | 1950 | 1 | warm | 3.6e-05 | 2.8e-06 | 3.8e-05 | 0.12653 | 280.7 | -0.09328 |
| hisa_g2_m08349_a0565_swp | train 35 | 0.8349 | 5.65 | converged | 5750 | 3 | warm | 1.6e-04 | 1.1e-05 | 1.5e-04 | 0.40221 | 504.6 | -0.28404 |
| hisa_g2_m07417_a0042_swp | train 36 | 0.7417 | 0.42 | limit_cycle, absolute ranges | 2550 | 1 | warm | 1.8e-05 | 4.6e-06 | 1.3e-05 | 0.03202 | 98.1 | -0.02279 |
| hisa_g2_m07071_a0521_swp | train 37 | 0.7071 | 5.21 | converged | 1300 | 1 | warm | 6.7e-05 | 7.8e-06 | 6.6e-05 | 0.37508 | 268.1 | -0.26086 |
| hisa_g2_m08425_a0142_swp | train 38 | 0.8425 | 1.42 | converged | 1400 | 1 | warm | 2.2e-05 | 2.0e-06 | 1.7e-05 | 0.12285 | 118.8 | -0.08715 |
| hisa_g2_m08747_a0311_swp | train 39 | 0.8747 | 3.11 | converged | 1050 | 1 | warm | 5.3e-05 | 3.9e-06 | 5.8e-05 | 0.28240 | 267.5 | -0.21345 |
| hisa_g2_m07884_a0240_swp | train 40 | 0.7884 | 2.40 | converged | 900 | 1 | warm | 2.0e-05 | 2.4e-05 | 1.4e-05 | 0.18995 | 137.4 | -0.13370 |
| hisa_g2_m09207_a0003_tun | tunnel (test 2296) | 0.9207 | 0.03 | converged, absolute ranges | 1250 | 1 | warm | 4.8e-05 | 2.8e-06 | 6.1e-05 | 0.00127 | 310.8 | -0.00038 |
| hisa_g2_m09208_a0107_tun | tunnel (test 2297) | 0.9208 | 1.07 | converged | 3150 | 2 | warm | 1.9e-05 | 2.0e-06 | 2.3e-05 | 0.05855 | 322.9 | -0.03224 |
| hisa_g2_m09180_a0205_tun | tunnel (test 2298) | 0.9180 | 2.05 | converged | 1400 | 1 | warm | 2.7e-05 | 3.2e-06 | 2.9e-05 | 0.13051 | 340.8 | -0.08576 |
| hisa_g2_m09190_a0307_tun | tunnel (test 2299) | 0.9190 | 3.07 | converged | 3550 | 2 | warm | 2.2e-05 | 2.8e-06 | 2.5e-05 | 0.20056 | 414.3 | -0.13652 |
| hisa_g2_m08840_a0003_tun | tunnel (test 2300) | 0.8840 | 0.03 | converged, absolute ranges | 1250 | 1 | warm | 2.6e-05 | 2.6e-06 | 1.9e-05 | 0.00278 | 144.0 | -0.00218 |
| hisa_g2_m08833_a0108_tun | tunnel (test 2301) | 0.8833 | 1.08 | converged | 950 | 1 | warm | 1.5e-05 | 2.9e-06 | 1.5e-05 | 0.10034 | 159.6 | -0.07806 |
| hisa_g2_m08803_a0205_tun | tunnel (test 2302) | 0.8803 | 2.05 | converged | 1300 | 1 | warm | 3.4e-05 | 3.9e-06 | 3.2e-05 | 0.18855 | 197.6 | -0.14475 |
| hisa_g2_m08809_a0306_tun | tunnel (test 2304) | 0.8809 | 3.06 | converged | 900 | 1 | warm | 4.4e-05 | 5.0e-06 | 4.1e-05 | 0.27544 | 278.4 | -0.21016 |
| hisa_g2_m08399_a0004_tun | tunnel (test 2305) | 0.8399 | 0.04 | converged, absolute ranges | 1250 | 1 | warm | 1.9e-05 | 2.4e-06 | 1.6e-05 | 0.00348 | 100.7 | -0.00248 |
| hisa_g2_m08398_a0107_tun | tunnel (test 2306) | 0.8398 | 1.07 | converged | 1600 | 1 | warm | 2.3e-05 | 1.9e-06 | 1.8e-05 | 0.09193 | 109.9 | -0.06506 |
| hisa_g2_m08386_a0206_tun | tunnel (test 2307) | 0.8386 | 2.06 | converged | 1500 | 1 | warm | 2.9e-05 | 3.2e-06 | 2.4e-05 | 0.17714 | 138.1 | -0.12538 |
| hisa_g2_m08395_a0306_tun | tunnel (test 2308) | 0.8395 | 3.06 | converged | 1050 | 1 | warm | 2.3e-05 | 2.6e-06 | 2.2e-05 | 0.26583 | 193.3 | -0.18880 |
| hisa_g2_m06998_a0004_tun | tunnel (test 2309) | 0.6998 | 0.04 | converged, absolute ranges | 1250 | 1 | warm | 1.6e-05 | 6.1e-06 | 6.8e-06 | 0.00297 | 97.3 | -0.00212 |
| hisa_g2_m07003_a0108_tun | tunnel (test 2310) | 0.7003 | 1.08 | converged | 1700 | 1 | warm | 2.6e-05 | 6.3e-06 | 2.2e-05 | 0.07944 | 103.5 | -0.05652 |
| hisa_g2_m07001_a0206_tun | tunnel (test 2311) | 0.7001 | 2.06 | converged | 1450 | 1 | warm | 3.4e-05 | 6.3e-06 | 3.3e-05 | 0.15145 | 120.4 | -0.10772 |
| hisa_g2_m06990_a0306_tun | tunnel (test 2312) | 0.6990 | 3.06 | converged | 700 | 1 | warm | 4.8e-05 | 4.6e-06 | 3.6e-05 | 0.22409 | 149.2 | -0.15894 |
| hisa_g2_m07009_a0408_tun | tunnel (test 2313) | 0.7009 | 4.08 | converged | 1250 | 1 | warm | 5.3e-05 | 4.7e-06 | 3.9e-05 | 0.29682 | 193.9 | -0.20909 |
| hisa_g2_m08371_a0003_tun | tunnel (test 2396) | 0.8371 | 0.03 | converged, absolute ranges | 1250 | 1 | warm | 1.9e-05 | 2.9e-06 | 1.6e-05 | 0.00261 | 100.5 | -0.00186 |
| hisa_g2_m07019_a0506_tun | tunnel (test 2541) | 0.7019 | 5.06 | converged | 800 | 1 | warm | 6.7e-05 | 5.5e-06 | 2.3e-04 | 0.36380 | 254.4 | -0.25366 |
| hisa_g2_m06971_a0609_tun | tunnel (test 2542) | 0.6971 | 6.09 | converged | 700 | 1 | warm | 2.5e-05 | 6.3e-06 | 2.5e-05 | 0.42691 | 352.7 | -0.29664 |
| hisa_g2_m06977_a0006_tun | tunnel (test 2551) | 0.6977 | 0.06 | converged, absolute ranges | 1250 | 1 | warm | 2.0e-05 | 6.3e-06 | 1.5e-05 | 0.00446 | 97.4 | -0.00318 |
| hisa_g2_m08359_a0408_tun | tunnel (test 2563) | 0.8359 | 4.08 | converged | 950 | 1 | warm | 4.6e-05 | 6.1e-06 | 2.7e-05 | 0.35191 | 277.0 | -0.24992 |
| hisa_g2_m08447_a0506_tun | tunnel (test 2564) | 0.8447 | 5.06 | converged | 950 | 1 | warm | 5.6e-05 | 3.7e-06 | 5.3e-05 | 0.39803 | 451.3 | -0.28732 |
| hisa_g2_m08372_a0606_tun | tunnel (test 2565) | 0.8372 | 6.06 | converged | 2000 | 1 | warm | 1.2e-04 | 1.0e-05 | 9.4e-05 | 0.41848 | 573.4 | -0.29671 |
| hisa_g2_m09262_a0408_tun | tunnel (test 2583) | 0.9262 | 4.08 | converged | 1850 | 1 | warm | 9.0e-05 | 6.9e-06 | 1.0e-04 | 0.25709 | 548.4 | -0.17206 |
| hisa_g2_m09181_a0506_tun | tunnel (test 2584) | 0.9181 | 5.06 | converged | 2450 | 1 | warm | 1.6e-04 | 1.2e-05 | 1.9e-04 | 0.35471 | 643.3 | -0.26453 |
| hisa_g2_m09298_a0607_tun | tunnel (test 2585) | 0.9298 | 6.07 | converged | 800 | 1 | warm | 2.5e-05 | 3.2e-06 | 2.9e-05 | 0.40270 | 846.9 | -0.29425 |
| hisa_g2_m08831_a0407_tun | tunnel (test 2591) | 0.8831 | 4.07 | converged | 900 | 1 | warm | 2.6e-05 | 4.4e-06 | 3.0e-05 | 0.34667 | 411.9 | -0.26593 |
| hisa_g2_m08808_a0507_tun | tunnel (test 2592) | 0.8808 | 5.07 | converged | 2050 | 1 | warm | 1.3e-04 | 5.0e-06 | 1.2e-04 | 0.42017 | 552.2 | -0.32311 |
| hisa_g2_m08868_a0607_tun | tunnel (test 2593) | 0.8868 | 6.07 | converged | 6400 | 3 | warm | 1.9e-04 | 2.4e-05 | 1.9e-04 | 0.44603 | 705.6 | -0.33632 |

U_it is the iterative uncertainty of the solver: the largest of half range, drift and Ferziger estimate.

## Author, licence, citation, AI assistance

- Author and contact: Dinesh Natarajan, MSc Aerospace Engineering (University of Salford), dn2066671@gmail.com
- Licence: CC BY 4.0
- How to cite: Dinesh Natarajan (2026). M6 Lab: a transonic wing simulated and compared with the wind tunnel, a surrogate model and an agent benchmark. Version 1.0.0. https://github.com/Dineshnae/m6-lab
- Use of AI assistance: Dinesh Natarajan set the goal, the budget and the approvals. Planning, code, simulations, checks and texts were carried out by AI agents (Claude Opus 5.6 and Claude Fable 5.2). Each main part was then given to other agents that had to refute it, and repaired. The numbers come from stored solver output and measured data, not from a language model; the scripts that make them are in this repository, except those that fill the web page and those of the private part of the benchmark.
- Updates: no updates are planned; errors are corrected when they are reported

<!-- Written by surrogate/m6/make_cards.py from the template with sha256 76c656aba4af33c0edc18608841a34221d38476a41f6f840d56461b593a839b2 -->

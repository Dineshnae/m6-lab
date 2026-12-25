# Validation report: pressure on the ONERA M6 wing, HiSA against the AR-138 wind-tunnel tests

Made on 2026-12-25 16:10 UTC by `analysis/validation/run.py`. Every number comes from `report/validation/validation.json`.

## Summary

Steady Reynolds-averaged simulations with the Spalart-Allmaras model are compared with the surface pressure measured in the wind tunnel and published in AGARD AR-138. The report also says how large the numerical error of the simulations is. All targets were fixed in the plan `docs/plan/validation_plan.md`. Its sha256 (`f789f0fce88caf305cb83dcd2ef2698f08e3903943aa9397b3f02debd992094c`) was recorded on 2026-12-23T07:21:15Z, and the file has not changed since. The next section says which runs of this wing existed by then.

| target | quantity | limit | result | status | reason or note |
|:---|:---|:---|:---|:---|:---|
| V1 | Flat plate: skin friction at x = 0.97 against the NASA TMR reference, finest grid run | within 2 % | −0.08 % | **met** | grid 273x193; largest difference from the finest-grid values of CFL3D and FUN3D; the finer grid 545x385 has no finished run and is not used |
| V2 | Grid convergence on four grids, NASA numerical case | reported with the case of the procedure that applies and its uncertainty; no clean order expected | CL: U95 2.96 % (no reliable order; fixed second order, factor 3); CD: U95 16.52 % (no reliable order; fixed second order, factor 3) | reported (no pass mark) | grids G1 to G4, as planned; U95 of the finest grid |
| V3 | CL and CD on G3 against NASA codes at about 1 M cells | CL 0.2606 to 0.2762; CD 0.01624 to 0.01864 | CL 0.2700; CD 0.01800 | **met** | CL is inside the range of NASA's codes at this size (0.2659 to 0.2708); CD is 1.4 % above the range of NASA's codes at this size (0.01709 to 0.01775); for the pressure part alone it is 8.3 % above their range, for the friction part alone it is 8.6 % below their range |
| V4 | NASA finest-grid band inside the continuum estimate ± U95 | CL 0.2692 to 0.2706; CD 0.01691 to 0.01705 | CL 0.2737 ± 0.0080; CD 0.01639 ± 0.00287 | **met** | grids G1 to G4, as planned |
| V5 | SU2 on the same G3 grid (code-to-code, not validation) | \|ΔCL\| ≤ 2 %; \|ΔCD\| ≤ 8 counts; shock within 0.02 chord at stations 2 to 5 | ΔCL −0.30 %; ΔCD −7.4 counts; shock up to 0.434 chord | **missed** | SU2 minus HiSA on the same grid; a code-to-code comparison, not validation; at station 2 the codes differ in which of two compressions is steeper; on the one that is steepest in HiSA the difference is −0.012 |
| V6 | Iterative uncertainty of every reported coefficient | U_it ≤ 0.1 U_h | largest U_it/U_h 0.098 (CL, CD, CMy; 84 cases) | partly evaluated | every value that could be checked passes (CL, CD, CMy); no iteration history is stored for CDp and CDv, so they are not evaluated |
| V7 | Numerical uncertainty of the sweep grid G2 at the anchor | U95(CL) ≤ 3 %; U95(CD) ≤ 10 % | U95(CL) 9.32 %; U95(CD) 49.83 % | **missed** | at the NASA case; 2 of 2 planned grid studies at other conditions could be evaluated on G2 |
| A1 | RMS of Cp(CFD) − Cp(tunnel), test 2308 on G3, all 271 taps | ≤ 0.060 | 0.0641 | **missed** | 271 taps |
| A2 | The same, without the shock region and the two taps flagged as suspect (5 and 45 of section 5) | ≤ 0.040 | 0.0548 | **missed** | 254 taps |
| A3 | Shock position error at stations 1 to 5 | ≤ 0.03 chord | 0.542 chord | **missed** | largest at station 1, where the rule finds the end of the pressure rise behind the nose at 0.080 chord in the readings and the compression at 0.622 chord in the simulation; compared like with like the errors are +0.000 and +0.050 chord |
| A4 | Bias, MAE, f95, area between curves, worst section | reported, no pass mark | bias +0.0055; MAE 0.0369; f95 86 %; worst section 5 | reported (no pass mark) | u_val includes the grid uncertainty and the input uncertainty |

Targets with a pass mark: 9. Met: 3. Missed: 5. Not judged, or only in part: 1. 88 of 88 records in the case folder pass the selection rules (appendix B). Appendix A lists every record, and why one does not count; runs that broke down and were repeated are listed there too. The labelled scenario runs are not among these records. A target without its runs is "not evaluated", never met. Numbers of a run that does not count are labelled "for information" wherever they appear.

## What was known when the targets were fixed

The plan says: "At this time no M6 simulation of this project had been run or post-processed; only solver timing tests on shipped examples existed." That is correct for the cases and grids of this project. But the shipped examples of both solvers contain this same wing, close to the conditions of the comparison:

| run | Mach | alpha, deg | cells | iterations | end, UTC | end, against the recorded hash of the plan | CL | CD |
|:---|---:|---:|---:|---:|:---|:---|:---|:---|
| SU2 tutorial, inviscid | 0.8395 | 3.06 | 582,752 | 145 | 2026-12-23 06:55:44 | 26 min before | 0.2849 | 0.01197 |
| HiSA example, timing test, processes: 8 | 0.8395 | 3.06 | 294,912 | 60 | 2026-12-23 07:08:25 | 13 min before | not computed | not computed |
| HiSA example, timing test, processes: 4 | 0.8395 | 3.06 | 294,912 | 60 | 2026-12-23 07:09:17 | 12 min before | not computed | not computed |
| HiSA example, timing test, processes: 1 | 0.8395 | 3.06 | 294,912 | 60 | 2026-12-23 07:11:19 | 10 min before | not computed | not computed |
| HiSA example, timing test on the refined grid, processes: 8 | 0.8395 | 3.06 | 2,359,296 | 12 | 2026-12-23 07:13:16 | 8 min before | not computed | not computed |
| HiSA example, timing test on the refined grid, processes: 4 | 0.8395 | 3.06 | 2,359,296 | 12 | 2026-12-23 07:15:46 | 5 min before | not computed | not computed |
| HiSA example, timing test on the refined grid, processes: 1 | 0.8395 | 3.06 | 2,359,296 | 12 | 2026-12-23 07:21:50 | 35 s after | not computed | not computed |
| HiSA example, run to its end | 0.8395 | 3.06 | 294,912 | 2000 | 2026-12-23 08:37:31 | 76 min after | 0.2628 | 0.01663 |

The SU2 example is an inviscid flow. It ran to its end before the plan was written, and it prints CL and CD. The HiSA examples of that time were stopped after a few iterations to measure speed; they computed no forces and stored no pressure. No run of this list was compared with the tunnel, and no number of this report comes from one of them.

The tunnel pressures and NASA's results are published and were known too. The limits of V3 and V4 are derived from NASA's values.

## Intended use

The simulations are made to build a dataset of surface pressure over Mach number and angle of attack, for training and testing surrogate models. They are not made for predicting drag to design accuracy, for buffet, or for certification work.

The comparison gives, for every pressure tap, the difference between simulation and measurement and the uncertainty of that difference. AR-138 publishes no forces. Lift, drag and pitching moment are therefore only verified: they are compared with finer grids, with the values of NASA's codes and with a second solver, never with the tunnel.

> **Comment IC-USE.** *Does this comparison support the intended use? State the range of Mach number and angle of attack in which the dataset may be used, and the limits the surrogate has to carry.*
>
> Yes, for the purpose above: the data can train surrogates and compare them. It does not say how the real wing behaves over the whole range.
> 
> - **As data of one model on one grid: the whole range**, Mach 0.695 to 0.93 and 0 to 6.1 degrees. Every run that counts has settled, and all of them share grid, schemes and turbulence model. A surrogate is scored against the same simulation, so its score does not contain the distance to the tunnel.
> - **As an estimate of the pressure in the tunnel: up to 2 degrees at every Mach number tested, up to 3 degrees at Mach 0.88, 4 degrees at Mach 0.84 and 5 degrees at Mach 0.70.** At the 20 tests of this range the RMS of Cp is 0.054 to 0.086. We drew the range after the errors were known, so that each of its tests stays below 0.09. The plan asks for more: 0.060 at the standard test, and only 4 of these 20 tests are that close. The standard test has 0.068 on the same grid; NASA's codes have 0.066 to 0.071 there on grids of about one million cells.
> - **Not beyond.** From 3 degrees near Mach 0.92, 4 degrees near Mach 0.88, 5 degrees near Mach 0.84 and 6 degrees near Mach 0.70 the simulated flow over the outer wing separates on a large scale where the readings show no sign of it yet, or a weaker one. 8 of the 10 tests there have an RMS of 0.11 to 0.29. The others, near Mach 0.92 at 4 and 5 degrees, lie just below 0.10. There the pressure near the trailing edge has fallen in the tunnel too. The table on the pressure near the trailing edge gives the angles. On the finer grid we tried, at Mach 0.88 and 4 degrees, the error was larger, not smaller.
> - **Lift, drag and moment: only with the uncertainty of V7.** They show trends of this model on this grid and are not the loads of the wing.
> 
> The surrogate has to carry three errors: its own, that of the grid and that of the turbulence model. Its band covers the first one only, because it was set on the simulations. The model card names the error of the grid beside it, and `data/dataset/regimes.csv` marks the training runs in which the flow separates, behind the nose or behind the shock.

## Model and numerics

- Solver: HiSA tag validated-v2606, commit f6171c1, built on OpenFOAM v2606 (apt 2606.0~rc2-1). Second solver: SU2 v8.6.0 linux64-mpi.
- Turbulence model: SpalartAllmaras (ft2 on, Stilda clipped at 0.3 Omega, no negative branch), wall treatment boundaryCorrectedNutLowReWallFunction. No trip is set: the model itself decides where the boundary layer becomes turbulent. In the HiSA runs the layer stays laminar over a short stretch behind the leading edge (section "Where the boundary layer becomes turbulent").
- Schemes: convective flux AUSMPlusUp, limiter wVanLeer for pressure and temperature and wVanLeer for velocity, convection of the turbulence variable upwind phi. Read from the record hisa_g3_m08400_a0306_nasa.
- Gas: air with the Sutherland law, free-stream temperature 300 K.
- Model, schemes and template of every record that counts were compared with those of the frozen solver scripts (`analysis/validation/evidence/frozen_setup.json`). Only labelled scenario runs may differ. When the settings were frozen, and which variants were tried before, is recorded in `campaign/PLAN.md` (section on amendments).
- Free stream: most runs start from the solution of a neighbouring condition, and a run that keeps the old free stream still gives plausible forces. So the free stream was read back from the far field of 85 stored solutions and compared with the design table (`campaign/far_field.py`): 85 agree. The largest difference is 6.3e−07 in Mach number, 7.0e−06 degrees in angle of attack and 1.8e−04 % in pressure.
- Every cell: a few broken cells show neither in the forces nor in the residuals. In a run outside this campaign, made for a benchmark task, four cells at the trailing edge were close to zero kelvin. Its forces were flat, yet the same run without such cells gave a lift more than one percent lower. So the script that reads back the free stream also reads the temperature of every cell of these solutions. 0 of 85 have a cell colder than a local Mach number of 3 would make it; the coldest cell of all belongs to Mach 1.8. A few cells, most of them at the sharp trailing edge, are hotter than the stagnation temperature, which this flow cannot reach: by more than 5 % in at most 39 cells of one run, and by 31 % in the worst cell.
- Reference values: area 0.757501 m², chord 0.649749 m, moment about the leading edge at the root, nose up positive.
- Geometry: the wing with a sharp trailing edge of the NASA Turbulence Modeling Resource. The wind-tunnel model has a blunt trailing edge and a chord that is 0.57 % shorter. A tap is compared at the same physical distance behind the leading edge.
- NASA numerical case: Mach 0.84, angle of attack 3.06 degrees, Reynolds number 14.6 million on the root chord.
- Tunnel tests: the measured Mach number and angle of attack of each test, Reynolds number 11.72 million on the mean aerodynamic chord for test 2308.

## Tunnel data

AR-138 gives 30 tests with 271 pressure taps in seven sections each, 8130 readings in total (`data/exp/agard_ar138_m6.csv`). 542 readings (tests 2308 and 2565) come from NASA's digital files, 7588 were transcribed from the scanned report. Each page was read twice, independently. The two readings differ in 5 values, which were settled on enlarged scans. For the two tests that also exist as digital files, 0 of 542 transcribed values are wrong. 245 values are hard to read in print although both readings agree; they are used. The sha256 of the table was recorded on 2026-12-23T14:04:24Z in `docs/plan/plans_recorded.txt` and has not changed since.

AR-138 states an accuracy of ±0.02 in Cp at Mach 0.84 and gives no confidence level. 2 taps of section 5 (tap 5 and tap 45) repeat the readings of their neighbours in every test. They are flagged as suspect, kept in A1 and left out of A2, as the plan says.

## Grids

| grid | cells | faces around section x along span | first cell height, µm | estimated y+ at the cell centre | growth from the wall | largest non-orthogonality, deg | faces over 70 deg, % of internal faces |
|:---|---:|:---|---:|---:|---:|---:|---:|
| G0 | 90,000 | 60 x 25 | 3.99 | 1.26 | 1.30 | 86.6 | 6.7 |
| G1 | 155,520 | 72 x 30 | 3.25 | 1.03 | 1.24 | 86.1 | 6.7 |
| G2 | 368,640 | 96 x 40 | 2.37 | 0.75 | 1.18 | 84.9 | 6.8 |
| G3 | 958,320 | 132 x 55 | 1.69 | 0.53 | 1.13 | 83.1 | 6.8 |
| G4 | 2,430,000 | 180 x 75 | 1.22 | 0.38 | 1.09 | 82.6 | 6.8 |

y+ is estimated from a flat-plate formula at the NASA case; the values of the runs are in the next section. The first grid point lies at twice the height of the cell centre. The grids come from NASA's public generator with one set of parameters and are geometrically similar. They are not NASA's own grid levels.

On G2, 6.8 % of the internal faces are more than 70 degrees non-orthogonal, nearly all of them at the rounded tip (`cfd/mesh/MESH_REPORT.md`). The share does not fall with refinement. Stations 6 and 7 lie next to this region.

## Verification

### Flat plate (V1)

On the finest grid run (273x193), the largest difference of the skin friction at x = 0.97 from the finest-grid values of NASA's codes CFL3D and FUN3D is −0.08 %. The limit is 2 %. The plate runs use the schemes and turbulence settings of the wing runs. 8 settings of the result file are equal to those of the frozen set-up. The two files with all schemes and with the turbulence model have the same sha256 in the plate case and in the frozen set-up. They differ in settings that change the path to the steady state but not the discrete equations: CFL limit 200 instead of 20. A run on a finer grid that is not finished is listed in the table and not used.

![Skin friction on the flat plate against grid size, with NASA's codes on the same grids](validation/figures/flat_plate.png)

*Skin friction on the flat plate against grid size, with NASA's codes on the same grids. Station x = 0.970 of the plate. Not shown because it is not finished: grid 545x385.*

| grid | cells | Cf at the station | difference from CFL3D, same grid, % | difference from FUN3D, same grid, % | largest difference from the finest NASA values, % | residual drop, orders | change of the drag over the last 1000 iterations, % |
|:---|---:|:---|---:|---:|---:|---:|---:|
| 545x385 | 208896 | not used |  |  |  |  | 87 |
| 273x193 | 52224 | 0.0027034 | −0.12 | −0.04 | −0.08 | 3.3 | 0.0041 |
| 137x97 | 13056 | 0.0027019 | −0.34 | −0.01 | −0.14 | 3.4 | 0.0047 |
| 69x49 | 3264 | 0.0026987 | −1.09 | +0.14 | −0.26 | 6.4 | 0.0021 |
| 35x25 | 816 | 0.0027016 | −3.36 | +1.28 | −0.15 | 6.3 | 0.0016 |

### Grid study at the NASA case (V2)

| grid | run at the NASA case | status | cells | first cell centre y+, mean | first cell centre y+, max | CL | CD | CDp | CDv | CMy |
|:---|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| G0 | hisa_g0_m08400_a0306_nasa | converged | 90,000 | 0.89 | 1.51 | 0.25349 | 0.024788 | 0.020756 | 0.004032 | −0.17983 |
| G1 | hisa_g1_m08400_a0306_nasa | converged | 155,520 | 0.74 | 1.40 | 0.25939 | 0.022083 | 0.017863 | 0.004220 | −0.18415 |
| G2 | hisa_g2_m08400_a0306_nasa | converged | 368,640 | 0.56 | 1.12 | 0.26636 | 0.019429 | 0.014901 | 0.004528 | −0.18947 |
| G3 | hisa_g3_m08400_a0306_nasa | converged | 958,320 | 0.41 | 0.82 | 0.26996 | 0.018001 | 0.013213 | 0.004788 | −0.19186 |
| G4 | hisa_g4_m08400_a0306_nasa | converged | 2,430,000 | 0.30 | 0.61 | 0.27085 | 0.017352 | 0.012405 | 0.004947 | −0.19203 |

The uncertainty rests on grids G1 to G4, as planned. With four or more grids the uncertainty U95 is the one of Eca and Hoekstra (2014). With three grids it is a grid convergence index with a bounded order. The Celik values (2008) use the finest three grids and are given for comparison, only where the three values are monotone and the formula has a solution.

| quantity | values, finest grid first | estimate at zero cell size | U95 finest grid | U95 finest grid, % | rule and safety factor | order | Celik order, finest three grids | Celik GCI, % |
|:---|:---|:---|:---|---:|:---|:---|:---|---:|
| CL | 0.27085, 0.26996, 0.26636, 0.25939 | 0.27371 | 0.00802 | 2.96 | fixed second order, factor 3 | none reliable | 4.34 | 0.14 |
| CD | 0.017352, 0.018001, 0.019429, 0.022083 | 0.016390 | 0.002867 | 16.52 | fixed second order, factor 3 | none reliable | 2.42 | 4.18 |
| CDp | 0.012405, 0.013213, 0.014901, 0.017863 | 0.011324 | 0.003227 | 26.01 | fixed second order, factor 3 | none reliable | 2.25 | 8.05 |
| CDv | 0.004947, 0.004788, 0.004528, 0.004220 | 0.005335 | 0.000493 | 9.96 | power law with fitted order, factor 1.25 | 1.16 | 1.47 | 6.98 |
| CMy | −0.19203, −0.19186, −0.18947, −0.18415 | −0.19431 | 0.00622 | 3.24 | fixed second order, factor 3 | none reliable | 8.16 | 0.01 |

The factor is the safety factor of the method. The smaller of its two values is used only if the order is plausible. With four or more grids an order is quoted only if the fit is a power law with an order between a half and two, all differences have one sign and the scatter is small. With three grids the order solves three equations for three unknowns. Nothing shows how good it is, so no claim rests on it, and the order used for the uncertainty is kept between a half and two. Where three grids give no order, the value in the column U95 is three times the range of the values. That is a precautionary bound, not a 95 % value.

All available grids together, for information:

| quantity | values, finest grid first | estimate at zero cell size | U95 finest grid | U95 finest grid, % | rule and safety factor | order | Celik order, finest three grids | Celik GCI, % |
|:---|:---|:---|:---|---:|:---|:---|:---|---:|
| CL | 0.27085, 0.26996, 0.26636, 0.25939, 0.25349 | 0.27373 | 0.00792 | 2.93 | fixed second order, factor 3 | none reliable | 4.34 | 0.14 |
| CD | 0.017352, 0.018001, 0.019429, 0.022083, 0.024788 | 0.016282 | 0.003070 | 17.69 | fixed second order, factor 3 | none reliable | 2.42 | 4.18 |
| CDp | 0.012405, 0.013213, 0.014901, 0.017863, 0.020756 | 0.011285 | 0.003283 | 26.47 | fixed second order, factor 3 | none reliable | 2.25 | 8.05 |
| CDv | 0.004947, 0.004788, 0.004528, 0.004220, 0.004032 | 0.005510 | 0.000721 | 14.57 | power law with fitted order, factor 1.25 | 0.90 | 1.47 | 6.98 |
| CMy | −0.19203, −0.19186, −0.18947, −0.18415, −0.17983 | −0.19442 | 0.00628 | 3.27 | fixed second order, factor 3 | none reliable | 8.16 | 0.01 |

Shock position on the upper surface at the seven stations. A section can have two compressions, and which one is steeper can change with the grid. The values follow the one that is steepest on the finest grid; the last column names the grids on which another one is steeper. The search covers x/c from 0.05 to 0.95, so a position at the edge of this range can lie outside it:

| station | eta | x/c, finest grid first | U95 finest grid | U95 of G3 | U95 of G2 | rule and safety factor, or reason | other compression steepest on |
|:---|---:|:---|---:|---:|---:|:---|:---|
| 1 | 0.20 | 0.058, 0.055, 0.050, 0.060 | 0.029 | 0.027 | 0.046 | fixed first order, factor 3 |  |
| 2 | 0.44 | 0.120, 0.112, 0.094, 0.060 | 0.037 | 0.066 | 0.123 | fixed second order, factor 3 | G3 (x/c 0.549), G2 (x/c 0.529) |
| 3 | 0.65 | 0.481, 0.473, 0.458, 0.453 | 0.121 | 0.154 | 0.187 | fixed first plus second order, factor 3 |  |
| 4 | 0.80 | 0.371, 0.372, 0.390, 0.394 | n/a | n/a | n/a | no shock (Cp not below critical ahead of the steepest rise) on at least one grid |  |
| 5 | 0.90 | 0.269, 0.278, 0.291, 0.265 | 0.090 | 0.086 | 0.143 | fixed first order, factor 3 |  |
| 6 | 0.96 | 0.208, 0.215, 0.205, 0.227 | 0.031 | 0.051 | 0.081 | fixed second order, factor 3 |  |
| 7 | 0.99 | 0.203, 0.196, 0.206, 0.200 | 0.033 | 0.049 | 0.047 | fixed second order, factor 3 |  |

Pressure at the taps of the tunnel tests, one estimate per tap:

| grid | RMS over the taps of U95(Cp) | median | largest | taps with an order that may be claimed |
|:---|---:|---:|---:|:---|
| G4 | 0.1254 | 0.0241 | 0.783 | 41 of 271 |
| G3 | 0.1626 | 0.0326 | 0.975 | 41 of 271 |
| G2 | 0.2123 | 0.0528 | 1.179 | 41 of 271 |
| G1 | 0.2752 | 0.0727 | 1.307 | 41 of 271 |

The runs on G2 and G3 began as trial runs, before the settings were frozen. That they count only if their settings turn out identical to the frozen ones was written down before they ended. They are identical. When this was found, the forces of both runs were known (`campaign/PLAN.md`, amendments).

![Forces and moment against grid size at the NASA case, with NASA's codes](validation/figures/grid_convergence.png)

*Forces and moment against grid size at the NASA case, with NASA's codes. N is the number of cells (for FUN3D the number of nodes). A straight line towards the left axis would mean second order.*

> **Comment IC-V2.** *Is the grid study good enough to quote the U95 of CL and CD? If no order was found, say which bound is used and why.*
>
> Yes, as a cautious bound; no order is claimed. CL, CD and CMy change in one direction from G1 to G4, but the order that three grids give is not usable: 4.3 for CL and 8.2 for CMy, where the scheme can have two at most. The least-squares method therefore falls back to a fixed second-order fit with its larger safety factor of 3. That gives 3.0 % for CL and 16.5 % for CD on G4. The last step itself is much smaller: from G3 to G4, CL rises by 0.3 % and CD falls by 3.6 %. The fall of CD is all in its pressure part (−8.1 counts, friction +1.6), and most of that part sits in the first 5 % of the chord (`cfd/hisa/SCHEME_SENSITIVITY.md`). A smaller uncertainty would need a finer fifth grid. It was not run.

### NASA's codes at a similar grid size (V3) and at zero cell size (V4)

| source | grid size | CL | CD | pressure part of CD, counts | friction part of CD, counts | CMy |
|:---|:---|:---|:---|---:|---:|---:|
| HiSA, G3 | 958,320 cells | 0.26996 | 0.018001 | 132.1 | 47.9 | −0.19186 |
| NASA, CFL3D | 1,081,344 cells | 0.26603 | 0.017352 | 118.1 | 55.4 | −0.18661 |
| NASA, FUN3D-FE | 960,225 nodes | 0.27083 | 0.017088 | 118.5 | 52.4 | −0.19169 |
| NASA, FUN3D-FV | 960,225 nodes | 0.26585 | 0.017227 | 118.1 | 54.1 | −0.18683 |
| NASA, USM3D prism/hex | 1,081,344 cells | 0.26696 | 0.017745 | 122.0 | 55.5 | −0.18779 |
| limits of V3 |  | 0.2606 to 0.2762 | 0.01624 to 0.01864 |  |  |  |

V3 judges the total drag only, and the total hides its parts. The pressure part is 132.1 counts, 10.1 counts (8.3 %) above the range of NASA's codes; the friction part is 47.9 counts, 4.5 counts (8.6 %) below the range of NASA's codes. In the total these two differences partly cancel. With the margin of V3 (5 %) on each part, neither part would be within the limit.

NASA notes that its run with FUN3D-FV used slightly wrong inputs (Reynolds number, temperature and reference area). This run sets the lower end of NASA's range of CL. Without it the verdict of V3 is the same.

The drag of HiSA depends on its schemes too. With another limiter or another flux it is 7.3 to 18.6 counts lower on the two coarser grids. Both changes move it towards the values of NASA's codes. These runs were made after the settings had been frozen, and the settings stayed (`cfd/hisa/SCHEME_SENSITIVITY.md`). A run that is not converged gives the size of a change, not its last digit:

| grid | changed scheme | end of the run | iterations | CL, change in % | CD, change in counts | CD, change in % | pressure part, counts | friction part, counts |
|:---|:---|:---|---:|---:|---:|---:|---:|---:|
| G1 | limiter wMUSCL | not converged | 750 | +1.19 | −18.6 | −8.4 | −19.2 | +0.7 |
| G1 | flux HLLC | converged | 700 | −0.38 | −12.6 | −5.7 | −13.2 | +0.6 |
| G2 | limiter wMUSCL | not converged | 350 | +0.69 | −9.7 | −5.0 | −10.0 | +0.3 |
| G2 | flux HLLC | not converged | 350 | −0.30 | −7.3 | −3.7 | −7.6 | +0.3 |

V4 asks whether the band of NASA's finest grids lies inside the interval of the HiSA grids at zero cell size. The band is the one that NASA's paper prints (Diskin and others, see References). NASA's public data file does not hold every run of that paper, so its lowest values are a little higher.

| quantity | band of NASA's finest grids | estimate at zero cell size | U95 of the finest grid | interval | band inside | value on the finest grid | interval around it | band inside that interval |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|
| CL | 0.2692 to 0.2706 | 0.2737 | 0.0080 | 0.2657 to 0.2817 | yes | 0.2709 | 0.2628 to 0.2789 | yes |
| CD | 0.01691 to 0.01705 | 0.01639 | 0.00287 | 0.01352 to 0.01926 | yes | 0.01735 | 0.01449 to 0.02022 | yes |

The wider the interval, the easier this target is met. The U95 of the finest grid is 3.0 % of CL and 16.5 % of CD.

> **Comment IC-V4.** *The target reads the interval around the extrapolated value. If the interval around the finest grid gives another verdict, say which one you rely on and why.*
>
> Both readings give the same verdict. We rely on the interval around the finest grid, because the value at zero cell size rests on an assumed order. For drag the target says little: an interval of ±17 % also holds values that are clearly wrong. The direct comparison says more: on G4, CL is 0.1 % above the top of NASA's band and CD 1.8 % above it, with 2.4 million cells against 61 to 363 million (the top of the band is USM3D on 363 million tetrahedra).

### Second solver on the same grid (V5)

| grid | quantity | HiSA | SU2 | SU2 minus HiSA | SU2 minus HiSA, % | iterative uncertainty, HiSA | iterative uncertainty, SU2 | note |
|:---|:---|---:|---:|---:|---:|---:|---:|:---|
| G1 | CL | 0.25939 | 0.26087 | +0.00148 | +0.57 | 1.1e−04 | 3.2e−05 | +0.56 % with the forces that the solvers print themselves |
| G1 | CD | 0.02208 | 0.01894 | −0.00314 | −14.24 | 9.3e−06 | 5.0e−06 | −13.99 % with the forces that the solvers print themselves |
| G1 | CDp | 0.01786 | 0.01385 | −0.00401 | −22.46 | n/a | n/a |  |
| G1 | CDv | 0.00422 | 0.00509 | +0.00087 | +20.56 | n/a | n/a |  |
| G1 | CMy | −0.18415 | −0.18294 | +0.00121 | −0.66 | 1.2e−04 | 3.4e−05 | −0.68 % with the forces that the solvers print themselves |
| G1 | shock x/c, station 1 | 0.060 | 0.051 | −0.009 |  |  |  |  |
| G1 | shock x/c, station 2 | 0.060 | 0.511 | +0.451 |  |  |  | another compression is the steepest one in SU2; on the same one the difference is +0.010 |
| G1 | shock x/c, station 3 | 0.453 | 0.466 | +0.014 |  |  |  |  |
| G1 | shock x/c, station 4 | 0.394 | 0.372 | −0.023 |  |  |  | not a shock in both solutions |
| G1 | shock x/c, station 5 | 0.265 | 0.285 | +0.020 |  |  |  |  |
| G1 | shock x/c, station 6 | 0.227 | 0.208 | −0.019 |  |  |  |  |
| G1 | shock x/c, station 7 | 0.200 | 0.209 | +0.009 |  |  |  |  |
| G1 | RMS difference of Cp at the taps |  |  | 0.0403 |  |  |  | 271 taps |
| G2 | CL | 0.26636 | 0.26608 | −0.00028 | −0.10 | 5.9e−05 | 5.8e−05 | −0.11 % with the forces that the solvers print themselves |
| G2 | CD | 0.01943 | 0.01773 | −0.00170 | −8.73 | 7.8e−06 | 4.6e−06 | −8.55 % with the forces that the solvers print themselves |
| G2 | CDp | 0.01490 | 0.01253 | −0.00237 | −15.90 | n/a | n/a |  |
| G2 | CDv | 0.00453 | 0.00520 | +0.00067 | +14.87 | n/a | n/a |  |
| G2 | CMy | −0.18947 | −0.18738 | +0.00209 | −1.10 | 7.6e−05 | 6.3e−05 | −1.11 % with the forces that the solvers print themselves |
| G2 | shock x/c, station 1 | 0.050 | 0.055 | +0.005 |  |  |  |  |
| G2 | shock x/c, station 2 | 0.529 | 0.547 | +0.018 |  |  |  |  |
| G2 | shock x/c, station 3 | 0.458 | 0.477 | +0.020 |  |  |  |  |
| G2 | shock x/c, station 4 | 0.390 | 0.372 | −0.018 |  |  |  |  |
| G2 | shock x/c, station 5 | 0.291 | 0.280 | −0.011 |  |  |  |  |
| G2 | shock x/c, station 6 | 0.205 | 0.217 | +0.012 |  |  |  |  |
| G2 | shock x/c, station 7 | 0.206 | 0.197 | −0.009 |  |  |  |  |
| G2 | RMS difference of Cp at the taps |  |  | 0.0224 |  |  |  | 271 taps |
| G3 | CL | 0.26996 | 0.26915 | −0.00081 | −0.30 | 1.1e−04 | 8.7e−05 | −0.31 % with the forces that the solvers print themselves |
| G3 | CD | 0.01800 | 0.01726 | −0.00074 | −4.12 | 1.3e−05 | 6.3e−06 | −4.01 % with the forces that the solvers print themselves |
| G3 | CDp | 0.01321 | 0.01200 | −0.00121 | −9.15 | n/a | n/a |  |
| G3 | CDv | 0.00479 | 0.00526 | +0.00047 | +9.76 | n/a | n/a |  |
| G3 | CMy | −0.19186 | −0.19003 | +0.00183 | −0.95 | 1.8e−04 | 9.5e−05 | −0.95 % with the forces that the solvers print themselves |
| G3 | shock x/c, station 1 | 0.055 | 0.059 | +0.004 |  |  |  |  |
| G3 | shock x/c, station 2 | 0.549 | 0.115 | −0.434 |  |  |  | another compression is the steepest one in SU2; on the same one the difference is −0.012 |
| G3 | shock x/c, station 3 | 0.473 | 0.485 | +0.012 |  |  |  |  |
| G3 | shock x/c, station 4 | 0.372 | 0.384 | +0.012 |  |  |  |  |
| G3 | shock x/c, station 5 | 0.278 | 0.267 | −0.011 |  |  |  |  |
| G3 | shock x/c, station 6 | 0.215 | 0.225 | +0.010 |  |  |  |  |
| G3 | shock x/c, station 7 | 0.196 | 0.205 | +0.009 |  |  |  |  |
| G3 | RMS difference of Cp at the taps |  |  | 0.0132 |  |  |  | 271 taps |

SU2 and HiSA share the grid, but not the discretisation. Both use the Spalart-Allmaras model; SU2 uses its negative branch and a slightly different laminar Prandtl number. The comparison shows how far two codes differ. It does not say which one is right. For V5 an SU2 run counts also if it ended as a limit cycle within the limits of the HiSA runs (appendix B). Its CL, CD and CMy are then means over the window, and half the range enters the iterative uncertainty.

How far the solutions of the NASA case are apart, as the RMS of the difference in Cp over the taps. The first column of numbers gives the distance from the measurement of test 2308:

| solution | tunnel, test 2308 | HiSA, G2 | HiSA, G3 | HiSA, G4 | SU2, G3 | CFL3D, finest grid | FUN3D, finest grid |
|:---|---:|---:|---:|---:|---:|---:|---:|
| HiSA, G2 | 0.0683 |  |  |  |  |  |  |
| HiSA, G3 | 0.0645 | 0.0243 |  |  |  |  |  |
| HiSA, G4 | 0.0644 | 0.0333 | 0.0125 |  |  |  |  |
| SU2, G3 | 0.0635 | 0.0316 | 0.0132 | 0.0111 |  |  |  |
| CFL3D, finest grid | 0.0634 | 0.0409 | 0.0211 | 0.0130 | 0.0165 |  |  |
| FUN3D, finest grid | 0.0647 | 0.0442 | 0.0253 | 0.0174 | 0.0199 | 0.0069 |  |
| USM3D, finest grid | 0.0637 | 0.0401 | 0.0201 | 0.0119 | 0.0157 | 0.0024 | 0.0086 |

On their finest grids NASA's codes differ from each other by 0.002 to 0.009 (RMS over the taps). HiSA differs from them by 0.040 to 0.044 on G2, by 0.020 to 0.025 on G3 and by 0.012 to 0.017 on G4. All of them are 0.063 to 0.068 away from the tunnel, so the comparison with the tunnel hardly tells them apart.

The comparison is not independent evidence. The limiter of the SU2 runs was chosen after several limiters had been tried on G1 and compared with NASA's values, and the one that came closest was taken (`cfd/su2/NOTES.md`). That was before the HiSA runs of this case had ended, and the choice was not changed afterwards (`campaign/PLAN.md`, amendments).

The choice matters as much as the limits of V5, 2 % in CL and 8 counts in CD. With VENKATAKRISHNAN_WANG K=0.05 in place of VAN_ALBADA_EDGE, CL of SU2 changes by −2.3 % on G1 and −1.4 % on G2, and CD by +14.9 counts on G1 and +8.2 counts on G2. So the result of V5 on G3 depends on this choice, and another limiter could turn it round:

| grid | limiter used | other limiter | CL, other minus used, % | CD, other minus used, counts | end of the run with the other limiter | its range of CD over the window, counts |
|:---|:---|:---|---:|---:|:---|---:|
| G1 | VAN_ALBADA_EDGE | VENKATAKRISHNAN_WANG K=0.05 | −2.26 | +14.9 | limit cycle | 0.40 |
| G2 | VAN_ALBADA_EDGE | VENKATAKRISHNAN_WANG K=0.05 | −1.43 | +8.2 | limit cycle | 0.23 |

The same holds for HiSA: its drag moves by a similar amount if its limiter or its flux is changed (table beside V3).

> **Comment IC-V5.** *If the difference exceeds a limit, is it larger than the grid uncertainty of either code? What does it say about the influence of the numerical schemes?*
>
> Lift and drag meet their limits, the shock does not. On G3 the codes differ by 0.3 % in CL and 7.4 counts in CD. Both are far smaller than the grid uncertainty of HiSA on that grid (U95 5 % in CL, 52 counts in CD).
> 
> - **The shock is missed through the definition.** In section 2 both codes show two compressions, near 0.11 and near 0.54 chord, that are equally steep within 1 %. HiSA is a trace steeper at the second, SU2 at the first. On the same one they differ by 0.012 chord, inside the limit. A3 has the same trouble. The target was written with the other definition, so it stays missed.
> - **The drag looks better than its parts.** The gap closes with the grid: 31, 17 and 7 counts on G1, G2 and G3. But on G3 SU2 has 12 counts less pressure drag and 5 counts more friction drag, and these partly cancel.
> - **The schemes explain much of the gap.** On G1 and G2 the other limiter moves the drag of SU2 towards HiSA by 15 and 8 counts, about half of the difference. It was not run on G3. The RMS difference in Cp falls from 0.040 to 0.022 and 0.013. The error against the tunnel is five times the last value, so the choice of the code does not explain it.
> 
> For the dataset this matters more than for the verdict: it is computed on G2, where the codes differ by 17 counts. Its drag shows trends. It is not an absolute drag.

### Where the boundary layer becomes turbulent

No trip is set in any run. Both solvers have the same small eddy viscosity in the free stream, 0.21 times the laminar one, and the turbulence model decides where the layer becomes turbulent. To find the place, the largest eddy viscosity within 3 % of the chord from the wall was read from the stored solutions. The table gives the position behind which it stays above the laminar viscosity. A value below a thousandth of the chord is the first cell behind the leading edge.

| solution | condition | turbulent from x/c, upper side, 0.44 | turbulent from x/c, upper side, 0.65 | turbulent from x/c, upper side, 0.80 | turbulent from x/c, upper side, 0.90 | the same, lower side, 0.65 | 1000 Cf, upper side, 0.65, 0 to 1 % of the chord | 1000 Cf, upper side, 0.65, 1 to 2 % of the chord | 1000 Cf, upper side, 0.65, 5 to 10 % of the chord |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| HiSA, G1 | NASA case | 0.0314 | 0.0312 | 0.0315 | 0.0321 | 0.0289 | 3.8 | 4.1 | 4.1 |
| HiSA, G2 | NASA case | 0.0298 | 0.0301 | 0.0303 | 0.0304 | 0.0272 | 3.9 | 4.3 | 4.2 |
| HiSA, G3 | NASA case | 0.0238 | 0.0239 | 0.0240 | 0.0242 | 0.0236 | 4.0 | 4.3 | 4.3 |
| HiSA, G4 | NASA case | 0.0167 | 0.0171 | 0.0173 | 0.0176 | 0.0184 | 4.0 | 4.5 | 4.3 |
| SU2, G1 | NASA case | 0.0008 | 0.0008 | 0.0008 | 0.0008 | 0.0008 | 5.3 | 6.1 | 4.1 |
| SU2, G2 | NASA case | 0.0005 | 0.0005 | 0.0005 | 0.0005 | 0.0005 | 5.6 | 6.3 | 4.2 |
| SU2, G3 | NASA case | 0.0002 | 0.0002 | 0.0002 | 0.0002 | 0.0002 | 5.6 | 6.4 | 4.2 |
| HiSA, G2 | test 2308 | 0.0297 | 0.0300 | 0.0302 | 0.0304 | 0.0271 | 3.9 | 4.3 | 4.2 |
| HiSA, G2 | test 2563 | 0.0297 | 0.0296 | 0.0297 | 0.0301 | 0.0274 | 4.0 | 4.3 | 4.2 |
| HiSA, G2 | test 2564 | 0.0299 | 0.0299 | 0.0295 | 0.0239 | 0.0279 | 4.1 | 4.2 | 4.1 |
| HiSA, G2 | test 2565 | 0.0294 | 0.0303 | 0.0211 | 0.0201 | 0.0283 | 4.2 | 4.3 | 3.6 |
| NASA CFL3D, about one million cells | NASA case |  |  |  |  |  | 6.0 | 7.0 | 4.5 |
| NASA CFL3D, finest grid | NASA case |  |  |  |  |  | 5.6 | 6.6 | 4.2 |
| NASA FUN3D, about one million cells | NASA case |  |  |  |  |  | 5.7 | 6.6 | 4.4 |
| NASA FUN3D, finest grid | NASA case |  |  |  |  |  | 5.6 | 6.6 | 4.2 |

In every HiSA run of the table the layer stays laminar behind the leading edge, on both sides. At the NASA case it becomes turbulent at 3.2 % of the chord on G1 and at 1.7 % on G4 (upper side, median over the span from 0.20 to 0.95 of the semispan; lower side 2.9 % and 1.9 %). SU2, on the same grids and with the same free-stream value, is turbulent from the first cell behind the leading edge on both sides (G1, G2, G3). The place depends on the threshold. With ten times the laminar viscosity as the threshold it is 3.8 to 4.9 % of the chord for HiSA at the NASA case and 2.0 to 2.2 % for SU2. The skin friction does not depend on such a threshold, and it shows the same difference. At 0.65 of the semispan, over the first 1 % of the chord on the upper side, 1000 Cf is 4.0 for HiSA on G4, 5.6 for SU2 on G3 and 5.6 for NASA's codes on their finest grids. On G3 the friction drag of HiSA is 4.7 counts below that of SU2; 1.6 of them arise on the first 5 % of the chord.

Earlier versions of this report said that the boundary layer is turbulent from the leading edge. For HiSA that was wrong. V1 could not show it, because it looks at one point far behind the leading edge of a flat plate. In the tunnel the transition was free, and AR-138 does not say where it took place.

![Near the nose at the NASA case, upper side: eddy viscosity in the wall layer and skin friction](validation/figures/boundary_layer.png)

*Near the nose at the NASA case, upper side: eddy viscosity in the wall layer and skin friction. The free stream has a ratio of 0.21. NASA's files hold the skin friction, not the eddy viscosity.*

### Iterative error (V6)

U_it is the largest of four estimates. Three are in the records: the remaining change from a decay fitted to the last fifth of the iterations, half the range over that fifth, and the drift between the last two tenths. The fourth is the change still to come, if the changes over the last four tenths of the run go on shrinking at the same rate. It was added later for the grid study (`campaign/PLAN.md`, amendments) and is used here for every run. For 135 of 252 values it cannot be formed, because the changes show no trend. The other three stand alone there. 2 of the 252 values still changed in one direction and hardly slower at the end. There the change still to come is formed with the largest ratio allowed, 0.95 from one tenth of the run to the next, and can be larger. U_h is the U95 of the same grid. The limit is a ratio of 0.1. It is checked for every HiSA run that counts, also for the runs of the dataset, because appendix A lists the coefficients of all of them. U_h is known only at the NASA case, so it stands in for the other conditions.

| case | grid | CL: U_it | CL: U_it / U_h | CD: U_it | CD: U_it / U_h | CMy: U_it | CMy: U_it / U_h | U_it is the change still to come for | U_h from |
|:---|:---|---:|---:|---:|---:|---:|---:|:---|:---|
| hisa_g2_m09262_a0408_tun | G2 | 7.5e−04 | 0.03 | 6.9e−06 | 0.00071 | 1.8e−03 | 0.098 | CL, CMy (at least) | the NASA-case study, same grid |
| hisa_g3_m08800_a0400_swp | G3 | 8.7e−04 | 0.064 | 3.7e−05 | 0.0071 | 8.6e−04 | 0.086 |  | the NASA-case study, same grid |
| hisa_g2_m08932_a0346_swp | G2 | 3.0e−04 | 0.012 | 3.4e−06 | 0.00035 | 7.7e−04 | 0.043 | CL, CMy | the NASA-case study, same grid |
| hisa_g3_m08395_a0306_tun | G3 | 3.6e−04 | 0.027 | 7.4e−06 | 0.0014 | 1.6e−04 | 0.016 | CL (at least), CMy | the NASA-case study, same grid |
| hisa_g2_m09300_a0610_swp | G2 | 2.8e−04 | 0.011 | 3.7e−05 | 0.0038 | 3.4e−04 | 0.019 |  | the NASA-case study, same grid |
| hisa_g3_m08400_a0306_nasa | G3 | 1.1e−04 | 0.0079 | 1.3e−05 | 0.0025 | 1.8e−04 | 0.018 |  | its own grid study |
| hisa_g2_m06950_a0610_swp | G2 | 4.2e−04 | 0.017 | 1.6e−05 | 0.0017 | 6.9e−05 | 0.0038 | CL | the NASA-case study, same grid |
| hisa_g2_m09108_a0593_swp | G2 | 2.4e−04 | 0.0097 | 2.9e−05 | 0.003 | 2.7e−04 | 0.015 |  | the NASA-case study, same grid |
| hisa_g2_m07308_a0471_swp | G2 | 2.2e−04 | 0.0087 | 1.3e−05 | 0.0014 | 2.2e−04 | 0.012 |  | the NASA-case study, same grid |
| hisa_g2_m08100_a0610_swp | G2 | 2.0e−04 | 0.0082 | 1.8e−05 | 0.0018 | 2.1e−04 | 0.012 |  | the NASA-case study, same grid |

The table shows the 10 cases with the largest ratios, out of 84 that count and lie on a grid of the study. `report/validation/tables/v6.csv` has all of them.

The records hold no iteration history of the pressure and friction parts of the drag and of the pressure at the taps, so this part of the iterative error cannot be given.

### Uncertainty of the grid used for the dataset (V7)

| condition | quantity | value on G2 | value on G3 | U95 on G2 | U95, % | method |
|:---|:---|---:|---:|---:|---:|:---|
| NASA case | CL | 0.26636 | 0.26996 | 0.02483 | 9.32 | Eca-Hoekstra least squares |
| NASA case | CD | 0.01943 | 0.01800 | 0.00968 | 49.83 | Eca-Hoekstra least squares |
| NASA case | CDp | 0.01490 | 0.01321 | 0.01108 | 74.36 | Eca-Hoekstra least squares |
| NASA case | CDv | 0.00453 | 0.00479 | 0.00102 | 22.43 | Eca-Hoekstra least squares |
| NASA case | CMy | −0.18947 | −0.19186 | 0.01796 | 9.48 | Eca-Hoekstra least squares |
| NASA case | Cp at the taps (RMS of U95) |  |  | 0.21229 |  | per tap |
| Mach 0.695, alpha 0 deg | CL | −0.00000 | −0.00001 | 0.00004 |  | grid convergence index, three grids, bounded order, percent not given (value near zero) |
| Mach 0.695, alpha 0 deg | CD | 0.00974 | 0.00813 | 0.01027 | 105.46 | grid convergence index, three grids, bounded order |
| Mach 0.695, alpha 0 deg | CDp | 0.00485 | 0.00294 | 0.00508 | 104.74 | grid convergence index, three grids, bounded order |
| Mach 0.695, alpha 0 deg | CDv | 0.00489 | 0.00519 | 0.00393 | 80.41 | grid convergence index, three grids, bounded order |
| Mach 0.695, alpha 0 deg | CMy | 0.00001 | 0.00001 | 0.00008 |  | three times the range of the three grids, which give no order: a bound, no 95 % value, percent not given (value near zero) |
| Mach 0.695, alpha 0 deg | Cp at the taps (RMS of U95) |  |  | 0.16550 |  | grid convergence index at every tap, three grids |
| Mach 0.88, alpha 4 deg | CL | 0.34535 | 0.35225 | 0.04393 | 12.72 | grid convergence index, three grids, bounded order |
| Mach 0.88, alpha 4 deg | CD | 0.03952 | 0.03966 | 0.00477 | 12.07 | three times the range of the three grids, which give no order: a bound, no 95 % value |
| Mach 0.88, alpha 4 deg | CDp | 0.03540 | 0.03528 | 0.00076 | 2.15 | grid convergence index, three grids, bounded order |
| Mach 0.88, alpha 4 deg | CDv | 0.00412 | 0.00438 | 0.00454 | 110.35 | grid convergence index, three grids, bounded order |
| Mach 0.88, alpha 4 deg | CMy | −0.26449 | −0.27202 | 0.04798 | 18.14 | grid convergence index, three grids, bounded order |
| Mach 0.88, alpha 4 deg | Cp at the taps (RMS of U95) |  |  | 0.38428 |  | grid convergence index at every tap, three grids |

> **Comment IC-V7.** *Which statements of the dataset card does this uncertainty allow, and which have to change?*
>
> Both limits are missed by far. The card therefore limits what the loads may be used for.
> 
> - **Allowed: pressure and loads as data of one model on one grid.** The runs are converged and share the grid and the set-up. That is enough to train surrogates and to compare them, because they are scored on the same grid.
> - **Not allowed: the drag as an absolute value.** The interval is half of CD at the NASA case and as large as CD at Mach 0.695 and 0 degrees. There is no lift and no shock there, and still the pressure part of the drag is 49 counts on G2 and 29 on G3. A good part of it is numerical.
> - **Not allowed either: small differences in drag between two conditions.** The error is no constant offset. From G2 to G3 the drag falls by 14 counts at the NASA case and by 16 at Mach 0.695, but rises by 1 at Mach 0.88 and 4 degrees. Carried on to zero cell size with second order, the errors at the last two conditions differ by about 37 counts, with first order by about 64. So a difference below about 40 counts is not resolved, and a larger one may not be either.
> - **Lift and moment only with their interval.** It is 9 to 13 % for CL and 9 to 18 % for CMy. The last step itself is smaller: from G2 to G3 the lift rises by 1.4 and 2.0 %.
> 
> Before, the card gave the change between grids at one condition only. It now has the uncertainty at all three and says the above.

## Comparison with the tunnel: test 2308 (A1 to A4)

E is the simulated minus the measured Cp at a tap. Its uncertainty at a tap is u_val = sqrt(u_num^2 + u_input^2 + u_D^2), with u_num = U95 / 1.15 from the grid study, u_input from the uncertainty of Mach number and angle of attack, and u_D from the stated accuracy ±0.02. The accuracy is read as a 95 % value (u_D = 0.0100), as the plan says. Two other readings are listed: a uniform bound (u_D = 0.0115) and one standard deviation (u_D = 0.0200).

| quantity | G3 | G2 |
|:---|:---|:---|
| RMS, all taps (A1) | 0.0641 | 0.0680 |
| taps in A1 | 271 | 271 |
| RMS with the rule of A2 | 0.0548 | 0.0564 |
| taps in A2 | 254 | 254 |
| bias | +0.0055 | +0.0132 |
| MAE | 0.0369 | 0.0425 |
| largest \|E\| | 0.518 | 0.551 |
| share of taps with \|E\| ≤ 2 u_val, ±0.02 as 95 %, % | 86 | 91 |
| RMS of E / u_val, ±0.02 as 95 % | 1.49 | 1.19 |
| RMS of u_val, ±0.02 as 95 % | 0.1418 | 0.1849 |
| median of u_val, ±0.02 as 95 % | 0.0308 | 0.0470 |
| share of taps with \|E\| ≤ 2 u_val, ±0.02 as uniform bound, % | 87 | 92 |
| RMS of E / u_val, ±0.02 as uniform bound | 1.39 | 1.12 |
| RMS of u_val, ±0.02 as uniform bound | 0.1420 | 0.1850 |
| median of u_val, ±0.02 as uniform bound | 0.0314 | 0.0474 |
| share of taps with \|E\| ≤ 2 u_val, ±0.02 as one standard deviation, % | 92 | 96 |
| RMS of E / u_val, ±0.02 as one standard deviation | 1.04 | 0.87 |
| RMS of u_val, ±0.02 as one standard deviation | 0.1429 | 0.1857 |
| median of u_val, ±0.02 as one standard deviation | 0.0354 | 0.0501 |
| u_num in u_val | yes | yes |
| u_input in u_val | yes | yes |
| worst section | 5 | 5 |

![Pressure at the seven stations, test 2308](validation/figures/cp_stations.png)

*Pressure at the seven stations, test 2308. The height of a tunnel mark is the stated accuracy of ±0.02 in Cp. x/c is on the chord of the simulated wing.*

At 39 of 271 taps the difference is larger than 2 u_val. The stated uncertainties do not explain it there. What remains can be an error of the model, an effect of the tunnel that is not simulated or a wrong reading. At the other taps the difference is no larger than 2 u_val, so such errors cannot be seen there. That is not evidence of agreement: u_val has a median of 0.031 and an RMS of 0.142, against an RMS of E of 0.064.

The grid uncertainty of every tap comes from the grid study at the NASA case, on the same grid. The plan adds an iterative part to u_num. It is NOT included, because the records hold no iteration history of the pressure at the taps. The input uncertainty comes from runs with a changed Mach number and angle of attack on G2.

Is the grid effect the same at both conditions? Over the taps, the RMS of Cp(G2) minus Cp(G3) is 0.0243 at the NASA case and 0.0243 at test 2308. The two differences differ by 0.0008 RMS.

Sections on G3:

| section | eta | RMS | bias | squared error near the shock, % | area between curves | R, rho 0 | R, rho 0.9 | measured shock x/c | ± half tap spacing | shock error | shock error, same compression | two compressions measured | simulated shock in the full curve, x/c |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---|---:|
| 1 | 0.20 | 0.0702 | −0.0202 | 7 | 0.0862 | 1.3 | 1.4 | 0.080 | 0.020 | +0.542 | +0.000 | yes | 0.055 |
| 2 | 0.44 | 0.0538 | −0.0034 | 8 | 0.0567 | 1.9 | 2.9 | 0.123 | 0.025 | +0.000 | +0.000 | yes | 0.108 |
| 3 | 0.65 | 0.0448 | −0.0050 | 3 | 0.0394 | 1.2 | 1.9 | 0.472 | 0.025 | +0.000 | +0.000 | yes | 0.476 |
| 4 | 0.80 | 0.0584 | −0.0024 | 5 | 0.0468 | 0.9 | 1.4 | 0.373 | 0.025 | +0.000 | +0.000 | yes | 0.372 |
| 5 | 0.90 | 0.0887 | +0.0174 | 8 | 0.0434 | 1.4 | 2.5 | 0.278 | 0.020 | +0.000 | +0.000 | no | 0.278 |
| 6 | 0.96 | 0.0389 | +0.0057 | 23 | 0.0290 | 0.9 | 1.2 | 0.199 | 0.020 | +0.000 | +0.000 | no | 0.215 |
| 7 | 0.99 | 0.0733 | +0.0333 | 4 | 0.0737 | 1.6 | 1.9 | 0.199 | 0.020 | +0.000 | +0.000 | no | 0.195 |

The worst section on G3 is section 5. Shares of its squared error: 76 % taps flagged as suspect (2 taps), 11 % leading edge, x/c up to 0.02 (5 taps). Largest difference without the flagged taps: −0.176 at x/c 0.001, upper surface. The steepest compressions of both curves fall on the same tap interval. The wall shear is reversed on 8 % of the upper surface around this section.

Without the two flagged taps it is section 7, with an RMS of 0.0733. Shares of its squared error: 72 % upper surface behind the shock (19 taps), 18 % leading edge, x/c up to 0.02 (6 taps). Largest difference: +0.196 at x/c 0.950, upper surface. The steepest compressions of both curves fall on the same tap interval.

> **Comment IC-A3.** *Where the two shock errors differ, which one describes the comparison better?*
>
> In section 1 neither of them. The rule looks for the steepest compression between 0.05 and 0.95 chord. It starts at 0.05 to leave out the pressure rise behind the nose, but in section 1 this rise goes on to 0.10 chord. So the rule finds the end of this rise in the readings, at 0.080 chord, and the shock in the simulation, at 0.622 chord. The value 0.542 is the distance between these two places. The value 0.000 compares the end of the rise with itself.
> 
> - **Compared like with like**, the shock of section 1 stands at 0.572 chord in the readings and at 0.622 chord in the simulation. That is 0.050 chord further aft, one interval between two taps, and it misses the limit of 0.03 as well.
> - **NASA's codes** show the same: on their finest grids all three have 0.542, 0.000 and 0.050.
> - **In sections 2 to 5** the steepest compression falls between the same two taps in both curves. The resolution there is ±0.020 to ±0.025 chord. Section 2 has a second shock near mid-chord, which the rule does not compare. There the simulation is 0.050 chord further aft too, like NASA's codes.
> 
> The rule was written before the run, so it stays, and the target stays missed.

> **Comment IC-A1.** *Explain the largest part of the error in engineering terms (shock position, leading edge, tip) with the table of sections. Do not attribute it to the tunnel unless a run shows it.*
>
> The error is spread over four places, and the main shock is not one of them (7 % of the squared error).
> 
> - **Upper surface behind the shock, 26 %.** Largest at the tip: in section 7 the simulated pressure is higher than the measured one from mid-chord on, by up to 0.20 in Cp at 0.95 chord.
> - **One flagged tap, 24 %.** Tap 45 of section 5 lies next to the leading edge and repeats the reading of its neighbour in every test. Without the two flagged taps the RMS is 0.056.
> - **The weaker of the two compressions in sections 1 to 4, 19 %.** The simulation has it, but further back by up to one tap. One tap in each section differs by 0.13 to 0.30.
> - **Leading edge, 17 %.** Cp changes by more than 1.5 within 2 % of the chord there, and the numerical uncertainty is large (RMS 0.20).
> 
> NASA's finest solutions show the same pattern (18, 23, 27 and 21 % for CFL3D), with other codes and up to 72 times as many cells. So most of this error comes with what all these solutions share: the turbulence model, the clean geometry without tunnel walls, and the taps themselves. The comparison cannot separate these three. The part of our own grid shows behind the shock: an RMS of 0.058 on G2, 0.054 on G3 and 0.045 for NASA.

Sections on G2, for information:

| section | eta | RMS | bias | squared error near the shock, % | area between curves | R, rho 0 | R, rho 0.9 | measured shock x/c | ± half tap spacing | shock error | shock error, same compression | two compressions measured | simulated shock in the full curve, x/c |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---|---:|
| 1 | 0.20 | 0.0703 | −0.0158 | 10 | 0.0910 | 0.9 | 0.9 | 0.080 | 0.020 | +0.542 | +0.000 | yes | 0.050 |
| 2 | 0.44 | 0.0564 | +0.0071 | 14 | 0.0535 | 1.4 | 1.9 | 0.123 | 0.025 | −0.045 | −0.045 | yes | 0.539 |
| 3 | 0.65 | 0.0430 | +0.0027 | 8 | 0.0466 | 1.0 | 1.5 | 0.472 | 0.025 | +0.000 | +0.000 | yes | 0.458 |
| 4 | 0.80 | 0.0570 | +0.0025 | 8 | 0.0505 | 0.8 | 1.2 | 0.373 | 0.025 | +0.000 | +0.000 | yes | 0.389 |
| 5 | 0.90 | 0.0966 | +0.0238 | 11 | 0.0485 | 1.1 | 1.7 | 0.278 | 0.020 | +0.000 | +0.000 | no | 0.291 |
| 6 | 0.96 | 0.0445 | +0.0136 | 27 | 0.0352 | 0.8 | 1.0 | 0.199 | 0.020 | +0.040 | +0.040 | no | 0.207 |
| 7 | 0.99 | 0.0809 | +0.0450 | 9 | 0.0824 | 1.3 | 1.3 | 0.199 | 0.020 | +0.000 | +0.000 | no | 0.179 |

The shock error is the position of the steepest compression in the simulation minus that in the measurement, on the upper surface. Where the measured curve has two compressions, the simulation can be steeper at the other one; "same compression" compares the simulation at the one that is steepest in the measurement. A3 is judged with the first number. Both curves are read at the tap positions, so an error is a multiple of the tap spacing. The last column gives the simulated shock in the full curve. The search covers x/c from 0.05 to 0.95; a position at the edge of this range can lie outside it.

R is the multivariate measure of a section. It is near one if the stated uncertainties explain the difference. It is given for tunnel errors that are independent from tap to tap (rho 0) and strongly correlated (rho 0.9). No value is given for all taps together, because a high correlation hides a uniform bias.

![Shock position along the span, test 2308](validation/figures/shock_span.png)

*Shock position along the span, test 2308. All curves are read at the tap positions, as for A3. Bars on the tunnel marks: ± half the tap spacing. At stations 1, 2, 3 and 4 the readings have two compressions of similar steepness in the range that the rule searches, so two curves can differ in which one is steeper.*

Where the squared error of all taps sits. The places come from the measured curves, so they are the same for every solution. NASA's solutions are at their own condition, and their numerical uncertainty is not known. Where the RMS of u_val is larger than the RMS of E, the uncertainty hides the error:

| place | taps | HiSA G3: share of the squared error, % | HiSA G3: RMS of E | HiSA G3: RMS of u_val | HiSA G2: share of the squared error, % | HiSA G2: RMS of E | HiSA G2: RMS of u_val | CFL3D, finest grid: share of the squared error, % | CFL3D, finest grid: RMS of E | FUN3D, finest grid: share of the squared error, % | FUN3D, finest grid: RMS of E | USM3D, finest grid: share of the squared error, % | USM3D, finest grid: RMS of E |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| taps flagged as suspect | 2 | 24 | 0.366 | 0.073 | 24 | 0.390 | 0.130 | 23 | 0.354 | 22 | 0.354 | 23 | 0.355 |
| within 0.05 chord of the measured shock | 15 | 7 | 0.074 | 0.448 | 11 | 0.097 | 0.534 | 5 | 0.061 | 6 | 0.069 | 5 | 0.061 |
| within 0.05 chord of a second measured compression at least 0.8 as steep | 8 | 19 | 0.164 | 0.211 | 11 | 0.134 | 0.268 | 27 | 0.193 | 29 | 0.202 | 27 | 0.194 |
| leading edge, x/c up to 0.02 | 39 | 17 | 0.070 | 0.197 | 19 | 0.077 | 0.283 | 21 | 0.076 | 20 | 0.076 | 20 | 0.076 |
| upper surface ahead of the shock | 35 | 4 | 0.035 | 0.077 | 6 | 0.046 | 0.137 | 3 | 0.032 | 3 | 0.032 | 3 | 0.033 |
| upper surface behind the shock | 100 | 26 | 0.054 | 0.053 | 27 | 0.058 | 0.069 | 18 | 0.045 | 18 | 0.045 | 19 | 0.045 |
| lower surface | 72 | 2 | 0.017 | 0.030 | 2 | 0.019 | 0.039 | 2 | 0.017 | 2 | 0.017 | 2 | 0.017 |

NASA's own solutions, scored on the same test with the same code. Their case is at Mach 0.84 and a slightly different Reynolds number, and their numerical uncertainty is not known:

| solution (NASA case, Mach 0.84) | level | RMS, all taps | RMS with the rule of A2 | bias | MAE | largest shock error, stations 1 to 5 | largest shock error on the measured branch | worst section |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|
| CFL3D | finest | 0.0634 | 0.0556 | +0.0000 | 0.0352 | 0.542 | 0.000 | 5 |
| CFL3D | about 1 M cells | 0.0659 | 0.0532 | +0.0064 | 0.0390 | 0.040 | 0.040 | 5 |
| FUN3D | finest | 0.0647 | 0.0565 | −0.0002 | 0.0358 | 0.542 | 0.000 | 5 |
| FUN3D | about 1 M cells | 0.0711 | 0.0607 | +0.0014 | 0.0424 | 0.542 | 0.040 | 5 |
| USM3D | finest | 0.0637 | 0.0558 | −0.0002 | 0.0352 | 0.542 | 0.000 | 5 |
| USM3D | about 1 M cells | 0.0706 | 0.0567 | +0.0027 | 0.0417 | 0.040 | 0.040 | 5 |

On their finest grids (61 to 69 million cells or points) the RMS of NASA's codes is 0.0634 to 0.0647, on grids of about one million it is 0.0659 to 0.0711. G3 has 958,320 cells, so the second range is the one for a similar grid size.

Of these 3 solutions on NASA's finest grids, 0 would be within the limit of A1, 0 within that of A2 and 0 within that of A3.

## All other tunnel tests

Every test with a run on G2 is scored with the same rules. No target exists for these tests. The tests with alpha of 5 degrees or more at a nominal Mach number of 0.84 or more were marked in advance as likely to be poor, because steady RANS is not expected to predict large separation. The nominal Mach number is the nearest of 0.70, 0.84, 0.88 and 0.92, the values AR-138 gives for its groups of tests. Test 2565 ran at a measured Mach number just below 0.84; it belongs to the 0.84 group and is marked. This reading was written down on 2026-12-23, when no run of these tests had finished.

| test | Mach | alpha, deg | Reynolds number of the run, difference in % | marked in advance | taps | RMS | RMS, rule of A2 | bias | MAE | taps within 2 u_val, % | median of u_val | RMS of E / u_val | mean area between curves | worst section | note |
|:---|---:|---:|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---|
| 2296 | 0.9207 | 0.03 | +0.00 |  | 271 | 0.0651 | 0.0546 | −0.0077 | 0.0454 | 78 | 0.0470 | 2.53 | 0.0793 | 1 |  |
| 2297 | 0.9208 | 1.07 | +0.00 |  | 271 | 0.0795 | 0.0612 | −0.0038 | 0.0572 | 74 | 0.0470 | 3.53 | 0.1001 | 5 |  |
| 2298 | 0.9180 | 2.05 | +0.00 |  | 271 | 0.0862 | 0.0678 | −0.0007 | 0.0598 | 75 | 0.0470 | 4.17 | 0.1054 | 5 |  |
| 2299 | 0.9190 | 3.07 | +0.00 |  | 271 | 0.1134 | 0.0919 | +0.0037 | 0.0722 | 64 | 0.0470 | 4.71 | 0.1287 | 5 |  |
| 2300 | 0.8840 | 0.03 | +0.00 |  | 271 | 0.0697 | 0.0501 | +0.0107 | 0.0443 | 81 | 0.0470 | 3.31 | 0.0766 | 5 |  |
| 2301 | 0.8833 | 1.08 | +0.00 |  | 271 | 0.0734 | 0.0556 | +0.0124 | 0.0491 | 83 | 0.0470 | 3.13 | 0.0813 | 5 |  |
| 2302 | 0.8803 | 2.05 | +0.00 |  | 271 | 0.0702 | 0.0551 | +0.0131 | 0.0483 | 83 | 0.0470 | 2.57 | 0.0775 | 5 |  |
| 2304 | 0.8809 | 3.06 | +0.00 |  | 271 | 0.0719 | 0.0586 | +0.0133 | 0.0473 | 82 | 0.0470 | 2.62 | 0.0742 | 5 |  |
| 2305 | 0.8399 | 0.04 | +0.00 |  | 271 | 0.0583 | 0.0482 | +0.0163 | 0.0361 | 92 | 0.0470 | 1.25 | 0.0490 | 5 |  |
| 2306 | 0.8398 | 1.07 | +0.00 |  | 271 | 0.0683 | 0.0553 | +0.0134 | 0.0415 | 95 | 0.0470 | 1.08 | 0.0532 | 5 |  |
| 2307 | 0.8386 | 2.06 | +0.00 |  | 271 | 0.0636 | 0.0493 | +0.0128 | 0.0411 | 96 | 0.0470 | 1.05 | 0.0551 | 5 |  |
| 2308 | 0.8395 | 3.06 | +0.00 |  | 271 | 0.0680 | 0.0564 | +0.0132 | 0.0425 | 91 | 0.0470 | 1.20 | 0.0582 | 5 |  |
| 2309 | 0.6998 | 0.04 | +0.00 |  | 271 | 0.0537 | 0.0438 | +0.0081 | 0.0264 | 97 | 0.0470 | 0.76 | 0.0257 | 5 |  |
| 2310 | 0.7003 | 1.08 | +0.00 |  | 271 | 0.0599 | 0.0484 | +0.0045 | 0.0307 | 97 | 0.0470 | 0.79 | 0.0305 | 5 |  |
| 2311 | 0.7001 | 2.06 | +0.00 |  | 271 | 0.0697 | 0.0577 | +0.0013 | 0.0376 | 97 | 0.0470 | 0.90 | 0.0390 | 5 |  |
| 2312 | 0.6990 | 3.06 | +0.00 |  | 271 | 0.0802 | 0.0689 | −0.0040 | 0.0451 | 94 | 0.0470 | 0.99 | 0.0506 | 5 |  |
| 2313 | 0.7009 | 4.08 | +0.00 |  | 271 | 0.0746 | 0.0572 | −0.0044 | 0.0419 | 93 | 0.0470 | 1.06 | 0.0524 | 5 |  |
| 2396 | 0.8371 | 0.03 | +0.00 |  | 271 | 0.0626 | 0.0504 | +0.0139 | 0.0368 | 94 | 0.0470 | 1.17 | 0.0473 | 5 |  |
| 2541 | 0.7019 | 5.06 | +0.00 |  | 271 | 0.0807 | 0.0620 | −0.0043 | 0.0440 | 93 | 0.0470 | 1.43 | 0.0574 | 5 |  |
| 2542 | 0.6971 | 6.09 | +0.00 |  | 271 | 0.1416 | 0.0785 | +0.0084 | 0.0779 | 74 | 0.0470 | 2.44 | 0.1029 | 5 |  |
| 2551 | 0.6977 | 0.06 | +0.00 |  | 271 | 0.0536 | 0.0431 | +0.0070 | 0.0261 | 96 | 0.0470 | 0.79 | 0.0257 | 5 |  |
| 2563 | 0.8359 | 4.08 | +0.00 |  | 271 | 0.0750 | 0.0631 | +0.0077 | 0.0462 | 87 | 0.0470 | 1.72 | 0.0661 | 5 |  |
| 2564 | 0.8447 | 5.06 | +0.00 | yes | 271 | 0.2436 | 0.2312 | +0.0424 | 0.1500 | 55 | 0.0470 | 6.67 | 0.2399 | 5 |  |
| 2565 | 0.8372 | 6.06 | +0.00 | yes | 271 | 0.2859 | 0.2540 | +0.0669 | 0.1792 | 48 | 0.0470 | 7.11 | 0.2877 | 7 |  |
| 2583 | 0.9262 | 4.08 | +0.00 |  | 271 | 0.0902 | 0.0776 | −0.0079 | 0.0623 | 66 | 0.0470 | 4.30 | 0.1341 | 5 |  |
| 2584 | 0.9181 | 5.06 | +0.00 | yes | 271 | 0.0928 | 0.0742 | −0.0024 | 0.0675 | 65 | 0.0470 | 3.29 | 0.1325 | 5 |  |
| 2585 | 0.9298 | 6.07 | +0.00 | yes | 271 | 0.1110 | 0.0807 | −0.0166 | 0.0732 | 68 | 0.0470 | 4.54 | 0.1598 | 7 |  |
| 2591 | 0.8831 | 4.07 | +0.00 |  | 271 | 0.1325 | 0.1123 | +0.0122 | 0.0864 | 62 | 0.0470 | 4.46 | 0.1440 | 6 |  |
| 2592 | 0.8808 | 5.07 | +0.00 | yes | 271 | 0.1327 | 0.1025 | +0.0085 | 0.0782 | 64 | 0.0470 | 3.40 | 0.1236 | 7 |  |
| 2593 | 0.8868 | 6.07 | +0.00 | yes | 271 | 0.1608 | 0.1173 | +0.0248 | 0.0921 | 61 | 0.0470 | 2.97 | 0.1456 | 7 |  |

The same metrics for each of the seven sections of every test, with the shock error and the measure R, are in `report/validation/tables/tests_sections.csv`.

u_val of these tests contains the grid uncertainty of G2 at the NASA case and u_D. That grid uncertainty is large where the shock stands at the NASA case. In a test with the shock at another place it is too large at some taps and too small at others, so the share of taps within 2 u_val is only a rough guide here. u_val contains no input uncertainty here, because the runs for it exist only at test 2308. AR-138 states the accuracy of Cp at Mach 0.84 only.

![Error of every tunnel test over Mach number and angle of attack](validation/figures/error_map.png)

*Error of every tunnel test over Mach number and angle of attack. Tests with a run that counts: 30 of 30. Tests at nearly the same condition are drawn side by side.*

![Simulated against measured pressure at every tap of the tests outside the marked group](validation/figures/parity.png)

*Simulated against measured pressure at every tap of the tests outside the marked group. Tests: 24, taps: 6,504. 85 % of the taps lie within ± 2 of their own u_val. u_val holds the grid uncertainty and the reading of ±0.02 as a 95 % value.*

Worst section of each test. The two flagged taps of section 5 make that section the worst one in many tests, so the section that is worst without them is given too:

| test | worst section | RMS there | worst section without the flagged taps | RMS there without them | where the error of that section sits |
|:---|---:|---:|---:|---:|:---|
| 2565 | 7 | 0.3458 | 7 | 0.3458 | Shares of its squared error: 46 % within 0.05 chord of the measured shock (3 taps), 25 % upper surface ahead of the shock (3 taps), 24 % upper surface behind the shock (19 taps). Largest difference: +1.000 at x/c 0.075, upper surface. The steepest compression of the simulation is 0.057 chord upstream of the measured one. The wall shear is reversed on 58 % of the upper surface around this section. |
| 2564 | 5 | 0.3222 | 5 | 0.3180 | Shares of its squared error: 61 % upper surface ahead of the shock (7 taps), 19 % upper surface behind the shock (17 taps). Largest difference without the flagged taps: +0.757 at x/c 0.220, upper surface. The steepest compression of the simulation is 0.216 chord upstream of the measured one (a different compression; on the measured one the difference is −0.079 chord). The wall shear is reversed on 91 % of the upper surface around this section. |
| 2593 | 7 | 0.2367 | 7 | 0.2367 | Shares of its squared error: 57 % within 0.05 chord of the measured shock (5 taps), 32 % upper surface ahead of the shock (3 taps). Largest difference: +0.817 at x/c 0.075, upper surface. The steepest compression of the simulation is 0.057 chord upstream of the measured one. The wall shear is reversed on 82 % of the upper surface around this section. |
| 2542 | 5 | 0.2529 | 5 | 0.2296 | Shares of its squared error: 69 % within 0.05 chord of the measured shock (6 taps), 21 % taps flagged as suspect (2 taps). Largest difference without the flagged taps: +0.921 at x/c 0.050, upper surface. The steepest compressions of both curves fall on the same tap interval. The wall shear is reversed on 87 % of the upper surface around this section. |
| 2592 | 7 | 0.2107 | 7 | 0.2107 | Shares of its squared error: 64 % within 0.05 chord of the measured shock (5 taps), 19 % upper surface ahead of the shock (3 taps), 15 % upper surface behind the shock (21 taps). Largest difference: +0.711 at x/c 0.100, upper surface. The steepest compression of the simulation is 0.057 chord upstream of the measured one. The wall shear is reversed on 81 % of the upper surface around this section. |
| 2591 | 6 | 0.1719 | 6 | 0.1719 | Shares of its squared error: 45 % within 0.05 chord of the measured shock (4 taps), 28 % upper surface behind the shock (18 taps), 21 % upper surface ahead of the shock (6 taps). Largest difference: +0.633 at x/c 0.220, upper surface. The steepest compression of the simulation is 0.080 chord upstream of the measured one. The wall shear is reversed on 81 % of the upper surface around this section. |
| 2299 | 5 | 0.1588 | 5 | 0.1445 | Shares of its squared error: 44 % upper surface ahead of the shock (12 taps), 21 % taps flagged as suspect (2 taps), 17 % within 0.05 chord of the measured shock (4 taps), 11 % upper surface behind the shock (12 taps). Largest difference without the flagged taps: +0.571 at x/c 0.420, upper surface. The steepest compression of the simulation is 0.119 chord upstream of the measured one (a different compression; on the measured one the difference is −0.079 chord). The wall shear is reversed on 58 % of the upper surface around this section. |
| 2585 | 7 | 0.1342 | 7 | 0.1342 | Shares of its squared error: 74 % within 0.05 chord of the measured shock (5 taps), 17 % upper surface behind the shock (21 taps). Largest difference: +0.526 at x/c 0.100, upper surface. The steepest compression of the simulation is 0.032 chord upstream of the measured one. The wall shear is reversed on 84 % of the upper surface around this section. |
| 2541 | 5 | 0.1202 | 7 | 0.1080 | Shares of its squared error: 68 % upper surface behind the shock (22 taps), 22 % within 0.05 chord of the measured shock (6 taps). Largest difference: −0.302 at x/c 0.030, upper surface. The steepest compressions of both curves fall on the same tap interval. The wall shear is reversed on 1 % of the upper surface around this section. |
| 2584 | 5 | 0.1095 | 7 | 0.1066 | Shares of its squared error: 48 % upper surface behind the shock (20 taps), 40 % within 0.05 chord of the measured shock (4 taps). Largest difference: +0.297 at x/c 0.140, upper surface. The steepest compression of the simulation is 0.040 chord upstream of the measured one. The wall shear is reversed on 71 % of the upper surface around this section. |
| 2298 | 5 | 0.1211 | 5 | 0.1013 | Shares of its squared error: 33 % taps flagged as suspect (2 taps), 27 % within 0.05 chord of the measured shock (4 taps), 23 % upper surface ahead of the shock (14 taps). Largest difference without the flagged taps: +0.344 at x/c 0.540, upper surface. The steepest compression of the simulation is 0.079 chord upstream of the measured one. The wall shear is reversed on 47 % of the upper surface around this section. |
| 2583 | 5 | 0.1215 | 5 | 0.0987 | Shares of its squared error: 41 % within 0.05 chord of the measured shock (4 taps), 37 % taps flagged as suspect (2 taps). Largest difference without the flagged taps: −0.472 at x/c 0.750, lower surface. The steepest compression of the simulation is 0.040 chord upstream of the measured one. The wall shear is reversed on 63 % of the upper surface around this section. |
| 2300 | 5 | 0.1169 | 5 | 0.0982 | Shares of its squared error: 50 % within 0.05 chord of the measured shock (4 taps), 33 % taps flagged as suspect (2 taps). Largest difference without the flagged taps: +0.537 at x/c 0.550, lower surface. The steepest compressions of both curves fall on the same tap interval. |
| 2301 | 5 | 0.1188 | 5 | 0.0982 | Shares of its squared error: 45 % within 0.05 chord of the measured shock (5 taps), 35 % taps flagged as suspect (2 taps). Largest difference without the flagged taps: +0.487 at x/c 0.550, lower surface. The steepest compression of the simulation is 0.390 chord downstream of the measured one (a different compression; on the measured one the difference is −0.025 chord). |
| 2563 | 5 | 0.1003 | 7 | 0.0927 | Shares of its squared error: 84 % upper surface behind the shock (18 taps). Largest difference: +0.216 at x/c 0.820, upper surface. The steepest compressions of both curves fall on the same tap interval. |
| 2297 | 5 | 0.1103 | 5 | 0.0902 | Shares of its squared error: 36 % taps flagged as suspect (2 taps), 33 % within 0.05 chord of the measured shock (4 taps). Largest difference without the flagged taps: +0.322 at x/c 0.540, upper surface. The steepest compression of the simulation is 0.040 chord upstream of the measured one. The wall shear is reversed on 42 % of the upper surface around this section. |
| 2296 | 1 | 0.0901 | 1 | 0.0901 | Shares of its squared error: 39 % lower surface (9 taps), 31 % within 0.05 chord of the measured shock (2 taps), 18 % leading edge, x/c up to 0.02 (5 taps), 11 % upper surface ahead of the shock (16 taps). Largest difference: −0.308 at x/c 0.816, lower surface. The steepest compression of the simulation is 0.070 chord downstream of the measured one. |
| 2312 | 5 | 0.1321 | 5 | 0.0863 | Shares of its squared error: 59 % taps flagged as suspect (2 taps), 28 % upper surface (no shock measured) (26 taps), 12 % leading edge, x/c up to 0.02 (5 taps). Largest difference without the flagged taps: −0.366 at x/c 0.050, upper surface. |
| 2304 | 5 | 0.0962 | 7 | 0.0832 | Shares of its squared error: 83 % upper surface behind the shock (15 taps). Largest difference: +0.206 at x/c 0.950, upper surface. The steepest compression of the simulation is 0.040 chord downstream of the measured one. |
| 2308 | 5 | 0.0966 | 7 | 0.0809 | Shares of its squared error: 68 % upper surface behind the shock (19 taps), 14 % leading edge, x/c up to 0.02 (6 taps). Largest difference: +0.221 at x/c 0.950, upper surface. The steepest compressions of both curves fall on the same tap interval. |
| 2313 | 5 | 0.1243 | 7 | 0.0798 | Shares of its squared error: 75 % upper surface behind the shock (22 taps), 17 % leading edge, x/c up to 0.02 (5 taps). Largest difference: +0.215 at x/c 0.900, upper surface. The steepest compressions of both curves fall on the same tap interval. |
| 2306 | 5 | 0.0996 | 4 | 0.0796 | Shares of its squared error: 83 % upper surface ahead of the shock (8 taps). Largest difference: −0.360 at x/c 0.060, upper surface. The steepest compression of the simulation is 0.293 chord upstream of the measured one (a different compression; on the measured one the difference is +0.000 chord). |
| 2302 | 5 | 0.1067 | 5 | 0.0794 | Shares of its squared error: 47 % taps flagged as suspect (2 taps), 26 % within 0.05 chord of the measured shock (4 taps), 10 % upper surface ahead of the shock (12 taps). Largest difference without the flagged taps: +0.347 at x/c 0.550, lower surface. The steepest compressions of both curves fall on the same tap interval. |
| 2396 | 5 | 0.0985 | 7 | 0.0690 | Shares of its squared error: 48 % within 0.05 chord of the measured shock (8 taps), 41 % upper surface ahead of the shock (2 taps). Largest difference: −0.275 at x/c 0.030, upper surface. The steepest compression of the simulation is 0.025 chord upstream of the measured one. |
| 2307 | 5 | 0.0948 | 1 | 0.0659 | Shares of its squared error: 77 % upper surface (no shock measured) (20 taps), 20 % leading edge, x/c up to 0.02 (5 taps). Largest difference: +0.147 at x/c 0.035, upper surface. |
| 2311 | 5 | 0.1151 | 7 | 0.0652 | Shares of its squared error: 52 % upper surface (no shock measured) (27 taps), 45 % leading edge, x/c up to 0.02 (6 taps). Largest difference: +0.249 at x/c 0.020, upper surface. |
| 2305 | 5 | 0.0883 | 6 | 0.0587 | Shares of its squared error: 46 % leading edge, x/c up to 0.02 (5 taps), 32 % within 0.05 chord of the measured shock (7 taps), 11 % lower surface (9 taps). Largest difference: +0.198 at x/c 0.020, upper surface. The steepest compression of the simulation is 0.097 chord upstream of the measured one. |
| 2310 | 5 | 0.1003 | 7 | 0.0537 | Shares of its squared error: 69 % leading edge, x/c up to 0.02 (6 taps), 28 % upper surface (no shock measured) (27 taps). Largest difference: +0.180 at x/c 0.006, lower surface. |
| 2551 | 5 | 0.0913 | 6 | 0.0486 | Shares of its squared error: 88 % leading edge, x/c up to 0.02 (7 taps). Largest difference: +0.157 at x/c 0.020, upper surface. |
| 2309 | 5 | 0.0894 | 6 | 0.0481 | Shares of its squared error: 86 % leading edge, x/c up to 0.02 (7 taps), 12 % lower surface (12 taps). Largest difference: +0.171 at x/c 0.020, upper surface. |

At which angle does the pressure recovery at the trailing edge of the outer wing break down? Behind the shock the pressure normally rises to a value above that of the free stream at the trailing edge. When separated flow reaches the trailing edge, this recovery is lost and the pressure there falls quickly with the angle of attack (trailing-edge divergence, Pearcey and others). The taps show this in the tunnel, and the same places show it in the simulation. The table gives the angle at which the mean Cp of the upper taps near the trailing edge at stations 4 to 6 falls below zero, with straight lines between the tests. It was added after the runs were known, and no target belongs to it:

| nominal Mach number | tests | tunnel: below the free stream from, deg | simulation: below the free stream from, deg | simulation earlier by, deg |
|:---|---:|:---|:---|:---|
| 0.70 | 8 | not up to 6.1 | not up to 6.1 | n/a |
| 0.84 | 8 | not up to 6.1 | 4.4 | more than 1.6 |
| 0.88 | 7 | 4.7 | 3.7 | 1.0 |
| 0.92 | 7 | 3.5 | 2.6 | 0.9 |

![Pressure near the trailing edge of the outer wing over the angle of attack, tunnel and simulation](validation/figures/trailing_edge.png)

*Pressure near the trailing edge of the outer wing over the angle of attack, tunnel and simulation. Mean over stations 4 to 6 of the upper taps from 0.85 of the chord on. The span in each panel: how much earlier, in degrees, the simulated pressure falls below that of the free stream. Drawn after the runs were known.*

Near Mach 0.88 and 0.92 the pressure near the trailing edge falls below that of the free stream 1.0 and 0.9 degrees earlier in the simulation than in the tunnel. The tests are about one degree apart, so the tenths come from the straight lines. With other signs, a limit between −0.1 and 0.05 or a fall of 0.05 to 0.15 below the pressure at the smallest angle, it is 0.8 to 1.2 and 0.4 to 1.5 degrees (in this order). Near Mach 0.84 it happens at 4.4 degrees in the simulation and not in the tunnel up to 6.1 degrees. The measured pressure falls there too, but later: its mean is 0.13 at 1.1 and 0.03 at 6.1 degrees. With the other signs that both pressures reach, the simulated one falls 1.1 to 1.5 degrees earlier. Near Mach 0.70 it happens in neither up to 6.1 degrees. Before the simulated pressure falls, simulation and readings differ by at most 0.01 near Mach 0.84 and 0.88 and 0.07 near Mach 0.92 (Cp). At the 4 tests at which only the simulated pressure has fallen the RMS error of Cp is 0.11 to 0.29, at the 5 at which both have fallen 0.09 to 0.16. So the pressure recovery at the trailing edge of the outer wing breaks down too early in the simulation. Once the pressure has fallen in the tunnel too, the error is smaller again near Mach 0.92 (from 0.113 to 0.090), but not near Mach 0.88 (from 0.133 to 0.133). Each of the stations 3 to 6 alone gives the same order: where both pressures fall, the simulated one does so 0.3 to 2.3 degrees earlier. At station 7, right at the tip, the measured pressure falls first near Mach 0.70, 0.84 and 0.88, by 0.5 to 0.9 degrees. The tip vortex passes there, so this station does not count.

For the tunnel only the pressure is known. In the simulation the wall shear shows the separated flow itself, over the same part of the wing (from 0.85 chord on, between stations 4 and 6). Near Mach 0.84 (75 % at 5.1 degrees) and 0.88 (48 % at 4.1 degrees) it points upstream from the first test after the fall of the pressure on, and on less than 5 % of this part at every test before it. So the pressure marks the angle at which separated flow covers the rear of the outer wing there. Near Mach 0.92 it points upstream on 43 % of this part already at 0.0 degrees. There the fall of the pressure comes after the separation and does not mark its beginning. Near Mach 0.70 it does so on 10 % at 6.1 degrees, although the pressure has not fallen below the limit there.

The values of every test are in `report/validation/tables/trailing_tests.csv`.

Does a finer grid come closer to the tunnel? The runs of the grid studies, scored on each grid against the tunnel test next to their condition. This table was added after the runs, no target belongs to it, and the conditions differ by the small amounts given:

| condition of the grid study | tunnel test next to it | test minus study, Mach | test minus study, alpha, deg | grid | cells | RMS of Cp, all taps | RMS, sections 1 to 4 | RMS, sections 5 to 7 | reversed wall shear around sections 5 to 7, % of the upper surface | reversed wall shear on the whole upper surface, % |
|:---|---:|---:|---:|:---|---:|---:|---:|---:|---:|---:|
| Mach 0.84, alpha 3.06 deg | 2308 | −0.0005 | +0.00 | G1 | 155,520 | 0.087 | 0.078 | 0.095 | 0 | 0 |
| Mach 0.84, alpha 3.06 deg | 2308 | −0.0005 | +0.00 | G2 | 368,640 | 0.068 | 0.058 | 0.077 | 2 | 0 |
| Mach 0.84, alpha 3.06 deg | 2308 | −0.0005 | +0.00 | G3 | 958,320 | 0.064 | 0.058 | 0.070 | 4 | 0 |
| Mach 0.84, alpha 3.06 deg | 2308 | −0.0005 | +0.00 | G4 | 2,430,000 | 0.064 | 0.062 | 0.066 | 4 | 0 |
| Mach 0.695, alpha 0 deg | 2551 | +0.0027 | +0.06 | G1 | 155,520 | 0.077 | 0.065 | 0.088 | 0 | 0 |
| Mach 0.695, alpha 0 deg | 2551 | +0.0027 | +0.06 | G2 | 368,640 | 0.055 | 0.041 | 0.066 | 0 | 0 |
| Mach 0.695, alpha 0 deg | 2551 | +0.0027 | +0.06 | G3 | 958,320 | 0.043 | 0.028 | 0.055 | 0 | 0 |
| Mach 0.88, alpha 4 deg | 2591 | +0.0031 | +0.07 | G1 | 155,520 | 0.131 | 0.105 | 0.153 | 52 | 19 |
| Mach 0.88, alpha 4 deg | 2591 | +0.0031 | +0.07 | G2 | 368,640 | 0.128 | 0.079 | 0.164 | 62 | 18 |
| Mach 0.88, alpha 4 deg | 2591 | +0.0031 | +0.07 | G3 | 958,320 | 0.172 | 0.074 | 0.232 | 83 | 15 |

![Pressure on ever finer grids against the tunnel, at two conditions](validation/figures/refinement_cp.png)

*Pressure on ever finer grids against the tunnel, at two conditions. The darker the line, the finer the grid.*

> **Comment IC-TESTS.** *Which of the tests outside the marked group are worst, and what do they have in common?*
>
> Test 2542 (Mach 0.70, 6.1 degrees, RMS 0.142), test 2591 (Mach 0.88, 4.1 degrees, RMS 0.133) and test 2299 (Mach 0.92, 3.1 degrees, RMS 0.113). In all three the simulated flow over the outer wing separates and the readings do not show it yet.
> 
> - **Where it starts.** At 0.90 of the semispan the wall shear turns round at 0.03 chord in test 2542, right behind the nose, as in the marked tests 2565 and 2564 (0.03 and 0.04 chord). In tests 2591 and 2299 it turns round behind the shock, at 0.25 and 0.37 chord. In all three it stays reversed to beyond 0.9 chord, and around the worst section 87 %, 81 % and 58 % of the upper surface are affected.
> - **What the taps show.** The measured suction goes on where the simulated one has already collapsed. The largest differences are +0.92 at 0.05 chord, +0.63 at 0.22 chord and +0.57 at 0.42 chord.
> - **Our rule for marking tests was wrong in two places.** We had marked the tests from 5 degrees at Mach 0.84 and above. Large separation also appears at Mach 0.70 and 6 degrees and at Mach 0.88 and 4 degrees. Near Mach 0.92 test 2299 at 3.1 degrees was not marked and is worse than test 2584 at 5.1 degrees, which was (RMS 0.093).
> - **Reversed flow alone does not decide, nor does the place where it starts.** Test 2584 turns round at 0.25 chord at 0.90 of the semispan, like test 2591, and has an RMS of 0.093 against 0.133. The difference lies in the tunnel: in test 2584 the measured pressure near the trailing edge has fallen as well, in test 2591 it has not.
> 
> The 21 other tests outside the marked group lie between 0.054 and 0.090. In 20 of them section 5 is the worst. That is largely the work of its two flagged taps: without them another section is the worst in 13 of these 20.

### Scenario runs

At angles of attack of five and six degrees near the Mach number of test 2308 the simulated flow separates on the outer half of the wing, close behind the leading edge towards the tip, and the error against the tunnel is several times that of test 2308. Labelled runs are to show where that comes from: test 2565 with a plain scheme for the gradient of the velocity (`Gauss linear`), with the frozen settings from an attached flow and with SU2, and the plain scheme at two more tests, all on G2. The frozen settings on a finer grid came later, and last SU2 with the SST model at test 2565 and at test 2308. The runs were planned after the results of these tests were known (`campaign/PLAN.md`, block S).

They are no results: they count for no target, stand in no other table, figure or number of this report, and are not in the dataset or the surrogate. Nothing here is a claim of agreement with an experiment. The scenario runs that `docs/plan/validation_plan.md` had foreseen are among them: test 2308 with a slightly higher and a slightly lower angle of attack, and with the SST model. The grid of NASA's codes, marked "if time allows" there, was not used.

A flow counts as separated here if the wall shear points upstream on at least 5 % of the area of the upper side between 0.02 and 0.25 of the chord and between 0.50 and 0.95 of the semispan. The training runs of the surrogate are sorted by the same definition (`surrogate/m6/regimes.py`).

Ended so far: 10 of 10 planned runs. The free stream of 7 HiSA scenario runs was read back from the stored solution (`campaign/runs_scenario.csv` lists the runs): 7 have that of their condition. For each test the first row is the run of this report:

| test | set-up | start of the run | end of the run | settings and start as planned | reversed flow behind the nose, % of the area | it begins at x/c, 0.65 | it begins at x/c, 0.80 | it begins at x/c, 0.90 | turbulent from x/c, 0.65 |
|:---|:---|:---|:---|:---|---:|:---|:---|:---|---:|
| 2565 | HiSA, frozen settings, the run of this report | hisa_g2_m08349_a0565_swp, separated | converged |  | 64.5 | 0.116 | 0.033 | 0.032 | 0.0303 |
| 2565 | HiSA, `Gauss linear` for the gradient of the velocity | test 2563, attached | converged | yes | 69.3 | 0.097 | 0.041 | 0.038 | 0.0005 |
| 2565 | HiSA, frozen settings | test 2563, attached | converged | yes | 64.5 | 0.116 | 0.033 | 0.032 | 0.0303 |
| 2565 | HiSA, frozen settings, grid G3 | test 2565, separated | not converged | yes | 76.8 | 0.063 | 0.031 | 0.034 | 0.0234 |
| 2565 | SU2, its frozen settings | uniform flow | converged | yes | 66.2 | 0.111 | 0.039 | 0.034 | 0.0005 |
| 2565 | SU2 with the SST model, otherwise its frozen settings | uniform flow | converged | yes | 71.6 | 0.099 | 0.036 | 0.034 | 0.0005 |
| 2564 | HiSA, frozen settings, the run of this report | hisa_g2_m08569_a0543_swp, separated | converged |  | 29.9 | 0.360 | 0.151 | 0.042 | 0.0299 |
| 2564 | HiSA, `Gauss linear` for the gradient of the velocity | test 2563, attached | converged | yes | 37.2 | 0.306 | 0.100 | 0.046 | 0.0005 |
| 2308 | HiSA, frozen settings, the run of this report | hisa_g2_m08400_a0306_nasa, attached | converged |  | 0.3 | none | none | 0.287 | 0.0300 |
| 2308 | HiSA, `Gauss linear` for the gradient of the velocity | test 2308, attached | converged | yes | 0.3 | none | none | 0.282 | 0.0005 |
| 2308 | HiSA, frozen settings, +0.3 degrees | test 2308, attached | converged | yes | 0.0 | none | none | 0.293 | n/a |
| 2308 | HiSA, frozen settings, −0.3 degrees | test 2308, attached | converged | yes | 0.3 | none | none | none | n/a |
| 2308 | SU2 with the SST model, otherwise its frozen settings | uniform flow | converged | yes | 0.3 | none | none | 0.280 | 0.0005 |

Another ramp of the pseudo-time step (CFL number) than in the run of this report was used by `hisa_g2_m08395_a0306_scn_gl` (1 to 50 instead of 0.1 to 20), `hisa_g2_m08395_a0336_scn_ap` (1 to 50 instead of 0.1 to 20), `hisa_g2_m08395_a0276_scn_am` (1 to 50 instead of 0.1 to 20). It is the way to the steady state and does not change the equations.

In the measurement of test 2565 the steepest compression on the upper side lies at x/c 0.35 to 0.40 at 0.65 of the semispan, 0.20 to 0.25 at 0.80 of the semispan and 0.22 to 0.26 at 0.90 of the semispan.

RMS of the difference from the tunnel at the taps:

| test | set-up | all taps | section 1 | section 2 | section 3 | section 4 | section 5 | section 6 | section 7 |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2565 | HiSA, frozen settings, the run of this report | 0.286 | 0.069 | 0.112 | 0.297 | 0.289 | 0.345 | 0.333 | 0.346 |
| 2565 | HiSA, `Gauss linear` for the gradient of the velocity | 0.286 | 0.067 | 0.113 | 0.298 | 0.283 | 0.340 | 0.342 | 0.345 |
| 2565 | HiSA, frozen settings | 0.286 | 0.069 | 0.112 | 0.297 | 0.289 | 0.345 | 0.334 | 0.346 |
| 2565 | HiSA, frozen settings, grid G3 | 0.274 | 0.068 | 0.131 | 0.321 | 0.276 | 0.300 | 0.311 | 0.335 |
| 2565 | SU2, its frozen settings | 0.298 | 0.061 | 0.098 | 0.288 | 0.277 | 0.360 | 0.360 | 0.382 |
| 2565 | SU2 with the SST model, otherwise its frozen settings | 0.289 | 0.060 | 0.111 | 0.288 | 0.276 | 0.344 | 0.343 | 0.367 |
| 2564 | HiSA, frozen settings, the run of this report | 0.244 | 0.084 | 0.077 | 0.134 | 0.258 | 0.322 | 0.310 | 0.289 |
| 2564 | HiSA, `Gauss linear` for the gradient of the velocity | 0.240 | 0.076 | 0.093 | 0.179 | 0.285 | 0.320 | 0.269 | 0.276 |
| 2308 | HiSA, frozen settings, the run of this report | 0.068 | 0.070 | 0.056 | 0.043 | 0.057 | 0.097 | 0.045 | 0.081 |
| 2308 | HiSA, `Gauss linear` for the gradient of the velocity | 0.069 | 0.068 | 0.057 | 0.045 | 0.056 | 0.098 | 0.045 | 0.084 |
| 2308 | HiSA, frozen settings, +0.3 degrees | 0.079 | 0.087 | 0.068 | 0.069 | 0.084 | 0.100 | 0.059 | 0.077 |
| 2308 | HiSA, frozen settings, −0.3 degrees | 0.074 | 0.059 | 0.063 | 0.048 | 0.048 | 0.105 | 0.055 | 0.099 |
| 2308 | SU2 with the SST model, otherwise its frozen settings | 0.063 | 0.064 | 0.050 | 0.045 | 0.053 | 0.092 | 0.040 | 0.072 |

RMS of the change of Cp at the taps against the run of this report:

| test | set-up | all taps | section 1 | section 2 | section 3 | section 4 | section 5 | section 6 | section 7 |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2565 | HiSA, `Gauss linear` for the gradient of the velocity | 0.020 | 0.012 | 0.015 | 0.038 | 0.021 | 0.012 | 0.012 | 0.018 |
| 2565 | HiSA, frozen settings | 0.001 | 0.000 | 0.000 | 0.001 | 0.001 | 0.000 | 0.001 | 0.001 |
| 2565 | HiSA, frozen settings, grid G3 | 0.053 | 0.033 | 0.058 | 0.091 | 0.027 | 0.059 | 0.038 | 0.039 |
| 2565 | SU2, its frozen settings | 0.039 | 0.024 | 0.046 | 0.046 | 0.035 | 0.032 | 0.041 | 0.045 |
| 2565 | SU2 with the SST model, otherwise its frozen settings | 0.039 | 0.024 | 0.050 | 0.051 | 0.027 | 0.030 | 0.044 | 0.042 |
| 2564 | HiSA, `Gauss linear` for the gradient of the velocity | 0.046 | 0.022 | 0.028 | 0.066 | 0.075 | 0.021 | 0.056 | 0.025 |
| 2308 | HiSA, `Gauss linear` for the gradient of the velocity | 0.006 | 0.007 | 0.006 | 0.007 | 0.005 | 0.005 | 0.007 | 0.006 |
| 2308 | HiSA, frozen settings, +0.3 degrees | 0.033 | 0.025 | 0.030 | 0.035 | 0.039 | 0.031 | 0.034 | 0.035 |
| 2308 | HiSA, frozen settings, −0.3 degrees | 0.034 | 0.025 | 0.031 | 0.035 | 0.042 | 0.036 | 0.036 | 0.035 |
| 2308 | SU2 with the SST model, otherwise its frozen settings | 0.023 | 0.019 | 0.026 | 0.025 | 0.024 | 0.023 | 0.019 | 0.023 |

Lift, drag and skin friction near the nose:

| test | set-up | CL | CD, counts | pressure part, counts | friction part, counts | 1000 Cf, upper side at 0.65, 0 to 1 % of the chord | 1000 Cf, upper side at 0.65, 1 to 2 % of the chord | 1000 Cf, upper side at 0.65, 5 to 10 % of the chord |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|
| 2565 | HiSA, frozen settings, the run of this report | 0.4185 | 573.4 | 537.5 | 35.9 | 4.2 | 4.3 | 3.6 |
| 2565 | HiSA, `Gauss linear` for the gradient of the velocity | 0.4125 | 578.2 | 536.1 | 42.2 | 7.0 | 7.2 | 2.7 |
| 2565 | HiSA, frozen settings | 0.4186 | 573.5 | 537.6 | 35.9 | 4.2 | 4.3 | 3.6 |
| 2565 | HiSA, frozen settings, grid G3 | 0.4077 | 554.1 | 516.6 | 37.4 | 4.3 | 4.3 | 1.3 |
| 2565 | SU2, its frozen settings | 0.4176 | 561.9 | 520.5 | 41.5 | 6.1 | 6.3 | 1.7 |
| 2565 | SU2 with the SST model, otherwise its frozen settings | 0.4056 | 546.3 | 507.5 | 38.8 | 5.9 | 6.1 | 1.1 |
| 2564 | HiSA, frozen settings, the run of this report | 0.3980 | 451.3 | 412.3 | 39.0 | 4.1 | 4.2 | 4.1 |
| 2564 | HiSA, `Gauss linear` for the gradient of the velocity | 0.3810 | 451.2 | 405.9 | 45.3 | 6.7 | 7.2 | 4.1 |
| 2308 | HiSA, frozen settings, the run of this report | 0.2658 | 193.3 | 148.1 | 45.2 | 3.9 | 4.3 | 4.2 |
| 2308 | HiSA, `Gauss linear` for the gradient of the velocity | 0.2618 | 200.4 | 148.4 | 51.9 | 6.3 | 7.2 | 4.2 |
| 2308 | HiSA, frozen settings, +0.3 degrees | 0.2921 | 215.9 | 171.2 | 44.6 | 3.9 | 4.3 | 4.2 |
| 2308 | HiSA, frozen settings, −0.3 degrees | 0.2392 | 173.7 | 128.1 | 45.6 | 3.8 | 4.2 | 4.2 |
| 2308 | SU2 with the SST model, otherwise its frozen settings | 0.2620 | 171.8 | 122.5 | 49.3 | 5.4 | 6.1 | 3.9 |

![Scenario runs of test 2565: pressure at three stations](validation/figures/scenario_cp.png)

*Scenario runs of test 2565: pressure at three stations. Every run is on G2.*

Not there, or not to be read as a steady state:

- `hisa_g3_m08372_a0606_scn`: not converged (range CL 0.13 %, CD 1.4 counts, CMy 0.11 % over the last 500 iterations)

The rule for reading the three runs of test 2565 was written down before any of them had a result: "if the flow at 2565 stays attached with `Gauss linear` and with SU2 and separates with the frozen settings, the failure comes from the set-up; if it separates in all three, from the model or from the steady method; if the frozen settings stay attached from the attached start, the solution at this condition depends on the start; anything else is reported as it is."

The wall shear points upstream on 69.3 % of the area behind the nose with `Gauss linear`, on 66.2 % with SU2 and on 64.5 % with the frozen settings from an attached start. So the flow separates in all three runs. By the rule the failure at test 2565 comes from the model or from the steady method.

The rule does not name the grid, and its three runs are all on G2. So the frozen settings were run on G3 too, after the three had been read. State of that run: not converged (range CL 0.13 %, CD 1.4 counts, CMy 0.11 % over the last 500 iterations), so it has not settled. The grid stays an open cause.

How that run would be read was written down before it started: "if it separates, a grid with 2.6 times as many cells does not remove the separation; if it is attached, the failure comes from the grid and the statement above is withdrawn; if it has not settled when the report is closed, it is shown with its state and the grid stays an open cause."

All these runs use Spalart-Allmaras, so they cannot tell a fault of this model from a fault of the steady method. So SU2 was run with the SST model too, on the same grid and from a uniform flow, after the others had been read. There the wall shear points upstream on 71.6 % of the area behind the nose, so the flow separates as well. The failure is not special to Spalart-Allmaras.

This reading was written down before the run started as well: "if it separates, the failure is not special to Spalart-Allmaras; if it is attached, the failure comes from that model; if it has not settled when the report is closed, it is shown with its state and says nothing about the model."

An error of the flow angle does little at test 2308. With −0.3 degrees and +0.3 degrees the pressure at the taps changes by 0.034 and 0.033 (RMS of Cp), and the RMS difference from the readings is 0.074 and 0.079, against 0.068 at the angle of the test.

> **Comment IC-CAUSE.** *Do others find the same flow at this test?*
>
> Yes, with the same turbulence model. We looked this up after the runs, and the rule above does not use it.
> 
> - **The same test in another code.** Sun and others (2025) computed it with this model. In their figure 14 the suction collapses right behind the nose from 0.80 of the semispan outwards, as in our runs. With a changed production term of the model the plateau is back, but the shock then stands too far aft. So in that code the turbulence model decides whether the flow separates.
> - **Known since 1993.** Rumsey and Vatsa found the shock of this model upstream of the measured one on the outer wing, with separation behind it, at a test with a smaller separation. The conditions are not legible in the public copy, but the measured pressures in their figure 7 are those of test 2564 and in figure 6 those of test 2565.
> - **A small error of the flow angle does not explain it.** The training run at Mach 0.835 and 5.65 degrees, 0.4 degrees below this test, still has reversed flow on 56 % of the area behind the nose. In the simulation the pressure near the trailing edge breaks down about one degree too early or more, and near Mach 0.84 and 0.88 separated flow reaches the trailing edge at the same angle. An error of that size in the angle is not likely either: at test 2308 the RMS grows with 0.3 degrees less (0.074) and with 0.3 degrees more (0.079) than at the angle of the test (0.068).
> - **What all our runs leave out stays open too:** the walls of the tunnel, the plate at the root, the free transition of the boundary layer, and any motion in time, because every run is steady.
> - **A good match can mislead.** At test 2565 the same paper used another model. It followed the measured pressures as long as the scheme added much numerical dissipation. With less of it the shock moved far upstream, and the flow separated on a large scale and became unsteady. Our grid study at Mach 0.88 and 4 degrees points the same way: on the finest grid the separation next to the tip is largest and the pressure lies farthest from the tunnel, although the separated area of the whole wing is smallest there. So a run that matches such a test on one grid has not yet shown that it is right.

## Uncertainty

The parts of u_val at the taps of test 2308. They are taken as independent. A part that is missing is not zero, it is not known:

| part, as a standard uncertainty of Cp | where it comes from | how it is read | in u_val | RMS over the taps, G3 | median, G3 | RMS over the taps, G2 | median, G2 |
|:---|:---|:---|:---|---:|---:|---:|---:|
| grid, u_h | grid study at the NASA case, U95 / 1.15 | 95 % value | yes | 0.1414 | 0.0284 | 0.1846 | 0.0459 |
| iterative, u_it | no iteration history of Cp at the taps is stored |  | no | n/a | n/a | n/a | n/a |
| Mach number, ±0.001 | runs with a changed value on G2 | uniform bound | yes | 0.0034 | 0.0006 | 0.0034 | 0.0006 |
| angle of attack, ±0.03 deg | runs with a changed value on G2 | uniform bound | yes | 0.0020 | 0.0010 | 0.0020 | 0.0010 |
| tunnel reading, ±0.02 | accuracy stated in AR-138 | 95 % value | yes | 0.0100 | 0.0100 | 0.0100 | 0.0100 |
| together, u_val | root of the sum of the squares | independent parts |  | 0.1418 | 0.0308 | 0.1849 | 0.0470 |

On G3 the grid part makes up 99.4 % of the mean square of u_val. If the RMS of a part is far above its median, a few taps carry most of it. The table of places in the section on test 2308 shows where. An interval of ± 2 u_val stands for about 95 % only if the errors are normally distributed. At taps near a shock this cannot be assumed.

Not in u_val are the error of the turbulence model and the effects of the tunnel, which are what E is meant to show. Also missing are the error caused by the poor cells at the tip and the change of the grid uncertainty from the NASA case to the condition of a test.

Lift, drag and pitching moment are not compared with the tunnel. Their grid uncertainty is in the tables of V2 (finest grid) and V7 (G2), their iterative uncertainty in the table of V6.

## Iteration histories

A HiSA run counts as converged if, over the last 500 iterations, CL stays within 0.1 %, CD within 0.5 counts and CMy within 0.5 %, and if the residual lies at least 3 orders of magnitude below that of a uniform start or stays level.

In all 85 HiSA runs used here the residual did not reach 3 orders below that of a uniform start. It settled 1.8 to 2.3 orders below it and stayed level. 6 runs of these began with a uniform flow. 79 runs of these began with the solution of another run, 2.4 to 2.5 orders below a uniform start already. In all of them the residual rose by 0.1 to 0.7 orders to its final level. Where the residual stayed level, "converged" means that the forces are steady, not that the residual is small.

Below an angle of attack of 0.5 degrees a percentage of CL or CMy means nothing. There a run counts if CL stays within 2.7e−04, CMy within 9.5e−04 and CD within 0.5 counts, whatever word its monitor ended with (appendix B). 14 runs count in this way.

SU2 runs stop by a rule on the same three coefficients without a condition on the residual (`cfd/su2/monitor.py`).

![Residual and force histories of the main cases](validation/figures/histories.png)

*Residual and force histories of the main cases. Grey: the last fifth of the iterations, used for the mean. Curves leave the plot in the start-up phase. A run that starts from another solution begins with a low residual.*

## What this report does not show

- AR-138 publishes no forces. Nothing here compares lift, drag or pitching moment with the tunnel.
- Tunnel walls, the splitter plate at the wing root, free transition, a possible upwash and the bending of the model are neither simulated nor corrected. They are part of the difference E. This report does not say how large they are.
- AR-138 states the accuracy of Cp at one Mach number and without a confidence level. Reading it as a 95 % value is an assumption.
- Where the flow separates over a large area, steady RANS is not expected to predict the pressure. Results of the marked tests are not as reliable as those of test 2308.
- The simulated wing has a sharp trailing edge, the model a blunt one. The comparison close to the trailing edge is affected.
- The grids are of poor quality at the rounded tip on every level, so a comparison within this grid family cannot show an error caused by it. This concerns stations 6 and 7 first.
- The grid uncertainty comes from one condition and is applied to others. For most tests this is an assumption.
- The input uncertainty covers Mach number and angle of attack only.
- Tap 11 of section 5 shows the same pattern as the two flagged taps. It stays in, because the plan was fixed with two taps.
- Nothing here says anything about the surrogate model.

## Provenance and how to repeat

One command remakes this file and everything in `report/validation/`:

```
python analysis/validation/run.py
```

It reads the case records, the tunnel table, NASA's files, the flat-plate result and the facts in `analysis/validation/evidence/`, which `collect.sh` in that folder collects from the machines. `analysis/validation/refresh.sh` does the same on machine 2 for the laptop. Every table is also in `report/validation/tables/` as CSV with full precision. `values.csv` lists each number quoted in the text with its unit, definition, status and case ids. `fields.csv` gives the unit and definition of the numbers in the tables. `files.csv` lists the sha256 of every file that was read.

| results | cases | solver and version | grids | other files, sha256 (first 12 digits) |
|:---|:---|:---|:---|:---|
| set-up of every record | none | n/a | n/a | frozen_setup.json ee2a0c6413cb |
| V1 | none | n/a | n/a | results.json c480b15e4b17, flat_plate_schemes.json b57d78bee34b |
| V2 | hisa_g4_m08400_a0306_nasa, hisa_g3_m08400_a0306_nasa, hisa_g2_m08400_a0306_nasa, hisa_g1_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G1, G2, G3, G4 | none |
| V3 | hisa_g3_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G3 | combined_forces_pitchmom_maxmut.dat 054428ae6363 |
| V4 | hisa_g4_m08400_a0306_nasa, hisa_g3_m08400_a0306_nasa, hisa_g2_m08400_a0306_nasa, hisa_g1_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G1, G2, G3, G4 | band: Diskin and others 2018, table 5 (see References) |
| V5 | hisa_g3_m08400_a0306_nasa, su2_g3_m08400_a0306_nasa, hisa_g1_m08400_a0306_nasa, su2_g1_m08400_a0306_nasa, hisa_g2_m08400_a0306_nasa, su2_g2_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1, su2 v8.6.0 | G1, G2, G3 | limiter_spread.json bd13d448e050 |
| V6 | 84 cases, marked in the next table | hisa tag validated-v2606, commit f6171c1 | G1, G2, G3, G4 | none |
| V7 | hisa_g4_m08400_a0306_nasa, hisa_g3_m08400_a0306_nasa, hisa_g2_m08400_a0306_nasa, hisa_g1_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G1, G2, G3, G4 | none |
| V7, other conditions | hisa_g1_m06950_a0000_swp, hisa_g2_m06950_a0000_swp, hisa_g3_m06950_a0000_swp, hisa_g1_m08800_a0400_swp, hisa_g2_m08800_a0400_swp, hisa_g3_m08800_a0400_swp | hisa tag validated-v2606, commit f6171c1 | G1, G2, G3 | none |
| A1 to A4 | hisa_g3_m08395_a0306_tun, hisa_g2_m08395_a0306_tun | hisa tag validated-v2606, commit f6171c1 | G2, G3 | agard_ar138_m6.csv 8fff0107961e |
| input uncertainty | hisa_g2_m08415_a0306_sens, hisa_g2_m08375_a0306_sens, hisa_g2_m08395_a0311_sens, hisa_g2_m08395_a0301_sens | hisa tag validated-v2606, commit f6171c1 | G2 | none |
| all other tests | 30 cases, marked in the next table | hisa tag validated-v2606, commit f6171c1 | G2 | agard_ar138_m6.csv 8fff0107961e |
| solutions of NASA | none | n/a | n/a | CFL3D_OM6_A3p06_CP.dat 90ceb4e54351, CFL3D_OM6_A3p06_CPCF.dat d918ca18f0d9, FUN3D_OM6_A3p06_CP.dat 781e2aaf5d19, FUN3D_OM6_A3p06_CPCF.dat 57796a17b676, USM3D_OM6_A3p06_CP.dat f654e515597a, combined_forces_pitchmom_maxmut.dat 054428ae6363 |

Records used, with the first digits of the sha256 of their files:

| case | solver and version | grid | used for | case.json | taps.csv | sections.csv | history.csv |
|:---|:---|:---|:---|:---|:---|:---|:---|
| hisa_g0_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G0 | V2 grid study | c030be9ccb75 | e712421026d7 | cc449fe7e1d9 | 98efad80e602 |
| hisa_g1_m06950_a0000_swp | hisa tag validated-v2606, commit f6171c1 | G1 | V7 uncertainty of G2 at another condition; grid study against the tunnel test next to it; V6 iterative error | f7ca13cc0fc1 | 0fd6e68850bf | da9971b9a735 | b8e6b42cfc47 |
| hisa_g1_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G1 | V2 grid study; V4 continuum estimate; V5 second solver; V7 uncertainty of G2; grid study against the tunnel test next to it; place where the boundary layer becomes turbulent; V6 iterative error | db556194cc74 | db16f1b6dbf2 | de2ae1842433 | d3c766f68ffe |
| hisa_g1_m08800_a0400_swp | hisa tag validated-v2606, commit f6171c1 | G1 | V7 uncertainty of G2 at another condition; grid study against the tunnel test next to it; V6 iterative error | 9096718901e1 | 988ca5073704 | 4fa40603ee9e | 7c09df7f1f77 |
| hisa_g2_m06950_a0000_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V7 uncertainty of G2 at another condition; grid study against the tunnel test next to it; V6 iterative error | 8a8c231acbd7 | 515566f19629 | af07b021c271 | 9533bcc16c78 |
| hisa_g2_m06950_a0300_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 38a4e38e5555 | d798dc92d079 | c198b1c9957b | 69fa9620a8df |
| hisa_g2_m06950_a0610_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 0c059ba92e55 | 74a4f59d73ea | 3ff559b266f5 | f0c10d7b5ca1 |
| hisa_g2_m06971_a0609_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 7fc78c01a1ed | ee100f59d0fa | 502ca7e17c73 | c47895bad1cb |
| hisa_g2_m06977_a0006_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | ada79b9b48f5 | 0e0364ba582b | bab5b8bce59d | 52ab3137534b |
| hisa_g2_m06990_a0306_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | f1f532c693a9 | b7e6baaf97cf | c362d00e62f6 | 0c023d9571bd |
| hisa_g2_m06998_a0004_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | b9cd7436ab96 | 7b5a86270b7e | fd98106266d7 | 4ab929aa4add |
| hisa_g2_m07001_a0206_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | c8f77b00e6d5 | 9d174e8d2030 | 2ada0c44b873 | e5d33695adbf |
| hisa_g2_m07003_a0108_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | ad2303a744f1 | 2348dede17c0 | e37677042982 | 5d45678bf1d9 |
| hisa_g2_m07009_a0408_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | a9ce758bc15b | e751658e75f9 | 4cdc4ab57d62 | 17c601bd34fd |
| hisa_g2_m07019_a0506_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 4acb5f600712 | 7199265827ad | 06125d57d8ee | a54376c46787 |
| hisa_g2_m07071_a0521_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 2d690b857fea | 88df14ac388c | eb9de1d96f99 | a1e365561380 |
| hisa_g2_m07126_a0252_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 3f5b76347fef | cb20d0a27c3f | 287aa7ed1007 | ee46a394f03c |
| hisa_g2_m07199_a0562_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 8de7817c056f | e2e8644ad636 | bdbac2faf78d | e5bab66d3198 |
| hisa_g2_m07233_a0012_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 401d4b5e3c62 | 3b788c14569b | ce2e3642ffb2 | 2b82c7f8fb1b |
| hisa_g2_m07308_a0471_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | a43083044c26 | befff7dea899 | 2b0a28cf9a3c | 8d8a2dc56213 |
| hisa_g2_m07412_a0083_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 6384c3a23fe3 | d23bf2eb00c1 | 11a9351656f8 | 86be663d05da |
| hisa_g2_m07417_a0042_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 5f93ec271724 | c4a18e91165b | cf06992080ea | f9237fdef2a6 |
| hisa_g2_m07467_a0393_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 0964a758c2e1 | 4e0d78998db5 | 0ae384af849e | d01c65716655 |
| hisa_g2_m07562_a0366_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | ee8d544b1fda | 4c861c1d4c91 | d1f6d1ca9b2b | 3b097ecbd116 |
| hisa_g2_m07664_a0266_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | e4e032d07174 | 912d7969c42b | cb24a9bcceb5 | ee79166fb44c |
| hisa_g2_m07763_a0075_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | c3ffa945c401 | ff1c2e7cddb2 | acce681cc874 | e8c8f19a2313 |
| hisa_g2_m07809_a0400_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | adee2de60221 | c30ded5ef909 | 440fc5b520bb | fab603257af9 |
| hisa_g2_m07825_a0497_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 3996e97e1968 | 5cde9eea990d | afd890b353aa | d75e667f9ee1 |
| hisa_g2_m07884_a0240_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | bef5f4bab2f6 | 3e1984790c6c | 3daedec99ff2 | 6792037645fd |
| hisa_g2_m08010_a0444_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 0d36288f5909 | b6602faddcf7 | 2cd28831ff99 | 5632d1c32242 |
| hisa_g2_m08046_a0206_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | f1eb3d2170d5 | 655341bffdb2 | 67e21228a85c | 5bc9b70a3a1a |
| hisa_g2_m08100_a0000_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 973ce57255a9 | 4e5a4a7bd149 | b450e3d1c02e | 7d447cddfe6b |
| hisa_g2_m08100_a0610_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | ff6ea4f06c66 | d32fb521a9a3 | b2d27cb12d0b | 7b89307a1f16 |
| hisa_g2_m08121_a0453_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 1e4e9b7e1359 | 551b2fcbe41b | 6bc39e84569b | 3514b75ba238 |
| hisa_g2_m08223_a0103_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 377be487d16a | 250d83eab547 | 95f31e5302a5 | 59b68eb87dd4 |
| hisa_g2_m08339_a0163_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 555733423f4d | 7cbb6a07c63b | e1cff85e9d01 | 599fbc9bb9ce |
| hisa_g2_m08349_a0565_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | e938ecb50fa7 | 26e7a509d2ce | c989edb332e9 | c0d587bfa8a3 |
| hisa_g2_m08359_a0408_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; place where the boundary layer becomes turbulent; V6 iterative error | 5dd495a02a31 | 2061960bd87c | a434a353ac1d | 10c83cde90d1 |
| hisa_g2_m08371_a0003_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 4f01ca011c3d | 5a90f8830906 | 8071ee33c450 | b02fb7fbfa93 |
| hisa_g2_m08372_a0606_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; place where the boundary layer becomes turbulent; base of a scenario run; V6 iterative error | d4a2f4257215 | bc7f0f6a12ee | 7add39e7705c | 7b7b1caae7b4 |
| hisa_g2_m08375_a0306_sens | hisa tag validated-v2606, commit f6171c1 | G2 | input uncertainty; V6 iterative error | 5d8034a4a6ad | 8be47e3f618e | f4c2b550d51b | 39f92ec48d2f |
| hisa_g2_m08386_a0206_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 3ba9bff1c91c | fece9c06d6ad | b9922df78a6d | c1a5e32ec472 |
| hisa_g2_m08395_a0301_sens | hisa tag validated-v2606, commit f6171c1 | G2 | input uncertainty; V6 iterative error | b0706d838ef6 | 8f846409fc2c | f65cf4af8bcc | ed809e6e36fb |
| hisa_g2_m08395_a0306_tun | hisa tag validated-v2606, commit f6171c1 | G2 | input uncertainty; test 2308 on G2, for information; tunnel tests on G2; place where the boundary layer becomes turbulent; base of a scenario run; V6 iterative error | d0d82f57bdf2 | 9dd460ea1e74 | ef5f50301344 | 6c2dc3146577 |
| hisa_g2_m08395_a0311_sens | hisa tag validated-v2606, commit f6171c1 | G2 | input uncertainty; V6 iterative error | 7ec28285f559 | 3d1992d3bcc3 | 5f0e8797b4da | 64c5b2bfa024 |
| hisa_g2_m08398_a0107_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | bc80109da72c | 48c94b3c0400 | 3b356ab0abf4 | 78d55f0535e5 |
| hisa_g2_m08399_a0004_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | eaa35d840580 | 9bf49713915c | 1050dcfd4abe | fe5cc684f950 |
| hisa_g2_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G2 | V2 grid study; V4 continuum estimate; V5 second solver; V7 uncertainty of G2; grid study against the tunnel test next to it; distance between the solutions; place where the boundary layer becomes turbulent; V6 iterative error | 169bf579ec15 | 0b909928eb62 | 38d6afa5765f | 77401435055b |
| hisa_g2_m08402_a0322_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 81b98f8eed14 | d37de75094ff | 9c078319240a | e403a6fb4f1a |
| hisa_g2_m08415_a0306_sens | hisa tag validated-v2606, commit f6171c1 | G2 | input uncertainty; V6 iterative error | 19a74140c0ea | 363569bcd6a8 | f253e675ef79 | 12e0d01931a9 |
| hisa_g2_m08425_a0142_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | f05c9b16da20 | c5eedc914300 | 35079872b95c | 72008f9531f2 |
| hisa_g2_m08447_a0506_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; place where the boundary layer becomes turbulent; base of a scenario run; V6 iterative error | ca2728b16274 | cb8552b920d1 | 11719654f13d | 6f2df7e36141 |
| hisa_g2_m08569_a0543_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | eebc72fd77be | e949d933b331 | 2dcd89cdf9b5 | da3f72917b68 |
| hisa_g2_m08605_a0031_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 82afef0cdcf4 | 6f32d732aaf8 | 340f3949ab31 | 38f75e1602f2 |
| hisa_g2_m08747_a0311_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 75485d42324a | 25894d2c95e8 | db595c126992 | 749f783e3635 |
| hisa_g2_m08766_a0115_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | a11481506030 | d38bb8faa414 | 8300955f1475 | 9e72983dfbe8 |
| hisa_g2_m08800_a0400_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V7 uncertainty of G2 at another condition; grid study against the tunnel test next to it; V6 iterative error | 82b9b02b721f | 41fe3063409e | 1f4f41599569 | daa20250f017 |
| hisa_g2_m08803_a0205_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 6b8ec176e801 | ff1668836399 | b7a757f7e863 | dccf5dc198a8 |
| hisa_g2_m08808_a0507_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | f7b6fc5dd37a | a56940997af7 | 69873aaa25c3 | 5e040a4a035c |
| hisa_g2_m08809_a0306_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | a8d62b52b4d3 | ff7e17dbbce4 | 90b6194acab1 | 1dc41bdf11b5 |
| hisa_g2_m08823_a0425_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 929773130f32 | fd7ea8e55aa7 | b6f422febf5b | 173b4f0c3437 |
| hisa_g2_m08831_a0407_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 2f48528abd8c | 45a71c908ef7 | b4359f48eb8a | 50e061314edc |
| hisa_g2_m08833_a0108_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 88c52cbf1257 | 0be0d550c70a | cfb99d63912e | 5cb999e50894 |
| hisa_g2_m08840_a0003_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 82be8389d1f7 | f704da8d2c2c | 24b29db953ac | 3836cd0c6ba1 |
| hisa_g2_m08857_a0224_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 7875a4db362f | 5047604f4757 | d60959505806 | a2fc4ba4afbe |
| hisa_g2_m08868_a0607_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 444b21d486c3 | 8b99b007762f | b98e1a51d6d7 | 557bdf50b8ad |
| hisa_g2_m08932_a0346_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | b5e74ba79009 | d61b12cc2014 | 64bce433f363 | 5dedec479751 |
| hisa_g2_m09036_a0284_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 0aa0ae81ddf8 | c19b48213d6d | 7f61b751ce3d | 47d1dfe101dd |
| hisa_g2_m09093_a0170_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 506bbf80382a | 18ab70d3d392 | 1c475e18eadc | 99f7cbc00e4f |
| hisa_g2_m09108_a0593_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | d3ad103bef7f | ecf02ac43bf8 | 5876648602a4 | 2c6b91cd1cea |
| hisa_g2_m09180_a0205_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | e9116a79bed4 | bb68323de08f | 6b3017274c31 | 5f6bc44d04bc |
| hisa_g2_m09181_a0506_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 0cb320661ac3 | 0bb25da4dc34 | 34143d73fc07 | c9f37af7094d |
| hisa_g2_m09190_a0307_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | be29ec3b1ed7 | 3225b78c1eb2 | 456c89fafacd | 7536286916e9 |
| hisa_g2_m09207_a0003_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | b14659b8eac7 | 1c0b015ef20d | ae449d0a52c1 | b6bfc2d6a04f |
| hisa_g2_m09208_a0107_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | b15090580f63 | 65b75846c09e | c21488050184 | eed7efcef046 |
| hisa_g2_m09262_a0408_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 3d7f7fa5315a | 0c995667a0fa | b50b22b4a4b3 | 20d2a9c3f4c2 |
| hisa_g2_m09298_a0607_tun | hisa tag validated-v2606, commit f6171c1 | G2 | tunnel tests on G2; V6 iterative error | 177c6b098737 | f2df19eef79e | 1a3a7ea99c4c | abf018d69fd4 |
| hisa_g2_m09300_a0000_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | feca9b61a90b | c777b37bcb3f | db0c207ad057 | 9dc2aee939cf |
| hisa_g2_m09300_a0300_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 78af79ca42fa | 6a6309f28e9c | 431cdaea2416 | 2dff6a6e57c0 |
| hisa_g2_m09300_a0610_swp | hisa tag validated-v2606, commit f6171c1 | G2 | V6 iterative error | 00879c81e3ae | 85cd82ac0eec | c507f2f1ac4d | 6444a6110a9c |
| hisa_g3_m06950_a0000_swp | hisa tag validated-v2606, commit f6171c1 | G3 | V7 uncertainty of G2 at another condition; grid study against the tunnel test next to it; V6 iterative error | 0c62ac1d1a71 | a94ae77fe52c | 3b26f4a80635 | 4130b31749cf |
| hisa_g3_m08395_a0306_tun | hisa tag validated-v2606, commit f6171c1 | G3 | A1 to A4; V6 iterative error | ddcccd64ab05 | 37c0899c740e | 0b485df9cb8f | 9833b8ac5baf |
| hisa_g3_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G3 | V2 grid study; V3 code-to-code; V4 continuum estimate; V5 second solver; V7 uncertainty of G2; grid study against the tunnel test next to it; distance between the solutions; place where the boundary layer becomes turbulent; V6 iterative error | 1595d9b3e185 | c5990bbf3579 | 8ec14f1bf87a | a112ebed2b47 |
| hisa_g3_m08800_a0400_swp | hisa tag validated-v2606, commit f6171c1 | G3 | V7 uncertainty of G2 at another condition; grid study against the tunnel test next to it; V6 iterative error | 40cc5a9146e1 | 971468b4e8dd | 0ffe55aa3544 | e1bfe9153b9a |
| hisa_g4_m08400_a0306_nasa | hisa tag validated-v2606, commit f6171c1 | G4 | V2 grid study; V4 continuum estimate; V7 uncertainty of G2; grid study against the tunnel test next to it; distance between the solutions; place where the boundary layer becomes turbulent; V6 iterative error | 2eecd21ff064 | 717f6ea30f35 | 44bf346158c3 | 03c877d576f1 |
| su2_g1_m08400_a0306_nasa | su2 v8.6.0 | G1 | V5 second solver; place where the boundary layer becomes turbulent | 0b328686a903 | 650189a80f0b | 317b1bf5850f | 2e4eb13459e6 |
| su2_g2_m08400_a0306_nasa | su2 v8.6.0 | G2 | V5 second solver; place where the boundary layer becomes turbulent | 1548e4908122 | 52dd9a12dad6 | 8e72bed705c8 | f84cd463378a |
| su2_g3_m08400_a0306_nasa | su2 v8.6.0 | G3 | V5 second solver; distance between the solutions; place where the boundary layer becomes turbulent | a154b15129b3 | 5d1c68770a14 | 2cf384cc4481 | 45a5036ec73f |

| software | version |
|:---|:---|
| OpenFOAM ESI | v2606 (apt 2606.0~rc2-1) |
| Open MPI (for OpenFOAM, HiSA) | 4.1.6 |
| HiSA | tag validated-v2606, commit f6171c1 |
| SU2 | v8.6.0 linux64-mpi |
| MPICH (for SU2) | 4.2.0 |
| gcc / cmake / flex / bison | 13.3.0 / 3.28.3 / 2.6.4 / 3.8.2 |
| gmsh | 4.12.1 |
| uv | 0.14.0 |
| Python venv | 3.12.3 |
| Node.js / npm | v26.15.1 LTS / 11.21.3 |
| Xvfb / Mesa | 21.1.12 / 25.2.8 |

Known problems of the inputs:

- docs/plan/validation_plan.md says it was written at about 13:15 IST, but its sha256 was already recorded at 12:51 IST of that day. The clock time in the text is wrong. It was left as it is, because the file is fixed.

## References

- V. Schmitt and F. Charpin, Pressure Distributions on the ONERA-M6-Wing at Transonic Mach Numbers, in: Experimental Data Base for Computer Program Assessment, AGARD AR-138, 1979, chapter B1. The tunnel data.
- NASA Turbulence Modeling Resource, ONERA M6 wing, https://tmbwg.github.io/turbmodels/onerawingnumerics_val.html. Geometry, numerical case, solutions of CFL3D, FUN3D and USM3D, and the digital copy of tests 2308 and 2565.
- B. Diskin, W. K. Anderson, M. J. Pandya, C. L. Rumsey, J. L. Thomas, Y. Liu and H. Nishikawa, Grid Convergence for Three Dimensional Benchmark Turbulent Flows, 2018, https://ntrs.nasa.gov/citations/20190000713. The paper behind NASA's solutions; its table 5 is the band of the finest grids in V4.
- L. Eca and M. Hoekstra, Journal of Computational Physics 262 (2014) 104-130, doi 10.1016/j.jcp.2014.01.006. Grid uncertainty from four or more grids.
- I. B. Celik and others, Journal of Fluids Engineering 130 (2008) 078001, doi 10.1115/1.2960953. Grid convergence index from three grids.
- NIST IR 8298, https://nvlpubs.nist.gov/nistpubs/ir/2020/NIST.IR.8298.pdf. It explains the comparison method of ASME V&V 20, whose approach is followed here. The text of the standard itself was not available to this project, so no conformity is claimed.
- Summary of the 2020 workshop on the multivariate metric, http://web.tecnico.ulisboa.pt/ist12278/Workshop_MultivariateMetric_2020/html_files/MultivariateMetric_Summary.pdf. The measure R per section.
- X. Sun, X. Shan, Y. Liu and W. Zhang, Towards a Generalized SA Model: Symbolic Regression-Based Correction for Separated Flows, 2025, https://arxiv.org/abs/2503.09225. Test 2565 with the same turbulence model in another code.
- C. L. Rumsey and V. N. Vatsa, A Comparison of the Predictive Capabilities of Several Turbulence Models Using Upwind and Central-Difference Computer Codes, AIAA 93-0192, 1993, https://ntrs.nasa.gov/citations/20040129592. The M6 wing with separated flow.
- H. H. Pearcey, J. Osborne and A. B. Haines, The Interaction between Local Effects at the Shock and Rear Separation, in: Transonic Aerodynamics, AGARD CP-35, 1968, https://apps.dtic.mil/sti/tr/pdf/AD0685270.pdf. The classic source on trailing-edge divergence, cited for the term; the paper itself was not read for this project.

## Appendix A: every run, also those that failed or do not count

Every record in the case folder, except the scenario runs, which have their own section. If a run was continued, its wall time covers all parts, provided a campaign table lists the run. Without such a row it is the time of the last part.

| case | used | status | note | CL | range of CL, % | CD | range of CD, counts | CMy | iterations | wall time, h |
|:---|:---|:---|:---|---:|---:|---:|---:|---:|---:|---:|
| hisa_g0_m08400_a0306_nasa | yes | converged |  | 0.25349 | 0.089 | 0.024788 | 0.34 | −0.17983 | 2000 | 0.20 |
| hisa_g1_m06950_a0000_swp | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 6.3e-05, CD 0.49 counts, CMy 4.6e-05 over the last 500 iterations); the monitor says 'converged' | 0.00003 | n/a | 0.012676 | 0.49 | −0.00002 | 1300 | 0.24 |
| hisa_g1_m08400_a0306_nasa | yes | converged |  | 0.25939 | 0.090 | 0.022083 | 0.21 | −0.18415 | 2250 | 0.39 |
| hisa_g1_m08800_a0400_swp | yes | converged |  | 0.33127 | 0.086 | 0.041106 | 0.28 | −0.25089 | 1950 | 0.35 |
| hisa_g2_m06950_a0000_swp | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 7.1e-05, CD 0.15 counts, CMy 6.3e-05 over the last 500 iterations); the monitor says 'converged' | −0.00000 | n/a | 0.009743 | 0.15 | 0.00001 | 1250 | 0.55 |
| hisa_g2_m06950_a0300_swp | yes | converged |  | 0.21929 | 0.081 | 0.014684 | 0.29 | −0.15566 | 950 | 0.40 |
| hisa_g2_m06950_a0610_swp | yes | converged |  | 0.42733 | 0.038 | 0.035133 | 0.22 | −0.29695 | 3250 | 1.53 |
| hisa_g2_m06971_a0609_tun | yes | converged |  | 0.42691 | 0.035 | 0.035270 | 0.39 | −0.29663 | 700 | 0.32 |
| hisa_g2_m06977_a0006_tun | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 5.9e-05, CD 0.13 counts, CMy 4.6e-05 over the last 500 iterations); the monitor says 'converged' | 0.00446 | n/a | 0.009735 | 0.13 | −0.00318 | 1250 | 0.65 |
| hisa_g2_m06990_a0306_tun | yes | converged |  | 0.22409 | 0.059 | 0.014924 | 0.32 | −0.15894 | 700 | 0.41 |
| hisa_g2_m06998_a0004_tun | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 3.8e-05, CD 0.12 counts, CMy 1.9e-05 over the last 500 iterations); the monitor says 'converged' | 0.00297 | n/a | 0.009730 | 0.12 | −0.00212 | 1250 | 0.58 |
| hisa_g2_m07001_a0206_tun | yes | converged |  | 0.15145 | 0.084 | 0.012045 | 0.15 | −0.10772 | 1450 | 0.70 |
| hisa_g2_m07003_a0108_tun | yes | converged |  | 0.07943 | 0.099 | 0.010348 | 0.13 | −0.05652 | 1700 | 0.74 |
| hisa_g2_m07009_a0408_tun | yes | converged |  | 0.29682 | 0.082 | 0.019388 | 0.14 | −0.20909 | 1250 | 0.57 |
| hisa_g2_m07019_a0506_tun | yes | converged |  | 0.36380 | 0.094 | 0.025439 | 0.31 | −0.25366 | 800 | 0.36 |
| hisa_g2_m07071_a0521_swp | yes | converged |  | 0.37508 | 0.086 | 0.026808 | 0.32 | −0.26086 | 1300 | 0.53 |
| hisa_g2_m07126_a0252_swp | yes | converged |  | 0.18662 | 0.091 | 0.013303 | 0.15 | −0.13244 | 1650 | 0.75 |
| hisa_g2_m07199_a0562_swp | yes | converged |  | 0.40673 | 0.031 | 0.031188 | 0.46 | −0.28138 | 1400 | 0.62 |
| hisa_g2_m07233_a0012_swp | yes | not converged | counts by the absolute ranges for runs near zero lift (range CL 2.8e-05, CD 0.1 counts, CMy 1.9e-05 over the last 500 iterations); the monitor says 'not converged' | 0.00905 | n/a | 0.009728 | 0.10 | −0.00646 | 2400 | 1.26 |
| hisa_g2_m07308_a0471_swp | yes | converged |  | 0.34848 | 0.078 | 0.024286 | 0.17 | −0.24288 | 3400 | 1.50 |
| hisa_g2_m07412_a0083_swp | yes | converged |  | 0.06298 | 0.093 | 0.010115 | 0.10 | −0.04473 | 1250 | 0.57 |
| hisa_g2_m07417_a0042_swp | yes | limit cycle | counts by the absolute ranges for runs near zero lift (range CL 3.7e-05, CD 0.093 counts, CMy 2.5e-05 over the last 500 iterations); the monitor says 'limit cycle'; mean of the last window | 0.03202 | 0.114 | 0.009814 | 0.09 | −0.02279 | 2550 | 1.19 |
| hisa_g2_m07467_a0393_swp | yes | converged |  | 0.29654 | 0.080 | 0.019888 | 0.26 | −0.20760 | 950 | 0.42 |
| hisa_g2_m07562_a0366_swp | yes | converged |  | 0.27919 | 0.073 | 0.018662 | 0.20 | −0.19563 | 950 | 0.44 |
| hisa_g2_m07664_a0266_swp | yes | converged |  | 0.20553 | 0.096 | 0.014336 | 0.09 | −0.14484 | 1300 | 0.58 |
| hisa_g2_m07763_a0075_swp | yes | converged |  | 0.05876 | 0.097 | 0.010110 | 0.08 | −0.04165 | 1600 | 0.71 |
| hisa_g2_m07809_a0400_swp | yes | converged |  | 0.31454 | 0.094 | 0.021566 | 0.19 | −0.21894 | 1350 | 0.62 |
| hisa_g2_m07825_a0497_swp | yes | converged |  | 0.39124 | 0.057 | 0.029708 | 0.48 | −0.27046 | 1350 | 0.60 |
| hisa_g2_m07884_a0240_swp | yes | converged |  | 0.18995 | 0.055 | 0.013743 | 0.14 | −0.13370 | 900 | 0.40 |
| hisa_g2_m08010_a0444_swp | yes | converged |  | 0.36072 | 0.076 | 0.026252 | 0.43 | −0.25008 | 1000 | 0.47 |
| hisa_g2_m08046_a0206_swp | yes | converged |  | 0.16638 | 0.090 | 0.012864 | 0.09 | −0.11710 | 1350 | 0.64 |
| hisa_g2_m08100_a0000_swp | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 0.00013, CD 0.064 counts, CMy 0.00013 over the last 500 iterations); the monitor says 'converged' | 0.00005 | n/a | 0.009884 | 0.06 | −0.00004 | 1250 | 0.65 |
| hisa_g2_m08100_a0610_swp | yes | converged |  | 0.42216 | 0.090 | 0.053106 | 0.37 | −0.29697 | 2350 | 1.14 |
| hisa_g2_m08121_a0453_swp | yes | converged |  | 0.37495 | 0.082 | 0.028441 | 0.15 | −0.26110 | 1000 | 0.46 |
| hisa_g2_m08223_a0103_swp | yes | converged |  | 0.08539 | 0.094 | 0.010696 | 0.04 | −0.06028 | 1850 | 0.87 |
| hisa_g2_m08339_a0163_swp | yes | converged |  | 0.13837 | 0.097 | 0.012136 | 0.06 | −0.09762 | 1600 | 0.72 |
| hisa_g2_m08349_a0565_swp | yes | converged |  | 0.40221 | 0.029 | 0.050462 | 0.10 | −0.28404 | 5750 | 2.84 |
| hisa_g2_m08359_a0408_tun | yes | converged |  | 0.35191 | 0.053 | 0.027697 | 0.48 | −0.24992 | 950 | 0.44 |
| hisa_g2_m08371_a0003_tun | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 0.00011, CD 0.057 counts, CMy 9.8e-05 over the last 500 iterations); the monitor says 'converged' | 0.00261 | n/a | 0.010045 | 0.06 | −0.00186 | 1250 | 0.58 |
| hisa_g2_m08372_a0606_tun | yes | converged |  | 0.41848 | 0.098 | 0.057336 | 0.35 | −0.29671 | 2000 | 0.93 |
| hisa_g2_m08375_a0306_sens | yes | converged |  | 0.26471 | 0.069 | 0.019083 | 0.33 | −0.18755 | 800 | 0.37 |
| hisa_g2_m08386_a0206_tun | yes | converged |  | 0.17714 | 0.085 | 0.013809 | 0.09 | −0.12538 | 1500 | 0.71 |
| hisa_g2_m08395_a0301_sens | yes | converged |  | 0.26133 | 0.094 | 0.018985 | 0.25 | −0.18555 | 600 | 0.29 |
| hisa_g2_m08395_a0306_tun | yes | converged |  | 0.26583 | 0.046 | 0.019332 | 0.45 | −0.18880 | 1050 | 0.50 |
| hisa_g2_m08395_a0311_sens | yes | converged |  | 0.27007 | 0.070 | 0.019681 | 0.13 | −0.19179 | 700 | 0.32 |
| hisa_g2_m08398_a0107_tun | yes | converged |  | 0.09193 | 0.090 | 0.010990 | 0.05 | −0.06506 | 1600 | 0.74 |
| hisa_g2_m08399_a0004_tun | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 0.0001, CD 0.048 counts, CMy 9.3e-05 over the last 500 iterations); the monitor says 'converged' | 0.00348 | n/a | 0.010067 | 0.05 | −0.00248 | 1250 | 0.59 |
| hisa_g2_m08400_a0306_nasa | yes | converged |  | 0.26636 | 0.076 | 0.019429 | 0.16 | −0.18947 | 2050 | 0.98 |
| hisa_g2_m08402_a0322_swp | yes | converged |  | 0.27990 | 0.087 | 0.020574 | 0.30 | −0.19894 | 950 | 0.43 |
| hisa_g2_m08415_a0306_sens | yes | converged |  | 0.26670 | 0.020 | 0.019590 | 0.33 | −0.18980 | 800 | 0.37 |
| hisa_g2_m08425_a0142_swp | yes | converged |  | 0.12285 | 0.093 | 0.011880 | 0.05 | −0.08715 | 1400 | 0.63 |
| hisa_g2_m08447_a0506_tun | yes | converged |  | 0.39803 | 0.063 | 0.045129 | 0.44 | −0.28732 | 950 | 0.45 |
| hisa_g2_m08569_a0543_swp | yes | converged |  | 0.41813 | 0.012 | 0.053406 | 0.08 | −0.30523 | 6450 | 3.01 |
| hisa_g2_m08605_a0031_swp | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 3.6e-05, CD 0.061 counts, CMy 2.2e-05 over the last 500 iterations); the monitor says 'converged' | 0.02817 | 0.127 | 0.010771 | 0.06 | −0.02064 | 2500 | 1.13 |
| hisa_g2_m08747_a0311_swp | yes | converged |  | 0.28240 | 0.063 | 0.026745 | 0.18 | −0.21345 | 1050 | 0.50 |
| hisa_g2_m08766_a0115_swp | yes | converged |  | 0.10664 | 0.095 | 0.014661 | 0.10 | −0.08142 | 1300 | 0.59 |
| hisa_g2_m08800_a0400_swp | yes | converged |  | 0.34535 | 0.028 | 0.039516 | 0.43 | −0.26449 | 1050 | 0.49 |
| hisa_g2_m08803_a0205_tun | yes | converged |  | 0.18855 | 0.086 | 0.019760 | 0.13 | −0.14475 | 1300 | 0.60 |
| hisa_g2_m08808_a0507_tun | yes | converged |  | 0.42017 | 0.089 | 0.055223 | 0.10 | −0.32311 | 2050 | 0.99 |
| hisa_g2_m08809_a0306_tun | yes | converged |  | 0.27544 | 0.080 | 0.027840 | 0.37 | −0.21016 | 900 | 0.41 |
| hisa_g2_m08823_a0425_swp | yes | converged |  | 0.36037 | 0.046 | 0.043472 | 0.49 | −0.27636 | 2300 | 1.06 |
| hisa_g2_m08831_a0407_tun | yes | converged |  | 0.34667 | 0.064 | 0.041191 | 0.37 | −0.26593 | 900 | 0.41 |
| hisa_g2_m08833_a0108_tun | yes | converged |  | 0.10034 | 0.067 | 0.015955 | 0.29 | −0.07806 | 950 | 0.46 |
| hisa_g2_m08840_a0003_tun | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 0.00012, CD 0.075 counts, CMy 0.00012 over the last 500 iterations); the monitor says 'converged' | 0.00278 | n/a | 0.014397 | 0.08 | −0.00218 | 1250 | 0.61 |
| hisa_g2_m08857_a0224_swp | yes | converged |  | 0.20338 | 0.087 | 0.022389 | 0.15 | −0.15737 | 1600 | 0.73 |
| hisa_g2_m08868_a0607_tun | yes | converged |  | 0.44603 | 0.019 | 0.070558 | 0.12 | −0.33632 | 6400 | 2.95 |
| hisa_g2_m08932_a0346_swp | yes | converged |  | 0.29028 | 0.099 | 0.036126 | 0.07 | −0.22390 | 2150 | 0.96 |
| hisa_g2_m09036_a0284_swp | yes | converged |  | 0.22726 | 0.097 | 0.033105 | 0.27 | −0.17370 | 1950 | 0.91 |
| hisa_g2_m09093_a0170_swp | yes | converged |  | 0.12653 | 0.090 | 0.028069 | 0.06 | −0.09328 | 1950 | 0.85 |
| hisa_g2_m09108_a0593_swp | yes | converged |  | 0.43436 | 0.095 | 0.076336 | 0.48 | −0.33572 | 2700 | 1.20 |
| hisa_g2_m09180_a0205_tun | yes | converged |  | 0.13051 | 0.093 | 0.034084 | 0.13 | −0.08576 | 1400 | 0.65 |
| hisa_g2_m09181_a0506_tun | yes | converged |  | 0.35471 | 0.097 | 0.064331 | 0.24 | −0.26452 | 2450 | 1.14 |
| hisa_g2_m09190_a0307_tun | yes | converged |  | 0.20056 | 0.010 | 0.041431 | 0.05 | −0.13652 | 3550 | 1.56 |
| hisa_g2_m09207_a0003_tun | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 0.00023, CD 0.2 counts, CMy 0.0003 over the last 500 iterations); the monitor says 'converged' | 0.00127 | n/a | 0.031080 | 0.20 | −0.00038 | 1250 | 0.59 |
| hisa_g2_m09208_a0107_tun | yes | converged |  | 0.05855 | 0.049 | 0.032287 | 0.04 | −0.03224 | 3150 | 1.51 |
| hisa_g2_m09262_a0408_tun | yes | converged |  | 0.25709 | 0.099 | 0.054840 | 0.18 | −0.17206 | 1850 | 0.88 |
| hisa_g2_m09298_a0607_tun | yes | converged |  | 0.40269 | 0.047 | 0.084690 | 0.32 | −0.29425 | 800 | 0.38 |
| hisa_g2_m09300_a0000_swp | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 6.3e-05, CD 0.037 counts, CMy 7.4e-05 over the last 500 iterations); the monitor says 'converged' | −0.00008 | n/a | 0.037243 | 0.04 | 0.00011 | 5000 | 2.65 |
| hisa_g2_m09300_a0300_swp | yes | converged |  | 0.17252 | 0.095 | 0.047091 | 0.08 | −0.10169 | 1900 | 0.77 |
| hisa_g2_m09300_a0610_swp | yes | converged |  | 0.40435 | 0.077 | 0.085251 | 0.35 | −0.29544 | 3250 | 1.50 |
| hisa_g3_m06950_a0000_swp | yes | converged | counts by the absolute ranges for runs near zero lift (range CL 2.3e-05, CD 0.069 counts, CMy 1.6e-05 over the last 500 iterations); the monitor says 'converged' | −0.00001 | n/a | 0.008129 | 0.07 | 0.00001 | 1250 | 1.64 |
| hisa_g3_m08395_a0306_tun | yes | converged |  | 0.26936 | 0.021 | 0.017898 | 0.38 | −0.19113 | 1550 | 1.86 |
| hisa_g3_m08400_a0306_nasa | yes | converged |  | 0.26996 | 0.077 | 0.018001 | 0.21 | −0.19186 | 3250 | 3.72 |
| hisa_g3_m08800_a0400_swp | yes | converged |  | 0.35225 | 0.073 | 0.039656 | 0.18 | −0.27202 | 4050 | 5.23 |
| hisa_g4_m08400_a0306_nasa | yes | converged |  | 0.27085 | 0.059 | 0.017352 | 0.49 | −0.19203 | 750 | 2.58 |
| su2_g1_m08400_a0306_nasa | yes | converged |  | 0.26087 | 0.022 | 0.018938 | 0.09 | −0.18294 | 2657 | 0.11 |
| su2_g2_m08400_a0306_nasa | yes | converged |  | 0.26608 | 0.033 | 0.017733 | 0.07 | −0.18738 | 2866 | 0.30 |
| su2_g3_m08400_a0306_nasa | yes | converged |  | 0.26915 | 0.034 | 0.017260 | 0.06 | −0.19003 | 3766 | 1.16 |

Runs that broke down or were interrupted. They leave no record in the case folder, so they are listed from the campaign tables:

| case | how it ended | iterations | wall time, h | end, UTC | note of the run script | afterwards |
|:---|:---|---:|---:|:---|:---|:---|
| hisa_g2_m09180_a0205_tun | failed | 525 | 0.25 | 2026-12-24T21:32:11Z | killed from outside: a helper script of ours used up all processes of the machine. The solver had not failed, and the run was started again | repeated; the record of the new run says converged |

Read were: `analysis/validation/evidence/lane_runs_m1.csv`, `analysis/validation/evidence/lane_runs_m2.csv`.

Every planned public case has a record.

## Appendix B: selection rules

- Only cases that campaign/cases.csv marks public are used. Records of other cases are ignored and only counted. Development runs (a case id with an extra suffix) are used only if analysis/validation/config.json admits them by name with a reason.
- A record must be complete: the five coefficients, the pressure at all 271 taps (no tap missing or listed twice), the seven sections and the iteration history. It must lie in a folder with the name of its case. If two different records of one case pass all rules, neither counts.
- A record must agree with its case id (Mach number, angle of attack, grid, solver), with its row in campaign/cases.csv (Reynolds number per metre within 0.1 %, free-stream temperature within 0.5 K) and with the number of cells of its grid (data/grids).
- Turbulence model, schemes and template must be those of the frozen set-up (analysis/validation/evidence/frozen_setup.json, read from the frozen copy of the solver scripts). Only labelled scenario runs may differ, and they enter no target.
- A HiSA run at an angle of attack of 0.5 degrees or more counts only if its monitor ended it as `converged` by a rule at least as strict as that of the campaign: over the last 500 iterations a range of at most 0.1 % in CL, 0.5 count in CD and 0.5 % in CMy, and a residual that has fallen by 3 orders or no longer falls. The word is set by the monitor of the run (cfd/hisa/monitor.py), not by this report. A record that states a weaker rule, or whose own ranges or iteration history contradict the word, does not count.
- Below 0.5 degrees a percentage of CL or CMy means nothing, so absolute ranges decide there, whatever the monitor says: at most 0.00027 in CL, 0.00095 in CMy and 0.5 count in CD, with the condition on the residual met (campaign/PLAN.md, amendment of 2026-12-24, 08:49 IST, before the runs it concerns).
- An SU2 run counts if its monitor ended it as `converged`. For V5 only, an SU2 run that ended as a limit cycle counts too if its ranges meet the limits of the HiSA runs (0.1 % in CL, 0.5 count in CD, 0.5 % in CMy), because the monitor of SU2 asks for a five times smaller range of CD (campaign/PLAN.md, amendment of 2026-12-24, 08:10 IST, before any SU2 run on G3). CL, CD and CMy are then the mean over the window, and half the range enters the iterative uncertainty. The parts of the drag, the shock position and the pressure of such a run are those of its last iteration.
- Every other run that limit-cycles, has not converged or broke down is listed in appendix A with the range over its last window. A figure or table that shows it labels it. It never enters a target, a statistic or an uncertainty.
- The dataset asks more of its runs than this report does (surrogate/m6/RULES.md, section 1): it also limits the iterative uncertainty of CL, CD and CMy. A run can therefore count here and be missing in the dataset.
- The grids of one grid study must share solver, turbulence model, schemes and free stream (m6lab.cli._same_setup); only settings of the path to convergence may differ.
- A tunnel test is matched with a case of the tag `tun` whose Mach number is within 0.002, whose angle of attack is within 0.05 degrees and whose Reynolds number per metre is within 2 % of the test. Sweep points and sensitivity runs are never compared with a test.
- No tap is dropped without being counted. A1 to A4 are judged only if the tunnel table holds all 271 taps of test 2308 and is the table whose sha256 was recorded. Suspect taps are flagged, and metrics with and without them are given.

## Appendix C: targets as written in the plan

### 3. Verification targets (numerics)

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

### 4. Validation targets (against the tunnel)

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

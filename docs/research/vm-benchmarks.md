# Speed of the CFD machine (measured 2026-12-23)

Machine: AWS m8a.2xlarge, 8 cores AMD EPYC 9R45, 30 GiB RAM, 32 MiB L3. OpenFOAM v2606 (packaged Opt build),
HiSA validated-v2606, SU2 v8.6.0. Versions: env/VM_VERSIONS.md.

## Main finding: memory bandwidth is the limit, not cores
STREAM-style triad (own small OpenMP test): 45.9 GB/s on 1 core, 53.1 on 2, 53.3 on 4, 54.0 on 8.
One core already uses most of the bandwidth, so 3D cases gain little from 4 to 8 cores.

Throughput, HiSA ONERA M6 (294,912 cells, first 60 iterations), 8 cores always busy:

| simultaneous jobs | cores each | wall s | case-iterations per s |
|---|---|---|---|
| 1 | 8 | 38.8 | 1.55 |
| 2 | 4 | 76.9 | 1.56 |
| 4 | 2 | 147.4 | 1.63 |
| 8 | 1 | 316.5 | 1.52 |

Splitting the machine therefore neither helps nor hurts a sweep (within about 7%); choose by memory and convenience.
A larger instance helps only as far as it brings more memory bandwidth; this was not measured.

## Speed table
Seconds per iteration = slope of the solver's ExecutionTime after dropping the first fifth of the iterations
(SU2: its own running average after 40 iterations). No field output. One run each, no repeats. scotch decomposition,
processes bound to cores. Efficiency is relative to 1 core.

| case | solver | cells | cores | s/iteration | core-us/cell/iteration | speed-up | efficiency |
|---|---|---|---|---|---|---|---|
| h_rae2822 | hisa | 23552 | 1 | 0.0939 | 3.99 | 1.00 | 100% |
| h_rae2822 | hisa | 23552 | 4 | 0.0277 | 4.70 | 3.39 | 85% |
| h_rae2822 | hisa | 23552 | 8 | 0.0168 | 5.71 | 5.59 | 70% |
| naca_stock | rhoSimpleFoam | 16000 | 1 | 0.0228 | 1.43 | 1.00 | 100% |
| naca_stock | rhoSimpleFoam | 16000 | 4 | 0.0076 | 1.90 | 3.00 | 75% |
| naca_stock | rhoSimpleFoam | 16000 | 8 | 0.0059 | 2.95 | 3.87 | 48% |
| naca_x4 | rhoSimpleFoam | 64000 | 1 | 0.1138 | 1.78 | 1.00 | 100% |
| naca_x4 | rhoSimpleFoam | 64000 | 4 | 0.0342 | 2.14 | 3.33 | 83% |
| naca_x4 | rhoSimpleFoam | 64000 | 8 | 0.0236 | 2.95 | 4.82 | 60% |
| step_stock | rhoCentralFoam | 16128 | 1 | 0.0059 | 0.36 | 1.00 | 100% |
| step_stock | rhoCentralFoam | 16128 | 4 | 0.0020 | 0.49 | 2.98 | 75% |
| step_stock | rhoCentralFoam | 16128 | 8 | 0.0013 | 0.66 | 4.42 | 55% |
| bend_stock | rhoSimpleFoam | 112000 | 1 | 0.1599 | 1.43 | 1.00 | 100% |
| bend_stock | rhoSimpleFoam | 112000 | 4 | 0.0490 | 1.75 | 3.26 | 82% |
| bend_stock | rhoSimpleFoam | 112000 | 8 | 0.0344 | 2.46 | 4.65 | 58% |
| step3d_1M | rhoCentralFoam | 1032192 | 1 | 0.8369 | 0.81 | 1.00 | 100% |
| step3d_1M | rhoCentralFoam | 1032192 | 4 | 0.3491 | 1.35 | 2.40 | 60% |
| step3d_1M | rhoCentralFoam | 1032192 | 8 | 0.3287 | 2.55 | 2.55 | 32% |
| bend_1M | rhoSimpleFoam | 1037232 | 1 | 1.5878 | 1.53 | 1.00 | 100% |
| bend_1M | rhoSimpleFoam | 1037232 | 4 | 0.6619 | 2.55 | 2.40 | 60% |
| bend_1M | rhoSimpleFoam | 1037232 | 8 | 0.5694 | 4.39 | 2.79 | 35% |
| h_oneraM6 | hisa | 294912 | 1 | 2.0013 | 6.79 | 1.00 | 100% |
| h_oneraM6 | hisa | 294912 | 4 | 0.8121 | 11.01 | 2.46 | 62% |
| h_oneraM6 | hisa | 294912 | 8 | 0.6421 | 17.42 | 3.12 | 39% |
| h_oneraM6_ref | hisa | 2359296 | 1 | 29.5960 | 12.54 | 1.00 | 100% |
| h_oneraM6_ref | hisa | 2359296 | 4 | 10.9260 | 18.52 | 2.71 | 68% |
| h_oneraM6_ref | hisa | 2359296 | 8 | 8.3450 | 28.30 | 3.55 | 44% |
| su2_M6_tutorial | SU2_CFD (Euler JST 3W multigrid) | 582752 | 1 | 1.7345 | 2.98 | 1.00 | 100% |
| su2_M6_tutorial | SU2_CFD (Euler JST 3W multigrid) | 582752 | 4 | 0.5184 | 3.56 | 3.35 | 84% |
| su2_M6_tutorial | SU2_CFD (Euler JST 3W multigrid) | 582752 | 8 | 0.3545 | 4.87 | 4.89 | 61% |

Cases:
- naca_stock: tutorial rhoSimpleFoam/aerofoilNACA0012 (2D, k-omega SST, 250 m/s), 500 iterations. naca_x4: same with 4x cells, 300.
- bend_stock, bend_1M: tutorial rhoSimpleFoam/squareBend (3D, transonic option on), stock and refined, 100 and 40 iterations.
- step_stock: tutorial rhoCentralFoam/forwardStep (2D, inviscid, Mach 3), 2000 steps. step3d_1M: refined and extruded to
  16 cells across, 40 steps. rhoCentralFoam is explicit: a cheap step, but many more steps are needed, and these are
  inviscid. Do not compare its cost per iteration directly with the implicit solvers.
- h_rae2822, h_oneraM6: HiSA examples, 1250 and 60 iterations. h_oneraM6_ref: M6 mesh split 2x2x2, 12 iterations.
  These short M6 runs are start-up iterations. The full M6 run below averaged 0.658 s/iteration on 8 cores, so the
  60-iteration figure is representative; the 12-iteration refined figure has no such check.
- SU2 cells are tetrahedra; the solver works on 108,396 nodes (26.2 core-us per node per iteration on 8 cores).
- Function objects and SIMPLE residual stops were removed from the rhoSimpleFoam cases so the iteration count is fixed.
  These runs measure speed; their flow solutions were not checked.

## HiSA RAE 2822 (example as shipped, 23,552 cells, 1250 iterations)
21 s on 8 cores, 35 s on 4, 117 s on 1. Cl 0.691 and Cd 0.0136 to 0.0138 on all three core counts.
Cl is steady to about 0.01% late in the run. Cd alternates between 0.01363 and 0.01375 (samples every 10 iterations),
the same on 1, 4 and 8 cores. The flow residual falls to about 5e-3 of its start and stays there (the example's target is 1e-8).
So: forces settled to under 1%, residuals not deeply converged. Not compared with experiment here.

## HiSA ONERA M6 (example as shipped, 294,912 cells, Mach 0.84, 3.06 deg, 2000 iterations)
1317 s (22 min) on 8 cores. Final CL 0.2628, CD 0.01663 (half-wing area 0.7532 m2, far-field density 1.0975 kg/m3).
From iteration 1000 to 2000 CL stays within 0.02% and CD within about 0.15%. The flow residual stalls near 1.3e-3.
checkMesh reports 2 failed checks on this mesh (213 highly skewed faces, maximum skewness 16; 1622 faces above
70 deg non-orthogonality, maximum 88). Pressure was not compared with the experiment here.

## SU2 inviscid ONERA M6 tutorial (official config unchanged, 8 cores)
| quantity | result | tutorial |
|---|---|---|
| iterations to log10 rms density < -12 | 145 (0 to 144) | page: about 100 for "rapid convergence"; its plot reaches -8 near 165 |
| wall time | 52 s | not given |
| CL | 0.284858 | no number on the page; read from its Figure 5: about 0.286 |
| CD | 0.011967 | no number on the page; read from its Figure 5: about 0.012 |

Stronger check: SU2's own v8.6.0 regression file lists, for iteration 0 of this tutorial, -5.204928, -4.597762,
0.243530, 0.111160. Our binary on 2 ranks gives exactly these. On 1 or 8 ranks the residuals match but CL and CD
differ slightly at iteration 0, because the multigrid depends on the partitioning.
Reference area: SU2 computes 0.7586 m2 itself (REF_AREA=0), against 0.7532 m2 used for HiSA above. Rescale before comparing.

## Files on the machine
- ~/m6/runs/su2_m6_inviscid_tutorial/surface_flow.vtu (kept surface output), su2.log, history.csv
- ~/m6/runs/bench: prep.sh, bench.sh, throughput.sh, results.csv, throughput.txt, run_* logs, hisa_oneraM6_full

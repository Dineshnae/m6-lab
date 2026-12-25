# Code verification: NASA TMR 2D zero-pressure-gradient flat plate, SA model

**Target V1 is met on the finest converged grid (273x193).** Cf at x = 0.97 is 2.7034e-3. NASA's values on the same grid
are 2.7067e-3 (CFL3D, we are 0.12 % lower) and 2.7045e-3 (FUN3D, 0.04 % lower). On NASA's finest grid they are 2.7056e-3 and
2.7054e-3 (0.08 % and 0.07 %). The target was 2 %. Nothing was tuned. The 545x385 grid was started but did not converge within
the budget and is not used.

This shows that the SA model, the viscous terms, the wall treatment and the skin-friction output are right for an attached,
nearly incompressible boundary layer. It says nothing about shocks, separation, pressure gradients, 3D flow or non-orthogonal
cells. Its coarsest grid has a mean first-cell y+ of 0.78, so it does not support wing grids with larger y+.

## Results (all numbers from `results.json`)

| Grid | Cells | Cf(0.97) | vs CFL3D, same grid | vs FUN3D, same grid | CD | vs CFL3D | vs FUN3D | mean y+ (first cell centre) |
|---|---|---|---|---|---|---|---|---|
| 35x25 | 816 | 2.7016e-3 | -3.36 % | +1.28 % | 2.8635e-3 | -3.08 % | +3.23 % | 0.78 |
| 69x49 | 3,264 | 2.6987e-3 | -1.09 % | +0.14 % | 2.8641e-3 | -0.70 % | +1.47 % | 0.38 |
| 137x97 | 13,056 | 2.7019e-3 | -0.34 % | -0.01 % | 2.8636e-3 | -0.09 % | +0.83 % | 0.19 |
| 273x193 | 52,224 | 2.7034e-3 | -0.12 % | -0.04 % | 2.8627e-3 | +0.05 % | +0.52 % | 0.09 |

CD uses area 2 (plate length x unit width), as NASA does. NASA 545x385: CD 2.8599e-3 (CFL3D), 2.8525e-3 (FUN3D).

- **Grid trend, Cf.** It falls from 35x25 to 69x49, then rises towards NASA's limit. The three finest grids give an observed
  order of 1.09, an extrapolated value of 2.7047e-3 and a fine-grid GCI of 0.06 %. NASA's three finest give 1.98 (CFL3D) and
  1.34 (FUN3D). First-order upwinding of the SA convection term is a likely cause of the low order; this was not tested.
  With one non-monotone step in the family, treat the order as indicative.
- **Grid trend, CD.** All four grids lie within 0.05 % of each other. The changes grow on the finest step (0.018 %, then
  0.031 %), so no order is quoted. NASA warns that CD on this case need not show a clean order (leading-edge singularity).
- **Profile at x = 0.97, 273x193.** u+ differs from CFL3D's 545x385 profile by at most 0.04 % for y+ < 2000. It lies 0.12 to
  0.46 above the log law (kappa 0.41, B 5.0) for 50 < y+ < 500. CFL3D does the same. Peak eddy viscosity is 208.5 mu_inf
  (CFL3D 208.3, FUN3D 208.3).

Figures: `report/figures/verif_flatplate_convergence.png`, `verif_flatplate_profile.png`, `verif_flatplate_cf.png`.

## Iterative convergence

| Grid | Iterations | rho residual drop, orders | CD range over the last 1000 iterations |
|---|---|---|---|
| 35x25 | 12,000 | 6.3 | 0.002 % |
| 69x49 | 14,000 | 6.4 | 0.002 % |
| 137x97 | 6,000 | 3.4 | 0.005 % |
| 273x193 | 3,700 | 3.3 | 0.004 % |

The two finer grids started from the next coarser solution, so their residuals start lower and the drop looks smaller. On
273x193, Cf moved by 0.005 % between iterations 2,400 and 3,700. That is about a tenth of the last grid-to-grid change in Cf,
but a larger share of the change in CD.

## What matches the wing setup, and what cannot

`make_case.py` reads the template in `cfd/hisa/template` and the option defaults of `cfd/hisa/make_case.py`; it holds no
numerical settings of its own. The runs used the template as of 2026-12-23 07:32 UTC. The template later gained a
non-orthogonal-correction option. A case rebuilt from the later version had identical fvSchemes, fvSolution, constant/ and 0/
files. If the wing defaults change again, repeat that check, and rerun if they differ. When this was written `cfd/hisa/NOTES.md` did not exist.

Same: AUSM+up flux (`lowMachAusm false`), wVanLeer reconstruction with unlimited faceLeastSquares gradients, grad(U) limited 0.6,
grad(nuTilda) limited 0.1, first-order upwind for SA convection (NASA's codes did this too), SA with ft2 on and Prt 0.9,
Sutherland viscosity (As 1.4584e-6, Ts 110.33 K), gamma 1.4, R 287.05, nuTilda_inf = 3 nu_inf, GMRES/LU-SGS, relaxation 0.5.
Wall: boundaryCorrectedFixedValue for U and nuTilda, boundaryCorrectedNutLowReWallFunction, adiabatic characteristic wall.

Different:
- Inflow: total pressure 1.02828 p_inf and total temperature 1.008 T_inf (characteristicPressureInletOutlet*). The wing has none.
- Outflow: static pressure p_inf with the same boundary type. The wing has none.
- Top: the wing's characteristic far field. Ahead of the plate: symmetry. Front and back: empty.
- CFL cap 200 on the grids from 137x97 up; the wing default is 20. It changes the path, not the answer: on 69x49, caps of
  20 and 200 gave Cf equal to 1.3 parts in 10^6 and CD equal to 0.006 %.

Model differences from NASA's SA that remain: Stilda clipped at 0.3 Omega, no grad(rho).grad(nuTilda) term, laminar Pr 0.69
instead of 0.72, sigma 0.66666. Their combined effect on this case is inside the differences above.

## Files and how to run

- `p3d_to_foam.py` NASA PLOT3D grid to polyMesh (x downstream, z off the plate, y one cell thick). `setup_case.sh` mesh + case.
- `run_segment.sh` one queued segment, continues from the last save. `post.py` one case. `summarise.py` table, json, figures.
- `fp_lib.py` conditions and file readers. Reference data: `data/raw/ref_tmr_flatplate/`, fetched by `tools/fetch_nasa.sh`. The commands below go through `tools/vm`; the direct ones are in `cfd/README.md`.

```
tools/vm push cfd/verification m6/repo/cfd; tools/vm push cfd/hisa m6/repo/cfd; tools/vm push data/raw/ref_tmr_flatplate m6/data/raw
tools/vm run '~/m6/repo/cfd/verification/flatplate/setup_case.sh 137x97 ~/m6/runs/dev_flatplate/<case> --cfl-max 200 --iters 6000 --init ~/m6/runs/dev_flatplate/t0_69x49'
tools/vm q fp_<name> 4 'bash ~/m6/repo/cfd/verification/flatplate/run_segment.sh ~/m6/runs/dev_flatplate/<case> 4 420'
```
Never queue two segments of the same case at once; both could start. Runs are in `~/m6/runs/dev_flatplate/t0_<grid>` on the VM.

## Known problems

- **545x385 not converged.** It took about 5 s per iteration on 4 cores while the VM was shared. Two jobs gave 300 iterations;
  the 273x193 grid needed over 1,000 after a warm start. Its Cf at that point (2.7040e-3) is listed in `results.json`
  under `unconverged_runs_not_used` and must not be quoted as a result. The case can be continued.
- The first 545x385 job ran 629 s and broke the 10-minute rule: the stop timer waits for the next save.
- `wVanLeerV`, proposed in `docs/research/openfoam-solver.md` section 6, does not exist in this HiSA build. Valid names: Minmod,
  wMUSCL, wSuperBee, wVanLeer.
- checkMesh fails its aspect-ratio check (about 21,000) on every grid. This is how NASA built the family.
- NASA's 273x193 and 545x385 grids are missing from the GitHub mirror (links give 404). They come from the zip on nasa.gov
  that the mirror's page links to. Its three coarse grids are byte-identical to the mirror's copies.
- Failed start-up jobs, no results used: fp_t0_* and fp_t0b_* (script error, then `wVanLeerV`), fp_t1_* (case not built).
  The queue log of fp_273_a says exit 1; the solver finished and only the clean-up line failed (fixed).

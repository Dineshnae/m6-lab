# HiSA case for the ONERA M6 wing: what it is, how to run it, what was measured

Steady RANS of the half wing with HiSA (tag validated-v2606) in OpenFOAM v2606. State of 24 December 2026. **The numerics are frozen.**
Production uses the read-only copy `~/m6/frozen/hisa_v1` on both machines (`campaign/PLAN.md` section 5). This folder is the source of that
copy. Section 6 lists what changed here since then; none of it changes a result.

Units: CD in counts (1 count = 0.0001). CMy about the leading edge of the root, nose up positive. y+ at the centre of the first cell.
"Converged" always means the rule in section 2. Case ids follow SPEC 8.1; `_name` stands for the suffix of a development run (section 8).

## 1. What is here

| File | Purpose |
|---|---|
| `template/` | OpenFOAM dictionaries and start fields with `@TOKENS@` |
| `make_case.py` | writes one case folder from grid, Mach, alpha and Reynolds number; cold, warm or mapped start |
| `run_case.sh` | runs or continues a case, then writes the surface file and the summary; only inside a queue job |
| `monitor.py` | started by `run_case.sh`; stops the solver when the forces have settled; writes `history.csv` and `run_summary.json` |
| `tools/check_surface.py` | integrates the surface file and prints it beside the solver's own forces; lists Cp, Cf, y+ along one chord |
| `tools/run_tables.py` | makes every table of this file and of `SCHEME_SENSITIVITY.md` from stored output |
| `tools/compare_with_frozen.sh` | makes the same cases with the frozen copy and with this one and compares them file by file |
| `dev_runs.csv` | 28 runs behind section 5: settings read from the case files, coefficients, convergence, y+, speed |
| `SCHEME_SENSITIVITY.md`, `scheme_sensitivity.csv` | production scheme against the limiter wMUSCL and the flux HLLC on g1 and g2 |

A mapped start also needs `campaign/index_map.py` and `cfd/mesh/foam_mesh.py`.

## 2. How to run

Production goes through `campaign/`. A development run (at most 4 cores and 10 minutes) from the project folder on the laptop:

```
tools/vm push cfd/hisa m6/repo/cfd
tools/vm run 'python3 ~/m6/repo/cfd/hisa/make_case.py --grid g1 --mach 0.84 --alpha 3.06 --re 14.6e6 --re-length root --tag nasa --out ~/m6/runs/dev_hisa --suffix _mytest'
tools/vm q hisa_mytest 4 'bash ~/m6/repo/cfd/hisa/run_case.sh ~/m6/runs/dev_hisa/hisa_g1_m08400_a0306_nasa_mytest --cores 4 --max-seconds 540'
tools/vm wait hisa_mytest 540
```

- **Conditions.** NASA case as above. Tunnel test 2308: `--mach 0.8395 --alpha 3.06 --re 11.72e6 --re-length mac --tag tun`.
- **Continue.** Run `run_case.sh` again on the same case. It goes on from the last written iteration.
- **Warm start** (same grid): `--start warm --from <finished case>`. **Mapped start** (another grid of the wing family): `--start mapped
  --from <finished case>`. First CFL number: `--cfl-start`, default 1.
- **Pseudo-time step.** Defaults: ramp 0.1, cap 20. Faster: `--cfl-init 1.0 --cfl-max 50` (section 5c).
- **Sensitivity runs.** Change one option (`--limiter`, `--limiter-u`, `--flux`, `--nut-wall`, ...) and always give a `--suffix`.
- **When it stops.** `monitor.py` looks every 5 s at the last 500 iterations since this start: CL range at most 0.1 %, CD range at most 0.5
  counts, CMy range at most 0.5 %, and the residual down by three orders or flat. A steady oscillation is reported as `limit_cycle`. Other
  ends: `--max-iter` (counted from the current iteration, rounded up to a multiple of 50) and `--max-seconds`. The solver only stops at the
  next write, up to 49 iterations later. Below alpha 0.5 deg this rule does not work (section 7).
- **Exit code.** 0 means that the solver ended and all files were written, not that the case converged: read `status` in `run_summary.json`.
  101 reconstructPar failed, 102 postProcess failed, 103 no surface file, 1 wrong call or preparation failed; otherwise HiSA's own code.

## 3. Settings in force, with reasons

"Shipped" is HiSA's own example `examples/oneraM6/simulation`.

| Item | In force | Shipped | Reason |
|---|---|---|---|
| Flux | AUSMPlusUp, `lowMachAusm false` | same | recommended and most tested flux of HiSA; used in its M6 example. HLLC: `SCHEME_SENSITIVITY.md` |
| Reconstruction | `wVanLeer gradTVD` for rho, U, T | `wVanLeer` without a gradient name, so with the default gradient | same scheme. The name keeps the gradient that feeds the limiter unlimited, even if somebody limits the default |
| Gradients: default, gradTVD | `faceLeastSquares linear` | same | the HiSA guide says never to limit the gradient that feeds the limiter |
| grad(U) | `cellLimited faceLeastSquares linear 0.6` | not set, so the default | **the friction force needs it**, see below |
| grad(nuTilda) | `cellLimited Gauss linear 0.1` | same | 0.9 tested together with the next line |
| Convection of nuTilda | `bounded Gauss upwind phi`, first order | same | robust, and NASA's codes also use first order here. Second order changed CL by +0.3 % and CD by +0.2 counts on g1 (section 5f) |
| Diffusion | U and e `Gauss linear compact`, others and snGrad `corrected` | same | `limited corrected 0.33` changed CL by +0.03 % and CD by +0.02 counts on g1, although 6.8 % of the faces exceed 70 degrees |
| Flow solver | GMRES, LU-SGS, Lax-Friedrichs Jacobian, 20 x 8, tolerance 0.1 | same | |
| nuTilda solver | tolerance 1e-12, relative 0.1, relaxation 0.5 | 1e-6, 0.1, 0.5 | the residual of nuTilda is near 4e-9 during a run, so 1e-6 would always be met at once |
| Pseudo-time step | local; CFL = ramp x first residual / current residual, growth at most 1.2 per iteration, ramp 0.1, cap 20 | same | production rows started after 21:07 IST on 23 December use ramp 1.0 and cap 50 (section 5c). Affects the path only |
| End of the run | `monitor.py`; `pseudoTol` 1e-11 | pseudoTol 1e-6 | the residual levels off after about 2 orders, so it cannot decide |
| Wall: U, nuTilda | `boundaryCorrectedFixedValue` 0 | same | |
| Wall: nut, alphat | `boundaryCorrectedNutLowReWallFunction`; 0 | wall functions (Spalding; alphatWallFunction) | the grids resolve the wall: mean y+ 0.78 on g1 to 0.32 on g4. Spalding changed CL by +0.06 % and CD by +0.06 counts on g1 |
| Wall: p, T | `characteristicWallPressure`, `characteristicWallTemperature` (adiabatic) | same | |
| Far field | characteristic conditions for p, T, U; nuTilda `inletOutlet` with 3 nu; nut and alphat to match | same types | 3 nu as in NASA's runs of this case |
| Turbulence model | SpalartAllmaras, ft2 on, Prt 0.9, no negative branch | OpenFOAM defaults | ft2 and Prt 0.9 as in NASA's definition of the standard model |
| Gas | R 287.05 J/(kg K), gamma 1.4 | 28.966 kg/kmol, Cp 1005 | SPEC section 5 |
| Viscosity | Sutherland, As 1.4584e-6, Ts 110.33 K | same | laminar Prandtl number is 0.690: OpenFOAM's `sutherland` ignores the entry Pr |
| Output | binary, 12 digits, last solution kept, forces every iteration | ascii, 6 digits, last 4 kept | a restart needs full precision |

**grad(U) and the friction force.** OpenFOAM's `forces`, `forceCoeffs` and `wallShearStress` use grad(U) on the wall face. Plain
`faceLeastSquares` leaves the first-cell gradient there. The `cellLimited` wrapper replaces its wall-normal part by the difference between
wall and first cell. Test: one iteration from the same field gave 70.24 counts of friction drag with the wrapper and 35.11 without (`_gA`,
`_gB`; pressure drag 204.64 in both). With the shipped setting the flow is nearly the same, but the reported friction is far too low.

**The nose is laminar with this set-up** (measured on 24 December 2026, after the freeze). No trip is set, and the free stream carries 0.21 times the
laminar viscosity as eddy viscosity. At the NASA case the eddy viscosity in the layer passes the laminar one only at 3.2 % of the chord on g1, 3.0 % on
g2, 2.4 % on g3 and 1.7 % on g4 (upper side, median over the span; the lower side is similar). SU2 is turbulent from the first cell behind the leading
edge, on the same grids and with the same free stream. Ahead of that place the skin friction of HiSA is about 30 % below that of SU2 and of NASA's codes.
Numbers and figure: report section "Where the boundary layer becomes turbulent", from `analysis/validation/evidence/boundary_layer.json`. The scheme
of grad(U) may be the reason. Scenario runs with `--grad-u "Gauss linear"` test it (`campaign/PLAN.md`, block S). The frozen settings stay for all
other runs. The flat plate (V1) did not show this: it is judged at one point far behind the leading edge.

The flat-plate verification (`cfd/verification/flatplate`) reads this template and the defaults of `make_case.py`. Do not add tokens to the
template without testing its `make_case.py` as well.

## 4. Output files

| File in the case folder | Content |
|---|---|
| `conditions.json` | free stream, gas, reference values, model, numerics, start, fingerprint of the template, command |
| `history.csv` | one row per iteration: `iteration`, `res_rho`, `res_rhoUx`, `res_rhoUy`, `res_rhoUz`, `res_rhoE`, `res_nuTilda`, `cfl`, `CL`, `CD`, `CMy` |
| `run_summary.json` | `status`, `convergence` (ranges, residual drop, limits used), `coefficients_last` (also CDp, CDv, CLp, CLv), means over the window, `y_plus`, `stop_reason`, `run` |
| `postProcessing/forceCoeffs/<start>/coefficient.dat` | Cd, Cl, CmPitch every iteration |
| `postProcessing/forces/<start>/force.dat`, `moment.dat` | N and N m in grid axes: total, pressure, viscous, every iteration |
| `postProcessing/yPlus/<start>/yPlus.dat` | min, max, mean on the wing every 50 iterations |
| `postProcessing/wingSurface/<iteration>/wing.vtp` | the surface solution, see below |
| `<iteration>/` | last solution, binary, with `uniform/pseudotimeState`; needed to continue or to start another case |
| `log.hisa.N`, `log.monitor`, `log.reconstructPar`, `log.surface`, `stop_reason.txt` | logs, one `log.hisa.N` per start |

**Surface file.** Binary VTK PolyData. Values belong to faces and are not interpolated. The faces are in the order of the wing patch of the
polyMesh, so the order is the same for all cases on one grid. Coordinates in m, SPEC section 5 axes (x downstream, y to the tip, z up).

| Array | Meaning |
|---|---|
| `p` | static pressure, Pa. Cp = (p - p_inf) / q_inf with the values in `conditions.json` |
| `wallShearStress` | Pa, 3 components, OpenFOAM sign: **minus** the force of the air on the wall per area. Cf vector = -wallShearStress / q_inf |
| `yPlus` | at the cell centre. The first grid node lies at twice this value |

| Grid | Cells | Wing faces | Size of `wing.vtp` |
|---|---|---|---|
| g1 | 155,520 | 2,160 | 151 kB |
| g2 | 368,640 | 3,840 | 267 kB |
| g3 | 958,320 | 7,260 | 504 kB |
| g4 | 2,430,000 | 13,500 | 936 kB |

Reader: `m6lab.io.read_openfoam_surface`. Check on g1 with `tools/check_surface.py`: integrating the file gives the solver's CL, CDp and CDv
within 0.000001. CMy differs by 0.07 %, because the tool uses simple face centres.

Reference values for all coefficients: area 0.757501 m^2 (half wing), length 0.649749 m, moment centre at the origin (leading edge of the
root).

**Sample:** `~/m6/runs/dev_hisa/sample_surface/` on machine 1 holds `wing.vtp`, `conditions.json` and `run_summary.json` of the converged g1
run `_cold50` (iteration 1,700; same sha256 as in the case).

## 5. Measurements

Source: `dev_runs.csv` and the commands at the end of this section. Machine 1 and machine 2 are the same type (8 cores).

### a) Shipped-style setup on the tutorial grid

`hisa_nparc295k_m08395_a0306_sens_shake`: the 294,912-cell NPARC grid of HiSA's example, Mach 0.8395, alpha 3.06 deg, Re 11.72 million on
0.64607 m, cold start, 4 cores. 650 iterations in two jobs at 1.42 and 1.18 s per iteration. CL 0.2573, CD 184.6 counts, CMy -0.1792, y+
0.34 / 10.9 / 20.1 (min / mean / max). **Not converged** (CL range 2.6 %, CD range 14 counts), and the grid is made for wall functions. The
run served to get the scripts right; its values are not a result. That its CD equals the g2 run with wMUSCL to three decimals is chance.

### b) NASA case, production settings

Mach 0.84, alpha 3.06 deg, Re 14.6 million on the root chord, T 300 K. All four converged. Values at the last iteration.

| | g1 | g2 | g3 | g4 |
|---|---|---|---|---|
| Start | cold | cold | cold, 2 jobs | mapped from g3, ramp 1.0, cap 50 |
| Iterations (force limits first met at) | 2,250 (2,201) | 2,050 (2,014) | 3,250 (2,752) | 750 (747) |
| s per iteration (cores) | 0.634 (4) | 1.71 (3) | 3.71 (3), 4.52 (4) | 12.5 (4) |
| Solver time, s | 1,414 | 3,532 | 13,385 | 9,288 |
| CL | 0.25939 | 0.26636 | 0.26996 | 0.27085 |
| CD (pressure + friction) | 220.83 (178.63 + 42.20) | 194.29 (149.01 + 45.28) | 180.01 (132.13 + 47.88) | 173.52 (124.05 + 49.47) |
| CMy | -0.18415 | -0.18947 | -0.19186 | -0.19203 |
| y+ min / mean / max | 0.116 / 0.780 / 1.395 | 0.052 / 0.596 / 1.119 | 0.023 / 0.437 / 0.824 | 0.056 / 0.321 / 0.609 |
| Range over 500 iterations: CL %, CD counts, CMy % | 0.090, 0.21, 0.14 | 0.076, 0.16, 0.08 | 0.077, 0.21, 0.16 | 0.059, 0.49, 0.06 |
| Residual drop, orders (then flat) | 2.26 | 2.12 | 2.01 | 1.78 |
| CFL number at the end | 18.1 | 13.3 | 10.3 | 50 |

Folders: `~/m6/runs/campaign/hisa_g<n>_m08400_a0306_nasa` on machine 2. A second cold g1 run on machine 1 (`_base`, stopped once and
continued) ended at CL 0.25943, CD 220.84, CMy -0.18418 after 2,150 iterations.

### c) Pseudo-time CFL number

The ramp was the limit, not the cap. The residual falls by only about two orders, so with ramp 0.1 the CFL number settles at 18.1 (g1), 13.3
(g2) and 10.3 (g3), below the cap of 20. A higher cap works only together with a higher ramp.

| Case | Ramp / cap | Force limits first met at iteration | Iterations run | CL | CD |
|---|---|---|---|---|---|
| NASA case g1, cold, production | 0.1 / 20 | 2,201 | 2,250 | 0.25939 | 220.83 |
| same, `_base` | 0.1 / 20 | 2,126 | 2,150 | 0.25943 | 220.84 |
| same, `_cold50` | 1.0 / 50 | 1,426 | 1,700 | 0.25931 | 220.86 |
| same, `_cfl50`, warm from `_base` | 0.3 / 50 | not met (CL range 0.20 %) | 700 | 0.25942 | 220.83 |
| Test 2308 g2, warm, production | 0.1 / 20 | 1,026 | 1,050 | 0.26583 | 193.33 |
| same, `_cflB` | 0.3 / 50 | 855 | 900 | 0.26576 | 193.30 |
| same, `_cflA` | 1.0 / 50 | 807 | 850 | 0.26573 | 193.29 |

- **Largest stable value.** 50 is the largest cap tried in 3D, and no run broke down with it. Besides the runs above, 25 public production
  runs with ramp 1.0 and cap 50 had finished by 07:48 IST on 24 December (g2 and g4, Mach 0.71 to 0.91, alpha 0.4 to 5.9 deg). None broke
  down and all ended at CFL 50. 24 converged; one is labelled a limit cycle only because its lift is small (section 7). Values above 50 were
  not tried in 3D. In 2D the flat-plate study used a cap of 200 on its fine grids.
- **Effect.** g1 cold: 1,426 instead of 2,201 iterations (35 % fewer). Test 2308 on g2, warm: 850 instead of 1,050 (19 % fewer).
- The end values agree within 0.05 % in CL and 0.04 counts in CD, so the step size changes the path and not the result.

### d) Continue, warm start, mapped start

All three work.

- **Stop and continue** (`_base`, stopped at 1,150). CFL 18.09 before and after, forces continuous. The end differs from the uninterrupted
  run by 0.016 % in CL and 0.01 counts in CD. HiSA's open issue (unstable after a restart) was not seen. The conditions for this are in
  section 7, first item.
- **Warm start at alpha + 1 deg** on g1, from 3.06 to 4.06 deg (`hisa_g1_m08400_a0406_nasa_warm`, ramp 0.3) against a cold start
  (`..._cold`, ramp 1.0). Distance from the mean of the last 100 iterations of the warm run:

  | Stays within | warm, from iteration | cold, from iteration |
  |---|---|---|
  | 1 % in CL | 124 | 237 |
  | 0.2 % in CL | 321 | 783 |
  | 0.1 % in CL | 449 | 947 |
  | 1 count in CD | 398 | 352 |

  So it saves about 500 iterations (half) in CL and none in CD. Both jobs ended at the time limit after 1,000 and 1,050 iterations. Neither
  met the rule (CD range 0.82 and 0.67 counts).
- **Warm start in production.** Test 2308 from the NASA case: 1,050 iterations on g2 and 1,550 on g3. The NASA case, nearly the same flow,
  took 2,050 and 3,250 from a cold start.
- **Mapped start g1 to g2** by grid index (`campaign/index_map.py`, 0.9 s), `_map`, ramp 0.3, against the cold start `_cold`, ramp 1.0.
  Distance from the converged g2 run:

  | | mapped | cold |
  |---|---|---|
  | CD stays within 5 counts from iteration | 53 | 209 |
  | CL stays within 1 % from iteration | 194 | 465 |
  | at iteration 350 | CL -0.76 %, CD -1.4 counts | CL -1.74 %, CD -2.6 counts |
  | at iteration 550 | not run | CL -0.17 %, CD -0.25 counts |

  It helps at the start. At its last iteration (350, time limit, not converged) it was still creeping by 0.13 % in CL per 100 iterations, so
  **the saving up to convergence was not measured**.
- **Mapped start g3 to g4** (production): CL within 0.1 % of its end value from iteration 77, CD within 1 count from 80, converged after
  750. There is no cold g4 run to compare with.

### e) Throughput on g2

| Layout | Cells per s, together | s per iteration of each | Source |
|---|---|---|---|
| two 4-core jobs side by side | 445,600 | 1.60, 1.71 | `hisa_g2_m07467_a0393_swp` and `hisa_g2_m08223_a0103_swp`, machine 1, 1,246 s |
| same | 443,200 | 1.68, 1.65 | `hisa_g2_m08339_a0163_swp` and `hisa_g2_m08932_a0346_swp`, machine 1, 1,275 s |
| same | 449,900 | 1.64, 1.64 | `_cflA` and `_cflB`, machine 2, 399 s |
| one 8-core job on g2 | **not measured** | | development jobs are limited to 4 cores, and it would have stopped both production lanes |
| one 8-core job, 294,912 cells | 459,000 | 0.642 | `docs/research/vm-benchmarks.md` |
| one 8-core job, 2,359,296 cells | 283,000 | 8.35 | same |
| g2 and g3 side by side, 3 cores each | 394,500 | 1.72, 5.31 | first runs of the NASA case, machine 2, 3,523 s |

Memory bandwidth is the limit. On 294,912 cells one 8-core job and two 4-core jobs were equally fast (1.55 and 1.56 case-iterations per s,
same source). For g2 the same is likely, but it was not measured. `campaign/PLAN.md` gives 475,000 cells per s for g2 and g3 on 3 + 3 cores.
That figure combines speeds from different times; while both ran it was 394,500.

### f) Other settings tried on g1

700 iterations each, warm from `_base` at iteration 1,150. Differences from the end of `_base` (CL 0.25943, CD 220.84).

| Run | Change | CL | CD |
|---|---|---|---|
| `_nonorth` | `limited corrected 0.33` instead of `corrected` | +0.03 % | +0.02 counts |
| `_spald` | `nutUSpaldingWallFunction` | +0.06 % | +0.06 counts |
| `_turb2` | nuTilda with `limitedLinear 1`, grad(nuTilda) limited 0.9 | +0.31 % | +0.23 counts |
| `_cfl50` | ramp 0.3, cap 50 | -0.01 % | -0.01 counts |

None met the limits of the rule (CL range 0.14 to 0.20 %, CD range 0.50 to 0.56 counts), so differences below about 0.1 % in CL mean
nothing. The reconstruction limiter and the flux matter far more: up to 18.6 counts on g1 and 9.7 counts on g2 (`SCHEME_SENSITIVITY.md`).

### g) Comparison with NASA's codes

NASA case. NASA's values: SA-neg model, no limiter, `docs/research/su2_and_reference_values.md` sections 4 and 8. Each range covers all
codes with a grid of that size.

| | Size | CL | CD | CMy |
|---|---|---|---|---|
| NASA, 4 codes | 122,000 nodes to 135,000 cells | 0.2586 to 0.2632 | 183.3 to 212.6 | -0.1812 to -0.1853 |
| **HiSA g1** | 155,520 cells | 0.2594 | 220.8 | -0.1842 |
| **HiSA g2** | 368,640 cells | 0.2664 | 194.3 | -0.1895 |
| NASA, 4 codes | 960,000 nodes to 1.08 million cells | 0.2659 to 0.2708 | 170.9 to 177.5 | -0.1866 to -0.1917 |
| **HiSA g3** | 958,320 cells | 0.2700 | 180.0 | -0.1919 |
| **HiSA g4** | 2,430,000 cells | 0.2709 | 173.5 | -0.1920 |
| NASA, finest grid of 5 codes | 7.6 million nodes to 363 million cells | 0.2693 to 0.2712 | 169.5 to 170.5 | -0.1898 to -0.1919 |

- **Signs, half-model factor and moment sign are right.** An error in one of them would change a coefficient by a factor of two or flip its
  sign. The reference area is NASA's value for the sharp trailing edge (SPEC section 5). A small error in it, say 1 %, would not show in
  this comparison.
- g1: CL and CMy lie inside NASA's range. CD is 3.9 % above the highest NASA value.
- g3: CL lies inside. CD is 1.4 % above the highest value. CMy is at the edge (0.1 % beyond it). The total hides two larger differences that partly
  cancel: the pressure part of CD is 8.3 % above NASA's range at this size, the friction part 8.6 % below it (report, table of V3).
- g2: NASA has no grid of similar size. The nearest has 709,632 cells (USM3D, tetrahedra: CL 0.2641, CD 190.5, CMy -0.1850).
- Our grids are not NASA's grids. They have the same shape but another clustering: at g2 size the spacing at the leading edge is 0.53 % of
  the chord instead of 0.19 % (`cfd/mesh/MESH_REPORT.md`). The drag error of our coarse grids sits at the leading edge
  (`SCHEME_SENSITIVITY.md` section 5). Compare fine-grid limits, not level by level.
- This is a check of the setup against other codes. It is not a validation.

### Commands

```
source ~/m6/venv/bin/activate; export OMP_NUM_THREADS=1; T="python $HOME/m6/repo/cfd/hisa/tools/run_tables.py"; N=m08400_a0306_nasa
# dev_runs.csv: first command on machine 1, second on machine 2 (drop its header line), joined; both in ~/m6/runs
$T runs - --machine 1 dev_hisa/hisa_*
$T runs - --machine 2 campaign/hisa_g{1,2,3,4}_$N campaign/hisa_g{2,3}_m08395_a0306_tun dev_cfl/hisa_*
# d) machine 1, in ~/m6/runs/dev_hisa: distance from a reference run against the iteration number
$T start hisa_g1_m08400_a0406_nasa_warm hisa_g1_m08400_a0406_nasa_{warm,cold}
$T start scheme_inputs/hisa_g2_$N hisa_g2_${N}_{map,cold}
$T start scheme_inputs/hisa_g4_$N scheme_inputs/hisa_g4_$N
# e) speed of two runs while both were running: machine 1 in ~/m6/runs/campaign, then machine 2 in ~/m6/runs
$T overlap hisa_g2_m07467_a0393_swp hisa_g2_m08223_a0103_swp
$T overlap hisa_g2_m08339_a0163_swp hisa_g2_m08932_a0346_swp
$T overlap dev_cfl/hisa_g2_m08395_a0306_cfl{A,B}
$T overlap early/hisa_g{2,3}_m08400_a0306_nasa_early
# section 7, near zero lift: on both machines, in ~/m6/runs/campaign
$T limits hisa_g2_*
```

## 6. Differences between this folder and the frozen copy

`diff -r` on machine 1, 24 December 2026. Fingerprint of the frozen copy: `9e4533ae...`, as recorded in `campaign/PLAN.md` section 5. Check
it again with `tools/vm run 'bash ~/m6/repo/cfd/hisa/tools/compare_with_frozen.sh'`.

| Where | Difference | Why results do not change |
|---|---|---|
| `make_case.py`, `splice_internal` | Warm start: wing and symmetry entries are now kept from the source solution. The frozen copy takes them from the template, which sets the wall temperature back to T_inf and drops the stored pressure gradient | Start values only. The solver recalculates the wall values from the cells in every iteration. Cell values, dictionaries and boundary types are the same. Evidence below |
| `make_case.py`, `--flux` and the constant `FLUX` | New option for sensitivity runs | The default is the frozen flux, and then the template line is copied as it is. The option acts only with another name |
| `make_case.py`, docstring | Text | No code |
| `run_case.sh`, mapped start | Fills `0/` with `campaign/index_map.py` instead of `mapFields` | Production runs `index_map.py` itself before it calls the frozen script and leaves the file `.mapped`, so the frozen `mapFields` step is skipped. Start values only |
| `run_case.sh`, end iteration | Rounded up to a multiple of the write interval (50) | Production passes multiples of 50 already |
| `run_case.sh`, comments | Text | No code |
| `NOTES.md`, `SCHEME_SENSITIVITY.md`, `dev_runs.csv`, `scheme_sensitivity.csv`, `tools/run_tables.py`, `tools/compare_with_frozen.sh` | New files | No run uses them |
| `__pycache__/` (machine 1 only) | Python cache | Not part of the project |

Identical: all of `template/`, `monitor.py`, `tools/check_surface.py`.

Evidence:
- `compare_with_frozen.sh` makes the NASA case on g1 with both copies. Cold, cold with cap 50, and mapped: all files are identical. Warm: 6
  of 22 files differ (the start fields), only in the boundary part; everything before it is identical. `conditions.json` is equal apart from
  command and time.
- The fvSchemes and fvSolution of the four production runs of section 5b equal the output of this copy, except for ramp and cap on g4.
- **What the warm-start reset does.** Two restarts of 10 iterations from the same converged field: with the frozen rule CL moved by 0.65 %
  and CD by 4.8 counts (`_diag`), with the new rule by 0.03 % and 0.2 counts (`_diag2`). In production (test 2308 on g2) the disturbance
  reaches +14 and -21 counts in CD within the first 150 iterations and then dies out. It costs iterations, not accuracy: `_cfl50`, warm with
  the frozen rule, ended at CL 0.25942 and CD 220.83; the cold production run at 0.25939 and 220.83.

From 19:40 IST on 23 December to 02:27 IST on 24 December the template here had a token for the flux. It broke the flat-plate case maker,
which reads the template. The line is a plain entry again. The development runs made in that time (template fingerprint `e8d8aa1f`) have the
same dictionaries.

## 7. Pitfalls

**Starting and continuing**
- `uniform/pseudotimeState` holds the first residual, from which the CFL number is calculated. It must travel with the solution: write
  binary, call `decomposePar -copyUniform`, keep `uniform/` when copying a case. Without it a restarted run stays near the first CFL number.
- `mapFields` is unusable here. It took 1,229 s from g1 to g2, for the mapping alone. In a run of the mesh task it took 1,187 s and the
  solver broke down at iteration 3. It also maps by position, so a thin wall cell can get its value from the wrong layer.
- After a continuation the 500-iteration window starts again. A run that is stopped just before the end needs 500 more iterations.
- The solver writes and stops only at multiples of 50 iterations. `--max-seconds 540` can overshoot by up to 80 s on g2 and by 10 minutes on
  g4.
- Two jobs side by side need `mpirun --bind-to none`. Otherwise both are bound to the same cores.

**Schemes**
- `wVanLeerV` is not a reconstruction scheme of HiSA. The run stops at once (`_rec`). Allowed: Minmod, wMUSCL, wSuperBee, wVanLeer. The
  vector U is limited component by component.
- Never remove the `cellLimited` wrapper from grad(U) (section 3).
- The wall pressure value in `0/p` is ignored. `characteristicWallPressure` without a stored gradient starts from the cell value.

**Reading the results**
- `status`, not the exit code, tells whether a run converged.
- In `run_summary.json`, after a continuation, `wall_s_per_iteration` and `cpu_s_per_iteration_rank0` are wrong or missing, because the
  clocks of two logs are mixed; `run.wall_time_s` covers the last start only. `run_tables.py runs` gives the time per start. Forces, history
  and status are not affected. `monitor.py` was left as it is, because it must stay identical to the frozen copy.
- The residual levels off after about two orders with the production scheme. "Converged" therefore means steady forces. One look at the
  residual field 10 iterations after a disturbed restart showed about half of the momentum residual at the wing tip (job `hisa_diag`); that
  is a hint, not a finding.
- The rule accepts a slow drift. g4 passed at 750 iterations while CD was still rising. The steps over the last four blocks of 75 iterations
  were 0.058, 0.044, 0.030 and 0.024 counts, which extrapolates to about 0.1 counts still to come (0.07 to 0.10). Look at the last 100
  iterations when tenths of a count matter.
- **Near zero lift the rule of section 2 cannot be met**, because its limits for CL and CMy are percentages of the mean. Example:
  `hisa_g2_m07233_a0012_swp` (alpha 0.12 deg, CL 0.0091). It met the fixed limits of `surrogate/m6/RULES.md` (ranges of 0.00027 in CL, 0.5
  counts in CD, 0.00095 in CMy) at iteration 1,068. It then ran on into its time limit of 4,500 s at iteration 2,378 and is labelled
  `not_converged`, because the CL range of 0.00003 is still 0.31 % of the mean. `hisa_g2_m07417_a0042_swp` (0.42 deg, CL 0.032) met them at
  1,109 and ended after 2,550 iterations as a `limit_cycle`. Both had settled; only the labels say otherwise.
  - **Production** since 08:49 IST on 24 December (`campaign/PLAN.md` section 5): below 0.5 deg the lane (`campaign/prelane.py`) adds
    `--cl-tol 1e12 --cm-tol 1e12 --min-iter 1200`. The run then stops on CD and the residual. The lane checks the fixed limits afterwards and
    continues the run once if they are not met. The frozen copy and `monitor.py` are unchanged.
  - **In such a run `converged` says nothing about CL and CMy.** `criteria` in its `run_summary.json` and `case.json` holds `cl_tol_pct` 1e12.
    Read the ranges instead, and never use that number as an error estimate.
  - **1,200 iterations are not always enough.** Both runs above would have stopped at 1,200 within the fixed limits. The run at Mach 0.93, alpha
    3 deg would have stopped at 1,332 with four times the allowed CL range. So a second job is likely for alpha 0 at Mach 0.93.
  - **In a run started by hand nobody checks afterwards.** For alpha between 0 and 0.5 deg use `--cl-tol <0.29/alpha> --cm-tol <1.34/alpha>`
    instead (alpha in deg). These are the fixed limits divided by the largest slopes measured on g2, 0.0927 (CL) and 0.0708 (CMy) per degree.
    Both checks stay active. The two runs above would have stopped at 1,132 and 1,169, within the fixed limits. At alpha 0 only the options of
    the lane work; check the ranges yourself.
- y+ is given at the cell centre. SU2 gives it at the first node, which is twice as far out.
- The case id of a negative angle is written `a-0030` here and `a-030` by the format in SPEC 8.1. No case of this project has a negative
  angle.
- The first lines of `log.hisa.N` contain the name and address of the machine. Do not copy logs into the project or publish them.

## 8. Development runs

Machine 1, `~/m6/runs/dev_hisa`, all from 23 December 2026. Numbers are in `dev_runs.csv`. Full names start with `hisa_g1_m08400_a0306_nasa`
unless given.

| Run | Purpose | Job in `~/m6/logs` | State |
|---|---|---|---|
| `hisa_nparc295k_m08395_a0306_sens_shake` | first run of the setup, tutorial grid | `hisa_shake`, `hisa_grad` | not converged; first job exit 103 (no surface file), since repaired |
| `..._sens_gA`, `_gB` | friction with and without the wrapper on grad(U), 1 iteration | `hisa_grad` | done |
| `_base` | full g1 run, stopped and continued | `hisa_g1_base`, `hisa_g1_basec` | converged |
| `_cfl50`, `_nonorth`, `_spald`, `_turb2` | variants of section 5f | `hisa_v_<name>` | not converged by the rule (CL range) |
| `_rec` | limiter `wVanLeerV` | `hisa_v_rec` | **failed at the start** |
| `_cold50` | cold, ramp 1.0, cap 50 | `hisa_cold50`, **`hisa_v_ausmM`** | converged |
| `_diag`, `_diag2` | restart disturbance, 10 iterations | `hisa_diag`, `hisa_diag2` | done; `_diag2` is labelled failed (101) only because the first write comes at 50 iterations |
| `_muscl`, `_hllc` | limiter and flux on g1 | `hisa_v_muscl`, `hisa_v_hllc` | not converged (CL range); converged |
| `hisa_g1_m08400_a0406_nasa_warm`, `_cold` | alpha + 1 deg | `hisa_a406w`, `hisa_a406c` | not converged by the rule (time limit) |
| `hisa_g2_m08400_a0306_nasa_cold` | cold, ramp 1.0, cap 50 | `hisa_g2cold` | time limit at 550 iterations |
| `hisa_g2_m08400_a0306_nasa_map` | mapped from g1 `_cfl50` | **`hisa_v_turb50`** | time limit at 350 iterations |
| `hisa_g2_m08400_a0306_nasa_muscl`, `_hllc` | limiter and flux on g2 | `hisa_g2_muscl`, `hisa_g2_hllc` | time limit at 350 iterations |

- Two job names are misleading (bold): `hisa_v_ausmM` continued `_cold50`, and `hisa_v_turb50` ran the mapped g2 case.
- `hisa_g2map` spent 1,229 s in `mapFields` and was stopped before the solver started. `hisa_g1_cold50c` and `hisa_g2map2` were queued and
  never ran.
- Other folders: `nparc_mesh` (tutorial grid), `sample_surface` (section 4), `scheme_inputs` (copies of production results from machine 2
  for `SCHEME_SENSITIVITY.md`).
- Machine 2: production runs in `~/m6/runs/campaign`, CFL test runs `_cflA` and `_cflB` in `~/m6/runs/dev_cfl`. The g2 and g3 runs of
  section 5b began as the trial runs `early` and became results at the freeze.

Not measured: one 8-core job on g2; a CFL number above 50 in 3D; the iterations a mapped start saves up to convergence; the variants of the
scheme on g3.

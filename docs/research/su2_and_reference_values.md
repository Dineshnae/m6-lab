# SU2 cross-check and published numerical reference values (ONERA M6)

Retrieved 2026-12-23. Confidence: H = read directly in a primary source; M = secondary source, or read off a plot; L = inference or my own estimate.

## 1. What matters for the build

1. **Reference band** (Case 2308, M 0.84, alpha 3.06, SA-neg, finest grids): CL 0.2692-0.2706, CD 0.01691-0.01705, CDp 0.01163-0.01174, CDv 0.005279-0.005309, CMy -0.1912 to -0.1898. These are code-to-code values. AR-138 publishes no forces: they were measured (its pages B1-3 and B1-4) but the values are not given. [H]
2. **Compare at equal grid level.** At about 1M cells the NASA codes are at CL 0.2660-0.2670 and CD 0.01735-0.01775, not at the finest-grid values.
3. **Normalisation is the main trap.** NASA forces use Sref 1.15315084119231, cref 0.801672958512342, moment centre (0,0,0), root chord = 1. The SU2 tutorial configs use `REF_AREA= 0` (automatic projected area) and moment origin x = 0.25, so their coefficients are not directly comparable.
4. **SU2 memory** is about 9-11 GB per million cells (secondary source). With 32 GiB, the 1.08M-cell NASA L3 grid fits; the 8.65M-cell L2 grid does not.
5. **Pressure-based OpenFOAM is poor on coarse grids for this case**: about 25% high drag on L3 (plot reading). SU2 on the same L3 grid is within about 1% of CFL3D. This argues for a density-based OpenFOAM solver, or for stating the bias openly.

## 2. SU2 v8.6.0

Source: https://api.github.com/repos/su2code/SU2/releases/latest [H]

- Tag v8.6.0, published 2026-10-30T10:43:23Z.
- `SU2_v8.6.0_linux64-mpi.zip`, 38,969,346 bytes, sha256 `a569fc02eeb5730537fe3b351233c069f8e251c01b431f82bf3450da46781137`
  https://github.com/su2code/SU2/releases/download/v8.6.0/SU2_v8.6.0_linux64-mpi.zip
- `SU2_v8.6.0_linux64-omp.zip` (no MPI, OpenMP threads), 31,553,370 bytes, sha256 `b306dcb7e76caec54e376542916aae14a32abd6c2f6fa8b871ec10ffe80b41ac`
- The binary was NOT downloaded, so its exact file list is unverified. The release workflow zips `install/bin/*`, i.e. a `bin/` folder with the C++ modules and Python scripts (documented modules include SU2_CFD, SU2_SOL, SU2_DEF, SU2_DOT, SU2_GEO). The docs say discrete adjoint is not in the binaries.
  https://raw.githubusercontent.com/su2code/SU2/v8.6.0/.github/workflows/release-management.yml , https://su2code.github.io/docs_v7/Installation/
- Build flags: `-Dcpu-arch=haswell -Dcustom-mpi=true`: AVX2 code, runs on Zen 5 but does not use AVX-512. A source build may be faster. [H flags, L speed]

### MPI requirement
- Docs: the MPI version needs an MPICH installation. https://su2code.github.io/docs_v7/SU2-Linux-MacOS/ [H]
- The build container links MPICH 3.3.2 **statically** (`-static ... -lmpi`). https://github.com/su2code/Docker-Builds/tree/master/build_cross [H; read from master, not from the exact container tag 260405-0054]
- Inference [L]: only a compatible launcher is needed (MPICH/Hydra `mpiexec`). Open MPI's `mpirun` will probably start N independent serial runs. Check on first run that SU2 reports the expected number of ranks. Ubuntu package: `mpich`.

### Run
```
export SU2_RUN=/opt/su2/bin
export PATH=$SU2_RUN:$PATH
export PYTHONPATH=$SU2_RUN:$PYTHONPATH
mpiexec.hydra -n 8 SU2_CFD case.cfg
SU2_CFD -d case.cfg        # dry run, lists the available output fields
```
`parallel_computation.py -n 8 -f case.cfg` is the tutorial route; direct mpiexec is simpler. Keep OMP_NUM_THREADS=1.

### Surface Cp export (from v8.6.0 source and config_template.cfg) [H]
```
OUTPUT_FILES= (RESTART, PARAVIEW, SURFACE_PARAVIEW, SURFACE_CSV)
VOLUME_OUTPUT= (COORDINATES, SOLUTION, PRIMITIVE)
SURFACE_FILENAME= surface_flow
MARKER_PLOTTING= ( <wing markers> )
HISTORY_OUTPUT= (ITER, RMS_RES, AERO_COEFF)
CONV_FILENAME= history
TABULAR_FORMAT= CSV
```
- **SURFACE_CSV is not in the default OUTPUT_FILES** (default: RESTART, PARAVIEW, SURFACE_PARAVIEW).
- `surface_flow.csv`: first column `"PointID"`, then coordinates (expected names `"x","y","z"`; I did not find the line that sets them, so check the header), then the solution and primitive fields. Read columns by name. Relevant names: `Pressure`, `Mach`, `Pressure_Coefficient`, `Skin_Friction_Coefficient_x/_y/_z`, `Heat_Flux`, `Y_Plus`.
- Points are unordered surface nodes, not span cuts: interpolate to the seven stations in our own post-processing.
- `history.csv` columns: `CD`, `CL`, `CMy`, `rms[nu]` and others. `forces_breakdown.dat` splits pressure and friction.

## 3. SU2 ONERA M6 tutorials and test cases (files in data/raw/su2_*)

| Case | Mesh | Settings |
|---|---|---|
| Inviscid tutorial | mesh_ONERAM6_inv_ffd.su2: 582,752 tets, 108,396 nodes | Euler, M 0.8395, alpha 3.06, JST, 3-level W-cycle multigrid, stop at log residual -12 |
| Turbulent tutorial | mesh_ONERAM6_turb_hexa_43008.su2: 43,008 hexes, 46,417 nodes | SA, M 0.8395, Re 11.72e6 on 0.64607 m, T 288.15 K, JST, CFL 100, FGMRES+ILU, stop when CD changes < 1e-6 over 100 iterations |
| Extra tutorial mesh | mesh_ONERAM6_100k.su2: 315,806 elements, 126,539 nodes | same markers: WING, SYMMETRY, FARFIELD |
| Test-case mesh | mesh_ONERAM6_turb_hybrid_258969.su2: 258,969 elements, 100,592 nodes | |
| Newton-Krylov test | 43,008-hex mesh | Roe + MUSCL, NEWTON_KRYLOV=YES, CFL 10 to 400 |

Tutorial pages: https://su2code.github.io/tutorials/Inviscid_ONERAM6/ and https://su2code.github.io/tutorials/Turbulent_ONERAM6/

Expected results:
- **The tutorials state no converged CL or CD in text.** From the inviscid convergence plot: CL about 0.286, CD about 0.012, with an automatic reference area. [M, plot reading]
- Inviscid convergence: about 160 iterations with multigrid to log residual -8, about 3,200 without (plot). The tutorial text says about 100 iterations.
- The turbulent tutorial calls its own 43k mesh very coarse. Its Cp plots come from a 9,252,922-node mesh that is not distributed.
- Regression values (v8.6.0 `parallel_regression.py`) are **unconverged early-iteration checks**, not physics: Euler at 10 iterations CL 0.277687, CD 0.006533; RANS at 10 iterations CL 0.238577, CD 0.159694; NK at 20 iterations CL 0.221522, CD 0.049358. Good only as an installation test, with the matching test-case config and mesh.
- **No run time is published on the tutorial pages.**

Time estimate for us [L, my scaling of the timings in section 6]: 1.83 s/iteration for 8.65M cells on 96 Turin cores is about 20 core-microseconds per cell per iteration. L3 (1.08M cells) on 8 cores is then roughly 2.7 s/iteration, or 2-4 h for 3,000-5,000 iterations. A 300k-cell case would be about 0.8 s/iteration. Measure before planning.

## 4. NASA Turbulence Modeling Resource (TMR)

**The site moved.** Its home page says the whole TMR moved to GitHub as of 2026-02-24: https://tmbwg.github.io/turbmodels/ (repo https://github.com/TMBWG/turbmodels, CC0-1.0). The old https host fails here with a certificate name mismatch; I did not bypass it. The Wayback copy (2025-06-28) of the force file is byte-identical to the GitHub copy.

Pages: `onerawingnumerics_val.html` (case), `onerawingnumerics_val_sa.html` (results), `onerawingnumerics_grids.html` (grids).

### Conditions
- Case 2308: M 0.84, Re 14.6e6 on root chord, alpha 3.06, T 540 R. Case 2565: same with alpha 6.06. **Results are published only for 2308.**
- Sharp trailing-edge geometry only. Root chord 810.491484086 mm, semispan 1196.300000084 mm, rounded-tip semispan 1218.535 mm.
- SA-neg, farfield nu-tilde = 3 nu, Pr 0.72, Prt 0.9, Sutherland law, fully turbulent, no limiter in the NASA runs, farfield at 100 root chords.
- Experiment: M 0.8395, Re 11.72e6 on MAC (2308); M 0.8372, Re 11.71e6 (2565). NASA says 14.6e6 on root chord approximately matches.
- Reference values with root chord = 1: area 1.15315084119231, chord 0.801672958512342, semispan 1.47601797621980, moment centre (0,0,0).
- **Station 6 is eta = 0.96, not 0.95** as in the original report.

Traps:
- The page source has a commented-out area of 753,200 mm2. The normalised area corresponds to about 757,500 mm2 (sharp TE), so the two sets differ by about 0.57%.
- NASA notes that FUN3D-FV was run with slightly wrong inputs: Re 14.623e6, T 536 R, area 1.1593164, chord 0.801469910371319. If the tabulated values were never renormalised, the correct-area values would be about CL 0.2710, CD 0.01704, CM -0.1916 [L: NASA does not say whether they were].
- The page's phrase "4 different codes" counts FUN3D-FV and FUN3D-FE separately.
- Table 5 of the NASA paper has a CD minimum of 0.01691, slightly below every value in the public file. The file does not hold every run in the paper.

### Files (data/raw/ref_tmr_om6)
- `combined_forces_pitchmom_maxmut.dat`: columns N, h, h^2, CL, CD, CDp, CDv, CM, max mu_t. In the CFL3D zone the third column is a placeholder 1.000. N is cells for USM3D and CFL3D, nodes for FUN3D. Lines starting with # are superseded or excluded runs. FUN3D-FE max mu_t = 0.00 means not reported.
- `CFL3D_/FUN3D_OM6_A3p06_CPCF.dat`: X,Y,Z,CP,CFX,CFY,CFZ,X/C; 28 zones (4 grids x 7 stations). `USM3D_..._CP.dat` and the `_CP` versions: X,Y,Z,CP,X/C. Tecplot ASCII.
- `case_2308.dat`, `case_2565.dat`: experiment, 7 zones, columns Section, Tap, X/L, Z/L, CP; 34 points in sections 1-4, 45 in 5-7 (271 in all).
- NASA sample inputs for FUN3D and CFL3D; ONERA geometry PDF; grid generator zip and inputs.

### Grids for an SU2-to-OpenFOAM comparison
- The NASA generator writes `.su2` directly: set `generate_su2grid_file = T`. Two Fortran files, built with gfortran. Not compiled or run here.
- The published route generates the 69M-cell L1 grid and coarsens it. That is likely too large for 32 GiB [L]. Generate L3 directly with the input counts divided by 4 (spanwise 192 to 48, tip 64 to 16, normal 704 to 176). This is my inference, and spacing will not be identical to the coarsened L3 (y+ target should be about 2 to mimic it).
- Structured cells: L1 69,206,016; L2 8,650,752; L3 1,081,344; L4 135,168.

## 5. Other published results

- **ONERA elsA**, Mayeur, Dumont, Destarac, Gleize, AIAA J. 54(9), 2016, 10.2514/1.J054512, open copy https://hal.science/hal-01426016. Grids 10.2M and 3.8M points, SA and k-omega SST, Jameson scheme. **No M6 force coefficients are given**, only Cp. Shocks merge at y/b about 0.826 (fine) and 0.814 (coarse). SA and SST gave the same Cp; the sharp trailing edge had a very small effect. ONERA states the experiment has no lift, drag or moment data. ONERA's own elsA results site (read through the Wayback Machine) does not include the M6 wing.
- **NASA paper behind the TMR data**: Diskin et al., https://ntrs.nasa.gov/citations/20190000713 (Tables 4-6).
- **Adapted grids**: Balan et al., https://ntrs.nasa.gov/citations/20200003084. FUN3D-FV, FUN3D-SFE, GGNS and Wolf converge toward the same values with 1.3-1.8M vertices. Plots only.
- **DLR TAU**: I found no published TAU or CODA force table for this case. Two searches, not exhaustive.
- **SU2 SST**: https://arxiv.org/abs/2109.15279, C-mesh of 306,577 points, M 0.8395, Re 11.72e6, Aref 0.7532 m2, JST: CL 0.2499, CD 0.01439. Far below the reference band. Treat as an outlier, not a target.
- **SU2 on adapted grids**: https://arxiv.org/abs/2404.18030 gives inviscid Cp only. The authors could not converge a viscous M6 run.

## 6. SU2 and OpenFOAM on the NASA grids (cloudHPC, Nov 2026)

https://cloudhpc.cloud/2026/11/13/su2-vs-openfoam-rans-verification-cloud-scalability/ : a vendor blog, said to have been presented at the 7th SU2 Conference. Not peer reviewed, but the closest match to our plan. [M]

- SU2 8.3: SA, Roe + MUSCL, Venkatakrishnan-Wang K = 0.05, FGMRES + ILU(0). OpenFOAM 13: pressure-based PIMPLE with local time steps.
- Shock position x/c at eta 0.20/0.44/0.65/0.80/0.90/0.96: experiment 0.639/0.570/0.497/0.396/0.303/0.253; SU2 L2 0.640/0.567/0.490/0.396/0.314/0.257; OpenFOAM L2 0.691/0.621/0.571/0.441/0.361/0.298.
- Lessons: on L3, CFL up to 100 diverged and a ramp 5 to 20 worked (the tutorial uses 100). Never freeze the limiter. Set a hard iteration cap and keep older restart files: one L2 run diverged after about 7,400 iterations.
- L2: 2,850 iterations to a 1e-5 Cauchy criterion; peak memory 76-95 GB.
- SU2 L1 was wavy behind the outboard shock and its residual stalled, although forces met the criterion.

## 7. Starting SU2 config for the NASA conditions (untested)
```
SOLVER= RANS
KIND_TURB_MODEL= SA
SA_OPTIONS= NEGATIVE
FREESTREAM_NU_FACTOR= 3.0
MACH_NUMBER= 0.84
AOA= 3.06
FREESTREAM_TEMPERATURE= 300.0
REYNOLDS_NUMBER= 14.6E6
REYNOLDS_LENGTH= 1.0
PRANDTL_LAM= 0.72
PRANDTL_TURB= 0.90
REF_AREA= 1.15315084119231
REF_LENGTH= 0.801672958512342
REF_ORIGIN_MOMENT_X= 0.0
REF_ORIGIN_MOMENT_Y= 0.0
REF_ORIGIN_MOMENT_Z= 0.0
CONV_NUM_METHOD_FLOW= ROE
MUSCL_FLOW= YES
SLOPE_LIMITER_FLOW= VENKATAKRISHNAN_WANG
VENKAT_LIMITER_COEFF= 0.05
LINEAR_SOLVER= FGMRES
LINEAR_SOLVER_PREC= ILU
CFL_NUMBER= 5
CFL_ADAPT= YES
CFL_ADAPT_PARAM= ( 0.1, 1.2, 5.0, 20.0 )
```

## 8. Reference table

M 0.84, alpha 3.06, Re 14.6e6 on root chord unless noted. c = cells, n = nodes. TMR = https://tmbwg.github.io/turbmodels/Onerawingnumerics_val/SA/combined_forces_pitchmom_maxmut.dat

| Condition | Code | Model | Grid | CL | CD | CMy | Source |
|---|---|---|---|---|---|---|---|
| 2308 | CFL3D | SA-neg | L1 69,206,016 c | 0.269315 | 0.016956 | -0.189760 | TMR |
| 2308 | CFL3D | SA-neg | L2 8,650,752 c | 0.266410 | 0.016917 | -0.186594 | TMR |
| 2308 | CFL3D | SA-neg | L3 1,081,344 c | 0.266033 | 0.017352 | -0.186608 | TMR |
| 2308 | CFL3D | SA-neg | L4 135,168 c | 0.261198 | 0.019046 | -0.184332 | TMR |
| 2308 | USM3D prism/hex | SA-neg | L1 69,206,016 c | 0.269348 | 0.016982 | -0.189796 | TMR |
| 2308 | USM3D prism/hex | SA-neg | L2 8,650,752 c | 0.267400 | 0.017033 | -0.187701 | TMR |
| 2308 | USM3D prism/hex | SA-neg | L3 1,081,344 c | 0.266964 | 0.017745 | -0.187791 | TMR |
| 2308 | USM3D prism/hex | SA-neg | L4 135,168 c | 0.261274 | 0.021264 | -0.185345 | TMR |
| 2308 | USM3D tet | SA-neg | L1 363,331,584 c | 0.270624 | 0.017050 | -0.191204 | TMR |
| 2308 | USM3D tet | SA-neg | L2 45,416,448 c | 0.269071 | 0.017066 | -0.189522 | TMR |
| 2308 | USM3D tet | SA-neg | L3 5,677,056 c | 0.267355 | 0.017382 | -0.187766 | TMR |
| 2308 | USM3D tet | SA-neg | L4 709,632 c | 0.264118 | 0.019046 | -0.184973 | TMR |
| 2308 (a) | FUN3D-FV | SA-neg | L1 60,777,345 n | 0.269546 | 0.016947 | -0.190665 | TMR |
| 2308 (a) | FUN3D-FV | SA-neg | L2 7,625,153 n | 0.267879 | 0.016923 | -0.188883 | TMR |
| 2308 (a) | FUN3D-FV | SA-neg | L3 960,225 n | 0.265853 | 0.017227 | -0.186835 | TMR |
| 2308 (a) | FUN3D-FV | SA-neg | L4 121,841 n | 0.258629 | 0.020075 | -0.181220 | TMR |
| 2308 | FUN3D-FE | SA-neg | L2 7,625,153 n | 0.271195 | 0.016979 | -0.19187 | TMR |
| 2308 | FUN3D-FE | SA-neg | L3 960,225 n | 0.270826 | 0.017088 | -0.19169 | TMR |
| 2308 | FUN3D-FE | SA-neg | L4 121,841 n | 0.263215 | 0.018330 | -0.18518 | TMR |
| 2308 | SU2 8.3 | SA | L1 69.2M c | 0.2709 | 0.01720 | -0.1917 | cloudHPC text |
| 2308 | SU2 8.3 | SA | L2 8.65M c | ~0.268 | ~0.0170 | ~-0.188 | cloudHPC plot |
| 2308 | SU2 8.3 | SA | L3 1.08M c | ~0.268 | ~0.0175 | ~-0.188 | cloudHPC plot |
| 2308 | SU2 8.3 | SA | L4 135k c | ~0.258 | ~0.020 | ~-0.180 | cloudHPC plot |
| 2308 | OpenFOAM 13, pressure-based | SA | L1 69.2M c | 0.2763 | 0.01764 | ~-0.197 | cloudHPC text (CM plot) |
| 2308 | OpenFOAM 13, pressure-based | SA | L3 1.08M c | ~0.271 | ~0.0217 | ~-0.196 | cloudHPC plot |
| 2308 (b) | Luminary | SA | L1 69,206,016 c | 0.27007 | 0.017013 | n/a | https://luminary.ai/verification-and-validation/onera_m6/ |
| M 0.8395, Re_MAC 11.72e6 | OpenFOAM v2412 + HiSA | SA, wall functions | 12,962,287 c | 0.26718 | 0.01755 | -0.18770 | https://www.navier.ai/articles/2026-08-04-onera-m6-validation |
| M 0.8395, Re_MAC 11.72e6 (c) | SU2 | SST | 306,577 n | 0.2499 | 0.01439 | n/a | https://arxiv.org/abs/2109.15279 |
| M 0.8395, inviscid (d) | SU2 tutorial | Euler | 108,396 n | ~0.286 | ~0.012 | n/a | SU2 tutorial plot |
| 2565, alpha 6.06 | none found | | | | | | no published force values found |

(a) Run with slightly wrong Re, T and reference area; see section 4. (b) Uses area 1.1593, chord 0.8015. (c) Outlier. (d) Automatic reference area.

Suggested acceptance bands (my suggestion): at about 1M cells CL within 2% and CD within 5% of the CFL3D/USM3D L3 values; extrapolated CL and CD within 2% of the L1 band.

## 9. Skipped or unreachable
- SU2 release zips: not downloaded for this note.
- SU2 TestCases restart files (up to 41 MB each): not needed.
- NASA Turbulence Modeling Resource: the address turbmodels.larc.nasa.gov fails with a certificate error, so its official copy https://tmbwg.github.io/turbmodels/ was used.
- https://elsa-doc.onera.fr/TMR-0001/ (ONERA's elsA results site): 403. The Wayback copy (2021-03-18) loads and its contents list has no ONERA M6 case, so nothing is lost.
- Downloads total about 108 MB in seven folders, each with PROVENANCE.json.

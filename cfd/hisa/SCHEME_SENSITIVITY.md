# Sensitivity of the HiSA result to the limiter and the flux

Case: ONERA M6, steady RANS with Spalart-Allmaras, Mach 0.84, alpha 3.06 deg, Re 14.6 million on the root chord, T 300 K (NASA's numerical
case). Grids g1 (155,520 cells) and g2 (368,640 cells). Runs of 23 December 2026. CD is in counts (1 count = 0.0001). CMy is about the
leading edge of the root, nose up positive. Every number comes from stored runs through `tools/run_tables.py scheme` (section 8). The table
is `scheme_sensitivity.csv`.

## 1. Result

- **Both other schemes give less drag than the production scheme on the same grid.** With the limiter wMUSCL it is 9.7 counts (5.0 %) less
  on g2 and 18.6 counts (8.4 %) less on g1. With the flux HLLC it is 7.3 counts (3.7 %) and 12.6 counts (5.7 %) less.
- Lift and moment change by at most 0.7 % on g2 and 1.2 % on g1. wMUSCL moves both towards the values of the finer grids, HLLC away from
  them. The shock position changes by at most 0.005 chord.
- All three schemes solve the same equations, so the gap can only come from discretisation error. It shrinks by a factor of 1.9 (wMUSCL) and
  1.7 (HLLC) from g1 to g2.
- **The gap is smaller than the drag error of g2.** Production drag on g2 is 14.3 counts above g3 and 20.8 counts above g4, and it is still
  falling there. A power-law fit puts the error of g2 near 27 counts. The gap to wMUSCL shows about a third of that, so it is too small to
  serve as an error bar.
- The production scheme stays. It was frozen before these variants ran (section 6).

## 2. What was run

The settings below were read from `system/fvSchemes` and `system/fvSolution` of each case, not from the folder names.

| Run | Machine, folder | Flux | Limiter for rho, U, T | Ramp / cap of the pseudo-time CFL number | Start |
|---|---|---|---|---|---|
| production g1, g2, g3 | 2, `campaign/hisa_g<n>_m08400_a0306_nasa` | AUSMPlusUp | wVanLeer | 0.1 / 20 | free stream |
| production g4 | 2, same name | AUSMPlusUp | wVanLeer | 1.0 / 50 | g3 solution, mapped |
| g1 wMUSCL | 1, `dev_hisa/hisa_g1_..._muscl` | AUSMPlusUp | **wMUSCL** | 0.3 / 50 | g1 production settings, `_cfl50` at iteration 700 |
| g1 HLLC | 1, `dev_hisa/hisa_g1_..._hllc` | **HLLC** | wVanLeer | 0.3 / 50 | same |
| g2 wMUSCL | 1, `dev_hisa/hisa_g2_..._muscl` | AUSMPlusUp | **wMUSCL** | 0.3 / 50 | g2 production settings, `_cold` at iteration 550 |
| g2 HLLC | 1, `dev_hisa/hisa_g2_..._hllc` | **HLLC** | wVanLeer | 0.3 / 50 | same |

- Each variant was compared with production on the same grid, file by file. Only the entries above differ. Boundary conditions, gas,
  turbulence model and grid files are byte-identical (sha256).
- The CFL settings change the path, not the end point. Four production-scheme runs on g1 with ramps of 0.1, 0.3 and 1.0 end within 0.05 % in
  CL and 0.04 counts in CD (`NOTES.md` section 5c). The scheme gaps are at least 6 times larger in CL and 180 times in CD.
- What the names mean. The limiter decides how much of the second-order correction is kept when values are extrapolated to a cell face. With
  r the ratio of neighbouring gradients, on a uniform grid wVanLeer keeps 2r/(1+r) and wMUSCL min(2r, (1+r)/2, 2). They agree at r = 1. For
  any other positive r wMUSCL keeps more, so it adds less numerical dissipation. The leading w means that HiSA adapts the formula to
  non-uniform cells.

## 3. Results

Values at the last iteration. "Gap" is the variant minus production on the same grid. CMy is negative, so +0.6 % means more nose-down.

| Grid, scheme | CL | CD | pressure part | friction part | CMy | Gap CL | Gap CD | Gap CMy |
|---|---|---|---|---|---|---|---|---|
| g1 production | 0.25939 | 220.83 | 178.63 | 42.20 | -0.18415 | | | |
| g1 wMUSCL | 0.26248 | 202.27 | 159.40 | 42.87 | -0.18592 | +1.19 % | -18.56 | +0.96 % |
| g1 HLLC | 0.25840 | 208.18 | 165.39 | 42.79 | -0.18318 | -0.38 % | -12.65 | -0.53 % |
| g2 production | 0.26636 | 194.29 | 149.01 | 45.28 | -0.18947 | | | |
| g2 wMUSCL | 0.26820 | 184.59 | 139.04 | 45.55 | -0.19067 | +0.69 % | -9.70 | +0.63 % |
| g2 HLLC | 0.26556 | 187.03 | 141.42 | 45.61 | -0.18868 | -0.30 % | -7.26 | -0.42 % |
| g3 production | 0.26996 | 180.01 | 132.13 | 47.88 | -0.19186 | | | |
| g4 production | 0.27085 | 173.52 | 124.05 | 49.47 | -0.19203 | | | |

Against the unconverged field from which the g2 variants started (194.10 counts), wMUSCL is 9.5 counts lower. The converged production run
is the proper base.

Shock position x/c on the upper surface. "Level" is where Cp crosses one fixed value per station (-0.467, -0.496, -0.485, the middle of the
rise on g3). "Steepest" is the middle of the steepest grid interval, +/- half that interval. It is the same interval for all three schemes
on one grid.

| Grid, scheme | level, eta 0.44 | level, eta 0.65 | level, eta 0.80 | steepest, eta 0.44 / 0.65 / 0.80 |
|---|---|---|---|---|
| g1 production | 0.539 | 0.466 | 0.383 | 0.547 / 0.453 / 0.407, +/- 0.023 |
| g1 wMUSCL | 0.541 | 0.465 | 0.378 | same |
| g1 HLLC | 0.541 | 0.470 | 0.386 | same |
| g2 production | 0.544 | 0.473 | 0.384 | 0.535 / 0.465 / 0.395, +/- 0.018 |
| g2 wMUSCL | 0.546 | 0.472 | 0.379 | same |
| g2 HLLC | 0.545 | 0.474 | 0.386 | same |
| g3 production | 0.551 | 0.475 | 0.375 | 0.551 / 0.474 / 0.373, +/- 0.013 |
| g4 production | 0.552 | 0.476 | 0.373 | 0.556 / 0.481 / 0.371, +/- 0.010 |

RMS difference of the section pressures from production on g3 (7 stations, x/c 0.02 to 0.98, in Cp): on g1 0.033 production, 0.024 wMUSCL,
0.034 HLLC; on g2 0.015, 0.009, 0.015; on g4 0.008. So HLLC lowers the drag, but its pressures are not closer to the finer grid.

## 4. How well each run was converged

The project rule looks at the last 500 iterations: CL range at most 0.1 %, CD range at most 0.5 counts, CMy range at most 0.5 %, and the
residual down by three orders or flat. Drift is the slope of a straight line through the last 100 iterations, per 100 iterations. CD is in
counts, CL and CMy in % of their size.

| Run | Iterations | Status by the rule | CD range, 500 it | CD range / drift, last 100 | CL range / drift, last 100 | CMy range / drift, last 100 |
|---|---|---|---|---|---|---|
| g1 production | 2,250 | converged | 0.21 | 0.10 / -0.02 | 0.029 / -0.012 % | 0.043 / +0.018 % |
| g1 wMUSCL | 750 | **not converged** (CL range 0.29 %) | 0.46 | 0.14 / +0.02 | 0.069 / +0.014 % | 0.096 / -0.018 % |
| g1 HLLC | 700 | converged | 0.07 | 0.005 / +0.004 | 0.001 / 0.000 % | 0.002 / -0.001 % |
| g2 production | 2,050 | converged | 0.16 | 0.09 / -0.06 | 0.023 / -0.016 % | 0.046 / +0.040 % |
| g2 wMUSCL | 350 | **not converged** | n/a | 0.14 / +0.06 | 0.020 / -0.006 % | 0.049 / +0.038 % |
| g2 HLLC | 350 | **not converged** | n/a | 0.11 / -0.11 | 0.066 / -0.068 % | 0.118 / +0.121 % |
| g3 production | 3,250 | converged | 0.21 | 0.06 / -0.05 | 0.027 / -0.026 % | 0.045 / +0.045 % |
| g4 production | 750 | converged | 0.49 | 0.04 / +0.04 | 0.008 / -0.006 % | 0.007 / +0.006 % |

**What 350 iterations allow.** The two g2 variants are shorter than the 500-iteration window, so they cannot meet the rule. A small drift
alone does not prove that a run is finished. Two checks on other runs show how far off such a run can still be:

1. 14 finished runs (13 with the production scheme, 1 with HLLC) were searched for moments at which their last 100 iterations were as quiet
   in CD and CL as the g2 variants at their end. For the wMUSCL level, 7 runs had such moments. Their largest distance from the final values
   was 0.24 counts, 0.07 % in CL and 0.18 % in CMy. For the HLLC level it was 12 runs, 0.44 counts, 0.20 % and 0.30 %.
2. The same variants on g1 at their own iteration 350: wMUSCL was still 0.27 counts, 0.18 % (CL) and 0.27 % (CMy) short of its final values,
   with the same drift in CD as on g2. HLLC had arrived.

CD of the g2 variants in means of 50 iterations: wMUSCL 184.48, 184.19, 184.15, 184.42, 184.53, 184.60, 184.64 (rising, slowing down); HLLC
187.04, 186.86, 187.09, 187.17, 187.16, 187.11, 187.06 (falling again after iteration 200, not slowing down).

So, for g2:
- the drag gaps are good to about 0.5 counts: 9.7 +/- 0.5 for wMUSCL, 7.3 +/- 0.5 for HLLC;
- the lift and moment gaps of wMUSCL (+0.69 %, +0.63 %) are safe in sign and rough size;
- the lift and moment gaps of HLLC (-0.30 %, -0.42 %) are hardly larger than what may still be missing, so they are an indication only;
- the two runs must not enter a grid study or the dataset.

## 5. What the gap says about the error of g2

**Where it sits.** Pressure drag in counts by chord region. Faces that cross a limit are split in proportion, so grids can be compared.

| Difference | total | x/c < 0.05 | 0.05 to 0.15 | 0.15 to 0.60 | > 0.60 | tip cap |
|---|---|---|---|---|---|---|
| g2, wMUSCL - production | -9.97 | -7.80 | -0.54 | +0.13 | -1.80 | +0.04 |
| g2, HLLC - production | -7.59 | -6.94 | +0.34 | +0.16 | -1.20 | +0.05 |
| g1, wMUSCL - production | -19.22 | -14.17 | -1.30 | +0.12 | -3.92 | +0.04 |
| g1, HLLC - production | -13.24 | -11.84 | +0.29 | +0.19 | -1.95 | +0.08 |
| production, g2 - g1 | -29.61 | -26.45 | -0.89 | +1.88 | -4.10 | -0.05 |
| production, g3 - g2 | -16.88 | -14.95 | -0.19 | +1.10 | -2.83 | -0.01 |
| production, g4 - g3 | -8.09 | -6.56 | -0.23 | +0.31 | -1.63 | +0.02 |

A change of scheme and a change of grid act in the same place: 74 to 91 % at the leading edge (x/c < 0.05), most of the rest behind x/c 0.6,
and little between 0.15 and 0.60, where the shock stands at eta 0.44 and further out. The drag error of g2 is mainly a leading-edge error,
not a shock error. This fits numerical dissipation in the suction peak, where g2 has cells of 0.53 % of the chord
(`cfd/mesh/MESH_REPORT.md`). The entropy field was not examined, so the mechanism is an inference.

**How large it is.**

1. *From g2 alone.* If production has the error e1 and wMUSCL the error e2, then e1 - e2 = 9.7 counts. At least one of them is 4.8 counts or
   more in size. One grid says no more than this.
2. *With the finer grids.* Production falls by 26.5, 14.3 and 6.5 counts from g1 to g4. If the drag does not rise again beyond g4, the error
   of g2 is at least 20.8 counts. Power laws through g1 to g3 and through g2 to g4 give limits of 167.5 and 167.7 counts. The error on g2 is
   then about 27 counts for production, 17 for wMUSCL and 19 for HLLC. The fitted exponent is 2.4, above the formal order (2 at best), so
   these are an indication. The grid study in the validation report is the authority.
3. *Gap against the step from g2 to g3.* The wMUSCL gap is 0.68 of that step in drag (9.7 of 14.3 counts), 0.51 in CL and 0.50 in CMy. The
   HLLC gap is 0.51 in drag, but -0.22 in CL and -0.33 in CMy, which is the opposite direction. So the step to 2.6 times more cells removes
   more error than the less dissipative limiter does.
4. *In cells.* Production reaches the g2 drag of wMUSCL at about 660,000 cells and that of HLLC at about 560,000 (CD interpolated linearly
   in h^2 between g2 and g3).
5. *Do all schemes have the same limit?* With the limits above, the drag error of wMUSCL is 0.65 of production's on g1 and 0.64 on g2; for
   HLLC it is 0.76 and 0.73. An almost constant ratio is what a common limit would give. Two grids do not prove it. The variants were not
   run on g3.

**What follows for users of g2 results.**
- Drag from g2 (sweep, surrogate, app) is too high, by 21 to 27 counts at this condition. That is 11 to 14 % of the g2 value. Show the grid
  error next to every drag value from g2.
- CL on g2 is 1.7 % and the size of CMy 1.3 % below g4. Shock positions are within 0.012 chord of g4 at the three stations (level measure).
- A band in a test or grader must cover this. A correct run with another standard limiter differs from production by 18.6 counts on g1 and
  by 9.7 counts on g2.
- How the error changes with Mach number and alpha was not measured here. The grid ladder at two more corners (block J of
  `campaign/PLAN.md`) is meant for that.

SU2 behaves alike: on g1 its limiter moves CL by 2.3 % and CD by 15 counts (`cfd/su2/NOTES.md`).

## 6. Why the production scheme stays

- It was frozen on 23 December, 19:17 IST. The g1 variants started at 20:09 and 20:17 IST, the g2 variants at 23:09 and 23:20 IST.
- AUSM+up with wVanLeer is the setting of HiSA's own ONERA M6 example, and the flat-plate verification used the same scheme.
- g1 to g4, test 2308 and the sweep share one scheme. A change now would break the grid study and the dataset.
- Picking a limiter because it comes closer to a finer grid or to NASA's values would be tuning, not validation. If a later campaign wants
  less dissipation, choose the limiter on other test cases first.

## 7. Limits of this comparison

- One wing, one condition, two grids.
- Two of the four variant runs are too short and one more missed the CL limit of the rule (section 4).
- wMUSCL and HLLC were not combined in this comparison.
- It says nothing about the error of the turbulence model or about agreement with the wind tunnel.

## 8. How to reproduce

On machine 1, outside the queue (one core, 2 s). `dev_hisa/scheme_inputs/` holds copies of the production results from machine 2 (sha256
checked).

```
source ~/m6/venv/bin/activate; export PYTHONPATH=~/m6/repo/src; cd ~/m6/runs
N=m08400_a0306_nasa; I=dev_hisa/scheme_inputs
python ~/m6/repo/cfd/hisa/tools/run_tables.py scheme <out.csv> --dev dev_hisa --prod $I \
  --settle $I/hisa_g{1,2,3}_$N dev_hisa/hisa_g1_${N}_{base,cold50,hllc} \
  campaign/hisa_g2_{m07126_a0252,m07308_a0471,m07467_a0393,m08223_a0103,m08339_a0163,m08402_a0322,m08932_a0346}_swp \
  campaign/hisa_g2_m08395_a0306_tun
```

The script writes the csv and prints the derived numbers of sections 4 and 5. It stops if a surface file is not from the last iteration, if
the forces integrated from it differ from the solver's, or if any other scheme entry differs from production.

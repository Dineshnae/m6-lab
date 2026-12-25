# Grid family g1 to g4: mesh report

NASA TMR "family 5" grids for the sharp-trailing-edge ONERA M6 wing, made with NASA's `hcf_wing_v5p0.f90`, converted to OpenFOAM and checked on the VM on 2026-12-23. Tables come from `family_report.py`, which reads the stored `grid.json` and `lines.json`.

**Result.** All four grids are usable: no negative volumes and no wrongly oriented faces. The levels are geometrically similar (last table). Three weaknesses matter for results: about 6.8 % of internal faces are more than 70 degrees non-orthogonal, nearly all of them on the rounded tip; the chordwise spacing at mid-chord is 3.5 % of the chord on g2; the spanwise spacing is coarse inboard.

No flow solution was computed when the grids were built; the later HiSA runs on all four are compared in "Flow check at the NASA condition". SU2 v8.6.0 read `grid.su2` for g1 and g2 and reported all elements correctly oriented; it ran on g3 later (target V5 of the validation report). g4 was not tried in SU2.

## Family

| quantity | g1 | g2 | g3 | g4 |
|---|---:|---:|---:|---:|
| nr_gs / nc / nre | 12 / 18 / 72 | 16 / 24 / 96 | 22 / 33 / 132 | 30 / 45 / 180 |
| cells | 155,520 | 368,640 | 958,320 | 2,430,000 |
| points | 157,753 | 372,577 | 965,713 | 2,443,681 |
| h = (N_g4/N)^(1/3) | 2.5000 | 1.8750 | 1.3636 | 1.0000 |
| ratio to next finer | 1.3333 | 1.3750 | 1.3636 | - |
| wing faces | 2,160 | 3,840 | 7,260 | 13,500 |
| faces around section / along span with tip | 72 / 30 | 96 / 40 | 132 / 55 | 180 / 75 |
| first-cell height, um | 3.253 | 2.373 | 1.687 | 1.217 |
| y+ estimate, first node / cell centre | 2.06 / 1.03 | 1.50 / 0.75 | 1.07 / 0.53 | 0.77 / 0.38 |
| growth in BL, median | 1.2433 | 1.1768 | 1.1256 | 1.0906 |
| growth in BL, 99th percentile / max | 1.265 / 1.284 | 1.193 / 1.207 | 1.137 / 1.148 | 1.099 / 1.106 |
| cells within 0.0137 c_root of the wall | 31 | 41 | 57 | 77 |
| root spacing at LE / x/c 0.5 / TE, % c_root | 0.72 / 4.72 / 0.163 | 0.53 / 3.54 / 0.092 | 0.39 / 2.58 / 0.049 | 0.28 / 1.89 / 0.026 |
| span spacing at root / tip, % c_root | 25.1 / 1.22 | 19.2 / 0.89 | 14.2 / 0.64 | 10.6 / 0.46 |
| far-field distance, c_root | 100.00 | 100.00 | 100.00 | 100.00 |
| max / checkMesh average non-orthogonality, deg | 86.07 / 32.02 | 84.94 / 31.97 | 83.11 / 31.94 | 82.59 / 31.93 |
| faces over 70 deg (share of internal) | 30,896 (6.7 %) | 73,874 (6.8 %) | 193,096 (6.8 %) | 491,632 (6.8 %) |
| max skewness (faces over 4) | 2.77 (0) | 3.96 (0) | 3.50 (0) | 3.19 (0) |
| max aspect ratio | 852 | 2856 | 2299 | 6428 |
| min cell volume, m3 | 5.512e-13 | 1.279e-13 | 2.560e-14 | 5.383e-15 |
| negative volumes / wrongly oriented faces | False / False | False / False | False / False | False / False |
| checkMesh tests flagged | 4 | 5 | 5 | 5 |
| generator time, s / peak memory, MB | 0.25 / 30 | 0.58 / 66 | 1.48 / 164 | 3.72 / 408 |
| conversion time, s / peak memory, MB | 1.21 / 546 | 2.8 / 1260 | 7.19 / 3208 | 19.96 / 8090 |
| checkMesh time, s / peak memory, MB | 1.23 / 229 | 3.64 / 503 | 10.69 / 1259 | 34.53 / 3088 |
| projected area, upper / lower, over S | 1.000000 / 1.000000 | 1.000000 / 1.000000 | 1.000000 / 1.000000 | 1.000000 / 1.000000 |
| vector area y minus root section area, m2 | 9.7e-17 | -4.2e-17 | 7.6e-17 | 1.9e-16 |
| root section area, m2 | 0.044865 | 0.044891 | 0.044906 | 0.044914 |
| wetted area, m2 | 1.56621 | 1.56635 | 1.56644 | 1.56648 |

Notes on the table:

- First-cell height is the distance of the first node, median over the wing. The y+ estimate is for a flat plate at Re 14.6e6 (the generator's formula). The true y+ on the wing varies and must come from the solution.
- 19 to 46 nodes along the trailing edge have twice the first height (`lifting_factor_node_te = 2`).
- The mean non-orthogonality is the number checkMesh prints: the arccosine of the mean cosine. The plain mean of the angles is 23.8 to 23.9 degrees on all levels.
- Growth is the ratio of successive cell heights on each grid line within 0.0137 c_root of the wall (flat-plate boundary-layer thickness at x = c_root). g1 has a median of 1.243 and a maximum of 1.284, so it exceeds the 1.25 target on some lines. The likely cause is the bending of the lines away from the wall normal; this was not traced further.
- Times are wall-clock on one core, with other jobs running. Conversion of g4 peaks at 8.1 GB.
- The rounded tip ends at y = 1.2179 m. NASA's page gives 1.218535 m for the CAD. The generator's tip is 0.6 mm shorter; this is a property of the generator.

## Similarity

Similarity against g4, at parameter values that are nodes on every level:

| quantity | g1 | g2 | g3 |
|---|---:|---:|---:|
| wall distance r(k/nre), 12 stations, max relative difference | 6.38e-03 | 4.67e-03 | 2.30e-03 |
| root section x/c, 6 stations, max difference | 0.00e+00 | 4.44e-16 | 4.44e-16 |
| span position y, 3 stations, max difference in c_root | 0.00e+00 | 0.00e+00 | 0.00e+00 |

- The surface and spanwise distributions are the same functions of the index on every level. The wall-normal distribution differs by at most 0.64 % because the generator rounds the number of near-wall cells.
- The far field is a hemisphere of radius 100 c_root on every level.
- Refinement ratios are 1.333, 1.375 and 1.364, not constant. Use the actual h values in the convergence study.
- The wing surface is a faceted version of the same shape. Root section area changes by 0.11 % and wetted area by 0.02 % from g1 to g4; projected area equals S.
- First-cell y+ changes with the level, as it must in a similar family. Wall-treatment error therefore changes with h as well.
- These levels are not NASA's L1 to L4. NASA coarsens one 69 M cell grid and uses other clustering. Compare fine-grid limits with NASA, not level by level.

## Inputs: what was changed from NASA's file, and why

Starting point: `input.nml_wing_strct_stt`. Inputs are written by `design_inputs.py`.

| input | NASA | here | reason (measured at g2 size unless stated) |
|---|---|---|---|
| `target_y_plus` | 0.5 on L1 | 2.06, 1.50, 1.07, 0.77 | scales with the cell size so that the levels are similar |
| `bl_height_factor` | 0.5 (default) | 2.885 to 3.028 | default gives 6 near-wall cells with a growth of 6.77; 3.0 gives 1.173 |
| `stretching_factor_radial_outer` | automatic | 13.097 to 13.227 | outer growth equals near-wall growth, so one geometric series runs from wall to far field |
| `stretching_tanh_towards_lete` | 4.5 (1.0 in NASA's second set) | 1.0 | mid-chord spacing 3.54 % instead of 7.48 % of chord. Cost: leading-edge spacing 0.53 % instead of 0.19 % |
| `stretching_towards_tip` | automatic | 3.2 | the value the generator found at g2 size, fixed so all levels share one distribution |
| `stretching_2nd_te` | 13 (default) | 8 | max skewness 3.96 instead of 5.53; faces over 70 degrees parallel to the wall 1,168 instead of 3,082. Cost: first grid line behind the trailing edge (x = 1.02) at z = 0.0029 instead of 0.0019 c_root |
| `lifting_factor_node_te` | 3 (default) | 2 | max non-orthogonality 84.9 instead of 87.3 degrees. A value of 1 gives 82.5 but thins the wall cell at the tip trailing edge to 0.25 of the median height |

`docs/research/grids.md` predicted growth of 1.8 to 2.4 with the default `bl_height_factor`; the measured value at g2 size with y+ 1.5 is worse (6.77). Its proposal of 3 is confirmed.

**Generator bug found.** A positive `hc_region_fixed_outer` places the outer nodes one step too far round, so a second row of far-field nodes lands on the symmetry plane. Skewness reached 821 (g2) and 594 (g1). The input is left at its default, and `su2_to_foam.py` refuses such a grid.

Prism/hex grids (`igrid_type = 4`) were also tried: 58,886 faces over 70 degrees instead of 73,874 on g2, but the smallest interpolation weight fell from 0.020 to 0.012. The structured type was kept.

## Quality findings to plan for

1. **Non-orthogonality.** 98.3 % of the faces over 70 degrees belong to the rounded tip on every level (98.32, 98.34, 98.28, 98.25 % on g1 to g4), all within 0.1 c_root of the wall. The cause is the polar surface grid squeezed onto a thin tip. The share does not fall with refinement. Few of them are in the grid strips cut by the outer stations: 0.50 to 0.62 % of the near-wall faces at eta 0.96 and 1.30 to 1.66 % at 0.99 (`station_check.py`, `checks/stations_<id>.json`). The two stations are next to the bad region, not in it. Report both with this caveat.
2. **Chordwise spacing at mid-chord**: 4.7, 3.5, 2.6 and 1.9 % of chord on g1 to g4. The spacing is the same fraction of the local chord at all seven stations: on g2 2.7, 3.3, 3.5 and 3.3 % at x/c 0.20, 0.35, 0.50 and 0.65. A shock spread over two or three cells is 7 to 11 % of chord wide on g2. The measured effect is in the next section.
3. **Spanwise spacing** in eta at stations 0.20 / 0.44 / 0.65 / 0.80 / 0.90 / 0.96 / 0.99: g2 0.112 / 0.080 / 0.052 / 0.032 / 0.019 / 0.011 / 0.007; g4 0.060 / 0.043 / 0.028 / 0.017 / 0.010 / 0.006 / 0.004.
4. **Other checkMesh flags**, all four levels: low-quality face tets, small determinant, 16 to 18 concave cells, small interpolation weights (74 to 512 faces). g2 to g4 also flag aspect ratio (up to 6,428 on g4). Thin wall cells are the probable cause of most of them; this was not traced face by face. The full text is in each `checkMesh.log`.

## Flow check at the NASA condition

HiSA, M 0.84, alpha 3.06 deg, Re 14.6e6, SA. These are the production runs of the campaign on the installed grids (`campaign/runs.csv`, block A and I), read with `shock_compare.py` (output in `checks/shock_g1g2g3g4_production.json`; the comparison of the surface normal gradient below is in `checks/nonorth_g1.json`).

| | g1 | g2 | g3 | g4 |
|---|---:|---:|---:|---:|
| CL | 0.25939 | 0.26636 | 0.26996 | 0.27085 |
| CD, counts | 220.8 | 194.3 | 180.0 | 173.5 |
| iterative uncertainty of CL / CD in counts | 0.00011 / 0.09 | 0.00006 / 0.08 | 0.00011 / 0.13 | 0.00002 / 0.03 |
| iterations, start | 2,250, uniform flow | 2,050, uniform flow | 3,250, uniform flow | 750, from g3 |
| largest y+ | 1.40 | 1.12 | 0.82 | 0.61 |

Upper-surface shock, difference from g4 in chords. "Level" is the point where Cp crosses one fixed value, the middle of the rise on g4. "Steepest" is the middle of the steepest compression, so on a coarse grid it moves in whole cells (+/- 0.014 to 0.018 on g2). Slope is dCp/d(x/c) at the shock.

| eta | x/c on g4 (level) | g3 - g4, level | g2 - g4, level | g1 - g4, level | g3 - g4, steepest | g2 - g4, steepest | slope g1 / g2 / g3 / g4 | rms dCp g3 / g2 / g1 against g4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.20 | 0.632 | -0.005 | -0.008 | -0.021 | -0.004 | -0.026 | 4.7 / 5.5 / 7.7 / 9.7 | 0.011 / 0.026 / 0.046 |
| 0.44 | 0.554 | -0.001 | -0.007 | -0.011 | -0.005 | -0.021 | 5.4 / 7.9 / 10.4 / 11.7 | 0.009 / 0.024 / 0.042 |
| 0.65 | 0.479 | -0.001 | -0.001 | -0.005 | -0.006 | -0.016 | 5.0 / 7.1 / 10.5 / 11.9 | 0.007 / 0.022 / 0.041 |
| 0.80 | 0.374 | +0.002 | +0.011 | +0.011 | +0.002 | +0.024 | 4.7 / 6.5 / 7.0 / 8.0 | 0.008 / 0.023 / 0.037 |
| 0.90 | 0.271 | +0.000 | -0.000 | -0.003 | +0.010 | +0.027 | 7.5 / 8.9 / 11.7 / 14.5 | 0.007 / 0.017 / 0.030 |
| 0.96 | 0.211 | -0.000 | -0.003 | -0.008 | +0.007 | -0.001 | 8.4 / 11.0 / 14.4 / 15.9 | 0.006 / 0.016 / 0.035 |
| 0.99 | 0.201 | -0.000 | -0.000 | +0.001 | -0.007 | +0.005 | 6.2 / 8.1 / 11.5 / 13.7 | 0.008 / 0.022 / 0.041 |

- **Position.** With the fixed-level measure g3 is within 0.005 c of g4 and g2 within 0.012 c at all stations. The steepest-gradient measure differs by up to 0.010 c on g3 and 0.027 c on g2, about one cell. Do not quote it to better than half a cell.
- **Smearing is real.** The slope still rises at every station, by 7 to 47 % from g2 to g3 and by 11 to 26 % from g3 to g4. The shock is not resolved on g2, and g4 does not show a limit either.
- **Loads.** Against g4, CD is 20.8 counts (12 %) higher on g2 and 6.5 counts (3.7 %) higher on g3; CL is 1.7 % and 0.3 % lower. For the sweep this matters more than the shock position. The error bars are in the validation report, targets V2 and V7.
- **Use of g2.** On this one condition g2 reproduces the shock position of g4 to about 0.01 c. That is a difference between grids, not an error bound. It is not good enough for shock thickness or for drag levels without a stated grid error. Two other corners of the sweep are checked in the validation report.

**Surface-normal gradient limiting.** On g1, `limited corrected 0.33` and `corrected` were each run for 700 iterations from the same solution. Cp differs by at most 0.0003 rms at any station, 0.96 and 0.99 included, and CD by 0.09 counts. The `corrected` run used a higher CFL limit (50 against 20), so the comparison is not perfectly clean. HiSA ran on g1, g2 and g3 without the limiter and did not diverge from a cold start. Limiting is therefore a cheap safety measure here, not a fix for a seen failure. This says nothing about tip accuracy: all levels share the topology, so no comparison within the family can show an error caused by it. An independent grid would be needed.

**Failed attempt.** `mesh_flow_g2` started g2 from the g1 solution (`--start mapped`, first CFL 5). mapFields took 1187 s and the solver diverged at iteration 3. The case is kept in `~/m6/runs/dev_mesh/flow`. The cause was not traced.

## Conversion

`su2_to_foam.py` writes the polyMesh directly instead of using gmshToFoam, whose re-orientation of prisms is reported as wrong (`docs/research/grids.md` section 8). Every face must join two cells, or one cell and one marker, or the script stops. The generator's prisms are stored left-handed and are all flipped; no hexahedron needed it. The tip is already at positive y, so no mirroring was needed. Building g1 and g2 a second time gave identical points, faces and owner files.

## g0 and the sheared wing M6-S35

Built on the second machine on 2026-12-23 with the same generator source. Numbers come from `family_report.py`, `quality_map.py`, `wake_spacing.py` and `shear_check.py`. The full output of the last one is in `checks/shear_<id>.json`.

**Result.** g0 follows the family. The four M6-S35 grids are exact shears of grids of the family: same connectivity, same cell volumes, no negative volumes, no wrongly oriented faces. checkMesh quality is about the same as before the shear. The one clear change near the wall is at the leading edge: the first grid line leans 35.0 degrees from the wall normal instead of 30.0, and the first node is 5.4 % closer to the wall (5.7 to 5.9 % at the last station, next to the tip). SU2 v8.6.0 read all five grids and reports every volume and surface element correctly oriented (2 first-order Euler iterations, a read test only; queue jobs `vs35_checkmesh` and `mesh_fix_su2_g0`, logs in `~/m6/logs`). No flow solution was run for this section.

An independent check on 2026-12-23 found nine low-severity defects, in wording and in script guards, and none in the grids. They are corrected here. No grid file changed.

### g0 (fallback level)

nr / nc / nre = 10 / 15 / 60. Inputs come from the same rule as g1 to g4 (same total stretching, y+ scaled with the cell size). The inputs of g1 to g4 did not change when the levels were added.

| quantity | g0 | g1 |
|---|---:|---:|
| cells / points | 90,000 / 91,561 | 155,520 / 157,753 |
| h = (N_g4/N)^(1/3) / ratio to next finer | 3.0000 / 1.2000 | 2.5000 / 1.3333 |
| wing faces; around section / along span with tip | 1,500; 60 / 25 | 2,160; 72 / 30 |
| first-cell height, um | 3.993 | 3.253 |
| y+ estimate, first node / cell centre | 2.52 / 1.26 | 2.06 / 1.03 |
| growth in BL, median / 99th percentile / max | 1.2996 / 1.325 / 1.348 | 1.2433 / 1.265 / 1.284 |
| cells within 0.0137 c_root of the wall | 25 | 31 |
| root spacing at LE / x/c 0.5 / TE, % c_root | 0.87 / 5.66 / 0.235 | 0.72 / 4.72 / 0.163 |
| span spacing at root / tip, % c_root | 29.6 / 1.49 | 25.1 / 1.22 |
| far-field distance, c_root | 100.00 | 100.00 |
| max / checkMesh average non-orthogonality, deg | 86.59 / 32.09 | 86.07 / 32.02 |
| mean angle of non-orthogonality, deg | 23.97 | 23.89 |
| faces over 70 deg (share of internal) | 17,734 (6.7 %) | 30,896 (6.7 %) |
| max skewness (faces over 4) | 2.63 (0) | 2.77 (0) |
| max aspect ratio | 2279 | 852 |
| min cell volume, m3 | 1.397e-12 | 5.512e-13 |
| negative volumes / wrongly oriented faces | False / False | False / False |
| checkMesh tests flagged | 5 | 4 |
| projected area, upper / lower, over S | 1.000000 / 1.000000 | 1.000000 / 1.000000 |
| root section area / wetted area, m2 | 0.044840 / 1.56606 | 0.044865 / 1.56621 |
| wall distance r(k/nre) against g4, 12 stations, max relative difference | 7.62e-03 | 6.38e-03 |
| root section x/c, 6 stations, and span y, 3 stations, against g4 | 4e-16, 0 | 0, 0 |

- The first-cell height ratio g0/g1 is 1.227 for a refinement ratio of 1.200. The two are not equal in this family: the height follows R (g - 1)/(G - 1) with g = G^(1/nre). For comparison g1/g2 is 1.371 for a ratio of 1.333.
- Spanwise spacing in eta at the seven stations 0.20 to 0.99: 0.179 / 0.128 / 0.083 / 0.052 / 0.030 / 0.018 / 0.011.
- 17,362 of the 17,734 faces over 70 degrees (97.9 %) are side faces of the grid lines that start on the rounded tip. Definition used in this section, from `quality_map.py`: a face with nodes on more than one level, whose grid lines start at a mean y above 1.476 c_root (1.1963 m). By the same count g1 to g4 have 98.0, 98.0, 98.0 and 97.9 %. The 98.3 % quoted for g1 to g4 in "Quality findings" uses the nearest wing point instead.
- Growth of 1.30 and a mid-chord spacing of 5.7 % are coarse. g0 is a fallback for the convergence study, not a grid for results. The step to g1 is only 1.20, below the usual 1.3 for a grid-convergence step.

### M6-S35: how the grids are made

Every point is moved by x' = x + 0.1229 y, with y and z unchanged. `shear_su2.py` does this on the generator's `grid.su2` before anything else is computed. Only the x column changes: all other bytes of `grid.su2` are the same as in the unsheared grid, and the polyMesh files `faces`, `owner`, `neighbour` and `boundary` are identical. Points agree with x + 0.1229 y to 7e-16 m within 2 m of the origin and to 5e-14 m at the far field.

| grid | inputs | cells | first node, median, um | growth in BL, median / max | role |
|---|---|---:|---:|---:|---|
| s35_t1 | nr8 (8 / 12 / 48) | 46,080 | 5.165 | 1.389 / 1.460 | benchmark |
| s35_t2 | g1 | 155,520 | 3.253 | 1.243 / 1.290 | benchmark |
| s35_t3 | g2 | 368,640 | 2.373 | 1.177 / 1.212 | benchmark |
| s35_r1 | g3 | 958,320 | 1.687 | 1.126 / 1.150 | hidden reference only |

nr8 is a level of the same family (y+ estimate 3.26 at the first node). It has no result folder of its own; the unsheared copy used for the checks is in `~/m6/runs/dev_mesh/scratch/grids/nr8`.

### Geometry

Measured on the wing surface points; the four grids agree to better than 1e-6 m and 1e-6 degrees.

| quantity | M6 grids | M6-S35 |
|---|---:|---:|
| leading-edge sweep, deg | 29.9990 | 35.0007 |
| trailing-edge sweep, deg | 15.6918 | 21.9904 |
| root chord / tip chord, m | 0.810491 / 0.455914 | 0.810491 / 0.455914 |
| half-wing planform area, y <= 1.1963 m, m2 | 0.757501 | 0.757501 |
| wetted area with rounded tip, m2: t1 / t2 / t3 / r1 | 1.56580 / 1.56621 / 1.56635 / 1.56644 | 1.56832 / 1.56873 / 1.56888 / 1.56897 |
| mean aerodynamic chord, m | 0.649749 | 0.649749 |
| y of that chord / x of its leading edge, m | 0.542325 / 0.313099 | 0.542325 / 0.379751 |

- The reference area 0.757501 m2 and reference chord 0.649749 m stay valid because both are integrals over y of the local chord, and the shear changes neither the chord nor y. The x position of the mean chord does change, by 0.0667 m. The moment centre stays at the root leading edge.
- Only the planform area is unchanged. The wetted area grows by 0.16 % on every grid, because the shear tilts and stretches the surface. This matters when friction drag is compared with the M6.
- Sections: at all 25 span stations of s35_t3, (x - x_le(y), z) equals that of g2 to 9e-16 m.

| eta | 0.20 | 0.44 | 0.65 | 0.80 | 0.90 | 0.96 | 0.99 |
|---|---:|---:|---:|---:|---:|---:|---:|
| y, m | 0.239260 | 0.526372 | 0.777595 | 0.957040 | 1.076670 | 1.148448 | 1.184337 |
| x of leading edge, m | 0.167536 | 0.368580 | 0.544493 | 0.670145 | 0.753913 | 0.804174 | 0.829305 |
| x of trailing edge, m | 0.907112 | 1.023057 | 1.124509 | 1.196975 | 1.245286 | 1.274272 | 1.288765 |
| chord, m | 0.739576 | 0.654478 | 0.580016 | 0.526830 | 0.491372 | 0.470097 | 0.459460 |

### Volumes and checkMesh, before and after the shear

Largest relative change of any cell volume: 6e-11 (t1), 1.3e-10 (t2), 1.9e-10 (t3), 2.9e-10 (r1). This is the round-off of 16-digit coordinates in the thinnest cells. No volume is zero or negative.

| quantity, before -> after | s35_t1 (nr8) | s35_t2 (g1) | s35_t3 (g2) | s35_r1 (g3) |
|---|---:|---:|---:|---:|
| max non-orthogonality, deg | 87.08 -> 87.12 | 86.07 -> 86.10 | 84.94 -> 84.95 | 83.11 -> 83.06 |
| checkMesh average (angle of the mean cosine), deg | 32.23 -> 33.47 | 32.02 -> 33.28 | 31.97 -> 33.23 | 31.94 -> 33.21 |
| mean angle, deg | 24.12 -> 26.50 | 23.89 -> 26.30 | 23.82 -> 26.24 | 23.78 -> 26.21 |
| faces over 70 deg | 9,078 -> 9,134 | 30,896 -> 31,148 | 73,874 -> 74,356 | 193,096 -> 194,342 |
| share of internal faces, % | 6.73 -> 6.77 | 6.73 -> 6.78 | 6.76 -> 6.80 | 6.77 -> 6.82 |
| max skewness | 2.12 -> 1.80 | 2.77 -> 2.37 | 3.96 -> 3.58 | 3.50 -> 3.38 |
| max aspect ratio (checkMesh) | 2557 -> 524 | 852 -> 853 | 2856 -> 10001 | 2299 -> 2299 |
| cells over aspect ratio 1000 | 122 -> 0 | 0 -> 0 | 42 -> 610 | 278 -> 78 |
| longest / shortest edge, 99th percentile | 22,601 -> 23,748 | 22,824 -> 23,917 | 22,832 -> 23,981 | 22,889 -> 23,979 |
| cells with determinant below 0.001 | 17,572 -> 17,592 | 58,568 -> 58,650 | 137,904 -> 138,048 | 360,352 -> 360,912 |
| smallest cell determinant | 1.2e-15 -> 1.2e-15 | 5.4e-16 -> 5.4e-16 | 3.7e-16 -> 3.7e-16 | 2.7e-16 -> 0 |
| faces with low-quality tets | 1,090 -> 1,090 | 2,820 -> 2,820 | 5,156 -> 5,156 | 9,370 -> 9,370 |
| faces with interpolation weight below 0.05 | 28 -> 28 | 74 -> 74 | 142 -> 142 | 278 -> 276 |
| smallest interpolation weight | 0.0372 -> 0.0372 | 0.0265 -> 0.0265 | 0.0205 -> 0.0205 | 0.0153 -> 0.0153 |
| concave cells | 18 -> 18 | 16 -> 16 | 18 -> 18 | 18 -> 18 |
| checkMesh tests flagged | 5 -> 4 | 4 -> 4 | 5 -> 5 | 5 -> 5 |

- The mean angle rises by 2.4 degrees on every grid. checkMesh's average rises by only 1.3 because it is the arccosine of the mean cosine.
- The smallest determinants are at round-off level on every grid. The exact 0 on s35_r1 is not a new kind of failure: g3 has 2.7e-16 and is flagged by the same test.

The jump to 10,001 on s35_t3 looks worse than it is. checkMesh builds this number from the x, y and z components of the face areas, so it depends on how a thin cell lies relative to the axes. It falls on s35_t1 and rises on s35_t3 under the same shear. The ratio of longest to shortest edge does not depend on the axes; it rises by about 5 % on every grid.

### Near the wall

Values for s35_t3 against g2; the other three grids behave the same way.

| region | first node, distance along the line, um | first node, height normal to the wall, um (median) | growth, median | first line segment to wall normal, deg (median) |
|---|---:|---:|---:|---:|
| upper, x/c 0.1 to 0.9 | 2.373 -> 2.373 | 2.372 -> 2.371 | 1.1769 -> 1.1768 | 1.4 -> 2.0 |
| lower, x/c 0.1 to 0.9 | 2.373 -> 2.373 | 2.372 -> 2.371 | 1.1769 -> 1.1768 | 1.4 -> 2.0 |
| upper and lower, x/c 0.01 to 0.1 | 2.373 -> 2.373 | 2.360 -> 2.355 | 1.1768 -> 1.1768 | 5.9 -> 7.1 |
| leading edge | 2.373 -> 2.373 | 2.055 -> 1.944 | 1.1768 -> 1.1768 | 30.0 -> 35.0 |
| rounded tip, y > 1.1963 m | 2.373 -> 2.391 | 2.373 -> 2.380 | 1.1768 -> 1.1768 | 0.5 -> 6.2 |

- On the upper and lower surface the wall-normal first height changes by at most 0.11 % at x/c 0.1 to 0.9 and by at most 2.0 % at x/c 0.01 to 0.1 (2.4 % on s35_r1). The largest growth rises from 1.207 to 1.212.
- At the leading edge the first grid lines lie in planes of constant y, so the shear does not turn them. The wall turns instead. The lean from the wall normal is the sweep angle: 30.0 degrees before, 35.0 after. The height normal to the wall falls by the factor cos 35 / cos 30 = 0.946, a loss of 5.4 %. At the last station, next to the tip, the lean goes from 35.0 to 39.5 degrees and the loss is 5.7 % (5.9, 5.8, 5.7 and 5.7 % on t1, t2, t3 and r1).
- On the rounded tip the lines turn by up to 7.0 degrees, and the first distance changes by -5.8 % to +2.3 %.
- Away from the wall the lines bend strongly, sheared or not (measured on nr8, g1, g2, g3 and their sheared versions). The straight line from the wall node to the edge of the flat-plate layer (0.0137 c_root) leans a median 34.6 degrees from the wall normal on g2 at x/c 0.1 to 0.9, and 34.3 degrees on s35_t3.

### Known weaknesses

- Everything said above about the M6 grids also holds here: the tip carries nearly all faces over 70 degrees (72,346 of 74,356 on s35_t3, 97.3 %, counted as for g0; 72,414 of 73,874 on g2), and mid-chord spacing is coarse.
- s35_t1 is very coarse: growth 1.39 and first node at an estimated y+ of 3.26. Treat it as the coarse end of a convergence study only.
- The far field is a sheared hemisphere: 94.0 to 106.3 root chords from the point (0.5, 0, 0) c_root, instead of 100.0 (measured, `lines.json`).
- y+ estimates use the M6 condition (Re 14.6e6 on the root chord), not the benchmark conditions. Take y+ from the solution.
- `gen.log`, `input.nml` and `generator_inputs_before_shear` in the sheared folders describe the grid before the shear, so they show the M6 sweep.

### Check that g1 to g4 did not change

All nine grids (g0 to g4 and the four sheared ones) were built again with the final scripts into a scratch folder (queue job `mesh_fix_rebuild`). `points`, `faces`, `owner`, `neighbour`, `boundary`, `grid.su2`, `surface.npz`, `input.nml`, `lines.json`, `gen.log` and `units.txt` are identical to the installed files on all nine. `grid.json` differs only in the `build` entry (run times and memory). The checker had found the same with the earlier script (`vs35_rebuild`). The installed grids were not replaced.

### Script guards

`make_grids.sh` now checks the settings, the input file and the READY mark of every id before it builds or clears anything. It stops when SHEAR, WING or INPUT_ID is set for an s35_* id, when SHEAR is 0 or not a number, and when only one of SHEAR and WING is given. `finish_grid.py` refuses a shear of 0. Tested with 16 refused calls, which all left the build and export folders in place, and one accepted custom shear (job `mesh_fix_guards`).

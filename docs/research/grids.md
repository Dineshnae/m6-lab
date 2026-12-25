# ONERA M6 geometry and grids (researched 2026-12-23)

Labels: **[M]** measured here by parsing the file; **[S]** stated by the source; **[D]** derived here, not tested. No downloaded code was run and no OpenFOAM tool was run.

## 1. Hosts
- turbmodels.larc.nasa.gov fails from this machine: certificate name mismatch on https, and http redirects to https.
- Working official mirror: https://tmbwg.github.io/turbmodels/ (repo TMBWG/turbmodels, CC0-1.0). Page dated 04/17/2026. Wayback also works (snapshot 2024-11-28).
- cfl3d.larc.nasa.gov does not resolve. Use https://nasa.github.io/CFL3D/Cfl3dv6/cfl3dv6_testcases.html
- https://www.grc.nasa.gov/www/wind/valid/m6wing/m6wing.html answers HEAD with 500 but GET works.

## 2. Geometry
From https://tmbwg.github.io/turbmodels/onerawingnumerics_val.html [S]
- CAD, sharp TE: Onerawingnumerics_grids/AileM6_with_sharp_TE.igs (256,608 B), .stp (197,124 B), .x_t (115,042 B). IGS and STP in mm, Parasolid default metres.
- CAD, original blunt TE: Onerawingnumerics_grids/AileM6_with_thick_TE.igs (150,903 B).
- Root chord 810.491484086 mm; semispan 1196.300000084 mm; tip chord 455.914415721 mm; LE sweep 29.9990 deg; TE sweep 15.6918 deg; rounded-tip semispan 1218.535 mm.
- Reference area 753,200 mm2, MAC 646.07 mm. In root-chord units: area 1.15315084119231, MAC 0.801672958512342, semispan 1.47601797621980, moment centre (0,0,0).
- Re 14.6e6 on root chord. Experimental station 6 is eta = 0.96, not 0.95.
- Original TE base thickness 0.14104 % chord; the sharp model extends the chord by 0.55 % (Destarac and Dumont, ONERA_M6_Test_Case_TMR.pdf).

**There are two sharp geometries.** TMR extends the chord (root 0.81049 m). NPARC and CFL3D pinch the TE closed within the original chord: root chord 0.6737 x 1.1963 = 0.8059 m [M]. Do not mix them in one convergence study; x/c differs by about 0.55 %.

## 3. Grid inventory

| Grid | Cells / points | Format | Far field | First node off wall | Notes |
|---|---|---|---|---|---|
| TMR family 5 (struct) L1-L4 [S] | 69,206,016 / 8,650,752 / 1,081,344 / 135,168 cells; 69,305,025 / 8,675,681 / 1,087,665 / 136,793 nodes | generated: .ugrid, .ufmt or .p3d + .nmf, .su2 | hemisphere, 100 root chords | about y+ 0.5 on L1 | **Not downloadable; built from Fortran** |
| TMR tet L1-L4 [S] | 363,331,584 / 45,416,448 / 5,677,056 / 709,632 cells | generated | same | same | too many cells per node for OpenFOAM |
| TMR prism/hex L1-L4 [S] | same cells as struct; 60,777,345 / 7,625,153 / 960,225 / 121,841 nodes | generated | same | same | triangulated tip, no polar axis |
| CFL3D test case [M] | **884,736 hex; 289x65x49 = 920,465 pts, 909,521 merged** | 1-block formatted PLOT3D, 18,368,411 B .tar.Z | x -6.37 to 7.41 semispans | median 5.67e-6 semispan (6.8 um, y+ about 4) | growth 1.18; wing faces 10,752 |
| NPARC [M] | **294,912 hex; 25x49x33, 73x49x33, 73x49x33, 25x49x33 = 316,932 pts, 306,577 merged** | 4-block formatted PLOT3D with `n*value` repeats, 13,722,480 B | same box | median 3.4e-5 semispan (41 um, y+ about 26) | source says y+ about 30, wall function on; wing faces 4,608 |
| SU2 turbulent hexa [M] | 43,008 hex / 46,417 | .su2, 5,959,428 B | about 6.4 m | not measured | very coarse; source says so |
| SU2 hybrid 258969 [M] | 163,625 prism + 95,344 tet / 100,592 | .su2, 18,743,545 B | 59.9 | not measured | TestCases repo |
| SU2 "100k" [M] | 205,176 prism + 108,712 tet + 1,918 pyramid / 126,539 | .su2, 23,017,870 B | about 11 | not measured | prisms stored opposite-handed to tets |
| SU2 inviscid tet [M] | 582,752 tet / 108,396 | .su2, 26,636,752 B | about 10.5 | none (Euler) | best quality: non-orth max 52.6 deg |
| SU2 TestCases inviscid [M] | 104,141 tet + 34,201 prism + 1,902 pyramid / 38,810 | .su2, 8,240,939 B | about 11 | none | same filename as the tutorial, **different mesh** |
| FUN3D demo 1 / 2 [M] | 13,576 / 90,892 tet; 2,800 / 16,391 nodes | .fgrid ASCII | about 6.5 | not measured | demonstration only |

URLs of every downloaded file are in data/raw/grid_*/PROVENANCE.json.

Seen but not downloaded (community, licence null or not established):
- https://github.com/ajsanderson2222-maker/openfoam-oneraM6 : NPARC grid already converted to polyMesh (OpenFOAM 13 + hisa). Its owner file states nPoints 306577, nCells 294912, nInternalFaces 873216. **My independent rebuild gives exactly the same numbers.** Its README claims y+ < 1; that conflicts with NPARC's own y+ about 30 and my measurement.
- https://github.com/fontanadan/OneraM6_Inviscid : inviscid polyMesh; its header names an "ONERAM6_340k" Gambit mesh.
- https://github.com/orxshi/oneram6 : FreeCAD + Gmsh script, tetrahedral.
- https://wiki.openfoam.com/OneraM6_by_Michael_Alletto : snappyHexMesh, about 1e6 cells, 5 layers, about 94 % layer coverage, rhoSimpleFoam.
- SU2 tutorial mentions a 9,252,922-node fine mesh; no download link seen.
- hisa.gitlab.io examples: GitLab rate-limited, not verified.

## 4. Measured OpenFOAM-style quality [M]
Own implementation of face-pyramid centroids, non-orthogonality and skewness (data/raw/grid_tools/check_grid.py). Expect small differences from checkMesh.

| Grid | Negative cells | Max non-orth | Faces >70 deg | Max skew | Faces skew >4 |
|---|---|---|---|---|---|
| NPARC | 0 | 88.4 | 1,622 of 873,216 | 16.3 | 213 |
| CFL3D | 0 | 88.8 | 4,286 of 2,629,632 | 17.8 | 419 |
| SU2 hexa 43008 | 0 | 89.8 | 1,088 | 26.9 | 172 |
| SU2 hybrid | 0 once flipped | 89.9 | 460 | 18.1 | 858 |
| SU2 inviscid tet | 0 | 52.6 | 0 | 0.65 | 0 |

In NPARC and CFL3D the faces above 85 deg lie on the wake line downstream of the tip (y=0, z about 1 semispan, x 2.8 to 7), where the C-grid folds. The worst skewness is at the tip trailing edge. Both grids merge fully at 1e-6 semispan: every face has one or two cells, no collapsed hexahedra, no stray patches.

## 5. The TMR generator
https://www.nasa.gov/wp-content/uploads/2026/04/wing-release-072319.zip (125,194 B): hcf_wing_v5p0.f90, hcf_coarsening_v3p9.f90, readme, sample inputs. Build per readme: `gfortran -O2 -o hcf_wing hcf_wing_v5p0.f90`; copy the input to input.nml; run.

Read from source [M]:
- cells = 6*nr_gs * (nnodes_cylinder_input + nr_gs) * nre. This reproduces 69,206,016.
- PLOT3D is one block, (nc+nr+1) x (nre+1) x (6*nr+1). .nmf: imin = pole, imax = symmetry_y, jmin = viscous_solid, jmax = farfield, kmin/kmax = one_to_one.
- igrid_type 5 is hexahedra except prisms around the centre of the tip.
- .su2 output: VTK 12 hexes and 13 prisms, markers WING3D, SYMMETRY, FARFIELD.
- dr1 = sqrt(2/cf)/Re * y+, cf = 0.026/Re^(1/7), so dr1 = 1.95171e-6 root chord per unit y+ (1.58 um at full scale).
- drN = max(2*dr1, 0.1*h_surface), rmax = bl_height_factor*0.37/Re^0.2; growth follows from these.
- **Trap:** at coarse sizes with the default bl_height_factor = 0.5 the formula gives near-wall growth of 1.8 to 2.4 [D]. NASA avoids this by generating L1 and coarsening, but L3 then grows about 1.6 per cell [D]. Setting bl_height_factor = 3 brings it to 1.09 to 1.17 [D].
- NASA's second input set reduces stretching_tanh_towards_lete from 4.5 to 1.0 (nc 320, nre 448), putting more points at mid-chord, where the shocks are.

## 6. Recommendation
Ladder: TMR family 5, generated directly. Common inputs: igrid_type 5, Re 14.6e6, R_outer 100, bl_height_factor 3, generate_su2grid_file T.

| Level | nr_gs | nc | nre | Cells | Nodes | target_y_plus | dr1 full scale | BL growth |
|---|---|---|---|---|---|---|---|---|
| Coarse (also the sweep) | 16 | 24 | 96 | **368,640** | 372,577 | 2.00 | 3.16 um | 1.17 |
| Medium | 22 | 33 | 132 | **958,320** | 965,713 | 1.46 | 2.31 um | 1.12 |
| Fine | 30 | 45 | 180 | **2,430,000** | 2,443,681 | 1.07 | 1.69 um | 1.09 |

All of this table is [D]: **none of these grids has been generated yet.** Ratios 1.375 and 1.364. OpenFOAM's y+ uses the cell centre, half the first spacing, so about 1.0 / 0.73 / 0.54.

- Also run NASA's own L4 (135,168) and L3 (1,081,344) sizes if time allows. combined_forces_pitchmom_maxmut.dat gives CFL3D CL/CD 0.26120/0.019046 at L4, 0.26603/0.017352 at L3, 0.26932/0.016956 at L1. An exact L3/L4 needs the 69 M L1 grid first; its memory need was not checked.
- NASA's L4-to-L1 drag change is about 21 counts, so expect the sweep grid to carry a visible bias. Quantify it against the fine grid at 2-3 Mach/alpha points.
- Start today with the CFL3D grid: it exists, has 224 cells around the section, and needs no compiler. Use it as the pipeline proof and an independent-grid check, not as a ladder level.
- NPARC: smoke test only, with wall functions. At y+ about 26 at the first node (about 13 at the cell centre) it sits in the buffer layer.
- If the generator fails: resample the CFL3D block in index space at 0.75 (373,248), 1.0 (884,736) and 1.5 (2,985,984 cells).
- Second solver: feed SU2 the same .su2 file.

## 7. OpenFOAM pitfalls
1. **Wall treatment.** Ladder grids: low-Re walls (nut fixed 0 or a low-Re function), never a log-law function. nutUSpaldingWallFunction is the tolerant option where y+ varies.
2. **Tip pole (TMR).** Hexes collapse to prisms round a line from the tip centre to the far field. Write true prisms. Wing and far-field faces there are triangles.
3. **Sharp TE in an O-grid (TMR).** Expect high skewness and non-orthogonality at the TE. The source has lifting_factor_node_te = 3 to avoid vanishing volumes. Quality is unmeasured until generated.
4. **Wake fold (CFL3D, NPARC).** Non-orthogonality to 88 deg. Use limited laplacian/snGrad (0.33 to 0.5) and limited gradients; watch the tip wake.
5. **Symmetry plane.** Snap |span coordinate| < 1e-9 to 0 before writing, or symmetryPlane may reject it; `symmetry` is more tolerant.
6. **Far field.** TMR 100 chords: freestream-type conditions are fine. CFL3D/NPARC reach only 6.4 to 7.4 semispans: use characteristic conditions, and do not compare drag with NASA values without a domain check. One far-field patch includes the outflow plane.
7. **Interfaces.** Merge points; do not use cyclicAMI or stitchMesh. kmin/kmax in TMR is an interior plane, not cyclic.
8. **Aspect ratio** is very high at the wall. Use double precision and writePrecision of at least 12.
9. **Axes.** TMR and SU2: x stream, y span, z up. NPARC and CFL3D: x stream, y up, z span. Lift is z in the first pair, y in the second. The TMR source flips y and z for wing_side 2, so check the sign of span.

## 8. Conversion route
**A. TMR .su2 to Gmsh v2 to polyMesh (recommended).**
1. Read NELEM, NPOIN and the three MARKER_TAG blocks.
2. For each cell compute the signed volume from outward faces; if negative, reverse it (hex: swap 0-3 with 4-7; prism: swap 0-2 with 3-5).
3. Write ASCII MSH 2.2: `$MeshFormat 2.2 0 8`; `$PhysicalNames` with `2 1 "wing"`, `2 2 "symmetry"`, `2 3 "farfield"`, `3 4 "fluid"`; `$Nodes` (1-based, %.16g); `$Elements` with types 2 tri, 3 quad, 4 tet, 5 hex, 6 prism, 7 pyramid, each with tags `2 <phys> <phys>`.
4. `gmshToFoam -keepOrientation wing.msh`. Patch names come from $PhysicalNames.
5. Set patch types: wing wall, symmetry symmetry, farfield patch.
6. `transformPoints` by 0.810491484 for metres (syntax differs between OpenFOAM.com and .org).
7. `renumberMesh -overwrite`; `checkMesh -allGeometry -allTopology`.

**-keepOrientation is needed.** The gmshToFoam source (OpenFOAM-dev) corrects a wrong-way prism by writing 0,2,1,3,4,5, which twists it instead of flipping it. A user of the NPARC grid also reports it wrongly inverts good hexes. So orient cells yourself.

**B. PLOT3D (CFL3D, NPARC).**
1. Tokenise on whitespace and commas; expand `n*value`. Order is x, y, z per block, i fastest. No iblank.
2. Merge points with a hash grid at 1e-6 semispan, checking neighbouring bins.
3. Emit hexes; drop repeated vertices (6 unique = prism); drop faces with fewer than 3 unique points.
4. Count each face by its sorted node ids: 2 cells = internal, 1 = boundary, anything else = error.
5. Tag boundary faces: all |z| < 1e-6 = symmetry; from the j=1 index plane = wing; the rest = farfield. An unpaired cut face must abort.
6. Continue at A.3; scale by 1.1963.

Acceptance counts: NPARC 294,912 cells, 873,216 internal, 4,608 wing, 9,216 symmetry, 9,216 far field. CFL3D 884,736 cells, 2,629,632 internal, 10,752 wing, 18,432 symmetry, 19,968 far field.

**Not recommended:** plot3dToFoam (source says "Work in progress", expects blanking unless -noBlank, gives no patch names); fluent3DMeshToFoam and CGNS (extra format with no benefit here).

## 9. Skipped or unverified
- Skipped: community polyMesh files (licence); TMR L1/L2 (not hosted, over budget).
- AIAA 2018-1101 (grid paper) not read; its companion https://ntrs.nasa.gov/api/citations/20190000713/downloads/20190000713.pdf was.
- y+ values are flat-plate estimates.
- Licences: TMR CC0-1.0; CFL3D repo Apache-2.0; SU2 Tutorials LGPL-2.1; NPARC, FUN3D and SU2 TestCases: none found.

# ONERA M6 experiment (Schmitt & Charpin, AGARD AR-138, 1979): data and caveats

Retrieved 2026-12-23. Raw files are in `data/raw/exp_*`, each with a PROVENANCE.json. Confidence is high unless stated.

## 1. Sources

| Source | Folder | Conditions | Format |
|---|---|---|---|
| NASA Glenn NPARC archive, https://www.grc.nasa.gov/www/wind/valid/m6wing/m6wing.html | exp_nasa_glenn | Test 2308 only | `ONERAb114.tec` (Tecplot ASCII: NP, X/L, Y/b, Z/L, Cp); `cp{1..7}{l,u}.ex` (x/c, **-Cp**, 0.02, 0.02); section coordinates `airfoil.txt` |
| NASA TMR, GitHub mirror https://tmbwg.github.io/turbmodels/onerawingnumerics_val.html | exp_nasa_tmr | Tests 2308 and 2565 | `case_2308.dat`, `case_2565.dat` (Tecplot ASCII: Section, Tap, X/L, Z/L, CP); CAD; `ONERA_M6_Test_Case_TMR.pdf` |
| AGARD AR-138 full report, 612 pages, https://web.archive.org/web/20230507000401id_/https://www.sto.nato.int/publications/AGARD/AGARD-AR-138/AGARD-AR-138.pdf | exp_agard_ar138 | All 30 tests, tables B1-2 to B1-31 | Scanned PDF. The tables have no usable text layer. |
| ONERA re-analysis, Mayeur et al., AIAA J. 2016, https://hal.science/hal-01426016 | exp_onera_hal | none tabulated | PDF, CC BY-NC 4.0 |
| Diskin et al. 2018, https://ntrs.nasa.gov/citations/20190000713 | exp_nasa_ntrs | CFD reference | PDF |
| Nambu et al. 2015, https://doi.org/10.2322/tjsass.58.7 | exp_nambu_jsass | wall-interference CFD | PDF |

Access problems: turbmodels.larc.nasa.gov failed over https and its http address redirects to https; the GitHub mirror is used instead. The NATO STO link returns 404 (Wayback used). DTIC ADA073080 was only a guess at an accession number and returned 403. A browser user agent on HAL got a bot-check page; plain curl got the PDF, so no check was solved.

SU2: the Tutorials, TestCases and VandV trees contain meshes and configs but no file that looks like M6 experimental data. The documentation zip `ONERAM6.zip` (43 MB) was listed and not kept: it holds only meshes and solutions. ONERA's page https://www.onera.fr/en/news/onera-m6-wing-star-of-cfd has no data download that I found.

### AR-138 PDF page map
PDF page = B1 page number + 326. Items 1-6: PDF 327-331. Table B1-n is at PDF page 332+n (B1-2 at 334, B1-14 at 346, B1-17 at 349). Figure B1-1 (planform): PDF 364.

## 2. All 30 conditions (Re based on mean aerodynamic chord, millions)

From Table 2 of ONERA_M6_Test_Case_TMR.pdf, read from the rendered page. (Text extraction shifts the Re column.) The headers of tests 2309, 2308 and 2565 were checked against the report scan; the other 27 were not.

| Test | M | alpha | Re | | Test | M | alpha | Re |
|---|---|---|---|---|---|---|---|---|
| 2309 | 0.6998 | 0.04 | 11.74 | | 2300 | 0.8840 | 0.03 | 11.71 |
| 2551 | 0.6977 | 0.06 | 11.67 | | 2301 | 0.8833 | 1.08 | 11.77 |
| 2310 | 0.7003 | 1.08 | 11.74 | | 2302 | 0.8803 | 2.05 | 11.78 |
| 2311 | 0.7001 | 2.06 | 11.74 | | 2304 | 0.8809 | 3.06 | 11.77 |
| 2312 | 0.6990 | 3.06 | 11.74 | | 2591 | 0.8831 | 4.07 | 11.78 |
| 2313 | 0.7009 | 4.08 | 11.77 | | 2592 | 0.8808 | 5.07 | 11.78 |
| 2541 | 0.7019 | 5.06 | 11.66 | | 2593 | 0.8868 | 6.07 | 11.83 |
| 2542 | 0.6971 | 6.09 | 11.63 | | 2296 | 0.9207 | 0.03 | 11.78 |
| 2305 | 0.8399 | 0.04 | 11.72 | | 2297 | 0.9208 | 1.07 | 11.79 |
| 2396 | 0.8371 | 0.03 | 11.69 | | 2298 | 0.9180 | 2.05 | 11.76 |
| 2306 | 0.8398 | 1.07 | 11.71 | | 2299 | 0.9190 | 3.07 | 11.77 |
| 2307 | 0.8386 | 2.06 | 11.72 | | 2583 | 0.9262 | 4.08 | 11.73 |
| 2308 | 0.8395 | 3.06 | 11.72 | | 2584 | 0.9181 | 5.06 | 11.69 |
| 2563 | 0.8359 | 4.08 | 11.81 | | 2585 | 0.9298 | 6.07 | 11.71 |
| 2564 | 0.8447 | 5.06 | 11.78 | | 2565 | 0.8372 | 6.06 | 11.71 |

Repeat pairs named by the report: 2309/2551 (M 0.70) and 2305/2396 (M 0.84).

## 3. Geometry

| Quantity | Value | Source |
|---|---|---|
| Semi-span b (report's b is the semi-span) | 1.1963 m | AR-138 2.1.8 |
| Root chord, blunt TE | 0.8059 m | AR-138 fig. B1-1 |
| Tip chord, blunt TE | 0.45333 m | derived |
| Mean aerodynamic chord | 0.64607 m | AR-138 2.1.7 |
| Reference area (half wing) | 0.7532 m2 | AR-138 4.7 |
| Aspect ratio / taper | 3.8 / 0.562 | AR-138 |
| Sweep LE / 25% / TE | 30 / 26.7 / 15.8 deg | AR-138, fig. B1-1 |
| Twist | none | AR-138 |
| Planform points A, B, apex C | (0,0), (0.8059,0), (1.5787,2.7345) m | TMR PDF 2.2 |
| Section | symmetric ONERA D, normal to the generator at 40.18% chord; conical lofting | AR-138 2.1.10-11 |
| Base thickness, original TE | 0.14104% chord | TMR PDF 2.2 |
| Tip | cut parallel to root plus half body of revolution | AR-138 2.1.13 |
| Fabrication tolerance | 0.15 mm | AR-138 2.3 |

- `airfoil.txt` (72 points, upper half) is the **streamwise root section**, not the ONERA D normal section (`profile_ONERA-D.dat`). Do not swap them.
- The report does not give the rotation axis of the tip. ONERA chose a swept tip in the re-analysis (hal-01426016), so tip shape is a modelling choice. This matters most at eta 0.99.
- Sharp-TE CAD for TMR: root chord 810.491484 mm, tip 455.914416 mm, span with rounded tip 1218.535 mm. All surfaces were extended 0.55% chord. IGS and STP are in mm; the Parasolid file defaults to metres.
- My recomputation from the planform points gives S 0.75321, MAC 0.64607, AR 3.800, taper 0.5625, LE 29.999, TE 15.781: consistent with the report.
- **Reference-area trap.** TMR quotes S = 0.7532 m2 for forces, but its normalised value 1.15315084 (root chord = 1) equals 0.75750 m2, the sharp-TE trapezoid. The two differ by 0.57%, so CL and CD do too. TMR's normalised MAC 0.80167 likewise equals 0.64975 m.

## 4. Conditions usually simulated

- Test 2308: M 0.8395 (often 0.84), alpha 3.06, Re_MAC 11.72e6. Attached, lambda shock.
- Test 2565: M 0.8372 (often 0.84), alpha 6.06, Re_MAC 11.71e6. Large outboard separation.
- TMR runs both at M 0.84, Re_croot 14.6e6 on the sharp root chord, T 540 R. That is Re_MAC 11.64e6, 0.7% below test 2308. 14.62e6 is exact for the blunt root chord.
- SU2 tutorial: M 0.8395, alpha 3.06, Re 11.72e6 on 0.64607 m, T 288.15 K, SA, REF_AREA = 0 (automatic), 43,008-hex coarse mesh. https://github.com/su2code/Tutorials/tree/master/compressible_flow/Turbulent_ONERAM6
- Glenn: T 460 R, p 45.829 psia. This is a Reynolds-matching device, not the tunnel state (T0 about 300 K, p0 at most about 2.1 bar near M 0.8).

## 5. Reynolds number
Re_c uses the mean aerodynamic chord c = 0.64607 m (AR-138 list of symbols).

## 6. Measurement uncertainty (AR-138)
- Cp: +/-0.02, stated at M 0.84 only. No confidence level is given.
- Mach +/-0.001; alpha 0.03 deg. Upwash about 0.3 deg (depends on model size); flow angularity unknown.
- Orifices 0.8 mm; 271 in 7 rows.

## 7. Caveats
1. **No wall corrections** and no aeroelastic corrections (6.3.6, 6.3.7). Semi-span is 0.7 of tunnel width. Test section 1.77 x 1.75 m; solid side walls, perforated top and bottom, up to 6% porosity.
2. Nambu et al. modelled the porous walls. Walls lowered effective Mach and alpha, moved the rear shock upstream, and recovered the two-step shock at eta 0.80. They did not fix eta 0.20. At M 0.699, alpha 3.06 there was no visible wall effect.
3. Diskin et al. instead attribute better agreement at section 4 to grid resolution (very fine grids). So the cause of the eta 0.80 mismatch is **disputed**; at 1-3 M cells both effects are likely mixed.
4. **Splitter plate / diverter**: used at the root and not modelled by CFD codes. Diskin et al. believe it causes the inboard disagreement. Mayeur et al. also point to the diverter and see too strong a shock at section 1.
5. **Free transition**, position "variable", not tabulated. Fully turbulent RANS is a modelling difference.
6. **No force data**: the report tabulates only Cp. CL, CD and CM cannot be validated against this experiment, only compared with other CFD.
7. **Row 6 is at 0.96, not 0.95.** AR-138 contradicts itself: item 5.1.1 says 0.96, figure B1-1 says 0.95. TMR says recent measurements of the model confirm 0.96. Glenn's page says 0.95; do not use it.
8. **Suspect taps in section 5 (my finding; medium confidence).** Tap 45 (x/c 0.00184) reads the same as tap 44 (0.00626), and tap 5 (0.0655) the same as tap 4 (0.0403), within 0.003 in tests 2308, 2565 and 2309. In 2308 tap 45 reads -0.182 while rows 6 and 7 read about +0.22. That suggests shared or crossed tubing. Not documented in any source I read. Flag taps 5 and 45 of section 5 and report metrics with and without them.
9. Tap 1 is at the leading edge with z > 0. Counting it as upper gives the report's 23/11 and 31/14. Glenn's section 1 `.ex` files put it in the lower file (12/22).

### What NASA says: validation versus verification
- TMR lists the case under "Turbulence Model Numerical Analysis", says it has been widely used for CFD "validation" (its quotation marks), and says it is used there primarily for numerical analysis such as convergence and order of accuracy. For its code-to-code exercise only the sharp-TE wing should be used.
- Diskin et al. say validation is not the focus of their paper.
- Glenn presents it as a classic CFD validation case.
- I found no NASA statement that forbids or advises against using it for validation.

## 8. CFD reference values (sharp TE, SA-neg, test 2308, TMR normalised area)
From `combined_forces_pitchmom_maxmut.dat`:

| Code / finest grid | CL | CD |
|---|---|---|
| CFL3D, 69.2 M | 0.26932 | 0.016956 |
| USM3D prism/hex, 69.2 M | 0.26935 | 0.016982 |
| USM3D tet, 363 M | 0.27062 | 0.017050 |
| FUN3D-FV, 60.8 M nodes | 0.26955 | 0.016947 |
| CFL3D, 1.08 M (our budget) | 0.26603 | 0.017352 |

At about 1 M cells on these grids, CFL3D is 1.2% low in CL and 2.3% high in CD against its own finest grid.

## 9. Parsed sanity check
Script run with Python 3 in WSL. Upper includes tap 1. Eta 0.96 used for section 6.


### 2308

| Section | eta | surface | points | x/c min | x/c max | Cp min | at x/c | Cp max |
|---|---|---|---|---|---|---|---|---|
| S1 | 0.20 | upper | 23 | 0.00034 | 0.98518 | -1.0692 | 0.03525 | 0.8015 |
| S1 | 0.20 | lower | 11 | 0.00593 | 0.95030 | -0.2634 | 0.46599 | 0.5488 |
| S2 | 0.44 | upper | 23 | 0.00031 | 0.98387 | -1.1275 | 0.03402 | 0.7805 |
| S2 | 0.44 | lower | 11 | 0.00520 | 0.94937 | -0.2686 | 0.46706 | 0.5646 |
| S3 | 0.65 | upper | 23 | 0.00042 | 0.98611 | -1.1814 | 0.03508 | 0.7525 |
| S3 | 0.65 | lower | 11 | 0.00591 | 0.94999 | -0.2795 | 0.47037 | 0.5897 |
| S4 | 0.80 | upper | 23 | 0.00000 | 0.98498 | -1.2058 | 0.03530 | 0.7524 |
| S4 | 0.80 | lower | 11 | 0.00611 | 0.94987 | -0.2854 | 0.47220 | 0.5804 |
| S5 | 0.90 | upper | 31 | 0.00057 | 0.98506 | -1.1940 | 0.04966 | 0.7257 |
| S5 | 0.90 | lower | 14 | 0.00587 | 0.94977 | -0.2875 | 0.35016 | 0.5617 |
| S6 | 0.96 | upper | 31 | 0.00068 | 0.98462 | -1.2271 | 0.04972 | 0.6904 |
| S6 | 0.96 | lower | 14 | 0.00567 | 0.94953 | -0.3006 | 0.24997 | 0.5095 |
| S7 | 0.99 | upper | 31 | 0.00050 | 0.98455 | -1.2913 | 0.04995 | 0.6362 |
| S7 | 0.99 | lower | 14 | 0.00578 | 0.94946 | -0.3756 | 0.06536 | 0.3150 |
total 271


### 2565

| Section | eta | surface | points | x/c min | x/c max | Cp min | at x/c | Cp max |
|---|---|---|---|---|---|---|---|---|
| S1 | 0.20 | upper | 23 | 0.00034 | 0.98518 | -1.2921 | 0.03525 | 0.7021 |
| S1 | 0.20 | lower | 11 | 0.00593 | 0.95030 | -0.1378 | 0.46599 | 0.7332 |
| S2 | 0.44 | upper | 23 | 0.00031 | 0.98387 | -1.3335 | 0.03402 | 0.6645 |
| S2 | 0.44 | lower | 11 | 0.00520 | 0.94937 | -0.1470 | 0.46706 | 0.7514 |
| S3 | 0.65 | upper | 23 | 0.00042 | 0.98611 | -1.3984 | 0.03508 | 0.6099 |
| S3 | 0.65 | lower | 11 | 0.00591 | 0.94999 | -0.1649 | 0.47037 | 0.7573 |
| S4 | 0.80 | upper | 23 | 0.00000 | 0.98498 | -1.4225 | 0.03530 | 0.6158 |
| S4 | 0.80 | lower | 11 | 0.00611 | 0.94987 | -0.2076 | 0.47220 | 0.7453 |
| S5 | 0.90 | upper | 31 | 0.00057 | 0.98506 | -1.4224 | 0.04966 | 0.5797 |
| S5 | 0.90 | lower | 14 | 0.00587 | 0.94977 | -0.2421 | 0.54983 | 0.7146 |
| S6 | 0.96 | upper | 31 | 0.00068 | 0.98462 | -1.4406 | 0.04972 | 0.5433 |
| S6 | 0.96 | lower | 14 | 0.00567 | 0.94953 | -0.2616 | 0.34990 | 0.6222 |
| S7 | 0.99 | upper | 31 | 0.00050 | 0.98455 | -1.4920 | 0.04995 | 0.5001 |
| S7 | 0.99 | lower | 14 | 0.00578 | 0.94946 | -0.3073 | 0.34973 | 0.5153 |
total 271


### 2308 Glenn .tec

| Section | eta | surface | points | x/c min | x/c max | Cp min | at x/c | Cp max |
|---|---|---|---|---|---|---|---|---|
| S1 | 0.20 | upper | 23 | 0.00034 | 0.98518 | -1.0690 | 0.03525 | 0.8010 |
| S1 | 0.20 | lower | 11 | 0.00593 | 0.95030 | -0.2630 | 0.46599 | 0.5490 |
| S2 | 0.44 | upper | 23 | 0.00031 | 0.98387 | -1.1270 | 0.03402 | 0.7810 |
| S2 | 0.44 | lower | 11 | 0.00520 | 0.94937 | -0.2690 | 0.46706 | 0.5650 |
| S3 | 0.65 | upper | 23 | 0.00042 | 0.98611 | -1.1810 | 0.03508 | 0.7520 |
| S3 | 0.65 | lower | 11 | 0.00591 | 0.94999 | -0.2790 | 0.47037 | 0.5900 |
| S4 | 0.80 | upper | 23 | 0.00000 | 0.98498 | -1.2060 | 0.03530 | 0.7520 |
| S4 | 0.80 | lower | 11 | 0.00611 | 0.94987 | -0.2850 | 0.47220 | 0.5800 |
| S5 | 0.90 | upper | 31 | 0.00057 | 0.98506 | -1.1940 | 0.04966 | 0.7260 |
| S5 | 0.90 | lower | 14 | 0.00587 | 0.94977 | -0.2880 | 0.35016 | 0.5620 |
| S6 | 0.96 | upper | 31 | 0.00068 | 0.98462 | -1.2270 | 0.04972 | 0.6900 |
| S6 | 0.96 | lower | 14 | 0.00567 | 0.94953 | -0.3010 | 0.24997 | 0.5100 |
| S7 | 0.99 | upper | 31 | 0.00050 | 0.98455 | -1.2910 | 0.04995 | 0.6360 |
| S7 | 0.99 | lower | 14 | 0.00578 | 0.94946 | -0.3760 | 0.06536 | 0.3150 |
total 271

Checks:
- 271 points per test, equal to the report's orifice count. Upper/lower counts equal figure B1-1.
- TMR and Glenn agree for test 2308 to within 0.0005 in Cp (Glenn is rounded to 3 decimals). Five taps differ in the last digits of x/L or z/L (e.g. section 5 tap 33: 0.29983 Glenn, 0.29988 TMR).
- Glenn `.ex` files equal **-Cp** of the `.tec` file at every point.
- Tap coordinates are identical in 2308 and 2565, so one tap table serves all tests.
- Tables B1-14 (2308) and B1-17 (2565) in the scan were viewed and matched the digital files where compared by eye; this was not a full digit-by-digit check.
- Isentropic critical Cp (gamma 1.4): -0.779 at M 0.70, -0.328 at 0.8395, -0.334 at 0.8372, -0.232 at 0.88, -0.147 at 0.92.

## 10. Not done
- 28 of 30 tests exist only as scanned tables. They were not transcribed for this note. Only Cp needs reading (271 values per test), because tap coordinates are known. This was done later the same day: `data/exp/agard_ar138_m6.csv` holds all 30 tests, `data/exp/agard_transcription_report.json` says how the readings were checked.
- AIAA 2015-1745 and 2016-1357 are paywalled and were not read; the journal version (hal-01426016) was.
- Skipped downloads: TMR and SU2 grids (another topic). Kept total is about 38 MB; nothing exceeded 150 MB.

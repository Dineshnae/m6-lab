# OpenFOAM distribution and solver for the transonic M6 wing

Checked 2026-12-23. Nothing was installed, built or run for this note. Labels: [S] = read in the source named;
[C] = my calculation from sourced numbers; [J] = engineering judgement, to be tested. Confidence H/M/L.

## 1. Decision

| Role | Choice |
|---|---|
| Distribution | OpenCFD/ESI **v2512** from apt (final package, Ubuntu 24.04). Not v2606 (apt has only an rc2) and not v2612 (source only so far) |
| Primary solver | **HiSA**, git tag `validated-v2512` (version 1.13.4) |
| Fallback | **rhoSimpleFoam**, `transonic yes; consistent yes;` (SIMPLEC), same mesh, same v2512 install |
| Turbulence model | Spalart-Allmaras, `ft2 true`, `Prt 0.9`; report as "SA (ft2 on, Stilda clipped at 0.3 Omega)". k-omega SST as a sensitivity run only |
| Equally valid alternative | Foundation `openfoam14` + HiSA tag `validated-v14` (1.13.6) |

Why v2512 rather than Foundation 14: it has the `ft2` switch, Foundation 14 does not; and the published OpenFOAM M6
recipe (Alletto) is ESI. Both have HiSA-validated tags.

**Budget warning (section 5): 36 h on 8 cores does not cover a 2-3M-cell anchor plus 40-80 cold-started RANS cases of
300-600k cells. Measure seconds per iteration before fixing mesh sizes.**

## 2. Distributions

ESI
- Release history: v2612 on 2026-12-16, v2606 on 2026-06-26, v2512 on 2025-12-22. [S,H] https://www.openfoam.com/download/release-history
- apt index for noble, dated 2026-06-22: newest are `openfoam2606*` at `2606.0~rc2-1` and `openfoam2512*` at `2512.0-2`;
  no 2612. amd64 and arm64. [S,H] https://dl.openfoam.com/repos/deb/dists/noble/Release and .../main/binary-amd64/Packages.gz
- Docker Hub `opencfd/openfoam-default` newest tag 2512. conda-forge latest 2412. [S,H]
  https://hub.docker.com/v2/repositories/opencfd/openfoam-default/tags , https://api.anaconda.org/package/conda-forge/openfoam
- The repository moved to https://gitlab.com/openfoam (news, 2025-11-04). [S,H] https://www.openfoam.com/news/main-news

```
# usage line is in the header of the script itself: https://dl.openfoam.com/add-debian-repo.sh
curl -s https://dl.openfoam.com/add-debian-repo.sh | sudo bash
sudo apt-get install -y openfoam2512-default      # binaries + -dev headers + tutorials
source /usr/lib/openfoam/openfoam2512/etc/bashrc  # path from memory [M]; check: dpkg -L openfoam2512-common | grep etc/bashrc
```
`openfoam2512-default` depends on `-dev` and `-tutorials` [S,H], so wmake can build HiSA.

Foundation: OpenFOAM 14 published 2026-07-14, covers Ubuntu 22.04/24.04/26.04; noble package `openfoam14` is at build
20261008. [S,H] https://openfoam.org/download/14-ubuntu/ , https://dl.openfoam.org/ubuntu/dists/noble/main/binary-amd64/Packages
```
sudo sh -c "wget -O - https://dl.openfoam.org/gpg.key > /etc/apt/trusted.gpg.d/openfoam.asc"
sudo add-apt-repository "http://dl.openfoam.org/ubuntu main dev"
sudo apt update && sudo apt -y install openfoam14
. /opt/openfoam14/etc/bashrc
```

## 3. HiSA

- Supports OpenCFD 2006-2606 and Foundation 9-14. 2612 is not listed. [S,H] https://hisa.gitlab.io/download.html
- Validation table there: v2512 -> 1.13.4 (2026-04-03), v2606 -> 1.13.5, v14 -> 1.13.6 (both 2026-11-25). [S,H]
- Last commit on master 2026-11-25; tags `validated-v2512`, `validated-v2606`, `validated-v14` exist. [S,H]
  https://gitlab.com/hisa/hisa/-/tags
```
git clone https://gitlab.com/hisa/hisa.git && cd hisa && git checkout validated-v2512
./Allwmake            # after sourcing OpenFOAM; builds src then applications
hisa -version
```
- Method: GMRES with LU-SGS preconditioning, local pseudo-time step, CFL ramped by switched evolution relaxation (SER). [S,H]
  User guide (July 2021): https://hisa.gitlab.io/downloads/userManual.pdf
- Flux schemes: guide lists AUSMPlusUp (recommended, most tested) and HLLC. The DAFoam fork (1.12.8) also holds
  ausmPlusM, jst and laxFriedrichs; not checked in upstream. https://github.com/DAFoam/Hisa4DAFoam
- Boundary conditions: characteristicFarfield{Pressure,Temperature,Velocity}; characteristicWall{Pressure,Temperature};
  characteristicPressureInletOutlet* and characteristicVelocityInletOutlet* (P,T,U); boundaryCorrectedFixedValue;
  boundaryCorrectedNutLowReWallFunction; movingWallSlip; coupledSymmetry, coupledSymmetryPlane, coupledWedge. [S,H, fork file tree]
- Examples: aerodynamicHeating, agard445, agardB, basicFinner, flatPlate, forwardStep, modifiedFinner, nacaAirfoil,
  **oneraM6**, **rae2822**. [S,H] https://gitlab.com/hisa/hisa/-/tree/master/examples
- Open issue of 2026-09-01 on the project page of HiSA: instability after writeNow + restart from latestTime. Keep `uniform/pseudotimeState` with the
  fields, write binary, test a restart early. https://gitlab.com/hisa/hisa
- Licence GPL (header of source files).

### Shipped oneraM6 case
- NPARC 4-block grid, 294,912 cells [C from block sizes in m6wing.nmf], wall functions, SA, M 0.8395, 3.06 deg,
  p 80510.081 Pa, T 255.556 K, U (268.654 14.362 0), 8 subdomains, endTime 2000. y is the lift axis. [S,H]
- `setupMesh` runs p3d2gmsh.py, gmshToFoam, stitchMesh (6x), createPatch, then scales by 1.1963.
- The HiSA page warns that the NPARC-listed pressure (45.829 psia) gives Re 46M; 11.677 psia gives 11.72M. The shipped
  case already uses the latter. [S,H] https://hisa.gitlab.io/archive/nparc/oneraM6/notes/oneraM6.html
- **Its published residual plot falls only about 3 orders and is flat from about iteration 1000.** (read off the plot) [S,M]
  .../oneraM6/notes/screenShot/results/convRes.png
- Cp plot at y/b 0.8: follows the data away from the shocks, double shock smeared on this coarse grid. No error metric. [S,M]
- First grid point 1.524e-5 m is y+ about 10 by the page's own skin-friction formula at Re 11.72M; y+ = 1 needs ~1.6e-6 m. [C]

## 4. Solver comparison

| Solver | Steady convergence, M 0.7-0.92 | Robustness | Cost | Availability |
|---|---|---|---|---|
| HiSA | Best evidence: used for 121 CRM wing-body conditions per mesh at M 0.55-0.90, with cold runs accepted as references; warm-run budgets 5,000-15,000 its | CFL ramp + local bounding; max pseudo-CFL 5 (CRM), 10 (F6), 25 (SuperWing) | Highest per iteration | External, tags for v2512/v2606/14 |
| rhoSimpleFoam transonic + SIMPLEC | Published M6 case with good Cp; same algorithm family as DAFoam's DARhoSimpleCFoam | Depends on mesh and relaxation; no conservative shock flux | Low per iteration | In ESI |
| rhoPimpleFoam LTS | One M6 attempt: lift not converged after 4,000 its. High-lift study: 50,000-100,000+ its at local CFL 2-5 | Moderate | Low per it, far too many its | ESI; Foundation `fluid` |
| rhoCentralFoam LTS | Explicit inviscid part, acoustic Courant below 1 (tutorial maxCo 0.5) | Good for shocks, poor for y+~1 RANS | Low per it, prohibitive count | ESI, LTS in v2606 source |
| foamRun -solver fluid | Same pressure-based algorithm; steady and transonic branches in source | As rhoSimpleFoam | Low | Foundation |
| foamRun -solver shockFluid | Successor of rhoCentralFoam, LTS via localEuler, default maxCo 0.8, runs inviscid if mu = 0 | As rhoCentralFoam | As rhoCentralFoam | Foundation |

Sources
- HiSA CRM/SuperWing/F6: Zafar, Abuhanieh, Yigit, arXiv 2611.01240 (2026-10-31), https://arxiv.org/pdf/2611.01240 .
  A preprint about ML warm starts; drag was not compared with experiment in the parts I read. Highly relevant to project part 3:
  learned starts cut iterations ~2-4x, and it cites refinement raising iteration counts.
- rhoPimpleFoam LTS M6: Alletto's own post, https://www.cfd-online.com/Forums/openfoam-solving/236109-onera-m6-validation-openfoam.html (read via Wayback)
- High-lift: Ashton & Skaperdas, OpenFOAM 4.1, https://ora.ox.ac.uk/objects/uuid:d97356ae-0585-4d80-bd45-488d83aeb350 . They chose
  rhoPimpleFoam LTS after failing to converge OpenFOAM's density-based solvers.
- Foundation 14 source: https://github.com/OpenFOAM/OpenFOAM-14/tree/master/applications/modules (shockFluid/, isothermalFluid/correctPressure.C)

Other maintained options in 2026
- **DAFoam** (adjoint; DARhoSimpleCFoam; keeps a HiSA fork). Ships an Onera_M6_Wing tutorial, default mesh only ~37k cells.
  https://github.com/mdolab/dafoam , https://dafoam.github.io/tutorials-aero-m6.html
- **hybridCentralSolvers** (pimpleCentralFoam, LTS, branch digitef-dev-2512). Semi-implicit. https://github.com/unicfdlab/hybridCentralSolvers
- **blastFoam** (last push 2026-03), aimed at blast. https://github.com/synthetik-technologies/blastfoam
- **ICSFoam** (coupled, Roe/HLLC/AUSM+up): last push 2023-05, so not maintained. https://github.com/stefanoOliani/ICSFoam
- coupledFoam (v2606) is incompressible: not usable. https://github.com/JonasPangerl/Coupled_OF_Solver

## 5. Cost and the 36-hour budget

No published HiSA time per iteration was found. Nearest data:
- ICSFoam (GMRES+LU-SGS) on CRM, 45M cells, 4 nodes x 48 EPYC 7402 cores: 15,996 s per 500 its
  = **1.4e-4 core-s per cell per iteration** [C]. Integral coefficients converged after ~2,000 its. https://arxiv.org/html/2403.07882v1
- rhoPimpleFoam, 89M cells, 320 Haswell cores, 6.8 s/it = **2.4e-5 core-s per cell per iteration** [C] (Ashton).

Planning range for HiSA on Zen 5: 4e-5 to 1.4e-4, guess 8e-5 [J,L]. Eight memory-bound ranks may do no better.
36 h x 8 cores = 1.04e6 core-s, so the whole budget is 0.7-2.6e10 cell-iterations.

| Run | at 4e-5 | at 8e-5 | at 1.4e-4 |
|---|---|---|---|
| 150k cells x 1000 its | 0.2 h | 0.4 h | 0.7 h |
| 300k x 1500 | 0.6 h | 1.3 h | 2.2 h |
| 500k x 2500 | 1.7 h | 3.5 h | 6.1 h |
| 1M x 4000 | 5.6 h | 11 h | 19 h |
| 2M x 6000 | 17 h | 33 h | 58 h |

Consequences [J]
- On 8 cores: anchor about 1M cells; sweep about 40 cases at ~150k (RANS, wall functions) or an Euler sweep; warm-start every case.
- Or move to 32 cores before the anchor and sweep.
- First job on the server: 100 iterations of HiSA and rhoSimpleFoam on the 295k example, then fill in the real number.
- Memory for HiSA not found; measure on 295k cells before trying 2M in 32 GiB.

## 6. Primary numerics: HiSA

Base files: shipped `examples/oneraM6/simulation` + user-guide recommendations. Changes from the shipped case are marked.

`system/fvSchemes`
```
fluxScheme      AUSMPlusUp;
lowMachAusm     false;                       // as shipped oneraM6 and rae2822
ddtSchemes      { default bounded dualTime rPseudoDeltaT steadyState; }
gradSchemes
{
    default         cellLimited faceLeastSquares linear 0.6;   // guide; shipped: faceLeastSquares linear
    gradTVD         faceLeastSquares linear;                   // guide: never limit this one
    grad(nuTilda)   cellLimited Gauss linear 0.9;
    grad(k)         cellLimited Gauss linear 0.9;
    grad(omega)     cellLimited Gauss linear 0.9;
}
divSchemes
{
    default          none;
    div(tauMC)       Gauss linear;
    div(phi,nuTilda) bounded Gauss limitedLinear 1;   // shipped: bounded Gauss upwind phi (use for start-up)
    div(phi,k)       bounded Gauss limitedLinear 1;
    div(phi,omega)   bounded Gauss limitedLinear 1;
}
laplacianSchemes
{
    default              Gauss linear corrected;      // non-orthogonality > 70: limited corrected 0.33 (shipped rae2822)
    laplacian(muEff,U)   Gauss linear compact;
    laplacian(alphaEff,e) Gauss linear compact;
}
interpolationSchemes
{
    default          linear;
    reconstruct(rho) wVanLeer gradTVD;
    reconstruct(U)   wVanLeer gradTVD;          // corrected, see the note below
    reconstruct(T)   wVanLeer gradTVD;
}
snGradSchemes   { default corrected; }
wallDist        { method meshWave; }     // the guide prefers Poisson, but the shipped M6 case says yPsi did not converge
```
(The guide prints `dualTimestepping` in one place; the working keyword is `dualTime`.)

Correction of 24 December 2026: this list first named `wVanLeerV` for `reconstruct(U)`. That was wrong. HiSA accepts only Minmod, wMUSCL,
wSuperBee and wVanLeer for the reconstruction and stops at the start with `wVanLeerV` (run `dev_hisa/hisa_g1_m08400_a0306_nasa_rec`; the
flat-plate study met the same error). It limits U component by component. The case template, all production runs and the flat-plate study
use `wVanLeer` for rho, U and T.

What is in force is `cfd/hisa/template/system/fvSchemes`, with reasons in `cfd/hisa/NOTES.md` section 3. It differs from the proposal above
in three more places: the default gradient is not limited (only grad(U) is), grad(nuTilda) is limited with 0.1 instead of 0.9, and nuTilda
is convected with first-order upwind instead of limitedLinear 1. The tolerances of nuTilda and of the
pseudo-time loop and the gas constants differ as well.

`system/fvSolution`
```
solvers
{
    "(k|omega|nuTilda)"
    { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0.1; minIter 1; }
    "(k|omega|nuTilda)Final"
    { $nuTilda; relTol 0; }              // if the regex macro fails, repeat the entries
}
relaxationFactors { equations { nuTilda 0.5; k 0.5; omega 0.5; } }
flowSolver
{
    solver GMRES;
    GMRES
    {
        inviscidJacobian LaxFriedrichs;  viscousJacobian laplacian;  preconditioner LUSGS;
        maxIter 20;  nKrylov 8;  solverTolRel 1e-1 (1e-1 1e-1 1e-1) 1e-1;
    }
}
pseudoTime
{
    pseudoTol       1e-6 (1e-6 1e-6 1e-6) 1e-6;
    pseudoCoNum     0.1;        // shipped M6
    pseudoCoNumMax  20;         // shipped M6; drop to 5-10 for M >= 0.88 or alpha >= 5; default is 25
    localTimestepping true;
}
```
`controlDict`: `application hisa; deltaT 1;` endTime = iteration count; writeFormat binary; writePrecision 10.

`constant/thermophysicalProperties`: hePsiThermo, pureMixture, sutherland (As 1.4584e-6, Ts 110.33), hConst (Cp 1005, Hf 0),
perfectGas, molWeight 28.966, sensibleInternalEnergy.
`constant/turbulenceProperties`:
```
simulationType RAS;
RAS { RASModel SpalartAllmaras; turbulence on; printCoeffs on;
      SpalartAllmarasCoeffs { ft2 true; Prt 0.9; } }
```
Check the start-up log for "ft2 term: active" and the printed Prt.

Boundary types

| Field | Wing, wall-function mesh | Wing, y+ ~ 1 | Wing, Euler | Far field | Root plane |
|---|---|---|---|---|---|
| p | characteristicWallPressure | same | same | characteristicFarfieldPressure | symmetry |
| T | characteristicWallTemperature (adiabatic) | same | same | characteristicFarfieldTemperature | symmetry |
| U | boundaryCorrectedFixedValue (0 0 0) | same | slip | characteristicFarfieldVelocity | symmetry |
| nuTilda | boundaryCorrectedFixedValue 0 | same | - | inletOutlet, 3 x nu_inf | symmetry |
| nut | nutUSpaldingWallFunction | boundaryCorrectedNutLowReWallFunction | - | calculated | symmetry |
| alphat | compressible::alphatWallFunction | boundaryCorrectedFixedValue 0 | - | calculated | symmetry |
| k | kqRWallFunction | kLowReWallFunction | - | turbulentIntensityKineticEnergyInlet | symmetry |
| omega | omegaWallFunction | omegaWallFunction | - | turbulentMixingLengthFrequencyInlet | symmetry |

Every characteristic far-field patch needs U, p and T of the free stream: `#include "include/freestreamConditions"`.
If boundaryCorrectedNutLowReWallFunction complains on y+ > 1 cells, stay with nutUSpaldingWallFunction [J].

Euler: `transport const; mu 0;` and `simulationType laminar;` (guide 2.2.1). const transport also needs a Pr entry.

Free stream for TMR case 2308 (M 0.84, 540 R = 300 K, Re 14.6M on root chord 0.810491 m) [C]:
U 291.668 m/s, rho 1.14018, p 98,189 Pa, mu 1.8461e-5, nu 1.6191e-5, nuTilda = 3 nu = 4.857e-5.
Sweep at fixed Re and T: p scales as 1/M (117,827 Pa at 0.70; 89,651 Pa at 0.92).
Re 11.72M on the 0.64607 m MAC gives p 98,880 Pa, 0.7% higher; choose one definition and state it.

Initialisation [J, built on guide advice]
1. Uniform free stream (the guide's advice and the solver's normal start).
2. First ~300 iterations: turbulence convection upwind, pseudoCoNumMax 5. Then the schemes above.
3. If it diverges: lower pseudoCoNum, raise localTimesteppingLowerBound towards 0.99, keep turbulence upwind.
4. Fine grid: mapFields from the next coarser grid. Sweep: march in alpha at fixed Mach from the neighbour's solution.
   When mapping, the SER reference residual changes; arXiv 2611.01240 copied `pseudotimeState` from the cold run for this.
5. At M >= 0.88 or alpha >= 5, repeat a few cases from free stream: that paper found start-dependent states near separation.

Convergence: do not rely on residual level alone, since the authors' own M6 run stalls at 1e-3. Require all of [J]:
residual down >= 3 orders or flat; CL within 0.1% and CD within 0.5 counts over the last 500 its; CM within 0.5%;
max Cp change at the seven sections < 0.005 over 500 its. If CL still oscillates, report mean and range and flag as possibly unsteady.

Iterations to expect [J, bracketed by the sources]: Euler 300k 500-1,500; RANS 150-300k 1,000-2,000; RANS 1M 3,000-6,000;
RANS 2M+ 5,000-10,000. Warm-started neighbours perhaps half.

## 7. Fallback numerics: rhoSimpleFoam (v2512)

Alletto (v2312, snappyHexMesh, ~1e6 cells, SA, box edges 18 m from root) reports excellent Cp agreement, no error metric, no iteration
count. Settings published on the page: GAMG for all fields (tol 1e-8, relTol 0.1, GaussSeidel), transonic yes, consistent yes, pMinFactor 0.1,
pMaxFactor 2, relaxation p 1, U 0.9, e 0.8, nuTilda 0.8; residualControl p 1e-5, U 1e-6, e 1e-5.
https://wiki.openfoam.com/OneraM6_by_Michael_Alletto ; files https://gitlab.com/mAlletto/openfoamtutorials/-/tree/master/OneraM6Wing (not opened: rate limited)
His NACA0012 scheme study: upwind on div(phid,p) smears the shock; limitedLinear 0, 0.5 and 1 are nearly identical.
https://wiki.openfoam.com/NACA0012_numerical_schemes_variation_by_Michael_Alletto

```
// fvSchemes                                         // assembled from Alletto + DAFoam + the ESI tutorial [J]
ddtSchemes   { default steadyState; }
gradSchemes  { default Gauss linear; limited cellLimited Gauss linear 1; grad(U) $limited; grad(nuTilda) $limited; }
divSchemes
{
    default none;
    div(phi,U)       bounded Gauss linearUpwindV limited;
    div(phi,e)       bounded Gauss linearUpwind limited;    // start-up: bounded Gauss upwind
    div(phi,Ekp)     bounded Gauss linearUpwind limited;
    div(phi,K)       bounded Gauss linearUpwind limited;
    div(phid,p)      Gauss limitedLinear 1;                 // key shock term
    div((phi|interpolate(rho)),p) bounded Gauss upwind;
    div(phi,nuTilda) bounded Gauss upwind;                  // then limitedLinear 1
    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }  snGradSchemes { default corrected; }
interpolationSchemes { default linear; }              wallDist { method meshWave; }
// fvSolution
SIMPLE { transonic yes; consistent yes; nNonOrthogonalCorrectors 0; pMinFactor 0.1; pMaxFactor 2;
         residualControl { p 1e-5; U 1e-6; e 1e-5; nuTilda 1e-5; } }
relaxationFactors { fields { p 1; rho 1; } equations { p 1; U 0.8; e 0.7; nuTilda 0.7; } }
```
Boundary conditions: far field U freestreamVelocity, p freestreamPressure (`supersonic false`), T and nuTilda inletOutlet, nut/alphat calculated;
wall U noSlip, p zeroGradient, T zeroGradient, nuTilda fixedValue 0, nut nutUSpaldingWallFunction, alphat compressible::alphatWallFunction.
Start: potentialFoam or free stream, 200-500 its with first-order U and e, then second order. Expect 3,000-8,000 its [J].
If SIMPLEC diverges: `consistent no`, p 0.3, rho 0.01-0.05, U 0.3-0.5, e 0.5-0.7 (style of the shipped NACA0012 case).
DAFoam's M6 case is the same family (relaxation 0.8, p/rho 1.0, div(phid,p) limitedLinear 1.0, linearUpwindV), but upwinds energy.
Limits: pressure-based, non-conservative energy/kinetic split across shocks. Check shock position against HiSA on one mesh before trusting it.

## 8. Where the transonic tutorials are
- Foundation 14: `tutorials/fluid/aerofoilNACA0012Steady` (250 m/s at 298 K, M ~0.72; SST; p 0.3, rho 0.01, transonic not set; endTime 5000),
  `fluid/aerofoilNACA0012`, `fluid/nacaAirfoil`, `fluid/angledDuctLTS`, `fluid/squareBend`; `tutorials/shockFluid/{obliqueShock,forwardStep,wedge15Ma5,biconic25-55Run35}`.
  [S,H] https://github.com/OpenFOAM/OpenFOAM-14/tree/master/tutorials
- ESI: `$FOAM_TUTORIALS/compressible/rhoSimpleFoam/{aerofoilNACA0012,squareBend}`, `rhoPimpleFoam/RAS/{aerofoilNACA0012,angledDuctLTS}`,
  `rhoCentralFoam/{obliqueShock,biconic25-55Run35,...}`. Listed from v1912 in Debian; v2512 layout not confirmed.
  [S,M] https://sources.debian.org/src/openfoam/1912.200626-3/tutorials/compressible/
- HiSA: `examples/oneraM6`, `examples/rae2822` (y+~1 mesh, pseudoCoNumMax 200, 1250 its), `examples/nacaAirfoil`.

## 9. Turbulence model and the NASA reference

The NASA TMR site moved on 2026-02-24 to https://tmbwg.github.io/turbmodels/ ; the old host failed TLS here.

TMR's M6 results are all **SA-neg**, nuTilda_inf = 3 nu_inf, Pr 0.72, Prt 0.9, Sutherland, sharp trailing edge. [S,H]
https://tmbwg.github.io/turbmodels/onerawingnumerics_val_sa.html
TMR says SA-neg, SA and SA-noft2 should give essentially identical results here. So SA is the comparable choice; there is no TMR SST result for the M6.
Reference, case 2308 (combined_forces_pitchmom_maxmut.dat, CFL3D): [S,H]

| Cells | CL | CD | CDp | CDv |
|---|---|---|---|---|
| 69,206,016 | 0.26932 | 0.016956 | 0.011654 | 0.005303 |
| 8,650,752 | 0.26641 | 0.016917 | 0.011598 | 0.005319 |
| 1,081,344 | 0.26603 | 0.017352 | 0.011807 | 0.005545 |
| 135,168 | 0.26120 | 0.019046 | 0.012839 | 0.006207 |

A good ~1M-cell run should land near CL 0.266 and CD 0.0174, not on the fine-grid value.

OpenFOAM SA against the TMR "SA" form. Sources: https://api.openfoam.com/2606/SpalartAllmarasBase_8C_source.html (v2512 identical in these parts: replace 2606 by 2512) ;
Foundation 14 SpalartAllmaras.C ; https://tmbwg.github.io/turbmodels/spalart.html
1. ft2: ESI has a switch, **default false** (Ct3 1.2, Ct4 0.5 when on) -> SA-noft2 by default. Foundation 14 has no ft2 at all.
   (The ESI 2606 web page says "not implemented"; the 2606 source shows it is.)
2. Stilda: max(Omega + fv2 nuTilda/(kappa d)^2, 0.3 Omega). This is TMR's limiting option (b); report it. TMR option (c) is smoother.
3. No negative branch: nuTilda is bounded at zero, whereas SA-neg allows negative values.
4. Density-gradient term: TMR's conservation form ends with -(1/sigma)(nu+nuTilda) grad(rho).grad(nuTilda). The ESI v2512, v2606 and
   Foundation 14 equations have no such term. Zero for constant density; small at these Mach numbers [J].
5. sigma 0.66666, not 2/3 (negligible).
6. Prt: ESI default is **1.0** (EddyDiffusivity); set 0.9. Foundation 14 requires the entry.
7. Laminar Pr: `sutherland` ignores Pr and uses kappa = mu Cv (1.32 + 1.77 R/Cv), i.e. Pr 0.690 for these inputs [C], not 0.72.
   Minor for Cp on an adiabatic wing; record it.
8. Old versions used the fv3 form, which TMR does not recommend; DAFoam still offers SpalartAllmarasFv3.

OpenFOAM kOmegaSST (Foundation 14 and ESI v2512 source read) matches TMR **SST-2003** in the main points: strain-based nut limiter,
gamma 5/9 and 0.44, production limiter 10. Far field per TMR: U/L < omega < 10 U/L and 1e-5 U^2/Re < k < 0.1 U^2/Re.
The shipped HiSA M6 k/omega inputs (1% intensity, 1e-5 m mixing length) are not these.

## 10. Published transonic OpenFOAM-family results

| Case | Solver | Accuracy |
|---|---|---|
| ONERA M6, 295k, SA + wall functions | HiSA 2000 its | Plots only; close to WIND/CFL3D, shocks smeared |
| ONERA M6, ~1M snappy, SA | rhoSimpleFoam SIMPLEC v2312 | "Excellent" Cp, qualitative |
| RAE 2822 M 0.729, 2.31 deg, Re 6.5M, 369x65 grid, SA | HiSA | Cp plotted against WIND, NPARC and experiment https://hisa.gitlab.io/archive/nparc/rae2822/notes/raeTransonicAirfoil.html |
| CRM M 0.85, 45M and 260M cells | ICSFoam | Drag within DPW6 spread; Cp good at six stations except near the shock at eta 0.603 |
| CRM M 0.60-0.87, 2.16M and 5.11M | HiSA, SA | Solver campaign; experiment comparison not seen |

**No published OpenFOAM M6 result with a quantitative Cp error or a grid-convergence study was found. The project can fill that gap.**
Search was not exhaustive. Abuhanieh et al. 2021 (HiSA drag prediction, Parallel CFD) is relevant but was not located.

## 11. Not verified
- GitLab returned HTTP 429 (Retry-After 3600) after the first calls. So HiSA source details come from the DAFoam fork 1.12.8 (example files came
  from upstream master), and ESI tutorials, the ESI package wiki and Alletto's files were not opened.
- No build of HiSA on v2512 was attempted. Combined dictionaries in sections 6 and 7 are untested.
- HiSA cost per iteration and memory per cell are unknown.

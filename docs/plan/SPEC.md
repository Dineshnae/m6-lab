# M6 Lab: project specification

Working contract of the project: definitions, file formats and rules. Sections on machines and work organisation are left out of this public copy, so the numbering has gaps.
Research behind each decision is in `docs/research/`. Validation targets are in `docs/plan/validation_plan.md`.

## 1. What is being built

The project has five parts:

1. **Simulation and validation.** Steady RANS of the ONERA M6 wing in OpenFOAM (HiSA solver), compared with the AGARD AR-138 wind-tunnel pressures, with a grid-convergence study and an SU2 cross-check.
2. **Dataset.** A Mach and angle-of-attack sweep of surface pressure and loads, with per-case quality records.
3. **Surrogate.** Models that predict the surface pressure field and loads with calibrated uncertainty, tested on held-out runs and against wind-tunnel conditions.
4. **Web app.** A static page: 3D wing, sliders, live prediction, section plots against tunnel data.
5. **Agent benchmark.** Graded tasks built on these simulations, in Harbor format, with real model results.

## 2. Rules that are not negotiable

1. **Report what was measured.** No number goes into a report, card, app or README unless a script in this repo produced it from stored outputs. If a run failed or a target was missed, say so. Failed and discarded runs are listed, not deleted.
2. **Claims we never make** (see `docs/research/vv-method.md` section 10): "validated solver", "grid independent", "second-order convergence" without a fit, "within experimental error" without the stated level and u_val, any "experimental CL/CD" (AR-138 has no forces), "SU2 confirms the physics", "compliant with ASME V&V 20 / NASA-STD-7009", "first M6 dataset", that the surrogate is validated against experiment, or that its uncertainty covers turbulence-model error.
3. **No tuning presented as validation.** No adjustment of alpha, Mach, model constants or grid to improve agreement with the tunnel. Scenario runs are labelled as scenarios.
4. **Every tolerance has an origin.** A band in a grader or acceptance test states what it absorbs (grid error, second solver, input uncertainty).
5. **Sources and licences.** Downloads go to `data/raw/`, each with an entry in a `PROVENANCE.json` beside it. That folder is not published. Only files with a licence that allows it are redistributed. `tools/fetch_nasa.sh` fetches the files of NASA that a script reads, `env/setup_vm.sh` the solvers.
6. **Plain, exact writing** in every deliverable: short sentences, no hype, units on every number.

## 5. Geometry, frames and reference values

- **Geometry**: ONERA M6 with the sharp trailing edge of the NASA Turbulence Modeling Resource (TMR; `AileM6_with_sharp_TE.igs` there), as built into NASA's grid generator. Root chord `c_root = 0.810491484086 m`. Semispan `b = 1.196300000084 m` (1.218535 m with the rounded tip).
- **Axes**: x downstream, y along the span (root at y = 0, tip at positive y), z up. Origin at the root leading edge. Solver meshes are in metres.
- **Free-stream direction**: `(cos alpha, 0, sin alpha)`. Lift `L = -Fx sin(alpha) + Fz cos(alpha)`. Drag `D = Fx cos(alpha) + Fz sin(alpha)`. Pitching moment `My` about the y axis through the origin, nose-up positive.
- **Coefficients**: `Cp = (p - p_inf) / q_inf`, `q_inf = 0.5 rho_inf U_inf^2`. `CL = L / (q_inf S)`, `CD = D / (q_inf S)`, `CMy = My / (q_inf S c_ref)`.
  - `S = 1.15315084119231 c_root^2 = 0.757501 m^2` (NASA TMR value for the half wing).
  - `c_ref = 0.801672958512342 c_root = 0.649749 m`. Moment centre `(0, 0, 0)`.
  - The experiment report quotes `S = 0.7532 m^2` and `MAC = 0.64607 m` for the original blunt-edge wing. The two areas differ by 0.57 %. Always state which is used; ours is the TMR set.
- **Gas**: air, gamma 1.4, R 287.05 J/(kg K) (molar mass 28.966), Sutherland viscosity (As 1.4584e-6, Ts 110.33 K), turbulent Prandtl number 0.9.
- **Two condition sets**
  - *NASA numerical case* (code-to-code): M 0.84, alpha 3.06 deg, Re 14.6e6 on the root chord, T_inf 300 K (540 R), fully turbulent, SA model, free-stream nuTilda = 3 nu.
  - *Tunnel conditions* (validation and sweep): Mach and alpha of the test, Re 11.72e6 on the mean aerodynamic chord 0.64607 m unless the test states otherwise, T_inf 300 K.
- **Experimental stations**: eta = y/b = 0.20, 0.44, 0.65, 0.80, 0.90, **0.96**, 0.99 with b = 1.1963 m. (Station 6 is 0.96, not 0.95.)
- **Turbulence model**: Spalart-Allmaras as implemented in OpenFOAM v2606 with `ft2 true`, described in reports as "SA (ft2 on, Stilda clipped at 0.3 Omega, no negative branch)". SST only as a labelled sensitivity run.

## 6. Grids

- Family: NASA TMR "family 5" (hexahedra with prisms at the tip pole), generated directly at each size with NASA's public Fortran generator (`wing-release-072319.zip`, CC0), far field at 100 root chords, wall-resolved (target y+ near 1 at the first node on the finest grid).
- Levels (cells = 6 nr (nc + nr) nre): **G1** nr 12, nc 18, nre 72: 155,520. **G2** 16/24/96: 368,640. **G3** 22/33/132: 958,320. **G4** 30/45/180: 2,430,000. Refinement ratio about 1.35 between levels. Built and checked 2026-12-23; the actual ratios are 1.333, 1.375 and 1.364.
- Main measured properties (g1, g2, g3, g4): first node at 3.25, 2.37, 1.69, 1.22 um (flat-plate y+ 2.06, 1.50, 1.07, 0.77; half that at the cell centre); median near-wall growth 1.243, 1.177, 1.126, 1.091; mid-chord spacing 4.7, 3.5, 2.6, 1.9 % of chord. About 6.8 % of internal faces exceed 70 degrees non-orthogonality, 98 % of them at the rounded tip on every level; results at stations 0.96 and 0.99 are reported with this caveat. Changed generator inputs, reasons and limits are in `cfd/mesh/MESH_REPORT.md`; inputs are in `cfd/mesh/inputs/`. The levels are not NASA's L1 to L4.
- On the machine that runs the solvers each grid is in `~/m6/data/grids/<grid_id>/`: `foam/constant/polyMesh` (metres), `grid.su2` (root-chord units), `checkMesh.log`, `READY`.
- G2 is the sweep grid. Measured with HiSA at the NASA condition against g4, the finest grid (`cfd/mesh/MESH_REPORT.md`, flow check): on g2 the shock position is within 0.012 c, CD is 20.8 counts (12 %) higher and CL is 1.7 % lower. The shock is smeared: its slope rises by 7 to 47 % from g2 to g3 and by another 11 to 26 % from g3 to g4.
- Grid ids are used in every file name and record: `g1`, `g2`, `g3`, `g4`. Other grids get their own ids (`nparc295k`, `cfl3d885k`).
- Per grid, stored once: `data/grids/<grid_id>/surface.npz` with the wing surface (points, faces, face centres, unit normals, areas), in metres, in the axes above. Face order is that of patch `wing`; do not renumber the polyMesh again.

## 7. Repository layout

```
docs/research/     research notes
docs/plan/         this file, validation_plan.md, recorded hashes of the plans
env/               set-up scripts, version record, vm.env.example (the real vm.env is private)
tools/             helper for a remote machine (vm), job queue, fetch_nasa.sh, small utilities
cfd/mesh/          grid generation and conversion scripts, mesh report
cfd/hisa/          HiSA case template, run scripts
cfd/su2/           SU2 config template, run scripts
cfd/verification/  flat-plate case
src/m6lab/         Python package for CFD cases: reading, post-processing, uncertainty, validation metrics
src/m6sur/         Python package for the surrogate (section 8.4)
tests/             pytest tests for both packages
data/raw/          downloads, not published
data/exp/          cleaned experiment tables
data/grids/        per-grid surface geometry
data/cases/        one folder per finished CFD case (small files only)
data/dataset/      the assembled ML dataset with its datasheet
campaign/          plan, design of experiments, case tables, scripts that run many cases
analysis/          scripts behind the validation report and the pictures of the flow
surrogate/         rules, training pipeline, model card, evaluation outputs
app/               the static web app
bench/             the agent benchmark (Harbor layout)
report/            validation report with its tables and figures
```

Python: 3.12, standard `src/` layout with `pyproject.toml`. Dependencies limited to numpy, scipy, pandas, matplotlib, scikit-learn, torch (CPU), pyvista/meshio, h5py, pyyaml, pytest. `env/setup_vm.sh` installs them in `~/m6/venv`. Code must run headless. Every module with numerical logic has tests that run in under a minute without the full solver output.

## 8. Records and file formats

### 8.1 One CFD case: `data/cases/<case_id>/`
`case_id` = `<solver>_<grid>_m<mach x 10000, 5 digits>_a<alpha x 100, signed 4 digits>_<tag>`, for example `hisa_g2_m08395_a0306_tun`. Tags: `nasa` (NASA numerical case), `tun` (tunnel condition), `swp` (sweep point), `sens` (sensitivity), `scn` (scenario).

- `case.json`: case_id, solver, solver_version, grid_id, n_cells, condition {mach, alpha_deg, re, re_length_m, T_inf, p_inf, rho_inf, U_inf, mu_inf}, model {turbulence, variant, wall_treatment}, numerics {flux, limiter, cfl_max}, start {type cold|warm|mapped, from}, run {cores, iterations, wall_time_s, host_type}, convergence {residual_drop_orders, CL_window_range, CD_window_range_counts, CM_window_range, status converged|limit_cycle|not_converged|failed, notes}, coefficients {CL, CD, CDp, CDv, CMy} with the reference values used, y_plus {min, mean, max}, provenance {template_hash, repo_snapshot, created_utc}.
- `history.csv`: iteration, residuals, CL, CD, CMy.
- `surface.npz`: per wing face, in the face order of `data/grids/<grid_id>/surface.npz`: `cp`, `cf` (3 components), `y_plus`, float32.
- `sections.csv`: for each experimental station: eta, x_c, surface (upper|lower), cp. Dense cut of the surface solution.
- `taps.csv`: the solution interpolated to the 271 tap positions: section, tap, eta, x_c, surface, cp.
- Additions agreed on 2026-12-23 (written by `m6lab case`; readers ignore what they do not know):
  - `taps.csv` also has `cp_position` where the tap lies outside the simulated chord or is matched by position.
  - `case.json` may hold: `shocks` (position per station), `solver_coefficients` (the solver's own integration, for the
    consistency check), `tap_alignment`, `convergence.U_it` (iterative uncertainty), `coefficients.window_mean`,
    `y_plus.mean_faces`.
  - `cf` in `surface.npz` points the way the wall is dragged: positive x component in attached flow, whatever the sign
    convention of the solver.
  - Negative angles are written with a sign and three digits (`a-030` is -0.30 deg). Grid names may contain an underscore
    (`s35_t1`). Development runs may carry a suffix after the tag; production runs never do.
  - Surface normals point out of the wing. Triangles use -1 as fourth node.
  - Section 5 of the tunnel data: taps 5 and 45 are suspect (docs/research/experiment.md, item 8), and tap 11
    is in doubt as well (src/m6lab/NOTES.md). Metrics are reported with and without the taps 5 and 45.

### 8.2 Experiment: `data/exp/agard_ar138_m6.csv`
One row per tap and test: test, mach, alpha_deg, re_million, section, eta, tap, x_c, z_c, surface, cp, source (nasa_tmr_digital | scan_transcribed), status (agreed | refereed | low_confidence), flag (empty or suspect_tap). `x_c` and `z_c` are the report's X/L and Z/L. `surface` is upper when z_c > 0 or the tap is the leading-edge tap 1.

### 8.3 Dataset: `data/dataset/`
`cases.csv` (one row per case with split = train | test | tunnel), `surface_mesh.npz`, `cp.npy` (cases x faces, float32), `cf.npy`, `loads.csv`, `README.md` (datasheet), `croissant.json`.

### 8.4 Surrogate package, app data and the browser model API

- Surrogate code lives in `src/m6sur/` (import name `m6sur`), tests in `tests/sur/`. It may import `m6lab` but `m6lab` never imports `m6sur`.
- A dataset is a folder in the format of 8.3. Surface fields may be face-based (HiSA) or node-based (SU2, external data); `surface_mesh.npz` says which (`location = "face" | "node"`), and `cp.npy` has one column per face or node accordingly.
- Every surrogate model implements: `fit(X, Y, mesh=None, **kw)` with `X` = (n_cases, 2) array of [mach, alpha_deg] and `Y` = (n_cases, n_points) Cp; `predict(Xnew) -> (mean, sd)` each (m, n_points); `save(path)`, `load(path)`. Loads (CL, CD, CMy) use the same interface with n_points = 3.
- Splits are by simulation, never by point. Fold assignments are stored in `cases.csv` so that every model sees the same folds.

App data (`app/data/`), all JSON, typed arrays as `{"dtype": "float32", "shape": [..], "b64": "..."}` (little-endian, row-major; integer arrays may add `"scale"` and `"offset"`, value = raw * scale + offset):
- `mesh.json`: `version`, `units` ("m"), `n_vertices` V, `n_triangles` T, `bbox`, `positions` (V x 3, SPEC axes), `normals` (V x 3, into the fluid), `indices` (T x 3), and `stations`: seven entries `{eta, y, x_le, chord, upper: {x_c, v0, v1, w}, lower: {...}}` where a station value is `w * field[v0] + (1 - w) * field[v1]` for any per-vertex field.
- `model.json`: the shipped surrogate, which is the model that `surrogate/m6/RULES.md` selects: mean field and modes, the weights of the modes as functions of the condition, loads models, calibration factors, training-case list, envelope of the training conditions, cross-validation summary. The weights have one of two forms:
  - POD + Gaussian process, as fitted: `gp` holds the process parameters, `trunc` the POD remainder (`src/m6sur/export.py`).
  - `"field": {"type": "table", ...}`, a compressed copy of the neural-field ensemble (`src/m6sur/export_field.py`). `Cp = mean + modes @ c(Mach, alpha)`, where every c is a cubic spline (tensor product of B-splines on `field.mach.knots` and `field.alpha.knots`, `field.coefficients` in the order Mach, alpha, mode). `field.sd` states the calibrated sd in the same way with its own mean, modes and coefficients and with `least`, its smallest value. There is no value outside the knots, which cover the sliders of the page. `compression` holds the measured differences between the copy and the ensemble that was scored; `cv` and `calibration` are those of the ensemble.
- `tunnel.csv`: test, mach, alpha_deg, section, eta, x_c, surface, cp, flag.
- `cases.csv`: one row per CFD case with its quality status and metrics.
- `reference.json`: at least five conditions with the Python prediction of the shipped model (of the compressed copy, if it is one) at every vertex, for the page's self-test.

Browser model API (`app/js/model.js`, ES module, no DOM access, also runs under Node for tests):
- `loadModel(obj) -> model` (takes the parsed `model.json`).
- `model.inputs` -> `[{name: "mach", min, max, value}, {name: "alpha", min, max, value}]`.
- `model.predict(mach, alpha) -> {cp: Float32Array(V), sd: Float32Array(V), loads: {CL: {mean, sd}, CD: {mean, sd}, CMy: {mean, sd}}, inside: boolean, nearest: {case_id, mach, alpha}}`. `sd` is the calibrated surrogate standard deviation (surrogate error against CFD only). `inside` says whether the point lies in the training envelope.
- `model.info` -> `{kind, n_train, n_modes, dataset, cv: {...}, calibration, notes, compression}`. `compression` is null for a model that runs as it was fitted.
- Parity rule: for every condition in `reference.json`, `model.predict` must match Python to max |dCp| < 1e-4.

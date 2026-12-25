# m6sur notes

## Data layer (data.py, convert_immordino.py, check_tunnel.py)

**What exists**
- `data.py`: `Dataset(folder)` loads any SPEC 8.3/8.4 folder, node or face based. `X`, `Y` and `cf` (memory-mapped), `coords`, `normals`,
  `weights` (areas), `train_index`, `test_index`, `tunnel_index`, `fold`, `cv()`, `assign_splits()`, `mirror`, `subsample()`, `section()`, `loads()`.
- `convert_immordino.py`: builds `~/m6/data/ext_immordino/` from the Zenodo files and writes `conversion_report.json`.
- `check_tunnel.py`: nearest run against test 2308.

**Use**
```python
from m6sur.data import Dataset, inside_hull
ds = Dataset("~/m6/data/ext_immordino")
for k, fit, val in ds.cv():                    # indices into ds.X and ds.Y, training runs only
    ...
i, w = ds.subsample(20000, seed=0)             # w sums to the total area
cp_minus_alpha = ds.mirror.apply(ds.Y[4])      # field at -alpha
s = ds.section(ds.Y[4], eta=0.44)              # x_c, z, upper, value
```
Never use `ds.test_index` or `ds.tunnel_index` in tuning. `ds.Y[index_array]` reads those rows into memory (0.6 MB per run).

**Run (on the VM, in ~/m6/repo, venv active, PYTHONPATH=src)**
- `python -m pytest -q tests/sur/test_data.py`: 19 passed, under a second.
- `python -m m6sur.convert_immordino ~/m6/data/ext_immordino` (job sur_data_convert3). Refuses to run if cases.csv exists.
- Splits: `Dataset(folder).assign_splits(n_test=12, n_folds=10, n_edge=4, seed=0)`. Refuses to replace a split unless `overwrite=True`.
- `python -m m6sur.check_tunnel ~/m6/data/ext_immordino <case_2308.dat>`

**Measured** (log ~/m6/logs/sur_data_convert3.log)
- Test runs: 008 009 015 019 029 037 046 049 051 059 068 069. Hull vertices and outside the training hull: 019 046 059 069.
- Over the 10 folds, 10 of 58 validation runs lie outside the hull of their fitting runs.
- Mirror: exact permutation, 8e-14 m; node weights symmetric to 2e-17 m2. The antisymmetric part of Cp falls in proportion to alpha:
  area RMS per degree is 0.059 to 0.068 in the six runs with alpha below 0.42 deg.
- Interpolating mirror (only for meshes without pairs), Cp error against the exact mirror in training runs 004, 039, 003, 022
  (jobs sur_data_mir1 to mir4). "Before" is without the limit on the weights, "after" with it (absolute sum at most 1.5, else nearest value):

  | Mesh | area RMS, run 004 | max, run 004 | nodes above 0.1, run 004 |
  |---|---|---|---|
  | random 90,000 nodes, before | 0.0061 | 1.28 | 147 |
  | random 90,000 nodes, after | 0.0062 | 1.42 | 150 |
  | random 20,000 nodes, before | 0.0176 | 1.39 | 131 |
  | random 20,000 nodes, after | 0.0183 | 1.73 | 141 |
  | offset rows, 19,177 nodes, before and after | 0.0148 | 0.60 | 193, 192 |
  | offset rows, 19,050 faces, before and after | 0.0101 | 0.45 | 154 |

- Project grids g1 to g4 (2,160 to 13,500 wing faces): exact permutation for faces and nodes, largest distance 3e-15 m.
- Subsample estimate of the area-mean Cp of run 004 (from sur_data_convert2, before the diagonal fix):
  standard deviation 0.005 with 5,000 points, 0.002 with 20,000.

**Plausibility against test 2308** (M 0.8395, alpha 3.06). Different conditions, so this is not a validation.

| Run | M | alpha | eta | RMS of dCp | max | steepest rise x/c, run and taps |
|---|---|---|---|---|---|---|
| 039 (nearest) | 0.825 | 3.559 | 0.44 | 0.082 | 0.199 | 0.503, 0.524 |
| 039 | 0.825 | 3.559 | 0.65 | 0.130 | 0.476 | 0.228, 0.475 |

At eta 0.65 there are two shocks: the detector picks the front one in the run and the rear one in the taps. The two positions are not
the same feature and must not be read as a shock error. Read from the profiles: front shock near x/c 0.23 in the run and between 0.15
and 0.20 in the taps; rear shock near 0.41 in the run and between 0.45 and 0.50 in the taps. The shocks of the run are closer together.
Any shock metric has to track both branches.

**Known problems**
- The target condition is just outside the dataset (largest Mach 0.839), and the nearest run differs by 0.0145 in Mach and 0.5 deg.
- Do not use the interpolating mirror for training data without measuring its error. The weight limit stops extrapolation (absolute sum was up
  to 3.1, 4.4 on the coarser set) but does not reduce the errors: of the 171 nodes above 0.1 in any of the four runs (90,000-node set), only 37 had a sum above 1.5. The large errors sit
  at the tip leading edge, where Cp changes by up to 1.08 across one 1 mm cell (run 004); a thinned mesh does not resolve that.
  Which mirror is in use is logged by logger `m6sur.data`: info for the permutation, warning for interpolation. See also `mirror.kind`, `mirror.n_limited`.
- Fixed: triangles padded with -1 (the format of `data/grids/*/surface.npz`) were read as the last mesh point. On g2 this spoiled the 96 tip
  triangles (areas wrong by up to a factor of 10,000) and forced the interpolating mirror. ext_immordino has no triangles and is unaffected.
- `loads()` on ext_immordino lacks tip-cap friction and uses an interpolated base pressure. Do not quote CD as a published value.
- `section()` on face data first averages faces to nodes, which smooths shocks by about one cell.
- Mesh and section helpers may duplicate m6lab once it exists; m6lab was not on disk when this was written.
- Dataset facts and unknowns: README.md in the dataset folder.

## Controls, POD + GP, metrics, evaluation (controls.py, gp.py, podgp.py, metrics.py, evaluate.py, evalplots.py)

**What exists**
- `controls.py`: `Nearest`, `IDW` (k and power chosen by leave-one-out on the fitting runs), `Linear` (Delaunay in scaled (Mach, alpha); outside the
  hull it uses the closest hull point), `TPS` (thin-plate spline plus linear trend, nothing tuned; it extrapolates outside the hull). Their sd is the pointwise RMS of their own leave-one-out errors: it varies over the surface, not with the condition.
- `gp.py`: exact GP, Matern 5/2, one length scale per input, nugget; grid search over all combinations, then L-BFGS from the best three. No random numbers.
- `podgp.py`: `PODGP` and `LoadsGP`. Every step uses all points through the Gram matrix; **no point subsampling was needed**.
  Number of modes: smallest K within 1 % of the lowest inner 10-fold RMSE. Mean, basis, scaling and hyperparameters are recomputed in every fold.
  `sd^2 = sum phi_k^2 s_k^2 + trunc^2`; `trunc` comes from the inner folds and does not depend on the condition.
- `metrics.py`: the shock rule and the shock score are defined in its header. They were fixed on CFD training fields before any surrogate was scored. Do not change them.
  The split into nose and aft at x/c 0.10 was added later; it changes no rule and no total.
- `evaluate.py`: the whole protocol. Units are cached in `~/m6/runs/sur_models/<dataset>/<model>/`; out-of-fold mean and sd fields are there as `oof_f<k>_seed<S>.npz`.
  The cache key covers code, `--seed`, cases.csv, cp.npy, surface_mesh.npz and loads.csv, and `--seed` is in every file name. Before this fix another seed
  or changed loads returned old results. Files without `_seed` in the name are from before the fix and are no longer read.

**Run (VM, ~/m6/repo, venv, PYTHONPATH=src, OMP_NUM_THREADS=1)**
```
python -m m6sur.evaluate ~/m6/data/ext_immordino --time-limit 520 --out ~/m6/runs/sur_models/out/ext_immordino   # exit 3 = repeat
... --models nearest,idw,linear,tps,podgp,field=m6sur.nfield:ClassName # add a model (class takes seed, SPEC 8.4 interface)
... --final                                                            # also opens the test set, once per model (another --seed counts as reopening)
python -m pytest -q tests/sur/test_podgp.py tests/sur/test_metrics.py  # about 30 s
python surrogate/ext_immordino/check_independent.py                    # scikit-learn cross-check, project-grid shock check
```
**The external test set has not been opened.** Open it once, with `--final` and all models, after the neural field is frozen.

**Measured: ext_immordino, 58 training runs, stored 10 folds** (job sur_gp_fixe, tables and figures in `surrogate/ext_immordino/`)

| Model | Cp RMSE | MAE | R2 | R2 against mean field | worst run RMSE | shock score, % chord | paired error, % chord | missed / false of 353 |
|---|---|---|---|---|---|---|---|---|
| nearest | 0.0343 | 0.0122 | 0.985 | 0.903 | 0.090 | 2.02 | 1.41 | 25 / 48 |
| idw | 0.0291 | 0.0093 | 0.989 | 0.931 | 0.094 | 2.02 | 1.41 | 25 / 61 |
| linear | 0.0269 | 0.0063 | 0.991 | 0.941 | 0.090 | 1.98 | 1.50 | 20 / 99 |
| tps | 0.0223 | 0.0049 | 0.994 | 0.959 | 0.056 | 1.61 | 1.29 | 13 / 117 |
| podgp | 0.0215 | 0.0069 | 0.994 | 0.962 | 0.052 | 2.33 | 1.49 | 35 / 92 |

Shocks split at x/c 0.10. Quote the aft score beside the total:

| Model | nose score (169 shocks) | missed / false | **aft score (184 shocks)** | missed / false |
|---|---|---|---|---|
| nearest | 1.25 | 8 / 32 | 2.73 | 17 / 16 |
| idw | 1.05 | 5 / 32 | 2.91 | 20 / 29 |
| linear | 0.99 | 5 / 42 | 2.89 | 15 / 57 |
| tps | 0.79 | 2 / 54 | 2.36 | 11 / 63 |
| podgp | 1.17 | 8 / 44 | 3.40 | 27 / 48 |

- **POD + GP does not beat the untuned thin-plate spline.** podgp minus tps (`paired.csv`, 95 % bootstrap interval over runs): RMSE -0.0008
  (-0.0019 to +0.0004, a tie; podgp better in 24 of 58 runs); shock score +0.72 % chord (+0.45 to +0.97, worse); aft score +1.04 (+0.61 to +1.52, worse);
  false shocks -25 (-52 to +2). MAE is also higher. What podgp adds is a condition-dependent sd, a small model, and better direct load models.
- The weak side of tps is false shocks: 117, the most of all models.
- tps was added after the other four had been scored, on a reviewer's finding. It has no tuned parameter. The reviewer also tried cubic and linear
  radial kernels on these folds (RMSE 0.0242 and 0.0229), so the choice of this kernel is not blind.
- **Bar for the neural field:** beat tps, not only podgp, on both RMSE and shock score, with the aft score and the false count quoted beside them.
- POD + GP against linear: RMSE difference -0.0053, 95 % interval -0.0099 to -0.0018, but better in only 28 of 58 runs and with a higher MAE:
  it wins by avoiding large errors. Shock score difference +0.35 % chord (-0.05 to +0.69): no gain, possibly a loss.
- Interior (48 runs) and edge (10 runs) RMSE: podgp 0.0202 and 0.0267, tps 0.0211 and 0.0273, linear 0.0257 and 0.0318.
- Learning curve, RMSE at 15, 30, 45, 52 or 53 fitting runs (mean of three subsets): podgp 0.047, 0.029, 0.026, 0.0215; tps 0.044, 0.029, 0.026, 0.0223; linear 0.048, 0.034, 0.030, 0.027.
  At 15 runs the subset choice matters more than the model (podgp 0.038 to 0.060, tps 0.036 to 0.058). The shock score of podgp stops improving after 30 runs (2.36, 2.20, 2.33).
- Modes used: 9 to 12. More modes do not help: their coefficients cannot be predicted from (Mach, alpha).
- Leave-one-out with everything recomputed: 0.0212. The closed form on a basis that saw the run: 0.0166. That gap is the leakage.
- Calibration of podgp before recalibration: pointwise coverage 75, 92, 95, 97 % at nominal 50, 80, 90, 95 %. Too wide on average.
  Edge runs at nominal 90 %: 88 %. Whole field inside the 95 % band: 1 of 58 runs; inside the 90 % band: 0 of 58. Mean 90 % width 0.043, CRPS 0.0060.
- Loads, direct GP, cross-validated MAE: CL 0.00007, CD 0.35 counts, CMy 0.00009 (tps: 0.00021, 0.85 counts, 0.00026; linear: 0.0023, 4.0 counts, 0.0018). loads.csv is integrated by us and lacks
  tip-cap friction. CL from the predicted podgp field is off by 0.0013 (pressure part), so use the direct GP for loads.
- scikit-learn SVD + GPR on folds 3 and 6: RMSE 0.0314 and 0.0158, the same as podgp. scikit-learn CL error: 0.00007.

**Where POD + GP fails**: `fig_worst_section.png` (worst interior section by section RMSE, chosen by rule: run 030, M 0.791, alpha 4.05, eta 0.80). The CFD
has one shock at x/c 0.20. POD + GP gives three pressure rises at 0.06, 0.15 and 0.27, and the CFD leaves its 90 % band. Linear interpolation and tps fail the same way
(both 0.16 and 0.24). All three are weighted sums of training fields, so they cannot move a shock.

**Known problems**
- Gaussian bands are the wrong shape here: too wide over smooth areas, too narrow at shocks. One global factor cannot fix both.
- 169 of the 353 reference shocks (48 %) lie at x/c 0.05 to 0.10. They are steep nose recompressions with small position errors, and they dilute the total
  score. They are not a low-Mach effect: 118 of the 169 occur at Mach 0.75 or above, where 66 % of the runs are. Aft of 0.10, 180 of 184 do.
  Read the aft columns and `shock_by_station.csv`.
  At eta 0.99 podgp misses 14 of 57.
- **Project grid**: moving these CFD fields to the g2 faces (nearest point, before any surrogate) already loses 84 of 353 shocks and adds 70; g3 loses 72 and
  adds 5. On g2 the slope window is 1.5 cells, about 5 % chord. Scores on g2 data compare g2 with g2 and must not be set beside the table above.
- `leave_one_out()` picks nothing itself, but choosing K from its table would be slightly optimistic. The cv stage nests that choice.
- **Neural-field adapter and seeds**: `train_nf.Trained` ignores its `seed` argument and takes the member seeds from the config file, and evaluate.py does not hash
  that file. So `--seed` changes only its learning-curve subsets. For a spread over training seeds use one config and one `--runs` folder per seed.
- Fit times in `fits.csv` are wall times and change between runs. All else is deterministic for a given seed.
- Shock detection repeats the basic rule of `m6lab.post.shock_position`; m6lab returns one shock, this one returns and pairs all branches.

## Browser export (export.py, app/js/model.js, tools/node_parity.mjs, tests/sur/test_export.py)

**What exists**
- `export.py`: fits POD-GP and the loads on the training runs, computes out-of-fold predictions on the stored folds, calibrates the sd with
  `conformal.py`, writes `mesh.json`, `model.json`, `cases.csv`, `tunnel.csv`, `reference.json`. Fits are kept in `--work` and reused while code and data are unchanged.
  Fields of test and tunnel runs are never read (a test sets them to NaN).
- `app/js/model.js`: `loadModel`, `decodeArray`, `bytesFromBase64`. No dependencies. `predict().loads` is null if the dataset has no loads.csv.
- `app/data/`: until 24 December 2026 an export of the external dataset, as a stand-in. Since then the surrogate of the project's own sweep: `dataset` in `model.json` begins with
  "M6 Lab sweep". The files come from `surrogate/m6` (its README, "What comes out"). The selected model is the neural field, so they are written by `export_field.py`, not by `export.py`.
- **A page that reads this folder must show the label.** It does: a label with "dry run", "stand-in" or "external" puts a warning bar on the page (`origin` and `notice` in
  `app/js/panels/first.js`).

**Run (VM, ~/m6/repo, venv, PYTHONPATH=src, OMP_NUM_THREADS=2, through the queue; 40 s for the external set)**
```
python -m m6sur.export ~/m6/data/<dataset> --out OUT --work WORK --label "text for dataset in model.json" --tunnel data/exp/agard_ar138_m6.csv --extra-reference 60
node tools/node_parity.mjs OUT                                # parity on reference.json and timing; exit 1 on failure
node tools/node_parity.mjs OUT WORK/reference_extra.json      # the same on 60 random conditions
python -m pytest -q tests/sur/test_export.py                  # 16 passed, 4 s; runs Node if it is installed
```
`--tunnel` also takes the NASA TMR files case_2308.dat and case_2565.dat. `app/data/tunnel.csv` holds all 30 tests of `data/exp/agard_ar138_m6.csv`. Copy OUT to `app/data/`.

**Choices**
- Thinning (only above 60,000 vertices, needs `grid_index`): 120 of 300 spanwise lines kept, all 499 chordwise points kept, no point moved. Every line next to a
  station and every line outboard of eta 0.99 stays. Larger surfaces without `grid_index` are refused.
- Face data: mean and modes averaged to vertices by area; the truncation term averaged as a variance. Station curves on face data are therefore smoothed by about one cell.
- Normals and winding are turned into the fluid, whatever the patch orientation. Points on z = 0 belong to both sides of a station.
- `tunnel.csv` x_c is on the chord of the mesh station: physical tap position / mesh chord. External wing: unchanged (1e-8). Project wing: up to 0.0056 smaller than X/L.
  Rows with status low_confidence get that word in `flag`, because SPEC 8.4 has no status column.
- `cases.csv`: `status` is empty for the external set (its files give no convergence status). Error values are given for training runs only (out of fold).

**Measured: external set, 58 training runs, 11 modes** (job sur_exp_sd1, 24 December; `~/m6/runs/sur_export/ext_immordino/work/export_report.json`)

| Quantity | Value |
|---|---|
| Vertices, triangles | 59,880 and 118,762 (dataset: 149,700 nodes) |
| Thinning error in Cp at the stations, 58 runs | 6e-17 (same cuts as the full mesh) |
| Thinning error between kept lines: RMS, worst run RMS, largest | 0.0013, 0.0032, 0.40 |
| Largest share of area above 0.02 in one run | 0.57 % |
| int16 modes, 499 conditions: largest dCp, relative change of sd | 4.0e-5, 2.3e-4 (so int16 is used) |
| Parity, 7 reference conditions: Cp, sd, loads sd | 4.3e-5, 2.5e-4 relative, 1.8e-8 relative |
| Parity, 60 random conditions, some outside the envelope | 4.2e-5, 2.1e-4 relative, 2.5e-8 relative |
| `sd` against the error, 58 held-out runs, by area: RMS of `sd`, RMS error | 0.0086, 0.0215: a factor of 2.5 |
| Squared error that lies outside ± 2 `sd` (11 % of the area) | 92 % |
| Held-out coverage, average and worst run: ± 1 `sd`; ± 2 `sd` | 69 %, 26 %; **88 %, 53 %** |
| The same for the 90 % band (2.42 `sd`); for the 95 % band (4.10 `sd`) | 91 %, 61 %; 97 %, 79 % |
| Loads CL, CD, CMy: RMS of error / `sd` (`tests/sur_verify/verify_export_c.py numbers`) | 1.02, 1.25, 1.02 |
| predict(), Node v26.15.1 on the VM | median 0.50 ms (0.7 ms slowest); loadModel 4 ms |
| model.json, mesh.json | 2.67 MB, 2.47 MB (gzip 1.97 and 1.36 MB) |
| reference.json, tunnel.csv, cases.csv | 4.47 MB (self-test only), 26 kB, 6 kB |

- Cross-validation from this code: RMSE 0.02150, shock score 2.33, missed 35, false 92. Same as the podgp row of the evaluation table.
- `node app/dev/test.mjs real` of the web app: 16 of 16 passed with these files.
- Rehearsal on project faces (job sur_exp_chk1): external fields moved to g2 (3,840 faces, OpenFOAM patch). Works unchanged; parity 3.7e-5,
  model.json 0.43 MB, predict 0.1 ms. It tests the format only; its error numbers are not results.

**Known problems**
- **`sd` is the half-width of a 68 % band. It is not the RMS error, and ± 2 `sd` is not 95 %** (numbers in the table). The calibration counts area, and a small part of the area
  holds most of the squared error, so `sd_factor` is only 0.37. On a page call it "68 % half-width", not "standard deviation", and state the coverage of the band that is drawn.
  The page draws the band for 90 % and names it so (`bandOf` in `app/js/physics.js`).
  `info.notes` says this in words. `info.cv` has the numbers: `cp_sd_rms`, `cp_rmse`, `sq_error_share_outside_2sd`, `coverage_2sd`, `coverage_2sd_worst_run`, `band_coverage`.
  Another level: multiply `sd` by `info.calibration.pointwise[level] / info.calibration.sd_factor`. No multiple describes whole fields: the 95 % whole-field factor is 87 `sd`.
- Test 2308 (M 0.8395) lies outside the training envelope of the external set (`inside` false), and so does test 2565. The app starts at 2308. Both lie inside the envelope of the project's own sweep.
- The Cp error of 0.40 from thinning is a single worst point between stations. The renderer shows it; the station plots do not.
- Outside the envelope the sd is not calibrated, and the GP mean returns to the training mean far away.
- Not tested: a phone, parity inside a browser (Node only), a dataset with more than 60,000 unstructured vertices. agard_ar138_m6.csv went through the exporter in the
  trial run of `surrogate/m6` on 24 December (8,130 rows, 30 tests).
- `cfd.json` (optional file the app asks for) is not written by `export.py`. For the project's own sweep `surrogate/m6/pipeline.py` writes it.

## Neural field, training script, calibration (nfield.py, train_nf.py, conformal.py)

**Training on a dataset folder: the command line is fixed since 24 December, `surrogate/m6/pipeline.py` calls it**
```
python -m m6sur.train_nf CONFIG.json --procs 4                      # all folds x seeds, to the end; one process per core
python -m m6sur.train_nf CONFIG.json --procs 2 --max-seconds 540    # the same in pieces: repeat while the exit code is 3
tools/vm q sur_nf_NAME 2 '. ~/m6/venv/bin/activate; cd ~/m6/repo; PYTHONPATH=src python -m m6sur.train_nf CONFIG.json --procs 2 --max-seconds 540'
```
Exit code 0 = `ALL DONE`, 3 = members left, anything else = error. Further options: `--folds`, `--seeds`, `--out`, `--threads`, `--set key=value`.
Queue jobs start without the Python environment: without the `activate` part a job ends at `import torch`.

For the project's own dataset (`surrogate/m6/pipeline.py` does all of this; by hand):
1. Folder in the format of SPEC 8.3 whose training rows have a fold. `own_dataset.py public` writes the folds itself. For any other folder
   call `Dataset(folder).assign_splits(n_test=0, n_folds=10)` once, before any model is fitted. Hidden runs do not belong in the folder.
2. Copy `surrogate/ext_immordino_nf/project_g2.json`, set `dataset` and `out`. Use a new `out` for every dataset version: a finished member
   that was trained on other runs, fields or settings stops the script with an error.
3. Train with one of the commands above. The result is `<out>/ensemble/`: three networks trained on all training runs (fold -1).
4. Compare with the other models on the same folds. `Trained` looks the members up by a hash of settings, runs and fields and never trains:
   `M6_NF_CONFIG=CONFIG.json python -m m6sur.evaluate DATASET --stages cv --models nearest,idw,linear,tps,podgp,nfield=m6sur.train_nf:Trained --runs NEW_RUNS_FOLDER --out OUT`
5. Calibrate from the out-of-fold fields of step 4 (same command for podgp):
   `python -m m6sur.conformal DATASET NEW_RUNS_FOLDER/<dataset folder name>/nfield --out calibration_nfield.json`
   The file also says what the band holds on the steepest 5 % of the area and near shocks (`leave_one_out`). Quote that beside the average.
6. ONNX: `e = NeuralFieldEnsemble().load(OUT/"ensemble"); export_onnx(e, "nfield.onnx"); check_onnx(e, "nfield.onnx", X)`.

**Recommended settings for grid g2** (`project_g2.json`): width 128, 4 layers, 64 Fourier frequencies, sigma 0.5, beta 0, 4096 points per run and
epoch, batch 1024, 64 epochs, learning rate 0.003, mirrored data, 3 seeds. 67,201 parameters. 40 runs, 10 folds x 3 seeds, final models and
learning curve: 0.55 core hours, about 17 minutes on 2 cores (two or three 10-minute jobs), about 9 minutes on 4 cores (estimated from the measured time per epoch).

**Time per epoch** (machine 1; one core unless stated; 4096 points per run)

| Case | Runs | Batch | Width 128 | Width 256 |
|---|---|---|---|---|
| external set, 149,700 points | 52 | 8192 | 1.09 s; 0.61 s on 2 cores | 1.81 s on 2 cores |
| external set | 47 | 2048 | 0.99 s | 2.91 s |
| g2 faces, 3,840 points | 36 | 1024 | 0.80 to 0.83 s | 2.4 to 2.7 s |

Two processes with one thread each do about 1.1 times the work of one process with two threads. Batch 2048, 4096, 16384: 0.66, 0.58, 0.69 s on 2 cores.

**Tuning on the external set** (`results/tuning.csv`, made by `tuning_report.py`). Fitted without folds 0 and 1 (47 runs), scored on fold 1 (5 runs, 42 shocks), so
fold 0 is untouched. A missed shock counts 10 % chord.

| Model | RMSE of Cp, seeds 0; 1 | Shock score, % chord | Missed |
|---|---|---|---|
| sigma 1, beta 0, 480 epochs | 0.0102; 0.0117 | 2.71; 2.25 | 10; 7 |
| sigma 1, beta 2, 480 epochs | 0.0128; 0.0133 | 1.92; 2.26 | 6; 7 |
| sigma 0.5 / sigma 2, beta 0, 480 epochs | 0.0094 / 0.0161 | 2.31 / 2.33 | 9 / 8 |
| no mirrored data, 480 epochs | 0.0109 | 2.42 | 9 |
| width 256, 160 epochs (same time) / 480 epochs | 0.0097 / 0.0152 | 3.05 / 2.30 | 12 / 8 |
| POD + GP / thin-plate spline | 0.0263 / 0.0260 | 2.45 / 1.51 | 5 / 2 |

- **Fourier scale matters above 1** (170 epochs, means of two seeds): sigma 2 gives 0.0162 against 0.0138 for sigma 1 (beta 0), sigma 4 gives 0.0204 against 0.0148
  (beta 2). Between 0.5 and 1 the difference is about as large as between two seeds.
- **Gradient weight (beta 2) does not pay**: RMSE higher, no measurable gain at shocks. The g2 test below confirms it on 40 runs.
- All misses of the networks but one lie at eta 0.90 to 0.99. In the network examined closely (10 misses) the fine mesh has two or three pressure rises within 2 to 5 % chord there. On those stations
  the networks score worse than the spline (3.2 to 5.4 against 1.9 % chord), inboard better (0.1 to 0.9 against 1.0). A fine mesh would need more there.

**Rehearsal at the project's size**: external fields on the g2 faces, 40 training runs in 10 folds, 18 held out (`make_rehearsal.py`). Not our CFD.

| | Networks | POD + GP | Thin-plate spline |
|---|---|---|---|
| Cross-validation, 40 runs: RMSE of Cp | **0.0142** (one seed) | 0.0274 | 0.0270 |
| of these 32 interior / 8 hull runs | 0.0111 / 0.0229 | 0.0235 / 0.0393 | 0.0236 / 0.0379 |
| shock score, % chord; missed of 229; false | **0.63**; 6; 4 | 1.58; 14; 35 | 1.19; 6; 22 |
| 18 held-out runs: RMSE of Cp | **0.0131** (mean of the 10 fold networks) | 0.0223 | 0.0236 |
| shock score, % chord; missed of 105; false | **0.62**; 3; 3 | 0.96; 2; 14 | 0.91; 3; 11 |

- Ratio of RMSE to POD + GP: 0.52 (95 % bootstrap interval 0.46 to 0.57) in cross-validation, 0.59 (0.49 to 0.70) on the held-out runs. Shock score lower by 0.95
  (0.60 to 1.30) and 0.33 (0.07 to 0.64) % chord. Against the spline the shock gain on the held-out runs is within noise (-0.29, interval -0.83 to +0.19).
- Without the runs that the tuning had scored: 0.0144 against 0.0274 (36 runs) and 0.0130 against 0.0207 (17 runs).
- Beta 2: RMSE 7 % higher, worse in 39 of 40 runs, same shock score. 300 instead of 64 epochs: only fold 0 finished, see `TRAINING_PLAN.md`.
- **Outside the hull a network can look right and be wrong**: in run 042 (Mach 0.829, alpha 4.28) the shock is sharp but 1 to 3 % chord too far upstream at six of
  the seven stations. POD + GP is worse there (0.084 against 0.047 RMSE), but its staircase is at least visible. The app must keep its hull warning.

**Calibration** (`results/calibration.csv`, `results/g2_heldout.csv`). Factors come from out-of-fold residuals, one unit = one simulation. Say "empirical coverage on held-out
runs", with counts, and never "guaranteed": the bounds in the header of conformal.py need exchangeable runs, and a designed sweep is not that.

| 18 held-out runs, nominal 90 % | Covered area, mean (worst run) | Mean width in Cp | Runs inside at every point | Width of that band |
|---|---|---|---|---|
| Networks (one seed, constant width) | 93.5 % (77 %) | 0.023 | 17 of 18 | 1.13 |
| POD + GP | 95.4 % (73 %) | 0.037 | 17 of 18 | 0.49 |
| Thin-plate spline | 92.9 % (65 %) | 0.025 | 17 of 18 | 0.55 |

**The band does not hold at shocks.** The same 90 % band where the pressure of the CFD changes fastest, mean over runs. First value: training runs out of fold, each
judged by the factors of the others. Second value: the 18 held-out runs.

| | Wing area | Steepest 5 % of the area | Near shocks (worst run) | RMS error; half-width there (held out) | Factor needed there |
|---|---|---|---|---|---|
| Networks, one seed, 64 epochs | 92 %, 93 % | 64 %, 68 % | **34 % (3 %), 34 % (19 %)** | 0.051; 0.012 | 12.0 times |
| Networks, three seeds, 12 epochs (dry run, its own 18 stand-in runs) | 92 %, 93 % | 75 %, 74 % | **37 % (14 %), 41 % (20 %)** | 0.072; 0.046 | 4.6 times |
| POD + GP | 92 %, 95 % | 80 %, 86 % | **65 % (16 %), 68 % (31 %)** | 0.084; 0.072 | 5.4 times |
| Thin-plate spline | 92 %, 93 % | 84 %, 87 % | **56 % (17 %), 63 % (19 %)** | 0.082; 0.053 | 4.9 times |
| POD + GP / spline on the external mesh, 58 runs out of fold | 91 % / 91 % | 71 % / 84 % | **50 % (22 %) / 39 % (12 %)** | | 4.0 / 6.5 times |

Made by `heldout_report.py`, `m6sur.conformal` and `calibration_table.py`; all commands are in `~/m6/runs/sur_nf/scratch/remeasure.sh` on machine 1 (stages g2, dry, ext podgp, ext tps, table).

- "Near shocks" = within 0.05 chord of a shock of the CFD behind 10 % chord, on the upper-side curves of the seven stations: what the reader of a section plot sees. Only 14 of the
  40, 6 of the 18 and 26 of the 58 runs have such a shock. The steepest 5 % of the area is 96 % nose on the g2 faces, so that number alone hides the shocks.
- Reason: at a shock the error grows more than the band. The one-seed networks have the same width everywhere; the band of POD + GP is about 4 times wider there than on average
  (half-width 0.072 against 0.019), which is not enough. 95 % of the squared error of the one-seed networks lies outside their 90 % band (POD + GP 81 %, spline 94 %; held-out runs).
- The band itself is unchanged: `surrogate/m6/RULES.md` section 6 fixes it, and the alternatives do not reach 90 % for every model (18 held-out runs, only 6 with a shock;
  `~/m6/runs/sur_nf/scratch/shock_band_options.py` on machine 1). In the order of the table: own factor within 0.05 chord of the *predicted* shocks 85, 69, 89, 91 % near the shocks of the CFD,
  with half-widths of 0.14, 0.21, 0.39, 0.26 in Cp; scale that grows with the predicted slope (times 0.02 chord) 85, 68, 77, 68 %, with the whole band 2.1 to 3.0 times as wide.
- In code: `places = conformal.SteepPlaces(ds)`, then `coverage(.., cal, places, X)`; `leave_one_out_coverage` and `calibrate` take `places=places, X=X`. New keys per level: `steep_coverage`,
  `shock_coverage`, their worst runs, `shock_runs`, `sq_error_outside`; in the calibration `factor_at_places`. Without `places` every old number stays the same to the last bit.
- **Page, export and model card show this since 24 December 2026, 08:09 UTC** (`surrogate/m6/RULES.md`, "Changes"): two columns in the card, one sentence in `info.notes` and one under
  the section plots. The change is kept as `surrogate/ext_immordino_nf/steep_band.patch`. It is applied already: do not apply it again. Tested before in a copy on machine 1: `tests/sur` 146 passed; after a last change of
  two lines in make_cards.py `test_export.py` and `test_own_dataset.py` 64 passed; `app/dev/test.mjs` 34 of 34, as without the patch. Trial export of the stand-in: the band on the page (± 2 `sd`) holds 88 % of the surface and 44 % near shocks. For the hidden set the value near shocks is given only for all runs together and only if two or more
  have a shock. The change adds two reported numbers; bands and selection stay as they were.

Other findings:
- The pointwise band holds as an average over the wing, not in every run, and the largest errors of a run lie far outside it: the factor for whole fields is 49 times the
  pointwise one for the networks, 13 times for POD + GP. Bands for whole fields are therefore too wide to be useful: say so instead of drawing them.
- External set, 58 runs, each judged by the factors of the others: the 90 % band covers 91.5 % (worst run 61 %) for POD + GP and 91.4 % (51 %) for the spline.
- Raw spreads need the factor: POD + GP 0.44 (0.37 on the external set), spline 0.19 (0.15), three seeds at 12 epochs 0.88 for the 68 % band.
- Three seeds instead of a constant width: 90 % band 0.038 instead of 0.049 wide, whole field 1.22 instead of 1.84 (dry run of the pipeline, 12 epochs, 18 stand-in runs).
- The spread of all fold members together is of another kind than the calibrated spread between seeds. Measured, the difference was small (0.0056 against 0.0061; 90 % coverage 0.931 against 0.934).
  Near shocks it is not small: with one seed the spread of the ten fold networks holds 81 % there (worst run 62 %, 6 runs) instead of 34 %, but no factor was calibrated for that spread.

**Checks**: 26 tests in 10 s (`tests/sur/test_nfield.py`, `tests/sur/test_conformal.py`). ONNX against PyTorch for 10 trained networks, 18 conditions, 3,840 points: largest difference 3.8e-7 in the
mean, 3.0e-7 in the sd; 2.7 MB, 36 ms per condition on one core. torch 2.16.0, onnx 1.24.0, onnxruntime 1.32.0, numpy 2.5.5, Python 3.12.

Small tables are in `surrogate/ext_immordino_nf/results/`; everything else is on machine 1 in `~/m6/runs/sur_nf/` (tune, reh, cal, time).

**Known problems**
- The bands do not hold at shocks (table above). Page, export and model card say so.
- Not measured: three seeds at 64 epochs. The two jobs for it stopped at `import torch` (missing `activate`), and the job limit was used up. Commands: `TRAINING_PLAN.md`, section 4.
- Until 24 December 04:06 IST a member could not be resumed if `eval_every` was set (numpy numbers in the checkpoint). Fixed, with a test.
- evaluate.py does not see the network settings: use a new `--runs` folder for every config.
- The learning-curve stage of evaluate.py works with networks only if `M6_NF_TRAIN=1`, and then trains inside the call. Expensive on the external set.
- `~/m6/runs/sur_nf/reh/{a_long,c_long}/f1_s0`, `f2_s0` are unfinished (job limit). Jobs used the code copies `~/m6/runs/sur_nf/code_1` and `code_2`.

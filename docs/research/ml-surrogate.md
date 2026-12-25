# ML surrogate for M6 surface pressure: research notes

Checked 2026-12-23. Confidence tags: [H] read in the source, [M] read only in part or inferred across sources, [L] weak.
"Estimate" means our own arithmetic, not a measurement and not a citation.

## 1. Bottom line

Regime: one fixed wing, 2 inputs (Mach, alpha), 40-100 runs, 10k-50k surface points.

| Role | Model | Why |
|---|---|---|
| Controls | k-nearest-neighbour and linear interpolation in (M, alpha) | Beat POD in two ONERA studies; any claim is weak without them |
| Baseline | POD + Gaussian process on modal coefficients; separate GPs for CL, CD, CM | Exact leave-one-out is cheap, gives a posterior, runs in milliseconds in plain JS |
| Main | Small conditional neural field (Fourier features on x,y,z + normals + M, alpha), K-fold ensemble | Same family won the closest public benchmark; best evidence at about 100 runs |
| Optional | Two-fidelity version of the baseline (inviscid to RANS), then of the main model | Only if it beats the single-fidelity model at equal compute cost |

Selection rule, to be written down before the test set is opened: ship the neural field as the headline only if it beats
POD-GP on shock-location error and field error under the same cross-validation folds. Otherwise ship POD-GP and report the negative result.
The published evidence is mixed, so the winner on our data is not known in advance.

## 2. Closest published evidence

### 2.1 ONERA CRM wall-distribution challenge (nearest benchmark)
- 468 RANS-SA runs, 13 Mach numbers x 12 angles x 3 stagnation pressures, 260,774 wall points; 312 train / 156 test. [H] https://arxiv.org/html/2505.06265v1
  (The winners' paper says 146 test cases; 468 - 312 = 156, so 146 looks like a typo.)
- Organiser baselines, R2 on Cp: POD+RBF 0.919, input-space kNN 0.954, pointwise MLP 0.974, Isomap+RBF 0.973, global MLP 0.972. POD+RBF was the worst of seven on overall R2. [H] same URL
- The best organiser model scored well and still **missed the upper-surface shock** at M 0.82, alpha 3. R2 alone is not evidence of shock fidelity. [H] same URL
- Winner (Cenaero): ensemble of 20 conditional neural fields; each an MLP 5 x 700, about 2.15M parameters, 128 Gaussian Fourier frequencies, sigma^2 = 1; Cp R2 0.983. [H] https://arxiv.org/html/2609.17160
- Ablation (total score, max 10): plain MLP 7.80; + Fourier features 8.34; + width 8.45; + relative squared loss 8.58; + 7-seed ensemble 8.65; + K-fold ensemble 8.81. The first network was 5 x 128, about 67k parameters. [H] same URL
- FluidFlow (flow matching, 81M parameters) on the same split: R2 0.965 against 0.973 for the neural-field ensemble. [H] same URL; original https://arxiv.org/html/2604.08586
- Data DOI 10.57745/K1UK6Z. DataCite resolves; the repository itself returned HTTP 503 (maintenance) on 2026-12-23, so **licence and file format are not checked**. https://api.datacite.org/dois/10.57745/K1UK6Z

### 2.2 Same input space as ours: XRF1 wing, Mach x alpha
- ONERA (Lippi and Peter, ECCOMAS 2024): 408 train, 18 test, 112,926 points. R2: pointwise MLP (3 layers, 50-60 neurons) 0.923; Isomap 0.876; global MLP 0.872; kNN 0.865; VAE 0.864; AE 0.861; POD 0.845. RBF and GP gave equivalent POD results. [H] https://scipedia.com/wd/images/0/06/Draft_Sanchez_Pinedo_955958172pap_879.pdf
  Caveat: they tuned hyperparameters on the test set and say so.
- Nieto-Centenero et al.: 435 runs, 49,574 nodes; trained on only **65** high-fidelity runs, R2 0.965, MAE 0.046. The "low fidelity" was a filtered copy of the high-fidelity data, and it is an input at inference. So this is not evidence for real Euler-to-RANS transfer. [H] https://arxiv.org/html/2512.13069

### 2.3 Other small-sample results
- DLR benchmark case 4 (CRM, 6 inputs, 105 train / 44 test, 454,404 points): POD + thin-plate RBF gives R2 0.933, RMSE 0.0826, and degrades badly once shocks appear. [H] https://rotorcraft.arc.nasa.gov/Publications/files/bekemeyer_etal_2025.pdf
- MARIO neural field on the same CRM data family, about 100 training runs: Cp MSE 0.76e-3 (POD RMSE squared is about 6.8e-3), CL error 3.1% on average and under 0.5% inside the training range; it still misplaces the shock at the envelope corner. Splits differ, so do not quote a ratio. 4 h on one GPU. [H/M] https://arxiv.org/html/2505.14704
- **Counter-evidence to "graph networks need big data"**: DLR, CRM-NLF, 4 inputs, 10-80 runs. The GNN reached R2 0.99 on integrated CL and CD at about 50 runs, POD-interpolation at 60-70, scalar GP at 70-80. But MC-dropout variance of the GNN was "high and erratic" in their words when used alone. [H] https://arxiv.org/html/2601.21832
- ML4CFD (NeurIPS 2024, 2D airfoils, 103 training samples, over 240 teams): the winner was mesh morphing + PCA + Gaussian process, ahead of a graph network and a neural field. [H] https://arxiv.org/html/2506.08516
- RAE2822 airfoil study: CNN and graph CNN beat POD+GP even for small training sets because POD cannot rebuild shocks (abstract only). [M] https://doi.org/10.1016/j.compfluid.2022.105759
- GNN scaling (delta wings, geometry varies): 80 snapshots or fewer is a "small data region" where the model only guesses; the power law starts after that. [H] https://arxiv.org/html/2512.20941

## 3. Options compared for our regime

| Method | Verdict | Reason |
|---|---|---|
| POD + GP / RBF | **Use as baseline** | Every prediction is a weighted sum of snapshots, so a shock between two runs becomes a staircase or smear. Cheap, transparent, with a posterior |
| Isomap + interpolation | Optional extra row | Did better than POD in both ONERA studies; back-mapping is still a mix of neighbours |
| Registration / optimal transport | Stretch experiment only | See below |
| Conditional neural field | **Main** | Works per point, so 60 runs x 20k points constrain a small network. The number of independent *conditions* is still 60, which is where overfitting shows |
| DeepONet / POD-DeepONet | Skip | With a scalar 2-vector input and a fixed mesh, the output is still a linear combination of learned modes: POD-like shock limit, more tuning. Our inference, not a cited result |
| MeshGraphNets | Skip as main | Message passing pays off when geometry changes; heavy in a browser. Not hopeless on data (section 2.3) |
| Transolver, GNOT, UPT, AB-UPT, GeoTransolver | **Overkill** | Built for varying geometry. Published wing training sets are 1,698 (SHIFT-Wing) to about 30,000 runs |
| Fine-tuning a pretrained wing transformer | Skip, mention as future work | AeroTransformer shows large gains, but fine-tunes with about 450 samples and on structured kinked wings: https://arxiv.org/html/2604.18062 |
| Diffusion / flow matching | **Overkill** | Our steady RANS map is deterministic, so there is no output distribution to learn; lost to a plain neural field on the CRM benchmark |
| VAE / autoencoder + GP | Skip | Below kNN in the ONERA XRF1 study; more knobs |

GNOT and UPT were judged by family only; no small-data result was found for either.

### Shock-aware reduced models
- Labatut, Chapelier, Iollo, Taddei (Jan 2026) applied registration + convex displacement interpolation to the **ONERA M6** itself: RANS-SA, M 0.84, Re 14.6e6, alpha 3.06 to 5.1. It moves the shock where plain interpolation mixes two shocks. [H] https://arxiv.org/html/2601.22712
- Their own conclusion for the M6: accuracy depends strongly on the shock sensor. Synthetic snapshots gave "only a modest improvement". It used two snapshots and one parameter. [H] same URL
- The M6 lambda shock changes topology (two branches merge). A smooth one-to-one warp cannot create or remove a branch, so do not promise this. Our inference. [M]
- Cheap variant worth a day at most: monotone chordwise warp per span station aligned on the detected main shock, then POD-GP on warped fields and on the warp.

## 4. Recommended line-up in detail

### 4.1 Baseline: POD-GP
- Subtract the mean; area-weight the inner product; SVD through the n x n Gram matrix.
- Keep modes by leave-one-out error, not by a fixed energy cut. The 99% rule kept 261 of 312 modes in the ONERA study.
- One GP per retained coefficient: Matern-5/2, one length scale per input, nugget, inputs scaled to [0,1].
- Recompute the POD basis inside each fold. Reusing a basis that saw the held-out run is leakage.
- Pointwise variance = sum over modes of phi_k(x)^2 s_k^2, plus a truncation term from cross-validation.
- Training: seconds to a few minutes on 8 cores (estimate).

### 4.2 Main: small conditional neural field ensemble
- Input: 64 Fourier frequencies on (x/c, y/b, z/c), normals, M, alpha. Start at 4 x 128 (about 70k parameters); try 4 x 256 (about 270k). Do not start from the 2.15M winner: that used 312 runs and an A100.
- Tune frequency scale and weight decay in inner folds only. Too high a frequency scale invents ripples.
- Loss: squared Cp error with area weights, plus a mild weight on high chordwise gradient. Avoid a pure relative loss on Cp, which crosses zero.
- Subsample points each epoch; Aero-Nef reports that dynamic subsampling works for neural fields: https://arxiv.org/html/2407.19916
- Ensemble: 5 folds x 3 seeds = 15 networks; ship 5.
- Cost (estimate): work per point is about 6 x parameters floating-point operations. 60 runs x 20k points x 0.42 MFLOP = 0.5 TFLOP per epoch. At an assumed 100-300 GFLOP/s on 8 cores that is 2-5 s per epoch, 10-25 min for 300 epochs, 2.5-6 h for 15 networks. 4 x 256 costs about 4 times more unless points are subsampled 4:1. **Time one epoch before scheduling.** This competes with CFD for the same instance.

### 4.3 Integrated loads
- Train GPs directly on CL, CD, CM. Also integrate the predicted Cp and report the gap to the direct GP as a consistency check.
- Cp alone gives pressure loads only. Drag also needs skin friction, so never present integrated Cp as total CD.
- State drag error next to the grid-convergence uncertainty. A surrogate error below the CFD numerical uncertainty is not a meaningful gain.

### 4.4 Optional: two fidelities
- Start with Kennedy-O'Hagan / AR1 on coefficients: y_RANS(p) = rho * y_Euler(p) + delta(p), using one POD basis for both levels. For the network, feed the inviscid Cp at the point as an extra input (the NARGP idea).
- Known risk: inviscid shocks sit further aft and are stronger than RANS shocks, so the residual has a sharp +/- pair at the shock. An additive correction can be harder to learn than the field itself. [M, standard aerodynamics, not sourced here]
- NARGP limits: levels are trained separately, and prediction needs the low-fidelity value: https://arxiv.org/html/2404.11965 . That study found multi-fidelity GPs beat single-fidelity ones, but on non-aerodynamic cases.
- Wing evidence: MF-BayNet (panel method + coarse RANS + 7 fine RANS runs) had 4.9% total error against 7.6% for co-kriging, on scalar loads only: https://arxiv.org/html/2407.05684
- M6 precedent: a small network fused CFD with AGARD pressures and generalised better than experiment-only training: https://arxiv.org/html/2109.12966
- Accept only if it beats single-fidelity trained on (RANS runs + the RANS runs the Euler budget would have bought). Measure our own Euler:RANS cost ratio first.

## 5. Uncertainty

- **Report three things**: sharpness (band width), coverage, and a proper score (CRPS for each point and each load, area-averaged). CRPS is strictly proper: Gneiting and Raftery 2007, https://doi.org/10.1198/016214506000001437 (title confirmed through Crossref; publisher page returned 403).
- Ensemble spread and GP variance are uncalibrated scales. Conformalise them.
- Sample-size floor for split conformal: a finite band needs ceil((n_cal+1)(1-a)) <= n_cal (https://arxiv.org/html/2606.08654). So **9 calibration runs minimum for 90%, 19 for 95%**. The unit is the simulation, not the mesh point.
- With about 60 runs do not spend 20 on calibration. Use jackknife+ or CV+ (https://arxiv.org/abs/1905.02928). The worst-case guarantee is 1-2a, not 1-a: a nominal 90% band is guaranteed 80%.
- Pointwise and whole-field coverage are different claims. On the XRF1 wing, a band with 95% pointwise coverage contained the entire field in only 5% of test cases (https://arxiv.org/html/2512.13069). Report both.
- Whole-field band: score = max over points of |error| / scale(x), then conformal quantile.
- **Exchangeability caveat**: a Sobol, grid or hand-placed design is not an i.i.d. sample, and wind-tunnel conditions are chosen points. The formal guarantee therefore does not strictly apply. Say "empirical coverage on held-out runs", never "guaranteed".
- With 12 test runs, a coverage estimate near 90% has a standard error of about 9 points. Show the count, not just a percentage.
- These bands cover surrogate error against our CFD. They do **not** cover turbulence-model, mesh or wind-tunnel error. Label them so in the app.
- Deep ensembles can be badly calibrated with little data: https://arxiv.org/abs/2007.08792 [M, abstract]

## 6. Evaluation protocol

1. Split by simulation, never by point. Random point splits leak the answer.
2. Design: about 60 training runs (space-filling plus envelope corners, denser where shocks form) and 12 independent test runs placed before training.
3. Outer validation: exact leave-one-out for POD-GP; 10-fold for networks, on the **same** folds for the comparison. Tuning stays in inner folds.
4. Report interior and hull-edge runs separately; edge folds are extrapolation.
5. Wind-tunnel conditions: hold those CFD runs out of training. Report three gaps: surrogate vs CFD, CFD vs experiment, surrogate vs experiment. The last cannot support a claim that the surrogate is better than the CFD.
6. Learning curve at 15, 30, 45, 60 runs for every model. This is the most useful figure for the target reader.
7. Seeds: at least 3; report spread.

Metrics
- Field: area-weighted RMSE and MAE of Cp, R2, worst-case run. Avoid MAPE.
- Shock: x/c of the steepest compression on the upper surface at the experimental span stations, error in % chord; plus the pressure jump. Track both lambda branches where present. Count missed and false shocks separately. Errors below the local chordwise mesh spacing are not resolvable.
- Loads: CL, CM absolute error; CD in counts, next to the grid-convergence band.
- Calibration: pointwise and whole-field coverage, band width, CRPS, reliability plot.

Precedents: the CRM challenge's worst-case metric (section 2.1); normalised MAE by Cp range, because Cp passes through zero (https://arxiv.org/html/2609.04267); reported shock misplacement (https://arxiv.org/html/2505.14704). No standard shock-location metric was found, so define ours explicitly.

## 7. Browser delivery

onnxruntime-web, npm `latest` = **1.31.1** (https://registry.npmjs.org/-/package/onnxruntime-web/dist-tags). Sizes below were measured by downloading the 1.31.1 files from jsDelivr.

| File | Raw | gzip -9 |
|---|---|---|
| ort-wasm-simd-threaded.wasm (CPU) | 14.85 MB | 3.80 MB |
| ort-wasm-simd-threaded.asyncify.wasm (WebGPU build) | 28.75 MB | 7.10 MB |
| ort.wasm.min.js / ort.webgpu.min.js | 54 / 71 kB | 17 / 22 kB |

GitHub's v1.31.1 WebGPU operator list includes Gemm, MatMul, Sin, Cos, LeakyRelu, Gelu, Tanh, Concat: https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.1/js/web/docs/webgpu-operators.md

Timings **measured by us** on the authoring laptop (4 cores), in the app's Chromium pane, random weights, one thread, no cross-origin isolation. One session, so treat as order of magnitude.

| Model | Points | Plain JS | ORT WASM | ORT WebGPU |
|---|---|---|---|---|
| POD, 40 modes | 20,000 | 1.5 ms | - | - |
| POD, 60 modes | 50,000 | 6.4 ms | - | - |
| MLP 4 x 64 (70 inputs) | 20,000 | 0.90 s | - | - |
| MLP 4 x 128 (0.27 MB) | 20,000 | 3.6 s | 0.17 s | 0.10 s |
| MLP 4 x 256 (1.06 MB) | 20,000 | - | 0.54 s | 0.19 s |
| MLP 4 x 256 | 50,000 | - | 1.42 s | 0.47 s |

Consequences
- POD-GP is real-time in plain JS. Payload: 20k points x 40 modes = 3.2 MB float32, 1.6 MB int16. GP mean and variance for 60 runs are negligible.
- The neural field needs ONNX Runtime. A naive JS loop is about 20 times slower. A 5-member 4 x 128 ensemble at 20k points is roughly 0.5-0.9 s (5 x the single-model time).
- Interface: POD-GP drives the sliders; the neural-field ensemble runs in a worker 150 ms after the slider stops. Label which model is on screen.
- Alternative with no runtime download: precompute the ensemble mean and band on a fine (M, alpha) grid. 25 x 25 x 20k points at int8 = 12.5 MB per field. Interpolating between grid nodes brings back mild shock smearing, so test it.
- WASM threads need SharedArrayBuffer, hence COOP/COEP headers (https://web.dev/articles/coop-coep). Many static hosts do not let you set them. Budget for one thread.
- Export check: compare Python and browser outputs on all test runs, max |dCp| below 1e-4.

## 8. Public datasets and positioning

| Dataset | Content | Licence / access | Source |
|---|---|---|---|
| ONERA 468 CRM (2025-26) | 468 RANS, wing-body-pylon-nacelle, M/alpha/p_i | Not checked (site down) | doi 10.57745/K1UK6Z |
| Emmi-Wing (Nov 2025) | about 30,000 OpenFOAM v2506 rhoSimpleFoam runs, extruded NACA0012 wings, y+ 50-200 | CC-BY-NC-4.0; now under `mistralai/Emmi-Wing` (old name redirects) | https://arxiv.org/html/2511.21474 |
| SuperWing (Dec 2025) | 4,239 wings, 28,856 RANS runs (ADflow) | CC-BY-SA-4.0 | https://huggingface.co/datasets/yunplus/SuperWing |
| SHIFT-Wing (2025) | CRM variants; 1,698 runs used in papers, 2,300 in a later one | CC-BY-NC-4.0, manual gate | https://huggingface.co/datasets/luminary-shift/WING |
| AIAA AASM case 4 | 149 CRM RANS runs, 6 inputs | "AASM website"; link not found | bekemeyer_etal_2025.pdf |
| HiLiftAeroML (2026) | 1,800 high-lift CRM runs | CC-BY-4.0 (search result only) | https://arxiv.org/abs/2605.19565 |

Emmi-Wing matters: it is the same solver family as ours at 500 times the size. **Do not claim scale, novelty of architecture, or "first".**

Defensible claim: "a small, fully reproducible study on a wing with public wind-tunnel data, showing how accuracy, shock position and calibration change with the number of runs, against strong simple baselines."
An arXiv query for "ONERA M6" + surrogate returned one paper (https://arxiv.org/abs/2411.09367, shape-varying loads at fixed M 0.84). We found no public M6 Mach-alpha pressure sweep, but the search was not exhaustive.
Current work already corrects CFD surrogates with wind-tunnel data (2,300 runs + CRM pressure-sensitive paint): https://arxiv.org/html/2609.04267

Weak baselines are the field's known failing: 60 of 76 papers (79%) claiming a win over a numerical method used a weak one. https://arxiv.org/abs/2407.07218
Speed-up statements must therefore name the CFD cost, hardware, accuracy level **and** the cost of the training runs.

## 9. Reporting

- Croissant **1.1** (published 2026-01-29), conformsTo `http://mlcommons.org/croissant/1.1`: https://docs.mlcommons.org/croissant/docs/croissant-spec-1.1.html
- Croissant RAI vocabulary is still **1.0**, `http://mlcommons.org/croissant/RAI/1.0`: https://docs.mlcommons.org/croissant/docs/croissant-rai-spec.html
- Validator package `mlcroissant` 1.1.1 on PyPI.
- Datasheet for the dataset: https://arxiv.org/abs/1803.09010 . Must list failed and unconverged runs, residual levels, solver version, mesh hash.
- Model card: https://arxiv.org/abs/1810.03993 ; Hugging Face format is README.md + YAML metadata: https://huggingface.co/docs/hub/model-cards . Must state the (M, alpha) hull, fixed geometry, fixed Reynolds number, and "not for design or certification".
- REFORMS checklist (32 items, 8 sections; covers leakage): https://reforms.cs.princeton.edu/ . Best single fit here.
- NeurIPS paper checklist as a second pass: https://neurips.cc/public/guides/PaperChecklist

Package versions on PyPI today: torch 2.16.0, scikit-learn 1.10.0, onnx 1.24.0, smt 2.15.1, gpytorch 1.15.2, mlcroissant 1.1.1. Compatibility between them was not tested.

## 10. Not established

- Training times are estimates; nothing was trained.
- Whether 40-60 runs are enough for the neural field to beat POD-GP on the M6. The learning curve decides.
- Euler:RANS cost ratio on our mesh and whether Euler correlation holds beyond shock-induced separation.
- Licence of the ONERA CRM data; download link of the AASM set.

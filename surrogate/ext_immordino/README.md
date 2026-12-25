# Test of the surrogate code on a dataset of other authors

We started the surrogate before our own simulations existed, and tested its code on a published set of 70 simulations of the ONERA M6 wing. This folder holds the figures and tables made from this data by us. **The dataset itself is not here. No number here is a result about our own simulations;** those are in [surrogate/m6](../m6/MODEL_CARD.md).

## Source of the data

- **Dataset:** Gabriele Immordino, *Dataset for the paper "Steady-State Transonic Flowfield Prediction via Deep-Learning Framework"*, Zenodo, 2024, [doi:10.5281/zenodo.17104981](https://doi.org/10.5281/zenodo.17104981). We used the file `ONERA_M6.zip`.
- **Paper:** G. Immordino, A. Da Ronch and M. Righi, *Steady-State Transonic Flowfield Prediction via Deep-Learning Framework*, AIAA Journal 62(5), 1915-1931, 2024, [doi:10.2514/1.J063545](https://doi.org/10.2514/1.J063545).
- **Licence of the dataset:** Creative Commons Attribution 4.0 International, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Content:** steady RANS simulations with SU2 v7.2.1 and the turbulence model of Spalart and Allmaras, Mach 0.701 to 0.839, angle of attack 0.04 to 4.98 degrees.
- **Changes by us** (`src/m6sur/convert_immordino.py`): single precision, conditions in a table, surface mesh rebuilt from the order of the points. The loads CL, CD and CMy are integrated by us; the authors did not publish them.

Our figures and tables are under CC BY 4.0 as well, see [NOTICE.md](../../NOTICE.md). If you use them, cite the dataset and the paper too.

## What was compared

Five models: nearest run, inverse distance, linear interpolation, thin-plate spline, and POD with Gaussian processes (`podgp`). 58 of the 70 runs are split into 10 folds. Each run is predicted by a model that was fitted without its fold. We set the other 12 runs aside as a test set, and no table here contains them. "Edge" runs lie outside the range of Mach number and angle of attack (convex hull) that the other folds cover, "interior" runs inside.

What we learned and the known problems: [src/m6sur/NOTES.md](../../src/m6sur/NOTES.md), section "Controls, POD + GP, metrics, evaluation". The figures and tables were written by `python -m m6sur.evaluate` on 23 December 2026.

## Files

| File | Content |
|---|---|
| `summary.csv` | one row per model and group of runs (all, interior, edge): error of Cp, shock score, missed and false shocks, coverage of the error bands |
| `paired.csv` | difference between two models on the same runs, with a 95 % bootstrap interval |
| `runs.csv` | one row per model and run |
| `sections.csv` | one row per model, run and span station: error and shocks on the upper side |
| `shock_by_station.csv` | the shock score per model and span station |
| `loads.csv` | error of CL, CD and CMy, predicted directly and from the pressure field |
| `learning_curve.csv` | errors with 15, 30, 45 and all fitting runs, three random subsets each |
| `reliability.csv` | share of the wing area inside the error band, against the nominal level |
| `modes.csv` | `podgp`: error against the number of modes |
| `loo.csv` | `podgp`: error of each run when only this run is left out, and the value that is too small because the basis had seen the run |
| `fits.csv` | time for fitting and prediction, number of modes, hyperparameters |
| `fig_learning_curve.png` | error of Cp, shock score and false shocks against the number of fitting runs |
| `fig_reliability.png` | plot of `reliability.csv` |
| `fig_error_map.png` | error of each run in the plane of Mach number and angle of attack |
| `fig_modes.png` | plot of `modes.csv` |
| `fig_worst_section.png` | the section where `podgp` is worst. It also shows pressure curves of two runs of the dataset: run 030 and the nearest run |
| `check_independent.py` | cross-check with scikit-learn, and shock detection on our own grids. Needs the converted dataset |

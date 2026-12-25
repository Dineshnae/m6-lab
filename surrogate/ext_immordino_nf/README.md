# Tuning and rehearsal of the neural network on a dataset of other authors

The settings of the neural network (`src/m6sur/nfield.py`) were chosen on a published set of simulations of the ONERA M6 wing, before our own simulations were finished. This folder holds the settings, the scripts and the tables made from this data by us. **The dataset itself is not here. No number here is a result about our own simulations;** those are in [surrogate/m6](../m6/MODEL_CARD.md).

## Source of the data

- **Dataset:** Gabriele Immordino, *Dataset for the paper "Steady-State Transonic Flowfield Prediction via Deep-Learning Framework"*, Zenodo, 2024, [doi:10.5281/zenodo.17104981](https://doi.org/10.5281/zenodo.17104981), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Paper:** G. Immordino, A. Da Ronch and M. Righi, *Steady-State Transonic Flowfield Prediction via Deep-Learning Framework*, AIAA Journal 62(5), 1915-1931, 2024, [doi:10.2514/1.J063545](https://doi.org/10.2514/1.J063545).
- What we changed in the data and how the runs are split: [surrogate/ext_immordino/README.md](../ext_immordino/README.md).

Our tables are under CC BY 4.0 as well, our scripts under MIT, see [NOTICE.md](../../NOTICE.md). If you use the tables, cite the dataset and the paper too.

## Two steps

1. **Tuning** on the mesh of the dataset: networks fitted to 47 runs, scored on 5 others.
2. **Rehearsal** at the size of our own dataset: the pressures of 58 runs moved to the 3,840 wing faces of our grid g2, 40 runs for training and 18 held out.

Results and known problems: [src/m6sur/NOTES.md](../../src/m6sur/NOTES.md), section "Neural field, training script, calibration".

## Files

| File | Content |
|---|---|
| `TRAINING_PLAN.md` | the rule for choosing between the variants, written before the results; the outcome; what was not run |
| `project_g2.json` | the settings that came out of this. The surrogate in `surrogate/m6/` is trained with them |
| `base.json` | first settings, before the tuning |
| `tune.json`, `tune.sh`, `variants_1.txt` to `variants_4.txt` | tuning: common settings, the script that trains, the lists of variants |
| `collect.py` | prints a table of the finished networks |
| `tuning_report.py` | scores the networks of the tuning beside the simple models, writes `results/tuning.csv` |
| `make_rehearsal.py` | makes the dataset of the rehearsal |
| `g2_40.json`, `g2_40_full.json`, `rehearse.sh`, `members_1.txt` to `members_3.txt` | rehearsal: settings for one and for three random seeds, the script that trains, the lists of networks |
| `variants_report.py` | compares the variants run by run, writes `results/g2_variants_paired.csv` |
| `heldout_report.py` | scores the calibrated models on the 18 held-out runs, writes `results/g2_heldout.csv` and `results/g2_heldout_cvplus.csv` |
| `calibration_table.py` | writes `results/calibration.csv` |
| `steep_band.patch` | a change of 24 December 2026 that reports how much of the error band holds at steep places and near shocks. It is already applied: do not apply it again |
| `results/tuning.csv` | tuning: one row per network and simple model |
| `results/g2_cv_runs.csv`, `results/g2_cv_summary.csv` | rehearsal, cross-validation: one row per model and run, and the summary |
| `results/g2_variants_paired.csv` | rehearsal: differences between two models on the same runs, with 95 % bootstrap intervals |
| `results/g2_heldout.csv`, `results/g2_heldout_cvplus.csv` | rehearsal: errors and coverage on the 18 held-out runs, for two kinds of error band |
| `results/calibration.csv` | factors and coverage of the error bands: on the mesh of the dataset, in the rehearsal, and in a dry run of `surrogate/m6/pipeline.py` with the same data |

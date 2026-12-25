# Neural field: training plan

## 1. Rule for choosing between the g2 variants (written 24 December, 02:25 IST, before any g2 result existed)

Rehearsal set: external fields on the g2 faces, 40 training runs, 10 folds (`make_rehearsal.py`). Variants, one seed each:
`a` width 128, sigma 0.5, beta 0, batch 1024, 64 epochs; `b` = a with beta 2; `a_long` = a with 300 epochs (folds 0 to 2 only);
`c_long` = width 256, 100 epochs, about the same time as a_long (folds 0 to 2 only).

- `b` replaces `a` only if its shock score is lower with a 95 % bootstrap interval that excludes zero, and its RMSE is at most 5 % higher.
- Longer training is recommended if it lowers the RMSE by at least 5 % on the shared runs. Smaller differences are within the scatter of seeds.
- Width 256 is recommended only if it beats `a_long` by at least 5 % in RMSE without a higher shock score.
- The chosen short variant is then completed to 10 folds x 3 seeds plus 3 final members, calibrated, and judged on the 18 held-out runs.

The rule above is unchanged since it was written; at that time only the baselines had been scored on this set. Outcome, 24 December, 07:50 IST:

| Question | Result | Decision |
|---|---|---|
| `b` (gradient weight 2) or `a` | all 40 runs: RMSE 7 % higher (95 % interval 4 to 10 %, worse in 39 runs), shock score +0.01 % chord (-0.12 to +0.13) | beta = 0 |
| 300 epochs or 64 | only fold 0 is finished (4 runs): RMSE 0.0368 against 0.0250 | 64 epochs |
| Width 256 (100 epochs) or 128 | only fold 0 is finished: 0.0326, better than a_long, worse than `a` (0.0250), at 4.6 times the time of `a` | width 128 |
| Three seeds and final members at 64 epochs | not trained, see section 4 | open |

Fold 0 is decided by one run outside the hull of its fitting runs (042: 0.047 with 64 epochs, 0.072 with 300). The three runs inside the hull
gain a little from longer training (together 0.0100 to 0.0095, 5 %). So 64 epochs is the safe choice, not a proven optimum.

## 2. Project's own runs on grid g2 (3,840 faces, 40 training runs): this is what ships

Settings: `project_g2.json`. The pipeline in `surrogate/m6` reads them and starts the training. By hand:
```
tools/vm q sur_nf_NAME 2 '. ~/m6/venv/bin/activate; cd ~/m6/repo; PYTHONPATH=src python -m m6sur.train_nf CONFIG.json --procs 2 --max-seconds 540'
```
Repeat while the exit code is 3.

| Work | Members | Core time | 2 cores | 4 cores |
|---|---|---|---|---|
| 10 folds x 3 seeds | 30 at 52 s | 26 min | 13 min | 6.5 min |
| Final models on all 40 runs | 3 at 58 s | 3 min | 1.5 min | 1 min |
| Learning curve, 10, 20 and 30 runs x 3 seeds | 9, together 260 s | 4 min | 2 min | 1 min |
| **Sum** | 42 | **0.55 h** | **17 min, two or three 10-minute jobs** | **9 min, one job** |

Measured: 52 s per member with 36 runs (0.81 s per epoch, four processes side by side next to a simulation). The other rows are scaled with
the number of runs. Check: in the dry run of the pipeline the same 42 members took 363 s of training with 12 epochs, which scales to 0.54 h with
64. With 300 epochs everything takes 4.7 times as long (2.6 core hours).

## 3. Full comparison on the external set (149,700 points, 58 training runs, 10 folds): not run

Purpose: does the network beat POD + GP on a fine mesh as well? It is not needed for the model that ships. Best done after the campaign.

Settings: width 128, sigma 0.5, beta 0, batch 2048, 480 epochs, 4096 points per run and epoch, seeds 0, 1, 2, folds 0 to 9 and -1. They come from the
tuning in `results/tuning.csv` and must not be changed after the first look at an outer fold.

| Work | Members | Core time | 2 cores | 4 cores | 10-minute jobs of 2 cores |
|---|---|---|---|---|---|
| Seed 0: 10 folds and final fit | 11 | 1.6 h | 0.8 h | 0.4 h | 6 |
| Seeds 1 and 2 | 22 | 3.3 h | 1.6 h | 0.8 h | 11 |
| **Sum** | 33 | **4.9 h** | **2.5 h** | **1.2 h** | **17** |

Estimate from a measured 5.16 microseconds per point and epoch on one core: 530 s per fold member, 590 s per final member. Width 256 needs 2.9 times
as much (14 core hours) and showed no advantage. The learning curve of `m6sur.evaluate` needs 90 more fits per seed: 7.6 core hours with one seed. Not
recommended.

1. Write a config like `g2_40_full.json` with dataset `~/m6/data/ext_immordino`, the settings above and a new `out` folder.
2. `python -m m6sur.train_nf CONFIG.json --seeds 0 --procs 2 --max-seconds 540`, repeated until the exit code is 0. One seed already allows the comparison:
   for step 4 use a copy of the config with seeds [0] and the same `out`. Go on with seeds 1 and 2 only if the result is of interest.
3. The same command without `--seeds`.
4. `M6_NF_CONFIG=CONFIG.json python -m m6sur.evaluate ~/m6/data/ext_immordino --stages cv --models nearest,idw,linear,tps,podgp,nfield=m6sur.train_nf:Trained --runs NEW --out OUT`.
   Report the comparison with and without fold 1: its five runs were scored in the tuning. Fold 0 is the only fold that the tuning never used.
5. `python -m m6sur.conformal ~/m6/data/ext_immordino NEW/ext_immordino/nfield --out calibration_nfield.json`.
6. Last, once, with everything fixed: the 12 test runs, `--stages test --final`. The set has not been opened so far.

Known risk: the tuning scored runs inside the hull only. At g2 size longer training made the run outside the hull worse, so watch the 10 hull runs.

## 4. Unfinished part of the rehearsal: two jobs of 2 cores and 10 minutes

The jobs sur_nf_full1 and sur_nf_full2 (24 December) stopped at `import torch`, because their commands did not activate the Python environment. They were the last
two of the allowed four, so they were not repeated. The project run does not depend on them. They would show what three seeds gain and whether
128 or 300 epochs are better for runs inside the hull (18 held-out runs). Commands, start-up tested without training:
```
tools/vm q sur_nf_full3 2 '. ~/m6/venv/bin/activate; cd ~/m6/repo; PYTHONPATH=src python -m m6sur.train_nf surrogate/ext_immordino_nf/g2_40_full.json --procs 2 --max-seconds 560'
tools/vm q sur_nf_full4 2 'bash ~/m6/repo/surrogate/ext_immordino_nf/rehearse.sh 560 < ~/m6/repo/surrogate/ext_immordino_nf/members_3.txt'
```
Then, directly on one core (seconds each), with C = `surrogate/ext_immordino_nf/g2_40_full.json` and R = `~/m6/runs/sur_nf/reh`:
```
python -m m6sur.train_nf $C                     # all members finished: only writes R/a/ensemble
M6_NF_CONFIG=$C python -m m6sur.evaluate $R/g2_40 --stages cv --models tps,podgp,nfield=m6sur.train_nf:Trained --runs $R/units_full --out $R/eval_full
python surrogate/ext_immordino_nf/heldout_report.py $C $R/units_full $R/held_full
python surrogate/ext_immordino_nf/variants_report.py $R/g2_40 $R $R/units_full $R/variants.csv a a_mid a_long
```

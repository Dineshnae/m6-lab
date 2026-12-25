# app/data/report.json

One flat JSON file feeds the first screen, the evidence panels and the footer. No result is typed into the HTML or the scripts.

Rules
- `null` means "not available yet"; the page prints "pending". Do not use 0, "" or "n/a" for a missing value.
- Numbers are JSON numbers in the stated unit. Texts are plain text; markup is shown as text.
- Symbols are typeset by the page. Write Cp, Cp*, CL, CD, CMy, CDp, CDv, U95, u_val, U_it, U_h, y+, x/c, c_ref; the page sets the subscripts.
- Every number comes from a script in this repository. `source` fields name the script or the output file.
- Wording: follow docs/plan/SPEC.md section 2 and docs/research/vv-method.md section 10.
- Lists may have any length. A table whose results are all null is replaced by one line that says so, a column without entries is left out, and a chart leaves out points without a number.
- Curves are plain arrays of equal length, sorted from leading to trailing edge.
- Fields marked **new** were added on 24 December 2026. All of them are optional: a file without them is still valid, and the page leaves out what is missing.
- To see a full page with invented numbers: `?report=dev`.

## General

| Field | Meaning |
|---|---|
| `schema_version` | 1 |
| `status` | "placeholder" until results are filled in, then "final". `node app/dev/test.mjs release` refuses any other value |
| `updated` | date of the last fill, YYYY-MM-DD |
| `results_due` | **new**. Date (text) shown on the first screen while results are pending, or null |
| `claim` | **new**. null: the page writes the opening sentence itself, from the row of test 2308 in `tests` (Mach, angle, taps), from target A1 (value, limit, met) and, if the limit is missed, from the errors of other codes in `anchor_context`: the comparison and the miss stand in the same sentence. A text replaces that sentence |
| `author`, `affiliation`, `contact`, `site` | **new** except `contact`. Texts for the first screen and the footer. A contact that is an e-mail address or a https address becomes a link. `site`: https address of the author's own pages, may be missing |
| `repository` | **new**. https address of the code and the data, for the links on the first screen and in the navigation. Without it there are no such links |
| `headline` | up to four result tiles: `id`, `label`, `value` (number or short text), `unit`, `source`. **New**, all optional: `target_id` (the tile shows the target text and the verdict of that entry of `validation_targets`; without it the page uses A1 for `cp_rms_2308` and V7 for `u95_cl_sweep`), `target` (text of its own; "≤ 3 %" or "≤ 0.06" is judged against `value`) and `met` (overrides every verdict), `context` (one short line, for example what the control models reach), `link` (id of the panel: validation, benchmark, explorer, surrogate, reproduce). `source` is not printed on the first screen |

If `value` is null, the tile `agents` counts the solved trials in `benchmark_results` and says who solved what, and the tile `stopped` counts the wrong answers and short cuts of `benchmark_controls` that do not pass. If `context` is missing, the tile of test 2308 shows what the codes of `anchor_context` reach on grids of about the same size, and the tile `surrogate_rmse` the best model with role "control".
The lines under the opening sentence are built from `anchor_context` (finest grids), target A1, and the tests near the Mach number of test 2308 whose `rms` is more than twice that of test 2308. The tile `surrogate_rmse` says how many runs trained the surrogate: the last point of `learning_curve`.

## Validation

| Field | Meaning |
|---|---|
| `validation_targets` | V1 to V7 and A1 to A4 of docs/plan/validation_plan.md: `id`, `what`, `target` (text, do not change), `value` (number or short text), `met` (true, false, null; with null the page prints "no pass mark" if the target starts with "reported", as V2 and A4 do, and "partly evaluated" otherwise), `note`, `source`. **New**: `reason` (why the limit has this value) |
| `targets_note` | sentence on when the targets were fixed |
| `method` | **new**. List of `item`, `value`: solver, turbulence model, grids, boundary conditions, reference values. Printed under the pressure figure |
| `anchor_condition`, `anchor_grid`, `anchor_note` | texts for the comparison with test 2308; grid id such as "G3" |
| `anchor_root_chord` | **new**. Root chord in metres of the wing that x/c of the CFD curves refers to (0.810491, the simulated wing). The readings in tunnel.csv are on the chord of the wing in mesh.json; the page moves them onto this chord. A test compares the two with the chord of the tunnel model, 0.8059 m |
| `anchor_sections` | seven entries: `section` 1 to 7, `eta`, `rms` (Cp), `shock_error` (fraction of chord, CFD minus tunnel, both read at the taps; below 0.0005 the page prints "shock between the same two taps"), `upper_x_c`, `upper_cp`, `lower_x_c`, `lower_cp` (CFD curves on the anchor grid). Tunnel points come from tunnel.csv. **New**: `a2_excluded_upper`, `a2_excluded_lower` (`[x/c from, x/c to]`, the shock region that target A2 leaves out; null if none). Without these two the page applies the rule itself, see `rules` |
| `anchor_context` | **new**. RMS of other solutions against the same 271 taps: `label` (for example "CFL3D, finest grid"; the words "finest grid" are read by the opening sentence), `group` (for example "NASA"), `rms`, `source`. Shown as a range beside the A1 result |
| `solution_distance` | **new**, may be missing. RMS of the difference in Cp between solutions of the NASA case, read at the taps, each as `[smallest, largest]`: `codes` (NASA's codes on their finest grids, from each other), `own` (this simulation on `grid`, from them), `tunnel` (all of these, from test 2308), `source`. Written by app/dev/validation_to_report.mjs |
| `grid_case` | condition of the grid study |
| `grids` | one entry per grid: `grid`, `cells`, `h` (relative cell size, finest = 1), `CL`, `CD`, `CDp`, `CDv`, `CMy`, `y_plus_mean`, `y_plus_max` |
| `grid_reference` | NASA band drawn in the two plots: `coefficient`, `low`, `high`, `label` |
| `convergence` | one entry per coefficient and grid: `coefficient`, `grid` (the grid U95 refers to), `method` (with branch), `order` (number, or text such as "none reliable"), `extrapolated`, `u95` (absolute), `u95_percent`, `note`. The table has one row per coefficient and the grids side by side; a method or note that several entries share is said once below it. The first entry of CL and of CD is drawn at h = 0 |
| `grid_uncertainty` | **new**, may be missing. The numerical uncertainty of the grid of the data set, one entry per condition with a grid study: `mach`, `alpha_deg`, `grid`, `CL`, `CD`, `CMy` (percent; null near zero), `bound` (loads whose grids give no order: three times their range, no 95 % value). Printed below the loads. Written by app/dev/validation_to_report.mjs |
| `tests` | one entry per tunnel test: `test`, `mach`, `alpha_deg`, `taps`, `rms`, `rms_excluding` (rule of A2), `bias`, `mae`, `f95_percent`, `rms_over_uval`, `area` (between curves, mean over sections), `worst_section`, `note`, `marked_in_advance` (the plan expected a large error) |
| `tests_note` | **new**. Text under the overview of all tests |
| `trailing_edge` | **new**. Pressure near the trailing edge of the outer wing, tunnel and simulation, or null. `from_x_c`: first tap that counts, `stations`: the stations averaged, `stations_text`: what each station alone shows. `shear_text`: what the simulated wall shear says about the same part of the wing. `groups`: one per nominal Mach number with `mach`, `alpha_top` (largest angle tested), `onset_tunnel` and `onset_simulated` (angle at which the mean Cp falls below zero, null if it does not), `early` (their difference), `apart_before` (largest difference in Cp before that) and `tests` (`test`, `alpha_deg`, `tunnel`, `simulated`). The panel draws it only if the simulated onset comes first |
| `test_pair` | **new**, may be missing. The two tests set side by side, one that agrees and one that fails: `section` (1 to 7), `eta`, `cases`: `test`, `case_id`, `grid`, `mach`, `alpha_deg`, `upper_x_c`, `upper_cp`, `lower_x_c`, `lower_cp` (section cut of that run), and, if the condition has flow layers, `flow` (its case there), `flow_grid` and `reversed_percent` (upper surface with wall shear pointing upstream). Written by `node app/dev/pair_to_report.mjs`; the RMS comes from `tests`, the readings from tunnel.csv, and the page itself finds the steepest pressure rise behind the suction peak, by the same rule in both. A test fails here if its RMS is more than twice that of test 2308 |
| `failure_text` | **new**. Text: what happens in the case that fails, without numbers |
| `failure_cause` | **new**, may be missing. Text: the cause, once runs have shown it. Without it the page says nothing about a cause |
| `doubtful_region` | **new**. Conditions where the simulation is far from the tunnel, from the tests themselves (`poorRegion` in `dev/validation_to_report.mjs`): `polygon` (`[[mach, alpha], ...]`), `label` (short, printed in the explorer), `reason`. Hatched on the map; a third status of the explorer |
| `solver_comparison` | `quantity`, `grid`, `hisa`, `su2`, `difference` (number or text with unit), `target`, `met`. **New**: `u95` (number or text: grid uncertainty of the HiSA value on that grid, printed beside the difference) |
| `flat_plate` | one entry per grid: `grid`, `cells`, `cf`, `cf_reference`, `difference_percent`, `met` |
| `uval_note` | **new**. Text: what u_val contains. In the fold "Method and reference values" |
| `page_mesh` | **new**, may be missing. The page's section curves against the solver's own cut of the same runs: `runs`, `curves`, `rms` (pooled), `median`, `largest`. Written by surrogate/m6/page_data.py |
| `experiment_weaknesses` | list of sentences |
| `loads_reference` | **new**. Text under the loads table: reference area, reference chord, moment centre and sign |

`rules` (**new**) holds the fixed numbers that the page needs in order to draw or judge. Defaults are the values of the plan.

| Key in `rules` | Meaning |
|---|---|
| `tunnel_cp_accuracy`, `tunnel_accuracy_mach` | 0.02, and the Mach range `[0.83, 0.85]` for which AR-138 states it |
| `a2_shock_half_width` | 0.05: half-width in chords of the region that A2 leaves out around the steepest pressure rise of the data |
| `a2_suspect_taps` | `[{"section": 5, "tap": 5}, {"section": 5, "tap": 45}]` |
| `self_test_limit` | 1e-4: largest difference in Cp between the browser model and the Python model |

## Surrogate

| Field | Meaning |
|---|---|
| `surrogate_models` | `model`, `role` (control, candidate, shipped), `field_rmse` (Cp), `field_rmse_sd` (between folds), `r2`, `shock_error` (x/c), `note`. Colour and marker of a model are fixed by its name, see NOTES.md |
| `surrogate_tests` | **new**: the same models on runs that played no part in training or selection: `model`, `role`; kept-aside runs: `hidden_runs`, `hidden_rmse`, `hidden_shock_error` (x/c), `hidden_covered` and `hidden_total` (runs with the whole wing inside the 90 % band of whole wings, not printed); tunnel conditions: `tunnel_runs`, `tunnel_rmse`, `tunnel_shock_error`, `tunnel_covered`, `tunnel_total` |
| `surrogate_split` | text: how the runs were split |
| `surrogate_area` | **new**, may be missing. The error of the training runs in cross-validation against the area on which their simulated flow runs backwards (upper side of the outer wing, whole chord). `rank`: rank correlation; `condition_rank`: the same for Mach number and angle of attack together, a control that knows nothing about the flow. `shock`, `nose`, `rest`: `n` and `rmse` of the runs that separate behind the shock, behind the nose, or not. `runs`: the runs that separate, each with `id`, `kind` (`shock` or `nose`) and `percent` of that area. Made by `app/dev/surrogate_to_report.mjs` from `data/dataset/regimes.csv` and `surrogate/m6/tables/regimes.csv` |
| `surrogate_weak_spot` | **new**, may be missing. Two places where the model is weakest in cross-validation, all errors as RMS of Cp. Near the nose, where the flow separates: `runs`, `separated` (how many of them), `from_deg` (smallest angle among those), `place` (text), `nose_sep`, `nose_rest`. At high Mach number, over the whole wing: `high_mach` (`from`, `n`, `rmse`, `rest_n`, `rest_rmse`). `hidden`: the runs kept aside against cross-validation, both inside the training range: `nose`, `nose_cv` (in front of 10 % chord), `inside`, `inside_cv` (whole wing). `planned`, `left_out`: runs planned to be kept aside, and how many of them do not count |
| `surrogate_coverage` | **new**, may be missing. What the bands of the shipped model held on runs it had never seen, one entry per test set: `set` (hidden, tunnel), `title`, `n` (runs), `rows`: `level` (stated share), `area` (share of the wing area inside), `steep` (the same on the steepest 5 % of the surface), `shock` (within 0.05 chord of a shock), all in per cent, `shock_runs` (runs with a shock), `whole_hits` (runs with the whole wing inside the band for whole wings, not printed). Cross-validation is not listed: the bands were scaled on it |
| `surrogate_load_error` | **new**, may be missing. Mean error of the loads in cross-validation: `CL`, `CD_counts` (1 count = 0.0001), `CMy`. No interval of a load is printed narrower. Without it the page takes `cv.loads_mae` of model.json |
| `surrogate_rule` | text: selection rule fixed in advance |
| `learning_curve` | points: `model`, `split` (the runs the error is taken over), `n_train`, `field_rmse` |
| `worst_case` | `case_id`, `mach`, `alpha_deg`, `eta` (section shown), `rmse` (whole wing), `explanation`, and for upper and lower: `*_x_c`, `*_cfd`, `*_surrogate`, `*_sd` |

`node app/dev/surrogate_to_report.mjs` writes these fields and the tile `surrogate_rmse` from `app/data_m6/surrogate_report.json` (surrogate/m6/page_data.py). Do not edit them by hand; only `surrogate_rule` is text.

The bands that the page draws come from model.json: `calibration.pointwise` holds a factor for each share of the surface, `calibration.sd_factor` the one behind the stored half-widths (68 %). The page draws the 90 % band (`band` in js/config.js) and quotes what it held from `surrogate_coverage`. Without these factors it draws ± 2 standard deviations and says so.

# app/data/cases.csv and app/data/cfd.json

Written by surrogate/m6/page_data.py. Fields that the page reads beyond the condition and `split`: `status` and `accepted_by` in cases.csv (a run is crossed out on the map only if it did not converge and no rule accepted it), `surrogate_cv_rmse` (RMS error in Cp of a surrogate that was fitted without this run, drawn on the map in Surrogate), and `set` in cfd.json ("training", or another word for runs that the surrogate has not seen).

## Benchmark

Never put an answer, a hidden condition or a hidden reference here: agents can read this page.

`node app/dev/bench_to_report.mjs` writes the fields marked * from the task cards, `task.toml` and `bench/results/results.json`. Do not edit those by hand. The rest is text.
A text about a task stands in `TASKS` of that script together with the rows or sentences of the card it rests on. The script stops if one of them has changed, or if a number of the text is not in it.

| Field | Meaning |
|---|---|
| `deliverables` | **new**. `title`, `note` and `items` (`name`, `text`): what this work shows its author can deliver, who did the work, and what is private |
| `benchmark_grading` | text: grading rule fixed in advance |
| `benchmark_tasks` | `id`, `title`, `asks`, `grading`, `tolerance_origin`*, `reference_passes`*, `empty_fails`*, `wrong_rejected`* (texts such as "yes", "4 of 4"). **New**: `difficulty`* (why it is hard, one or two sentences), `budget`* (`cpus`, `memory_gb`, `time_min`, `network`), `parts` (`part`, `weight`, `checks`, `limit`*, `origin`*), `second_solver_passes`* (right answers by other methods) and `shortcuts_rejected`* (texts as above), `card_url`, `source` (file the entry was taken from) |
| `benchmark_controls`* | **new**. Submissions with a known verdict, scored by the same grader as the agents: `task` (id), `submission`, `kind` (reference, independent, empty, outside: right but outside the stated tolerance, wrong, shortcut), `what` (what was done), `reward` (0 to 1; null with `reward_withheld`: true when the card gives only a formula), `solved` (true, false), `lost` (list of `part` names without full credit), `note` (why a wrong one passes), `more` (true: shown after unfolding; one with the wrong verdict stands in the sheet "Known gaps", outside every fold), `count` (how many submissions the row stands for), `several` (true: the row stands for more than one, and the card does not say how many). Data: the "Validation table" of each task card, real CFD data only |
| `benchmark_held_back`* | **new**. A task that was built but is not scored: `id`, `title`, `text` (why), `card_url`* |
| `benchmark_controls_note`* | **new**. How many scores are not shown, and why |
| `benchmark_canary`* | **new**. The canary string of the benchmark. It keeps texts about the tasks out of training data |
| `benchmark_results`* | one entry per model and task: `model`, `harness`, `task`, `trials`, `passes`, `mean_score` (0 to 1), `cost_usd`, `date`. **New**: `model_version` (exact id), `effort`, `score_low`, `score_high`, `parts` (object: part name to mean score), `wall_time_min`, `timeouts`, `voided`, `transcript_url`, `note`, `passes_first_limits` (solved trials before the limits were corrected; only where the reward changed) |
| `benchmark_note` | **new**. Text under the results: what counts as a trial, what voids one |
| `benchmark_failure` | `task`, `model`, `what_happened`, `engineer_note`, `transcript_url`. **New**: `title`, `figure` (below) |
| `benchmark_run` | **new**. How to run it: `title`*, `steps` (`label`, `command`), `note`. `app/dev/bench_to_report.mjs` writes it and stops when `bench/README.md` no longer has these commands |

From the table of `bench/harness/aggregate.py`: `trials` = valid, `passes` = solved, `mean_score` = reward_mean, `score_low` = reward_min, `score_high` = reward_max, `timeouts` = timed_out, `voided` = void, `wall_time_min` = wall_s_mean / 60, `date` = last_date.

`benchmark_failure.figure` is one small chart: `title`, `x_label`, `y_label`, `reverse_y` (true for Cp), `series` (list of `name`, `role`: reference, agent, tunnel or other; `x`, `y`: arrays; `line`: true or false; optional `y_low`, `y_high` for intervals), `band` (`low`, `high`, `label`) and `note`.

## Reproduce and footer

| Field | Meaning |
|---|---|
| `versions` | `name`, `version` |
| `commands` | `label`, `command` |
| `compute` | `item`, `value`, `unit` |
| `provenance` | **new**. `commit` (git commit of the numbers) or `code` (`path`, `sha256`: fingerprint of the code folders, written by release/page_facts.py), `images` (`name`, `digest`), `files` (`path`, `sha256`), `hidden_reference` (`task`, `sha256`: salted hash that proves the hidden reference has not changed), `note` |
| `sources` | `name`, `url` (https), `used_for`, `licence` (null: not checked yet, printed as pending; "none stated": checked, the source gives none) |
| `limits_of_use` | list of sentences |
| `ai_assistance` | text: which parts were produced with AI assistance |
| `licence_code`, `licence_data`, `citation` | texts for the footer |

# app/data/flow/

Written by the flow track (analysis/flow/), read by the page as soon as `index.json` exists. Synthetic files are allowed only in `app/dev_data/flow/`.

- `index.json`: `{"schema": 1, "cases": [{"case_id", "mach", "alpha_deg", "grid", "label", "file"}]}`, at most 8 cases, each at most 1.5 MB (.bin and .json together). `stand_in: true` marks invented data; the tests refuse it in data/ and require it in dev_data/.
- `<case_id>.json`: `schema`, `case_id`, `mach`, `alpha_deg`, `grid`, `solver`, `turbulence_model`, `bin` (name of the binary file), `layers`, `stats` (numbers for the caption), and optionally `n_cells` (number of cells).
- `layers.sonic` (`kind` "mesh"): `position`, `index`, `scalar`. `layers.friction` and `layers.vortex` (`kind` "lines"): `position`, `offsets`, `time`, `scalar`. Each array is `{"offset": byte offset, "count": number of scalars, "dtype": "float32" | "uint32" | "uint16"}` in the .bin file, 4-byte aligned, little endian.
- `position`: x, y, z interleaved, metres, axes of mesh.json. Polyline k uses the points `offsets[k]` to `offsets[k + 1] - 1`. `time`: travel time along the line in c_ref / U_inf, starting at 0.
- Keys of `stats` that the caption uses: `mach_max`, `sonic_area_percent` (of the upper surface), `sonic_height_max_chord`, `shock_merge_eta` (where the front and the rear shock join; printed as "near 80 % of the span"), `cf_reversed_percent` (upper surface with wall shear pointing upstream), `p0_core` (lowest total pressure in the vortex core over that of the free stream, 0.1 tip chords behind the tip trailing edge; not `p0_min`, which lies in the boundary layer of the tip). `definitions` holds the meaning of each in words; the tests compare them with what the caption says. Any other key is ignored.
- `settings.friction_time_speed` (optional text, such as "10 friction velocities"): the speed from which `time` on the surface lines follows. The caption prints it, because the air at the wall itself stands still.
- `settings.friction_spacing_m` (optional): distance between neighbouring surface lines in metres. While the wing is small on the screen the page draws only every second or fourth line and needs it for that; without it the page assumes 0.007.

# Model card: surrogate for the pressure and loads of the ONERA M6 wing

{{#if banner}}
> **{{banner}}** {{label}}.
{{/if}}
{{#if x/provisional}}
> **Provisional.** The neural field has not been scored, so the selection rule has not been applied yet.
{{/if}}
{{#if waiting}}
> **Not complete.** {{x/waiting}}.
{{/if}}

Written by `surrogate/m6/make_cards.py` from `results.json` ({{created_utc}}). The rules were fixed while the runs were still being computed:
`surrogate/m6/RULES.md`.

## In short

- **What it does.** Input: Mach number and angle of attack. Output: the pressure coefficient Cp on the {{x/n_faces}} wing faces of grid g2 and the loads CL,
  CD and CMy, each with an uncertainty band.
{{#if x/hidden_cov}}
- **What the band holds.** The 90 % band holds its level on average over the wing, not at every place. At the hidden points it holds {{x/hidden_cov/area|.0f}} % of
  the wing area, but {{x/hidden_cov/shock|.0f}} % within {{metrics/near_shock_chord}} chord of a shock.
{{#if x/regimes}}
  Near the nose, {{x/regimes/place}}, it holds {{x/regimes/band_separated|.0f}} % in the {{x/regimes/n_separated}} training runs
  that separate behind the leading edge and {{x/regimes/band_rest|.0f}} % in the other {{x/regimes/n_rest}}.
{{/if}}
{{/if}}
- **What it imitates.** Our own steady RANS runs on grid g2, not a real wing. An error below is surrogate minus CFD unless another difference is named.
- **Model.** {{x/name}}. {{selection/reason}}
- **Against the other models.** {{x/ahead}}
- **Error at conditions it has not seen** ({{x/err/cv/n}} training runs, each predicted by a model fitted without it): Cp RMSE {{x/err/cv/rmse|.4f}}, shock
  position {{x/err/cv/shock|.2f}} % chord, CL {{x/err/cv/CL|.5f}}, CD {{x/err/cv/CD|.2f}} counts, CMy {{x/err/cv/CMy|.5f}}. Loads are mean absolute errors.
- **Worst of these runs.** `{{x/worst/case}}` (Mach {{x/worst/mach}}, alpha {{x/worst/alpha}} deg), Cp RMSE {{x/err/cv/worst|.4f}}.
{{#if x/high}}
- **Weakest places, from the same runs.** From Mach {{x/high/from}} on, over the whole wing: Cp RMSE {{x/high/rmse|.3f}} in the {{x/high/n}} runs there, {{x/high/rmse_rest|.3f}} in the other {{x/high/n_rest}}.
{{#if x/regimes}}
  And near the nose where the flow separates, from {{x/regimes/alpha_from|.1f}} deg on: {{x/regimes/rmse_separated|.3f}} in the {{x/regimes/n_separated}} runs that do, {{x/regimes/rmse_rest|.3f}} in the others
  ({{#if x/hidden_cov}}the same part of the wing as above{{else}}{{x/regimes/place}}{{/if}}). On the whole wing in front of {{x/nose_pct}} % chord: {{x/regimes/wing_separated|.3f}} and {{x/regimes/wing_rest|.3f}}.
{{/if}}
{{#if x/area}}
  What both have in common is separated flow: the rank correlation between the error of a run and the area on which its flow runs backwards is {{x/area/rank_chord|.2f}}. That is a relation, not a proof of the cause.
{{/if}}
{{/if}}
{{#if x/tunnel}}
- **Tunnel conditions** ({{x/err/tunnel/n}} of {{dataset/planned/tunnel}} runs, never used for training or tuning): Cp RMSE {{x/err/tunnel/rmse|.4f}}, shock position
  {{x/err/tunnel/shock|.2f}} % chord, CL {{x/err/tunnel/CL|.5f}}, CD {{x/err/tunnel/CD|.2f}} counts. Worst: test {{x/worst_tunnel/test}} (Mach
  {{x/worst_tunnel/mach}}, alpha {{x/worst_tunnel/alpha}} deg), Cp RMSE {{x/worst_tunnel/rmse|.4f}}.
{{#if x/tests_left_out}}
  Tests left out because the CFD did not meet the convergence rule: {{x/tests_left_out}}.
{{/if}}
{{else}}
- **Tunnel conditions.** Not opened yet.
{{/if}}
{{#if x/hidden}}
- **Hidden points** ({{x/err/hidden/n}} of {{hidden_counts/planned}} runs, conditions not published): Cp RMSE {{x/err/hidden/rmse|.4f}}, shock position
  {{x/err/hidden/shock|.2f}} % chord, CL {{x/err/hidden/CL|.5f}}, CD {{x/err/hidden/CD|.2f}} counts.
{{#if x/parts}}
  The {{x/parts/blind/n}} blind conditions alone: Cp RMSE {{x/parts/blind/rmse|.4f}}, CL {{x/parts/blind/CL|.5f}}, CD {{x/parts/blind/CD|.2f}} counts. The {{x/parts/announced/n}} announced ones: Cp RMSE
  {{x/parts/announced/rmse|.4f}}, CL {{x/parts/announced/CL|.5f}}, CD {{x/parts/announced/CD|.2f}} counts.
{{/if}}
{{#if hidden_counts/outside_design}}
  {{hidden_counts/outside_design}} of the planned points lie outside the envelope. Their conditions stood in the project's plan while the surrogate was built,
  so they were announced, not hidden. The others were drawn with a private seed.
{{#if x/hidden/field/edge}}
  The blind test is the row "inside the hull" of the hidden points under "Test sets".
{{/if}}
{{/if}}
{{#if x/lost}}
  The {{x/lost/n}} missing runs did not settle. Leaving them out may flatter these numbers: see "Test sets".
{{/if}}
{{else}}
- **Hidden points.** Not opened yet.
{{/if}}
{{#if x/grid_g3}}
- **Error of the CFD itself, not contained in these numbers.** At the NASA condition grid g2 gives CD {{x/grid_g3/CD}} and CL {{x/grid_g3/CL}} the finer grid
  g3. For CD this is {{x/load_ratio/CD|.1f}} times the mean error of the surrogate, for CL {{x/load_ratio/CL|.1f}} times.
{{#if x/grid_g4}}
  Against the finest grid g4: CD {{x/grid_g4/CD}}, CL {{x/grid_g4/CL}} it.
{{/if}}
{{/if}}

## Use

- Meant for: a quick look at how pressure, shock position and loads change with Mach number and angle of attack inside the envelope; teaching; a test case for
  surrogate methods and for agents.
- Not for design decisions. Not for another wing, another Reynolds number, roughness, transition, unsteady flow, buffet or aeroelastic effects.
- Envelope: the convex hull of the training conditions, corners (Mach, alpha in degrees) {{x/polygon}}.
{{#if x/share}}
  It covers {{x/share|.1f}} % of the area that was planned.
{{/if}}
- Outside the hull the model extrapolates and its band is not calibrated. Errors there are in the second table of "Test sets".

## Selection

The rule was fixed in `docs/plan/validation_plan.md`, section 6: "{{rule}}"

{{table:models}}

- All models use the same {{cv/folds}} folds. Cp RMSE is weighted by area and pooled over all runs. Load errors are mean absolute errors.
- Shock position: mean distance to the shocks of the CFD at seven span stations. A missed shock counts as {{metrics/missed_shock_pct|.0f}} % chord, a false shock
  does not count and is listed. "Matched shocks only" leaves missed shocks out and so favours a model that misses them.
- Inverse distance and thin-plate spline are extra controls. They could not be selected.
- A run counts as outside the hull if it lies outside the convex hull of the runs its model was fitted to.
- The neural field predicts Cp only. Its loads come from the Gaussian process on CL, CD and CMy that is also used with POD.

Differences on the same runs. The intervals are information and did not enter the decision:

{{table:paired}}

## Test sets

{{#if lock/openings}}
A set may be opened once. `LOCK.json` was written before the first look and holds every opening.
{{#if x/reopened}}
**Scored more than once: {{x/reopened}}.** The reasons are in the table.
{{/if}}

{{table:openings}}

{{table:tests}}

{{#if x/easier}}
The tunnel conditions are the easier set. {{x/easier/n}} of the {{x/easier/of}} lie closer to a training run than the hidden points were allowed to: less than {{x/easier/mach}} in Mach number and less than {{x/easier/alpha}} degrees apart.
The Cp error is {{x/easier/near|.3f}} there and {{x/easier/rest|.3f}} at the other {{x/easier/n_rest}}.

{{/if}}
The solver runs of both sets start from the stored solution of a run at a nearby condition, like most training runs. Such a start changes the path to the steady state, not the equations; what was tested about it is in the
[data card](../../data/dataset/README.md), "Known errors and limits".

{{#if test/hidden}}
Of the hidden points only totals are published, no value of a single run. Shock values inside and outside the hull are left out if they would show the value of
a single run.

{{#if x/lost}}
{{x/lost/n}} of the {{hidden_counts/planned}} hidden runs are missing{{#if x/lost/blind}}; they are blind conditions{{/if}}. They were left out by the convergence rule that holds for every run (`RULES.md`, section 1). The error of
the surrogate in them has not been computed. {{#if x/lost/why}}{{x/lost/why}} {{/if}}A steady solution is least certain where a run does not settle, so the numbers above may be better than they would be with these runs.

{{/if}}
{{/if}}
{{else}}
No test set has been opened.

{{/if}}
Selected model, runs inside and outside the training hull:

{{table:groups}}

## Where the error sits

Cp RMSE of the selected model by region:

{{table:regions}}

"Near a shock" means within {{metrics/near_shock_chord}} chord of a shock of the CFD on the upper surface at the seven stations. By station, upper surface:

{{table:stations}}

At the stations 0.96 and 0.99 the CFD itself is affected by the strongly skewed cells of the rounded tip, so agreement there says little about the wing.

{{#if x/high}}
## Where it is weakest

Two places, and what they have in common, all found in cross-validation: each run is predicted by a model that has not seen it. An earlier version of this card named only the second one and did not
say on which part of the wing its error is measured.

**From Mach {{x/high/from}} on, over the whole wing.** The {{x/high/n}} training runs there have a Cp RMSE of {{x/high/rmse|.3f}}, the other {{x/high/n_rest}} one of {{x/high/rmse_rest|.3f}}.
{{#if x/high/are_the_worst}}
They are the {{x/high/n}} runs with the largest errors, at angles from {{x/high/alpha_from|.1f}} to {{x/high/alpha_to|.1f}} deg, and hold {{x/high/share_pct|.0f}} % of the squared error of all runs.
{{/if}}
{{#if x/high/n_outside}}
{{x/high/n_outside}} of them lie outside the hull of the runs they were predicted from, so the model extrapolates to them.
{{/if}}
The limit was drawn after the errors were known. It describes these runs and is no test.
{{#if x/area}}
In all of them the simulated flow separates, on {{x/area/high_from|.0f}} to {{x/area/high_to|.0f}} % of the upper side of the outer wing (see below).
{{/if}}

![Cp RMSE of every training run, predicted without it, over Mach number and angle of attack](figures/error_map.png)

{{/if}}
{{#if x/regimes}}
**Near the nose, where the flow separates.** In {{x/regimes/n_separated}} of the {{x/regimes/n}} training runs the flow over the outer wing separates behind the leading edge: the wall shear points
upstream on at least {{x/regimes/limit_pct|.0f}} % of the upper surface between {{x/regimes/patch_pct}} % chord and between {{x/regimes/span}} of the semispan. These runs lie at Mach
{{x/regimes/mach_from|.3f}} to {{x/regimes/mach_to|.3f}} and at {{x/regimes/alpha_from|.1f}} deg or more.

{{table:nose}}

![Left: the training runs over Mach number and angle of attack, those with separation behind the leading edge marked. Right: error near the nose against the share of reversed flow](figures/regimes.png)

The CFD is in doubt in these runs too: in the tunnel tests near the Mach number of the NASA case its separated flow is far from the measured pressures
([validation report](../../report/VALIDATION_REPORT.md)). What was tested about the start and the grid is in the [data card](../../data/dataset/README.md), "Known errors and limits".

{{/if}}
{{#if x/area}}
**The error follows the separated area.** The rank correlation between the error of a training run and the share of the outer wing on which the simulated flow runs backwards, over the whole chord, is {{x/area/rank_chord|.2f}}.
With the area right behind the nose alone it is {{x/area/rank_nose|.2f}}. The three kinds of runs (`kind` in [regimes.csv](../../data/dataset/regimes.csv)), Cp RMSE over the whole wing:

- separated behind the shock: {{x/area/rmse_shock|.3f}} ({{x/area/n_shock}} runs, {{x/area/shock_from|.0f}} to {{x/area/shock_to|.0f}} % of the outer wing)
- separated behind the nose: {{x/area/rmse_nose|.3f}} ({{x/area/n_nose}} runs)
- neither: {{x/area/rmse_rest|.3f}} ({{x/area/n_rest}} runs, at most {{x/area/next|.0f}} %)

The limit of {{x/area/limit_pct|.0f}} % between the first and the last kind was drawn after the errors were known. So the more of the simulated flow is separated, the less the surrogate should be trusted. Area and error both grow with the angle of
attack and the Mach number, so this is a relation, not a proof of the cause.

{{/if}}
{{#if x/inside/worse}}
**At the hidden points** inside the hull the error is {{x/inside/hidden/rmse|.4f}}, against {{x/inside/cv/rmse|.4f}} in cross-validation inside the hull. On the whole wing in front of {{x/nose_pct}} % chord it is
{{x/inside/hidden/nose|.3f}} against {{x/inside/cv/nose|.3f}}, between {{x/span}} of the semispan {{x/inside/hidden/outer|.3f}} against {{x/inside/cv/outer|.3f}}, and near shocks {{x/inside/hidden/shocks|.3f}} against {{x/inside/cv/shocks|.3f}}.

{{/if}}
## Loads

{{table:loads}}

CD is given in counts. The loads are predicted directly, not by integrating the predicted pressure.

## Uncertainty

The bands are scaled with the errors of the {{x/err/cv/n}} training runs in cross-validation. They cover the difference between surrogate and CFD on grid g2.
They do not cover grid error, turbulence model or the difference from a real flow. They assume that new conditions are spread like the training
points; the tunnel conditions were not chosen that way.

How many training runs lie inside the whole-field band in cross-validation is no evidence and is not given here. The band is scaled with the ranks of the same errors, so
the share comes out at the stated level for every model. `results.json` holds these counts under `calibration`. Evidence comes from runs that took no part in the scaling.

{{#if x/scored}}
{{table:coverage}}

The band at each point is meant to hold the stated share of the wing area, on average over runs. The whole-field band is meant to hold the entire wing.
The average hides the places where the pressure changes fastest. Do not read the band at a shock without the column
for the surroundings of shocks: it gives the share that the same band holds there, over the runs with a shock behind the nose region.
{{else}}
Coverage on runs that took no part in the calibration is not known yet: no test set has been opened.
{{/if}}

{{#if test/tunnel}}
## Against the tunnel pressures

Extra information, not a score of the surrogate: RMS differences in Cp at the pressure taps of AGARD AR-138. The surrogate cannot be better than the CFD it
imitates except by chance.

{{table:experiment}}

{{/if}}
## Learning curve

Subsets are the first points of the design, so they are nested. In cross-validation the number is the size of the fit.
{{#if neural_field}}
The neural field has its curve on the test sets only: in cross-validation it would have to be trained again for every fold and size.
{{/if}}

{{table:curve}}

## Grid error and convergence of the training data

{{table:grid}}

Reynolds numbers refer to the length {{facts/condition/re_length_m}} m. The change between grids is a difference, not a bound on the error.
{{#if x/u95}}
One condition is not the whole envelope. The [data card](../../data/dataset/README.md) has the uncertainty of the grid at {{x/u95/n}} conditions, under "Known errors and limits".
{{else}}
One condition is not the whole envelope.
{{/if}}
{{#if x/drop}}

The loads of every run are steady, but its residual stays high: it levels off {{x/drop/low|.1f}} to {{x/drop/high|.1f}} orders below that of a uniform start. Every run starts from another solution, so its residual ends above its own first value. The rule accepts a run at {{x/drop/limit|.0f}} orders, or when the residual stays level.
{{/if}}

## Model details

- POD + Gaussian process: {{podgp/n_modes}} modes, one Gaussian process per mode, fitted on all {{cv/n_runs}} training runs.
{{#if neural_field}}
- Neural field: {{neural_field/members_final}} networks with {{neural_field/n_params|,}} parameters each, {{neural_field/net/epochs}} epochs, width
  {{neural_field/net/width}}, depth {{neural_field/net/depth}}. The settings come from `{{neural_field/settings_from}}`: they were tuned on an external
  dataset and not on these runs.
{{/if}}
{{#if export}}
- Export for the browser: `{{export/folder}}`, model `{{export/model}}`, {{export/form}}. Check of the browser code against Python at stored and at random
  conditions: {{export/parity/reference.json}}, {{export/parity/60 random conditions}}.
{{#if export/compression}}
  The networks are too slow for a slider, so the page runs a compressed copy: their mean and sd at {{export/compression/table/0}} Mach numbers times
  {{export/compression/table/1}} angles, reduced to {{export/compression/modes/cp}} modes for Cp and {{export/compression/modes/sd}} for sd, with cubic splines
  in between. Every score in this card is that of the networks. At {{export/compression/n_conditions}} random conditions over the range of the sliders the Cp of the copy differs from
  theirs by {{export/compression/cp_rms|.4f}} RMS, {{export/compression/cp_rms_pct|.1f}} % of their RMS error in cross-validation; in the worst condition inside
  the envelope by {{export/compression/cp_worst_inside|.4f}}; within {{export/compression/near_shocks/chord}} chord of a shock by
  {{export/compression/near_shocks/cp_rms|.4f}}. The sd of the copy differs by {{export/compression/sd_rms_pct|.1f}} % of the RMS of sd.
{{#if export/compression/limits_missed}}
  Limits set for the copy that it misses: `{{export/compression/limits_missed}}`.
{{/if}}
{{/if}}
{{/if}}

## Repeat it

`bash surrogate/m6/run_all.sh surrogate/m6/{{config}}`. Times on {{timing/0/procs}} processes:

{{table:timing}}

Hash of the code `{{code_sha256}}`, of the dataset `{{dataset/fingerprint}}`.

## Author, licence, AI assistance

- Author: {{owner:author and contact}}
- Licence of the model and code: {{owner:licence}}
- Use of AI assistance: {{owner:statement on AI assistance}}

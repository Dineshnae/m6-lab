# Dataset: steady RANS runs of the ONERA M6 wing over Mach number and angle of attack

{{#if banner}}
> **{{banner}}** {{label}}.
{{/if}}
{{#if x/n_pending}}
> **Not complete.** {{x/n_pending}} planned runs are not finished. They are listed below as pending.
{{/if}}

Written by `surrogate/m6/make_cards.py` from the dataset folder and `results.json` ({{created_utc}}).

## In short

- {{dataset/accepted/train}} of {{dataset/planned/train}} design points and {{dataset/accepted/tunnel}} of {{dataset/planned/tunnel}} wind-tunnel conditions on one grid with {{x/n_cells}} cells. Each run has the pressure
  coefficient and the wall shear stress on {{x/n_faces}} wing faces, and the loads.
- Computed data, not measurements. The wind-tunnel conditions are those of AGARD AR-138; the measured pressures are not part of this folder.
{{#if x/grid_g3}}
- The grid is coarse for drag: at the NASA condition CD is {{x/grid_g3/CD}} and CL {{x/grid_g3/CL}} the finer grid g3.
{{/if}}
{{#if x/flow}}
- In {{x/flow/n}} runs the flow separates behind the leading edge{{#if x/flow/shock}}, in {{x/flow/shock/n}} more behind the shock{{/if}}. These runs are less certain than the others and marked in `regimes.csv`: see "Known errors and limits".
{{/if}}
- Not for design decisions.

## Why it was made

To train and test surrogate models of the surface pressure of a transonic wing, with a test at conditions for which wind-tunnel pressures exist.

## Files

{{table:files}}

Axes: x downstream from the leading edge of the root, y along the span, z up. Cp is the static pressure minus the free-stream pressure, divided by the free-stream
dynamic pressure. The shear stress points the way the wall is dragged. Loads refer to the area {{facts/reference/S_ref|.4f}} square metres of the half wing and, for CMy, to the
length {{facts/reference/c_ref|.4f}} m about the leading edge of the root.

{{table:columns}}

## How the runs were made

- **Shape.** ONERA M6 with sharp trailing edge and rounded tip, half model on a symmetry plane, in the size of the tunnel model.
- **Grid g2.** NASA TMR grid generator, {{x/n_cells}} cells: {{facts/grid/around}} faces around the section, {{facts/grid/along}} along the span with the tip,
  {{facts/grid/layers}} layers, first node {{facts/grid/first_node_um|.2f}} micrometres above the wall, median growth {{facts/grid/growth_median|.3f}}, far field at
  {{facts/grid/far_field_root_chords|.0f}} root chords. Details in `cfd/mesh/MESH_REPORT.md`.
- **Solver.** HiSA in OpenFOAM, density based, pseudo-time stepping to a steady state. Flux {{facts/numerics/flux}}, limiter {{facts/numerics/limiter}}, convection of
  the turbulence variable `{{facts/numerics/turb_convection}}`.
- **Turbulence.** {{facts/model/turbulence}} ({{facts/model/variant}}), wall resolved. No transition is prescribed. An earlier version of this card said "fully turbulent".
  That is wrong for the nose: see "Known errors and limits".
- **Conditions.** Reynolds number {{facts/condition/re|.3g}} on {{facts/condition/re_length_m}} m, temperature {{facts/condition/T_inf|.0f}} K, ratio of specific heats
  {{facts/gas/gamma}}. Mach number and angle of attack vary.
- **Start.** Most runs start from a finished run at a nearby condition (`start_type`, `start_from`). The start changes the path to the steady state, not the equations
  that are solved. Some runs were continued or restarted (`solver_starts`).
- **Design.** A hull of corner and edge points first, then a scrambled Sobol sequence: `campaign/PLAN.md`, `campaign/design_train.csv`. Any prefix covers the range.

## Which runs are in

A run is accepted by its convergence only, never by how well a model fits it. The rule was written before the sweep was complete: `surrogate/m6/RULES.md`.

- The solver monitor calls it converged: over the last {{facts/monitor/window}} iterations CL moves by at most {{facts/monitor/cl_tol_pct}} %, CD by at most
  {{facts/monitor/cd_tol_counts}} counts, CMy by at most {{facts/monitor/cm_tol_pct}} %.
- Below {{dataset/acceptance/low_alpha_deg}} deg the lift is close to zero and a percentage of it has no meaning. There the ranges are read as absolute values:
  {{dataset/acceptance/low_alpha_range/CL}} in CL and {{dataset/acceptance/low_alpha_range/CMy}} in CMy. Such runs are marked in `accepted_by`.
{{#if x/absolute}}
  Accepted this way: {{x/absolute}}.
{{/if}}
- The iterative uncertainty is small enough:

{{table:limits}}

{{#if x/drop}}
What is steady are the loads. The residual levels off about two orders below that of a uniform start ({{x/drop/low|.1f}} to {{x/drop/high|.1f}} orders, column `residual_drop_orders`). Every run starts from another solution, so its residual ends above its own first value.
The monitor accepts {{x/drop/limit|.0f}} orders or a residual that stays level. Every run here was accepted by the second part.
{{/if}}

Runs that are not in, with the reason:

{{table:excluded}}

They are not replaced by an average over a limit cycle, by another grid or by other settings.

## Checks of the build

The build stops if one of these fails. Largest value found in the accepted runs beside the limit:

- Same faces in the same order: largest shift of a face centre {{dataset/checks/largest_shift_of_a_face_centre_m|.1e}} m, limit {{dataset/tolerances/face_centre_m|.0e}} m.
- Loads integrated from the faces against the loads of the solver: CL {{dataset/checks/largest_load_difference/CL|.1e}}, limit {{dataset/tolerances/loads/CL|.0e}}; CD
  {{dataset/checks/largest_load_difference/CD|.1e}}, limit {{dataset/tolerances/loads/CD|.0e}}; CMy {{dataset/checks/largest_load_difference/CMy|.1e}}, limit
  {{dataset/tolerances/loads/CMy|.0e}}.
- Largest Cp minus the isentropic stagnation value: {{dataset/checks/largest_cp_minus_stagnation|.3f}}, limit {{dataset/tolerances/cp_above_stagnation}}.
- Condition of the run equal to the design, no condition twice, no value that is not finite, the same solver settings in all runs.
- Free stream of the stored solution equal to the design, read back from the far field of every run. Most runs start from a neighbouring solution, and a leftover free
  stream would not show in the loads. Made by `campaign/far_field.py`, which is separate from the build; one row for each run in `campaign/far_field.csv`.
- No cell of a stored solution colder than a local Mach number of three would make it. A few broken cells would not show in the loads either. Same script and table. The
  other end is counted there, not limited: a few cells, most of them at the sharp trailing edge, are more than five percent hotter than the stagnation temperature.

## Known errors and limits

- **Grid.** One grid for all runs. Change of the loads with the grid:

{{table:grid}}

  Reynolds numbers refer to the length {{facts/condition/re_length_m}} m. A change between grids is a difference, not a bound on the error.
{{#if x/u95}}
  The validation report estimates the uncertainty of this grid at {{x/u95/n}} conditions, as an interval of {{x/u95/level}} %:

{{table:u95}}

  So the loads of a run are values of this grid, not of the wing. That holds most of all for the drag, and its error is no constant offset: from g2 to g3 it changes by
  {{x/u95/cd_from|+.1f}} to {{x/u95/cd_to|+.1f}} counts, depending on the condition. Carried on to zero cell size, the errors of two conditions differ by about
  {{x/u95/apart2|.0f}} counts with second order and by about {{x/u95/apart1|.0f}} with first order. So a difference in drag below about {{x/u95/limit}} counts between two conditions is not resolved on this grid, and a larger one may not be either.
{{/if}}
- **Shocks** are spread over a few cells. The chordwise cell size at the shock is in the table by station in the model card.
- **Tip.** The grid at the rounded tip is strongly skewed: angles up to {{facts/grid/non_orthogonality_max_deg|.0f}} degrees, {{facts/grid/severe_share_pct|.1f}} % of the
  internal faces severely non-orthogonal by the definition of checkMesh. The stations 0.96 and 0.99 lie next to it. Treat them with care.
{{#if x/flow}}
- **Separated flow, behind the nose.** In {{x/flow/n}} runs the flow over the outer wing separates behind the leading edge: {{x/flow/n_train}} design points{{#if x/flow/tests}} and the tunnel tests {{x/flow/tests}}{{/if}}. A run counts if
  the wall shear points upstream on at least {{x/flow/limit_pct|.0f}} % of the upper surface between {{x/flow/patch_pct}} % chord and between {{x/flow/span}} of the semispan.
{{#if x/flow/shock}}
- **Separated flow, behind the shock.** In {{x/flow/shock/n}} more runs the flow stays attached at the nose and separates further aft, right behind the shock. A run counts as this kind if the wall shear points upstream on at least
  {{x/flow/shock/limit|.0f}} % of the upper surface over the whole chord, on the same part of the span. They have {{x/flow/shock/low|.0f}} to {{x/flow/shock/high|.0f}} %, the next run has {{x/flow/shock/next|.0f}} %. This limit was drawn after the results were known.
{{/if}}

{{table:separated}}

  Each of these solutions was computed on this grid and from one start (`start_from`){{#if x/flow/starts}}:
  {{x/flow/starts/separated}} of them{{#if x/flow/starts/tests}}, the tunnel tests {{x/flow/tests}} included,{{/if}} from a run that is separated itself, the other {{x/flow/starts/attached}} from one that is not{{/if}} (counted for the separation behind the nose). Whether the
  start matters was tested at one condition, the tunnel test at the highest angle near the Mach number of the NASA case: from an attached flow the same settings end in the same separated solution. The section
  "Scenario runs" of the validation report shows it, and also a run of that test on the next finer grid; that run had not settled when it ended, and the flow in its last solution is separated as well. The grid studies above cover flow without this separation only.
  But at the one with the highest angle the reversed flow behind the nose grows from grid to grid, up to just below its limit, while the separated area of the whole wing shrinks, and the pressure on the outer wing moves away from the
  tunnel readings (validation report, section "All other tunnel tests"). So a run near the edge of separation can lie on the other side of it on a finer grid.
{{/if}}
- **Nose.** With the settings of this project the boundary layer is not turbulent from the leading edge on.{{#if x/flow/nose_pct}} On the upper side it stays laminar over about the first {{x/flow/nose_pct}} % of
  the chord: there the skin friction has a minimum and rises behind it, in all {{x/flow/n_rest}} runs that do not separate at the nose.{{/if}} It is not what separates the
  flow at that tunnel test: with another scheme for the gradient of the velocity and with a second solver the layer is turbulent from the first cells on, and the flow separates there as well ("Scenario runs" in the
  validation report). None of these runs is in this dataset.
- **Physics.** One turbulence model. No tunnel walls, no deformation, no unsteady flow, no model for transition.
- **Loads** have no tunnel counterpart: AR-138 has pressures only.

## Splits

- `train`: design points, in {{dataset/folds}} folds for cross-validation. Column `fold`. `design_order` gives nested subsets.
- `tunnel`: conditions of the wind-tunnel tests. Never used for training or tuning. A user should do the same, or say so.
{{#if hidden_counts}}
- {{hidden_counts/planned}} further points with the same settings are kept private as a hidden test.
{{#if hidden_counts/outside_design}}
  {{hidden_counts/outside_design}} of them lie outside the envelope; their conditions stood in the project's plan while the surrogate was built.
{{/if}}
{{/if}}

## Uses

- Meant for: surrogate models of surface pressure and loads, active learning, uncertainty methods, teaching.
- Not meant for: design, statements about a real aircraft, ranking of turbulence models.

## Every run

{{table:runs}}

U_it is the iterative uncertainty of the solver: the largest of half range, drift and Ferziger estimate.

## Author, licence, citation, AI assistance

- Author and contact: {{owner:author and contact}}
- Licence: {{owner:licence}}
- How to cite: {{owner:citation}}
- Use of AI assistance: {{owner:statement on AI assistance}}
- Updates: {{owner:who maintains the dataset}}

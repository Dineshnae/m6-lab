<!-- Template of report/VALIDATION_REPORT.md. The generator (m6val/report.py) refuses any digit typed here that is not a name or a confidence level: every number comes from report/validation/validation.json. This comment is not copied into the report.
Do not edit the report itself, the next run replaces it. Text belongs in this file, answers to the marked questions in `analysis/validation/comments.json`. -->
# Validation report: pressure on the ONERA M6 wing, HiSA against the AR-138 wind-tunnel tests

Made on {{created}} by `analysis/validation/run.py`. Every number comes from `report/validation/validation.json`.

{{#true:development}}
> **DEVELOPMENT DATA.** This version was made from {{text:development.label}}. It shows how the report works. None of its numbers is a result of this project.
{{/true}}

{{#true:tunnel_table.preliminary}}
> **PRELIMINARY TUNNEL TABLE.** The tunnel pressures come from `{{text:tunnel_table.file}}`, a first transcription of the scanned report that has not been checked completely. Final numbers need the final table.
{{/true}}

## Summary

Steady Reynolds-averaged simulations with the Spalart-Allmaras model are compared with the surface pressure measured in the wind tunnel and published in AGARD AR-138. The report also says how large the numerical error of the simulations is. All targets were fixed in the plan `{{text:plan.path}}`. {{#true:plan.recorded_utc}}Its sha256 (`{{text:plan.sha256}}`) was recorded on {{text:plan.recorded_utc}}, and the file has not changed since.{{else}}The time at which it was fixed is not recorded.{{/true}} The next section says which runs of this wing existed by then.

{{table:targets_report}}

Targets with a pass mark: {{targets.n_mark}}. Met: {{targets.n_met}}. Missed: {{targets.n_missed}}. Not judged, or only in part: {{targets.n_open}}. {{n_counted}} of {{n_cases}} records in the case folder pass the selection rules (appendix B). Appendix A lists every record, and why one does not count; runs that broke down and were repeated are listed there too. The labelled scenario runs are not among these records. A target without its runs is "not evaluated", never met. Numbers of a run that does not count are labelled "for information" wherever they appear.

## What was known when the targets were fixed

The plan says: "At this time no M6 simulation of this project had been run or post-processed; only solver timing tests on shipped examples existed." That is correct for the cases and grids of this project. But the shipped examples of both solvers contain this same wing, close to the conditions of the comparison:

{{#true:before_plan}}
{{table:before_plan}}

The SU2 example is an inviscid flow. It ran to its end before the plan was written, and it prints CL and CD. The HiSA examples of that time were stopped after a few iterations to measure speed; they computed no forces and stored no pressure. No run of this list was compared with the tunnel, and no number of this report comes from one of them.
{{else}}
The list of these runs is missing (see "Known problems of the inputs").
{{/true}}

The tunnel pressures and NASA's results are published and were known too. The limits of V3 and V4 are derived from NASA's values.

## Intended use

The simulations are made to build a dataset of surface pressure over Mach number and angle of attack, for training and testing surrogate models. They are not made for predicting drag to design accuracy, for buffet, or for certification work.

The comparison gives, for every pressure tap, the difference between simulation and measurement and the uncertainty of that difference. AR-138 publishes no forces. Lift, drag and pitching moment are therefore only verified: they are compared with finer grids, with the values of NASA's codes and with a second solver, never with the tunnel.

{{comment:IC-USE|Does this comparison support the intended use? State the range of Mach number and angle of attack in which the dataset may be used, and the limits the surrogate has to carry.}}

## Model and numerics

- Solver: {{model.solver}}, built on {{model.openfoam}}. Second solver: {{model.su2}}.
{{#has:model.turbulence}}
- Turbulence model: {{model.turbulence}} ({{model.variant}}), wall treatment {{model.wall_treatment}}. No trip is set: the model itself decides where the boundary layer becomes turbulent. In the HiSA runs the layer stays laminar over a short stretch behind the leading edge (section "Where the boundary layer becomes turbulent").
- Schemes: convective flux {{model.flux}}, limiter {{model.limiter}} for pressure and temperature and {{model.limiter_U}} for velocity, convection of the turbulence variable {{model.turb_convection}}. Read from the record {{model.case_id}}.
- Gas: air with the Sutherland law, free-stream temperature {{cond.T_inf|.0f}} K.
{{else}}
- The turbulence model, the schemes and the free-stream temperature are read from the records of the runs, and no HiSA record exists yet.
{{/has}}
- Model, schemes and template of every record that counts were compared with those of the frozen solver scripts (`analysis/validation/evidence/frozen_setup.json`). Only labelled scenario runs may differ. When the settings were frozen, and which variants were tried before, is recorded in `campaign/PLAN.md` (section on amendments).
{{#has:freestream.n}}
- Free stream: most runs start from the solution of a neighbouring condition, and a run that keeps the old free stream still gives plausible forces. So the free stream was read back from the far field of {{freestream.n}} stored solutions and compared with the design table (`campaign/far_field.py`): {{freestream.n_ok}} agree. The largest difference is {{freestream.mach|.1e}} in Mach number, {{freestream.alpha_deg|.1e}} degrees in angle of attack and {{freestream.p_percent|.1e}} % in pressure.
{{/has}}
{{#has:cells.n}}
- Every cell: a few broken cells show neither in the forces nor in the residuals. In a run outside this campaign, made for a benchmark task, four cells at the trailing edge were close to zero kelvin. Its forces were flat, yet the same run without such cells gave a lift more than one percent lower. So the script that reads back the free stream also reads the temperature of every cell of these solutions. {{cells.n_broken}} of {{cells.n}} have a cell colder than a local Mach number of {{cells.mach_limit|.0f}} would make it; the coldest cell of all belongs to Mach {{cells.mach_max|.1f}}. A few cells, most of them at the sharp trailing edge, are hotter than the stagnation temperature, which this flow cannot reach: by more than {{cells.hot_limit|.0f}} % in at most {{cells.hot_max}} cells of one run, and by {{cells.hot_percent|.0f}} % in the worst cell.
{{/has}}
- Reference values: area {{S_ref|.6f}} m², chord {{c_ref|.6f}} m, moment about the leading edge at the root, nose up positive.
- Geometry: the wing with a sharp trailing edge of the NASA Turbulence Modeling Resource. The wind-tunnel model has a blunt trailing edge and a chord that is {{geom.chord_difference_percent|.2f}} % shorter. A tap is compared at the same physical distance behind the leading edge.
- NASA numerical case: Mach {{cond.nasa_mach|.2f}}, angle of attack {{cond.nasa_alpha|.2f}} degrees, Reynolds number {{cond.nasa_re_million|.1f}} million on the root chord.
- Tunnel tests: the measured Mach number and angle of attack of each test, Reynolds number {{cond.tunnel_re_million|.2f}} million on the mean aerodynamic chord for test 2308.

## Tunnel data

{{#has:exp.n_values}}
AR-138 gives {{n_tests}} tests with {{n_taps}} pressure taps in seven sections each, {{exp.n_values}} readings in total (`{{text:tunnel_table.file}}`). {{exp.n_digital}} readings (tests 2308 and 2565) come from NASA's digital files, {{exp.n_scan}} were transcribed from the scanned report. {{#has:exp.n_readers_differ}}Each page was read twice, independently. The two readings differ in {{exp.n_readers_differ}} values, which were settled on enlarged scans. For the two tests that also exist as digital files, {{exp.n_check_wrong}} of {{exp.n_checked}} transcribed values are wrong. {{exp.n_doubtful}} values are hard to read in print although both readings agree; they are used.{{else}}The accuracy of the transcription is not known: {{why:exp.n_readers_differ}}.{{/has}} {{#true:tunnel_table.recorded_utc}}The sha256 of the table was recorded on {{text:tunnel_table.recorded_utc}} in `docs/plan/plans_recorded.txt` and {{#true:tunnel_table.recorded_unchanged}}has not changed{{else}}HAS CHANGED{{/true}} since.{{/true}}

AR-138 states an accuracy of ±{{dcp_exp|.2f}} in Cp at Mach {{cond.accuracy_mach|.2f}} and gives no confidence level. {{exp.n_flagged}} taps of section 5 (tap 5 and tap 45) repeat the readings of their neighbours in every test. They are flagged as suspect, kept in A1 and left out of A2, as the plan says.
{{else}}
No tunnel table was found, so no target of the tunnel comparison can be evaluated.
{{/has}}

## Grids

{{table:grid_properties}}

y+ is estimated from a flat-plate formula at the NASA case; the values of the runs are in the next section. The first grid point lies at twice the height of the cell centre. The grids come from NASA's public generator with one set of parameters and are geometrically similar. They are not NASA's own grid levels.

{{#has:mesh.share_over_threshold}}On G2, {{mesh.share_over_threshold|.1f}} % of the internal faces are more than {{mesh.threshold|.0f}} degrees non-orthogonal, nearly all of them at the rounded tip (`cfd/mesh/MESH_REPORT.md`). The share does not fall with refinement. Stations 6 and 7 lie next to this region.{{else}}The share of strongly non-orthogonal faces is not known: {{why:mesh.share_over_threshold}}.{{/has}}

## Verification

### Flat plate (V1)

{{#has:V1.difference_percent}}
On the finest grid run ({{V1.grid}}), the largest difference of the skin friction at x = {{lim.V1_x|.2f}} from the finest-grid values of NASA's codes CFL3D and FUN3D is {{V1.difference_percent|+.2f}} %. The limit is {{lim.V1_percent|.0f}} %. {{#true:flat_plate.settings_check.same}}The plate runs use the schemes and turbulence settings of the wing runs. {{text:flat_plate.settings_check.compared}} settings of the result file are equal to those of the frozen set-up.{{#true:flat_plate.settings_check.files_same}} The two files with all schemes and with the turbulence model have the same sha256 in the plate case and in the frozen set-up.{{/true}}{{/true}}{{#true:flat_plate.settings_check.text}}The settings of the plate runs are NOT those of the wing runs: {{text:flat_plate.settings_check.text}}.{{/true}} {{#true:flat_plate.settings_check.path_text}}They differ in settings that change the path to the steady state but not the discrete equations: {{text:flat_plate.settings_check.path_text}}.{{/true}}{{#true:flat_plate.settings_check.compared}}{{else}}The schemes have not been compared with those of the wing runs.{{/true}}{{#true:flat_plate.not_used}} A run on a finer grid that is not finished is listed in the table and not used.{{/true}}

{{figure:flat_plate|Skin friction on the flat plate against grid size, with NASA's codes on the same grids}}

{{table:flat_plate}}
{{else}}
Not evaluated: {{why:V1.difference_percent}}.
{{/has}}

### Grid study at the NASA case (V2)

{{table:grids}}

{{#true:grid_study.kind}}
The uncertainty rests on {{text:grid_study.label}}. With four or more grids the uncertainty U95 is the one of Eca and Hoekstra (2014). With three grids it is a grid convergence index with a bounded order. The Celik values (2008) use the finest three grids and are given for comparison, only where the three values are monotone and the formula has a solution.

{{table:grid_study}}

The factor is the safety factor of the method. The smaller of its two values is used only if the order is plausible. With four or more grids an order is quoted only if the fit is a power law with an order between a half and two, all differences have one sign and the scatter is small. With three grids the order solves three equations for three unknowns. Nothing shows how good it is, so no claim rests on it, and the order used for the uncertainty is kept between a half and two. Where three grids give no order, the value in the column U95 is three times the range of the values. That is a precautionary bound, not a 95 % value.

{{#true:grid_study.all_grids}}
All available grids together, for information:

{{table:grid_study_all}}
{{/true}}

Shock position on the upper surface at the seven stations. A section can have two compressions, and which one is steeper can change with the grid. The values follow the one that is steepest on the finest grid; the last column names the grids on which another one is steeper. The search covers x/c from {{shock_range.low|.2f}} to {{shock_range.high|.2f}}, so a position at the edge of this range can lie outside it:

{{table:shock_study}}

Pressure at the taps of the tunnel tests, one estimate per tap:

{{table:tap_study}}
{{else}}
No grid uncertainty yet: {{why:V2.summary}}.
{{/true}}

{{#true:grid_study.kind}}
The runs on G2 and G3 began as trial runs, before the settings were frozen. That they count only if their settings turn out identical to the frozen ones was written down before they ended. They are identical. When this was found, the forces of both runs were known (`campaign/PLAN.md`, amendments).
{{/true}}

{{figure:grid_convergence|Forces and moment against grid size at the NASA case, with NASA's codes}}

{{comment:IC-V2|Is the grid study good enough to quote the U95 of CL and CD? If no order was found, say which bound is used and why.}}

### NASA's codes at a similar grid size (V3) and at zero cell size (V4)

{{table:v3}}

{{#true:code_to_code.parts_text}}
V3 judges the total drag only, and the total hides its parts. {{text:code_to_code.parts_text}}

NASA notes that its run with FUN3D-FV used slightly wrong inputs (Reynolds number, temperature and reference area). This run sets the lower end of NASA's range of CL. Without it the verdict of V3 is the same.
{{/true}}

{{#true:scheme_spread.text}}
{{text:scheme_spread.text}} These runs were made after the settings had been frozen, and the settings stayed (`cfd/hisa/SCHEME_SENSITIVITY.md`). A run that is not converged gives the size of a change, not its last digit:

{{table:scheme_spread}}
{{/true}}

V4 asks whether the band of NASA's finest grids lies inside the interval of the HiSA grids at zero cell size. The band is the one that NASA's paper prints (Diskin and others, see References). NASA's public data file does not hold every run of that paper, so its lowest values are a little higher.

{{#true:continuum.parts}}
{{table:v4}}

The wider the interval, the easier this target is met. The U95 of the finest grid is {{grid.CL.U95_finest_percent|.1f}} % of CL and {{grid.CD.U95_finest_percent|.1f}} % of CD.
{{else}}
Not evaluated: {{why:V4.CL}}.
{{/true}}

{{comment:IC-V4|The target reads the interval around the extrapolated value. If the interval around the finest grid gives another verdict, say which one you rely on and why.}}

### Second solver on the same grid (V5)

{{table:v5}}

SU2 and HiSA share the grid, but not the discretisation. Both use the Spalart-Allmaras model; SU2 uses its negative branch and a slightly different laminar Prandtl number. The comparison shows how far two codes differ. It does not say which one is right. For V5 an SU2 run counts also if it ended as a limit cycle within the limits of the HiSA runs (appendix B). Its CL, CD and CMy are then means over the window, and half the range enters the iterative uncertainty.

{{#true:solutions.rows}}
How far the solutions of the NASA case are apart, as the RMS of the difference in Cp over the taps. The first column of numbers gives the distance from the measurement of test 2308:

{{table:solutions}}

{{#true:solutions.text}}
{{text:solutions.text}}
{{/true}}
{{/true}}

The comparison is not independent evidence. The limiter of the SU2 runs was chosen after several limiters had been tried on G1 and compared with NASA's values, and the one that came closest was taken (`cfd/su2/NOTES.md`). That was before the HiSA runs of this case had ended, and the choice was not changed afterwards (`campaign/PLAN.md`, amendments).

{{#has:limiter.g1.CD_counts}}
The choice matters as much as the limits of V5, {{lim.V5_CL_percent|.0f}} % in CL and {{lim.V5_CD_counts|.0f}} counts in CD. With {{limiter.other}} in place of {{limiter.used}}, CL of SU2 changes by {{limiter.g1.CL_percent|+.1f}} % on G1{{#has:limiter.g2.CL_percent}} and {{limiter.g2.CL_percent|+.1f}} % on G2{{/has}}, and CD by {{limiter.g1.CD_counts|+.1f}} counts on G1{{#has:limiter.g2.CD_counts}} and {{limiter.g2.CD_counts|+.1f}} counts on G2{{/has}}. So the result of V5 on G3 depends on this choice, and another limiter could turn it round:

{{table:limiter_spread}}
{{else}}
How much this choice changes the forces is not known here: {{why:limiter.g1.CD_counts}}.
{{/has}}

{{#true:scheme_spread.rows}}
The same holds for HiSA: its drag moves by a similar amount if its limiter or its flux is changed (table beside V3).
{{/true}}

{{comment:IC-V5|If the difference exceeds a limit, is it larger than the grid uncertainty of either code? What does it say about the influence of the numerical schemes?}}

### Where the boundary layer becomes turbulent

{{#true:boundary_layer.rows}}
No trip is set in any run. Both solvers have the same small eddy viscosity in the free stream, {{layer.free_stream|.2f}} times the laminar one, and the turbulence model decides where the layer becomes turbulent. To find the place, the largest eddy viscosity within {{layer.depth_percent|.0f}} % of the chord from the wall was read from the stored solutions. The table gives the position behind which it stays above the laminar viscosity. A value below a thousandth of the chord is the first cell behind the leading edge.

{{table:boundary_layer}}

{{text:boundary_layer.text}}{{#true:boundary_layer.friction_text}} {{text:boundary_layer.friction_text}}{{/true}}

Earlier versions of this report said that the boundary layer is turbulent from the leading edge. For HiSA that was wrong. V1 could not show it, because it looks at one point far behind the leading edge of a flat plate. In the tunnel the transition was free, and AR-138 does not say where it took place.

{{figure:boundary_layer|Near the nose at the NASA case, upper side: eddy viscosity in the wall layer and skin friction}}
{{else}}
Not measured: the file `analysis/validation/evidence/boundary_layer.json` is missing or holds no run that counts.
{{/true}}

### Iterative error (V6)

U_it is the largest of four estimates. Three are in the records: the remaining change from a decay fitted to the last fifth of the iterations, half the range over that fifth, and the drift between the last two tenths. The fourth is the change still to come, if the changes over the last four tenths of the run go on shrinking at the same rate. It was added later for the grid study (`campaign/PLAN.md`, amendments) and is used here for every run.{{#has:V6.n_values}} For {{V6.n_no_extrapolation}} of {{V6.n_values}} values it cannot be formed, because the changes show no trend. The other three stand alone there.{{/has}}{{#has:V6.n_steady}} {{V6.n_steady}} of the {{V6.n_values}} values still changed in one direction and hardly slower at the end. There the change still to come is formed with the largest ratio allowed, {{V6.steady_ratio|.2f}} from one tenth of the run to the next, and can be larger.{{/has}} U_h is the U95 of the same grid. The limit is a ratio of {{lim.V6_ratio|.1f}}. It is checked for every HiSA run that counts, also for the runs of the dataset, because appendix A lists the coefficients of all of them. U_h is known only at the NASA case, so it stands in for the other conditions.

{{#has:V6.n_cases}}
{{table:v6_report}}

{{#true:iterative.all_shown}}The table shows all {{V6.n_cases}} cases that count and lie on a grid of the study, the largest ratio first.{{else}}The table shows the {{V6.n_shown}} cases with the largest ratios, out of {{V6.n_cases}} that count and lie on a grid of the study. `report/validation/tables/v6.csv` has all of them.{{/true}}
{{else}}
Not evaluated: {{why:V6.n_cases}}.
{{/has}}

The records hold no iteration history of {{#true:iterative.not_covered}}the pressure and friction parts of the drag and of {{/true}}the pressure at the taps, so this part of the iterative error cannot be given.

### Uncertainty of the grid used for the dataset (V7)

{{table:v7}}

{{comment:IC-V7|Which statements of the dataset card does this uncertainty allow, and which have to change?}}

## Comparison with the tunnel: test 2308 (A1 to A4)

E is the simulated minus the measured Cp at a tap. Its uncertainty at a tap is u_val = sqrt(u_num^2 + u_input^2 + u_D^2), with u_num = U95 / {{k_num}} from the grid study, u_input from the uncertainty of Mach number and angle of attack, and u_D from the stated accuracy ±{{dcp_exp|.2f}}. The accuracy is read as a 95 % value (u_D = {{u_D.u95|.4f}}), as the plan says. Two other readings are listed: a uniform bound (u_D = {{u_D.uniform|.4f}}) and one standard deviation (u_D = {{u_D.one_sigma|.4f}}).

{{table:anchor}}

{{figure:cp_stations|Pressure at the seven stations, test 2308}}

{{#has:anchor.g3.rms}}
At {{anchor.g3.n_beyond}} of {{n_taps}} taps the difference is larger than 2 u_val. The stated uncertainties do not explain it there. What remains can be an error of the model, an effect of the tunnel that is not simulated{{#true:anchor.grids.g3.u_input_included}}{{else}}, the input uncertainty, which is not in u_val yet,{{/true}} or a wrong reading. At the other taps the difference is no larger than 2 u_val, so such errors cannot be seen there. That is not evidence of agreement: u_val has a median of {{anchor.g3.u_val_median|.3f}} and an RMS of {{anchor.g3.u_val_rms|.3f}}, against an RMS of E of {{anchor.g3.rms|.3f}}.

{{#true:anchor.grids.g3.u_num_included}}The grid uncertainty of every tap comes from the grid study at the NASA case, on the same grid.{{else}}The grid uncertainty is NOT in u_val, because no grid study with taps exists yet.{{/true}} The plan adds an iterative part to u_num. It is NOT included, because the records hold no iteration history of the pressure at the taps. {{#true:anchor.grids.g3.u_input_included}}The input uncertainty comes from runs with a changed Mach number and angle of attack on G2.{{else}}The input uncertainty is NOT in u_val: {{why:u_input.rms}}.{{/true}}

{{#has:transfer.rms_difference}}
Is the grid effect the same at both conditions? Over the taps, the RMS of Cp(G2) minus Cp(G3) is {{transfer.rms_nasa|.4f}} at the NASA case and {{transfer.rms_tunnel|.4f}} at test 2308. The two differences differ by {{transfer.rms_difference|.4f}} RMS.
{{else}}
Whether the grid effect is the same at both conditions has not been checked: {{why:transfer.rms_difference}}.
{{/has}}

Sections on G3:

{{table:anchor_sections}}

The worst section on G3 is section {{anchor.g3.worst_section}}. {{text:anchor.grids.g3.worst_why}}

Without the two flagged taps it is section {{anchor.g3.worst_clean}}, with an RMS of {{anchor.g3.worst_clean_rms|.4f}}. {{text:anchor.grids.g3.worst_clean_why}}

{{comment:IC-A3|Where the two shock errors differ, which one describes the comparison better?}}

{{comment:IC-A1|Explain the largest part of the error in engineering terms (shock position, leading edge, tip) with the table of sections. Do not attribute it to the tunnel unless a run shows it.}}
{{else}}
The comparison on G3 is not evaluated: {{why:anchor.g3.rms}}. {{#true:anchor.no_verdict}}{{else}}Values on G2, if there are any, are for information only.{{/true}}
{{/has}}

{{#has:anchor.g2.rms}}
Sections on G2, for information:

{{table:anchor_sections_g2}}
{{/has}}

The shock error is the position of the steepest compression in the simulation minus that in the measurement, on the upper surface. Where the measured curve has two compressions, the simulation can be steeper at the other one; "same compression" compares the simulation at the one that is steepest in the measurement. A3 is judged with the first number. Both curves are read at the tap positions, so an error is a multiple of the tap spacing. The last column gives the simulated shock in the full curve. The search covers x/c from {{shock_range.low|.2f}} to {{shock_range.high|.2f}}; a position at the edge of this range can lie outside it.

R is the multivariate measure of a section. It is near one if the stated uncertainties explain the difference. It is given for tunnel errors that are independent from tap to tap (rho 0) and strongly correlated (rho 0.9). No value is given for all taps together, because a high correlation hides a uniform bias.

{{figure:shock_span|Shock position along the span, test 2308}}

Where the squared error of all taps sits. The places come from the measured curves, so they are the same for every solution. NASA's solutions are at their own condition, and their numerical uncertainty is not known. Where the RMS of u_val is larger than the RMS of E, the uncertainty hides the error:

{{table:error_places}}

NASA's own solutions, scored on the same test with the same code. Their case is at Mach {{cond.nasa_mach|.2f}} and a slightly different Reynolds number, and their numerical uncertainty is not known:

{{table:nasa}}

{{#true:nasa_ranges.text}}
{{text:nasa_ranges.text}}
{{/true}}

{{#has:nasa.n_finest}}Of these {{nasa.n_finest}} solutions on NASA's finest grids, {{nasa.n_meet_A1}} would be within the limit of A1, {{nasa.n_meet_A2}} within that of A2 and {{nasa.n_meet_A3}} within that of A3.{{/has}}

## All other tunnel tests

Every test with a run on G2 is scored with the same rules. No target exists for these tests. The tests with {{text:expected_poor_rule.rule}} were marked in advance as likely to be poor, because steady RANS is not expected to predict large separation. {{text:expected_poor_rule.note}}

{{table:tests_report}}

The same metrics for each of the seven sections of every test, with the shock error and the measure R, are in `report/validation/tables/tests_sections.csv`.

{{#true:tests_without_run}}
Tests without a run on G2:

{{table:tests_missing}}
{{/true}}

{{#true:grid_study.main.taps}}u_val of these tests contains the grid uncertainty of G2 at the NASA case and u_D. That grid uncertainty is large where the shock stands at the NASA case. In a test with the shock at another place it is too large at some taps and too small at others, so the share of taps within 2 u_val is only a rough guide here.{{else}}u_val of these tests contains only u_D, because no grid study with taps exists yet.{{/true}} u_val contains no input uncertainty here, because the runs for it exist only at test 2308. AR-138 states the accuracy of Cp at Mach {{cond.accuracy_mach|.2f}} only.

{{figure:error_map|Error of every tunnel test over Mach number and angle of attack}}

{{figure:parity|Simulated against measured pressure at every tap of the tests outside the marked group}}

Worst section of each test. The two flagged taps of section 5 make that section the worst one in many tests, so the section that is worst without them is given too:

{{table:tests_why}}

{{#true:trailing}}
At which angle does the pressure recovery at the trailing edge of the outer wing break down? Behind the shock the pressure normally rises to a value above that of the free stream at the trailing edge. When separated flow reaches the trailing edge, this recovery is lost and the pressure there falls quickly with the angle of attack (trailing-edge divergence, Pearcey and others). The taps show this in the tunnel, and the same places show it in the simulation. The table gives the angle at which the mean Cp of the upper taps near the trailing edge at stations 4 to 6 falls below zero, with straight lines between the tests. It was added after the runs were known, and no target belongs to it:

{{table:trailing}}

{{figure:trailing_edge|Pressure near the trailing edge of the outer wing over the angle of attack, tunnel and simulation}}

{{text:trailing.text}} {{text:trailing.stations_text}}
{{#true:trailing.shear_text}}

{{text:trailing.shear_text}}
{{/true}}

The values of every test are in `report/validation/tables/trailing_tests.csv`.
{{/true}}

{{#true:refinement}}
Does a finer grid come closer to the tunnel? The runs of the grid studies, scored on each grid against the tunnel test next to their condition. This table was added after the runs, no target belongs to it, and the conditions differ by the small amounts given:

{{table:refinement}}

{{figure:refinement_cp|Pressure on ever finer grids against the tunnel, at two conditions}}
{{/true}}

{{comment:IC-TESTS|Which of the tests outside the marked group are worst, and what do they have in common?}}

### Scenario runs

{{#true:scenarios.runs}}
At angles of attack of five and six degrees near the Mach number of test 2308 the simulated flow separates on the outer half of the wing, close behind the leading edge towards the tip, and the error against the tunnel is several times that of test 2308. Labelled runs are to show where that comes from: test 2565 with a plain scheme for the gradient of the velocity (`Gauss linear`), with the frozen settings from an attached flow and with SU2, and the plain scheme at two more tests, all on G2.{{#true:scenarios.grid.text}} The frozen settings on a finer grid came later{{#true:scenarios.model.text}}, and last SU2 with the SST model at test 2565 and at test 2308{{/true}}.{{/true}} The runs were planned after the results of these tests were known (`campaign/PLAN.md`, block S).

They are no results: they count for no target, stand in no other table, figure or number of this report, and are not in the dataset or the surrogate. Nothing here is a claim of agreement with an experiment. The scenario runs that `docs/plan/validation_plan.md` had foreseen are among them: test 2308 with a slightly higher and a slightly lower angle of attack, and with the SST model. The grid of NASA's codes, marked "if time allows" there, was not used.

{{text:scenarios.definition}}

{{#has:n_scenarios}}
Ended so far: {{n_scenarios}} of {{n_scenarios_planned}} planned runs.{{#true:scenarios.free_text}} {{text:scenarios.free_text}}{{/true}} For each test the first row is the run of this report:

{{table:scenario_state}}

{{#true:scenarios.ramp_text}}
{{text:scenarios.ramp_text}}

{{/true}}
{{#true:scenarios.shock_text}}
{{text:scenarios.shock_text}}
{{/true}}

RMS of the difference from the tunnel at the taps:

{{table:scenario_tunnel}}

RMS of the change of Cp at the taps against the run of this report:

{{table:scenario_change}}

Lift, drag and skin friction near the nose:

{{table:scenario_loads}}

{{figure:scenario_cp|Scenario runs of test 2565: pressure at three stations}}
{{else}}
No scenario run has ended yet.
{{/has}}

{{#true:scenarios.open}}
Not there, or not to be read as a steady state:

{{text:scenarios.open}}
{{/true}}

{{#true:scenarios.rule}}
The rule for reading the three runs of test 2565 was written down before any of them had a result: "{{text:scenarios.rule}}"

{{#true:scenarios.reading.text}}
{{text:scenarios.reading.text}}
{{/true}}
{{/true}}

{{#true:scenarios.grid.text}}
{{text:scenarios.grid.text}}

{{#true:scenarios.grid.rule}}
How that run would be read was written down before it started: "{{text:scenarios.grid.rule}}"
{{/true}}
{{/true}}

{{#true:scenarios.model.text}}
{{text:scenarios.model.text}}

{{#true:scenarios.model.rule}}
This reading was written down before the run started as well: "{{text:scenarios.model.rule}}"
{{/true}}
{{/true}}

{{#true:scenarios.angle_text}}
{{text:scenarios.angle_text}}
{{/true}}

{{comment:IC-CAUSE|Do others find the same flow at this test?}}
{{else}}
No scenario run is planned.
{{/true}}

## Uncertainty

The parts of u_val at the taps of test 2308. They are taken as independent. A part that is missing is not zero, it is not known:

{{table:budget}}

{{#has:budget.g3.grid_share}}On G3 the grid part makes up {{budget.g3.grid_share|.1f}} % of the mean square of u_val. {{/has}}If the RMS of a part is far above its median, a few taps carry most of it. The table of places in the section on test 2308 shows where. An interval of ± 2 u_val stands for about 95 % only if the errors are normally distributed. At taps near a shock this cannot be assumed.

Not in u_val are the error of the turbulence model and the effects of the tunnel, which are what E is meant to show. Also missing are the error caused by the poor cells at the tip and the change of the grid uncertainty from the NASA case to the condition of a test.

Lift, drag and pitching moment are not compared with the tunnel. Their grid uncertainty is in the tables of V2 (finest grid) and V7 (G2), their iterative uncertainty in the table of V6.

## Iteration histories

{{#has:conv.window}}
A HiSA run counts as converged if, over the last {{conv.window|.0f}} iterations, CL stays within {{conv.cl_tol_pct|.1f}} %, CD within {{conv.cd_tol_counts|.1f}} counts and CMy within {{conv.cm_tol_pct|.1f}} %, and if the residual lies at least {{conv.residual_orders|.0f}} orders of magnitude below that of a uniform start or stays level.

{{#true:residual.text}}{{text:residual.text}}{{/true}}{{#has:conv.n_level}} Where the residual stayed level, "converged" means that the forces are steady, not that the residual is small.{{/has}}

{{#has:conv.n_absolute}}Below an angle of attack of {{near_zero.alpha_deg|.1f}} degrees a percentage of CL or CMy means nothing. There a run counts if CL stays within {{near_zero.CL|.1e}}, CMy within {{near_zero.CMy|.1e}} and CD within {{near_zero.CD_counts|.1f}} counts, whatever word its monitor ended with (appendix B). {{conv.n_absolute}} runs count in this way.{{/has}}

SU2 runs stop by a rule on the same three coefficients without a condition on the residual (`cfd/su2/monitor.py`).
{{else}}
The convergence rule cannot be quoted: {{why:conv.window}}.
{{/has}}

{{figure:histories|Residual and force histories of the main cases}}

## What this report does not show

- AR-138 publishes no forces. Nothing here compares lift, drag or pitching moment with the tunnel.
- Tunnel walls, the splitter plate at the wing root, free transition, a possible upwash and the bending of the model are neither simulated nor corrected. They are part of the difference E. This report does not say how large they are.
- AR-138 states the accuracy of Cp at one Mach number and without a confidence level. Reading it as a 95 % value is an assumption.
- Where the flow separates over a large area, steady RANS is not expected to predict the pressure. Results of the marked tests are not as reliable as those of test 2308.
- The simulated wing has a sharp trailing edge, the model a blunt one. The comparison close to the trailing edge is affected.
- The grids are of poor quality at the rounded tip on every level, so a comparison within this grid family cannot show an error caused by it. This concerns stations 6 and 7 first.
- The grid uncertainty comes from one condition and is applied to others. For most tests this is an assumption.
- The input uncertainty covers Mach number and angle of attack only.
- Tap 11 of section 5 shows the same pattern as the two flagged taps. It stays in, because the plan was fixed with two taps.
- Nothing here says anything about the surrogate model.

## Provenance and how to repeat

One command remakes this file and everything in `report/validation/`:

```
python analysis/validation/run.py
```

It reads the case records, the tunnel table, NASA's files, the flat-plate result and the facts in `analysis/validation/evidence/`, which `collect.sh` in that folder collects from the machines. `analysis/validation/refresh.sh` does the same on machine 2 for the laptop. Every table is also in `report/validation/tables/` as CSV with full precision. `values.csv` lists each number quoted in the text with its unit, definition, status and case ids. `fields.csv` gives the unit and definition of the numbers in the tables. `files.csv` lists the sha256 of every file that was read.

{{table:provenance_report}}

Records used, with the first digits of the sha256 of their files:

{{table:case_files}}

{{table:versions}}

Known problems of the inputs:

{{text:problems_text}}

## References

{{text:references}}

## Appendix A: every run, also those that failed or do not count

Every record in the case folder, except the scenario runs, which have their own section. If a run was continued, its wall time covers all parts, provided a campaign table lists the run. Without such a row it is the time of the last part.

{{table:cases_report}}

Runs that broke down or were interrupted. They leave no record in the case folder, so they are listed from the campaign tables:

{{#true:campaign_tables}}
{{#true:failed_runs}}
{{table:failed_runs}}
{{else}}
No such run, by the tables that were read.
{{/true}}

Read were: {{text:campaign_tables}}.
{{else}}
Not known, because no campaign table was found.
{{/true}}

{{#true:cases_not_run}}
Planned public cases without a record, by reason. `report/validation/tables/cases_not_run.csv` names all of them:

{{table:missing_runs}}
{{else}}
Every planned public case has a record.
{{/true}}

## Appendix B: selection rules

{{text:selection_rules}}

## Appendix C: targets as written in the plan

{{text:plan_text}}

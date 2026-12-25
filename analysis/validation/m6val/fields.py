"""Unit and definition of every number in the structured blocks of validation.json (the numbers behind the tables).

The entries of the block `values` carry their own unit and definition. RULE says how the others are looked up; it is written
to validation.json (`fields_rule`) and to the first row of tables/fields.csv. tests/test_report.py fails if a number has no entry.
"""
from __future__ import annotations

import re

RULE = ("A number of a block is looked up as `block.field`, then as `parent.field`, then as `field`. The keys of a map are labels, not fields: grids (g1), stations (1 to 7), "
        "codes (CFL3D), correlations (rho=0), outcomes and settings. `anchor.grids.g3.metrics.sections.5.rms` is the field `rms`. The entries of `values` have their own unit and definition.")
TEXT = """
# constants and counts
k | - | coverage factor: standard uncertainty = U95 / k
u_D | Cp | standard uncertainty of a tunnel reading for each reading of the stated accuracy
u_mach | - | standard uncertainty of the Mach number, the stated accuracy read as a uniform bound
u_alpha_deg | deg | standard uncertainty of the angle of attack, the stated accuracy read as a uniform bound
S_ref | m2 | reference area of the half wing
c_ref | m | reference chord
b | m | semispan
c_root | m | root chord of the simulated wing
stations | - | distance of the station from the root over the semispan
alpha_min | deg | lowest angle of attack of the group marked in advance
mach_min | - | lowest nominal Mach number of the group marked in advance
tests | tests | tests in the tunnel table
rows | values | readings in the tunnel table
status_counts | values | readings by the outcome of the transcription
source_counts | values | readings by source
readers_differ | values | readings in which the two transcriptions differ
checked | values | transcribed readings that can be compared with NASA's digital files
check_wrong | values | of these, transcribed wrongly

# conditions
mach | - | Mach number
alpha_deg | deg | angle of attack
condition_difference.mach | - | Mach number of the run minus that of the test
d_mach | - | Mach number of the tunnel test minus that of the grid study
d_alpha_deg | deg | angle of attack of the tunnel test minus that of the grid study
rms_inner | Cp | root mean square of simulated minus measured Cp, taps of sections 1 to 4
rms_outer | Cp | root mean square of simulated minus measured Cp, taps of sections 5 to 7
reversed_outer | - | mean over sections 5 to 7: share of the upper surface around the section with negative streamwise wall shear
reversed_whole | - | share of the whole upper surface with negative streamwise wall shear
condition_difference.alpha_deg | deg | angle of attack of the run minus that of the test
re_percent | % | Reynolds number per metre of the run against that of the test
mach_limit | - | largest difference in Mach number for which a run is matched with a test
alpha_limit_deg | deg | largest difference in angle of attack for which a run is matched with a test
nominal_mach | - | nominal Mach number of the group of tests
re_million | million | Reynolds number of the test on the mean aerodynamic chord
re | - | Reynolds number of the run on the length re_length_m
re_length_m | m | length of the Reynolds number
re_per_m | 1/m | Reynolds number per metre
T_inf | K | free-stream static temperature
test | - | number of the tunnel test
taps | taps | pressure taps of the test

# grids and runs
cells | cells | size of the grid
faces_around_section | faces | wall faces around a wing section
faces_along_span | faces | wall faces along the span, tip included
first_cell_height_um | um | height of the first cell at the wall
y_plus_estimate | - | y+ at the centre of the first cell, estimated with a flat-plate formula at the NASA case
growth | - | median growth ratio of the cells away from the wall
max_non_orthogonality_deg | deg | largest non-orthogonality of a face
share_over_70_deg_percent | % | internal faces more than 70 degrees non-orthogonal
y_plus_mean | - | mean y+ at the centre of the first cell
y_plus_max | - | largest y+ at the centre of the first cell
iterations | iterations | iterations of the run
wall_time_s | s | wall time of the run
cores | cores | cores of the run
cfl_limit | - | limit of the pseudo-time Courant number
residual_drop_orders | orders | orders of magnitude by which the norm of the five flow residuals lies below that of a uniform start at the end of the run
flat_plate.residual_drop_orders | orders | fall of the density residual in orders of magnitude
residual_start_orders | orders | the same distance at the first iteration of the run; a run that starts from another solution starts low
start_orders | orders | the same distance at the first iteration of the run
end_orders | orders | the same distance at the end of the run
residual.n | runs | HiSA runs used here
n_level | runs | of these, runs whose residual stayed level before the distance was large enough on its own
seconds_after_plan | s | end of the run minus the time at which the hash of the plan was recorded
CL | - | lift coefficient
CD | - | drag coefficient
CDp | - | pressure part of the drag coefficient
CDv | - | friction part of the drag coefficient
CMy | - | pitching moment coefficient about the leading edge at the root, nose up positive
CL_range | - | range of CL over the last window of iterations
CD_range | - | range of CD over the last window of iterations
CMy_range | - | range of CMy over the last window of iterations
CL_window_range | - | range of CL over the last window of iterations
CD_window_range | - | range of CD over the last window of iterations
CMy_window_range | - | range of CMy over the last window of iterations
window_mean | - | mean of the coefficient over the last fifth of the iterations
nasa_forces.n | cells or nodes | size of the grid of NASA's solution (nodes for FUN3D)
code_to_code.n | cells or nodes | size of the grid of NASA's solution (nodes for FUN3D)
continuum.n | cells or nodes | size of the grid of NASA's solution (nodes for FUN3D)

# grid study
h | - | cell size relative to the finest grid
flat_plate.h | - | cell size as given in the result file of the flat plate
n_grids | grids | grids of the study
values | as the quantity | values on the grids, finest first
U95 | as the quantity | grid uncertainty meant as a 95 % value; without an order a precautionary bound
U95_percent | % | the same in percent of the value on that grid
U95_rms | Cp | RMS over the taps of U95
U95_median | Cp | median over the taps of U95
U95_max | Cp | largest U95 at a tap
n_reliable_order | taps | taps with an order that may be claimed
branch_count | taps | taps by the rule that gave their U95
extrapolated | as the quantity | estimate at zero cell size
p | - | observed order
p_used | - | order used for U95
Fs | - | safety factor
sigma | as the quantity | standard deviation of the fit
Delta | as the quantity | range of the values over the number of grids minus one
coeffs | as the quantity | coefficients of h to the powers `exps`
exps | - | exponents of the fit
celik.R | - | convergence ratio of the finest three grids
celik.f_ext | as the quantity | extrapolated value
celik.e_a | - | relative difference of the two finest grids, as a fraction
celik.e_ext | - | relative difference of the finest grid from the extrapolated value, as a fraction
celik.gci | - | grid convergence index of the finest grid, as a fraction
celik.U | as the quantity | the same as an absolute value
x_c | chord | position of the steepest compression on the upper surface, on the chord of the simulated wing
largest.x_c | chord | position of the tap on the chord of the tunnel model
steepest_x_c | chord | position of the steepest compression on each grid, whichever compression that is
half_width | chord | half the spacing of the points there

# comparison with NASA and with the second solver
CL_vs_nasa_percent | % | CL of HiSA against each NASA code at a similar grid size
CD_vs_nasa_percent | % | CD of HiSA against each NASA code at a similar grid size
code_to_code.limits | - | limits of target V3
continuum.limits | - | limits of target V4
finest_value | - | value on the finest grid
interval | - | estimate at zero cell size minus and plus U95
interval_around_finest | - | value on the finest grid minus and plus U95
hisa | as the quantity | value of HiSA
su2 | as the quantity | value of SU2
difference | as the quantity | SU2 minus HiSA
difference_same_compression | chord | SU2 minus HiSA on the compression that is steepest in HiSA
percent | % | SU2 minus HiSA in percent of HiSA
own_difference | as the quantity | SU2 minus HiSA with the forces that each solver prints itself
own_percent | % | the same in percent of HiSA
own_CL_percent | % | CL of SU2 minus HiSA with the forces that each solver prints itself
own_CD_counts | counts | the same for CD, in counts
U_it_hisa | as the quantity | iterative uncertainty of the HiSA run, from its record
U_it_su2 | as the quantity | iterative uncertainty of the SU2 run; for a limit cycle that counts for V5 at least half the range over the window
CL_percent | % | V5: CL of SU2 minus HiSA; V7: U95 of CL on G2
limiter_spread.CL_percent | % | CL of SU2 with the other limiter minus that with the limiter used
limiter_spread.CD_counts | counts | the same for CD, in counts
other_CD_window_range_counts | counts | range of CD over the window of the run with the other limiter
CD_percent | % | V7: U95 of CD on G2
CD_counts | counts | CD of SU2 minus HiSA, one count is 0.0001
shock_max | chord | largest difference of the shock position, SU2 minus HiSA, at the stations of target V5
checks.stations | - | stations of target V5
numbers.stations | - | stations of target V5
U_it | - | iterative uncertainty, the larger of the next two
window_estimate | - | iterative uncertainty of the record: the largest of three estimates over the end of the run
still_to_come | - | change after the last iteration, extrapolated from the changes over the last four tenths of the run; a lower bound where `trend` is steady
n_values | - | number of values checked, cases times coefficients
n_no_extrapolation | - | number of values without a trend, for which `still_to_come` cannot be formed
n_steady | - | number of values that still changed at a steady rate, for which `still_to_come` is only a lower bound
U_h | - | U95 of the same grid
ratio | - | U_it / U_h
sweep_grid.value | - | value on G2

# targets
targets.value | as the target | value that is compared with the target
largest_diff_percent | % | largest difference of the skin friction from NASA's finest-grid values
x | - | station on the plate
reference | - | skin friction on NASA's finest grids
largest_ratio | - | largest U_it / U_h
n_cases | cases | cases checked
corners_evaluated | conditions | conditions other than the NASA case with a grid study that contains G2
rms_literal | Cp | RMS with the shock region taken on every surface, as the words of A2 say
n_literal | taps | taps left by that reading
errors | chord | shock position of the simulation minus that of the measurement
same_branch | chord | the same on the compression that is steepest in the measurement
measured | chord | shock position in the readings by the rule of the plan, in a section where the simulation is steepest at another compression
simulated | chord | shock position in the simulation there, read at the taps
other | chord | shock position in the simulation there minus the steepest compression of the readings within 0.1 chord of it
search_from | chord | start of the range in which the rule of the plan looks for the shock
targets.largest | chord | largest absolute shock error
station | - | station with the largest shock error

# comparison with the tunnel; E is the simulated minus the measured Cp at a tap
n | taps | taps in the group
bias | Cp | mean of E
mae | Cp | mean of the absolute value of E
rms | Cp | RMS of E
max_abs | Cp | largest absolute value of E
rms_norm | - | RMS of E / u_val
f95 | - | share of the taps with an absolute E of at most 2 u_val, as a fraction
R | - | multivariate measure of the group, for an assumed correlation rho of the tunnel errors between taps
u_val_rms | Cp | RMS over the taps of the standard uncertainty u_val of E
u_val_median | Cp | median over the taps of u_val
u_val | Cp | RMS of u_val over the taps of the place
n_beyond | taps | taps with an absolute E above 2 u_val
n_shock_taps | taps | taps within 0.05 chord of a measured shock
n_taps | taps | taps of the test
area | Cp | integral of the absolute value of E over x/c, both surfaces
area_upper | Cp | the same, upper surface
area_lower | Cp | the same, lower surface
area_mean | Cp | mean of `area` over the seven sections
cn_sim_taps | - | integral of Cp over the taps of the section, simulation; not a force of the wing
cn_exp_taps | - | the same with the tunnel readings; not a measured force
second_x_c | chord | position of the second steepest compression of the measurement
second_ratio | - | its steepness over that of the steepest one
a2_excluded.upper | chord | range of x/c around the measured shock that A2 leaves out, on the chord of the simulated wing
a2_excluded.lower | chord | the same, lower surface
shock_error | chord | shock position of the simulation minus that of the measurement, both read at the taps
shock_errors | chord | shock position of the simulation minus that of the measurement, both read at the taps
shock_error_same_branch | chord | the same on the compression that is steepest in the measurement
shock_dense | chord | shock position in the full simulated curve
worst_section | - | section with the largest RMS
worst | - | section with the largest RMS
worst_rms | Cp | RMS of that section
worst_clean | - | section with the largest RMS without the flagged taps
worst_clean_rms | Cp | RMS of that section without the flagged taps
rms_without_flagged | Cp | RMS of the section without the flagged taps
share | - | share of the squared E, as a fraction
largest.E | Cp | largest E of the section, flagged taps left out
tap | - | number of the tap in its section
rms_A2 | Cp | RMS of E with the rule of A2
rms_excluding | Cp | RMS of E with the rule of A2
n_excluding | taps | taps left by the rule of A2
sections | Cp | RMS of E in the section
largest_shock_error_1_5 | chord | largest absolute shock error at stations 1 to 5
largest_same_branch_1_5 | chord | the same on the compression that is steepest in the measurement
whole | - | area share of the upper surface with reversed flow, as a fraction
strips | - | the same in a strip at the station
rear | - | the same on the rear of the outer wing: from trailing.from_x_c on, between the first and the last station of trailing.sections
u_num_rms | Cp | RMS over the taps of u_num = U95 / k
u_input_rms | Cp | RMS over the taps of the input uncertainty from central differences
u_input_max | Cp | largest value at a tap
u_input_endpoint_rms | Cp | the same with the change to the end-point runs in place of the central difference, RMS
u_input_endpoint_max | Cp | largest value of that at a tap
u_x | as the input | standard uncertainty of the input
u | as the input | standard uncertainty of the input
step | as the input | change of the input in the sensitivity runs
grid.rms | Cp | grid part of u_val, RMS over the taps
mach.rms | Cp | Mach number part of u_val, RMS over the taps
alpha_deg.rms | Cp | angle of attack part of u_val, RMS over the taps
reading.rms | Cp | tunnel reading part of u_val, RMS over the taps
total.rms | Cp | u_val, RMS over the taps
median | Cp | the same, median over the taps
grid_share_percent | % | share of the grid part in the mean square of u_val
rms_nasa | Cp | RMS over the taps of Cp on G2 minus Cp on G3 at the NASA case
rms_tunnel | Cp | the same at test 2308
rms_difference | Cp | RMS over the taps of the difference between the two
correlation | - | correlation of the two over the taps
upper_x_c | chord | position on the upper surface
lower_x_c | chord | position on the lower surface
upper_cp | Cp | pressure coefficient on the upper surface
lower_cp | Cp | pressure coefficient on the lower surface
second_solver.bias | Cp | mean of Cp of SU2 minus HiSA at the taps
second_solver.rms | Cp | RMS of Cp of SU2 minus HiSA at the taps
second_solver.max_abs | Cp | largest absolute difference of Cp between SU2 and HiSA at a tap

# drag parts beside V3, HiSA with other schemes, distances between solutions
counts | counts | part of the drag of HiSA on G3
nasa_counts | counts | range of the same part over NASA's codes at a similar grid size
outside_counts | counts | distance from that range; negative: below it
outside_percent | % | the same, percent of the end of the range
scheme_spread.CL_percent | % | CL with the other scheme against CL with the frozen one
scheme_spread.CD_percent | % | the same for CD
scheme_spread.CD_counts | counts | CD with the other scheme minus CD with the frozen one
scheme_spread.CDp_counts | counts | the same for the pressure part of the drag
scheme_spread.CDv_counts | counts | the same for the friction part of the drag
solutions.rms_tunnel | Cp | RMS over the taps of the solution minus the measurement of test 2308
distance | Cp | RMS over the taps of the difference between two solutions
nasa_ranges.rms | Cp | lowest and highest RMS against test 2308 in the group
nasa_ranges.n_solutions | solutions | solutions of NASA's codes in the group
nasa_ranges.grid_size | cells or points | smallest and largest grid of the group

# the flow near the nose
depth_chord | chord | distance from the wall within which the largest eddy viscosity is taken
end_chord | chord | end of the search for the place where the layer becomes turbulent
span | - | part of the span, distance from the root over the semispan
eta | - | station of the figure and of the skin friction, distance from the root over the semispan
bands | chord | ranges of x/c over which the skin friction is averaged
front | chord | end of the part of the chord for which the friction drag is given separately
free_stream | - | eddy viscosity over laminar viscosity in the free stream
upper | chord | upper side: place behind which the eddy viscosity in the wall layer stays above the laminar one; empty: not before mid-chord
lower | chord | the same on the lower side
first | chord | centre of the first cell face behind the leading edge
strict.upper | chord | the same place on the upper side for ten times the laminar viscosity, median over the strips
strict.lower | chord | the same on the lower side
boundary_layer.n | strips | strips of cells along the chord between the two ends of `span`
never | strips | of these, without such a place before mid-chord
boundary_layer.min | chord | smallest value over the strips
boundary_layer.median | chord | median over the strips
boundary_layer.max | chord | largest value over the strips
friction | - | mean skin friction coefficient on the upper side, one value for each range of x/c
friction_drag.front | counts | friction part of the drag on the first part of the chord
friction_drag.total | counts | friction part of the drag, summed over the faces of the wing

# scenario runs
n_broken | runs | earlier attempts of this run that broke down
n_planned | runs | scenario runs that are planned
n_finished | runs | of these, ended and with a record
n_settled | runs | of these, settled by the rule for all runs
scenarios.CD_counts | counts | CD
ranges.CL_pct | % | range of CL over the last iterations that the monitor looks at, share of the mean
ranges.CD_counts | counts | range of CD over the same iterations
ranges.CMy_pct | % | range of CMy over the same iterations, share of the mean
CDp_counts | counts | pressure part of the drag
CDv_counts | counts | friction part of the drag
scenarios.share | - | reversed flow behind the nose, share of the area named by `span` and `patch`
scenarios.whole | - | reversed flow on the whole upper side, share of its area
flow.stations | chord | first stretch of reversed flow on the upper side: begin and end
turbulent_from | chord | upper side at 0.65 of the semispan: place behind which the eddy viscosity in the wall layer stays above the laminar one
limit_percent | % | share of reversed flow from which a flow counts as separated
patch | chord | part of the chord that is searched
tunnel.rms | Cp | RMS over the taps of the run minus the measurement
tunnel.bias | Cp | mean over the taps of the run minus the measurement
tunnel.sections | Cp | the RMS for each section
change.rms | Cp | RMS over the taps of the run minus the run of this report
change.max_abs | Cp | largest difference at a tap
change.sections | Cp | the RMS for each section
scenarios.shock | chord | measured shock on the upper side: steepest compression ± half the tap spacing
scenarios.grid.outcome | - | the run of test 2565 on a finer grid: open, separated or attached
scenarios.factor | - | cells of the finer grid over those of G2
trailing.from_x_c | chord | first tap that counts as near the trailing edge
trailing.sections | - | stations over which the pressure near the trailing edge is averaged
trailing.limit | Cp | limit below which the pressure near the trailing edge counts as fallen
trailing.other_limits | Cp | other limits, to show how much the choice matters
trailing.other_falls | Cp | other signs of the same kind: a fall of this size below the pressure at the smallest angle
trailing.reversed_limit | - | share of the area from which the flow counts as reversed
trailing.reversed | - | share of the area near the trailing edge, between the first and the last of the stations, on which the simulated wall shear points upstream
trailing.reversed_from | deg | smallest angle of attack tested at which that share reaches the limit
trailing.reversed_first | - | that share at this angle
trailing.n_other | - | number of the other signs at which both pressures fall
trailing.tunnel | Cp | mean of the upper taps near the trailing edge, readings
trailing.simulated | Cp | the same in the simulation on G2
trailing.n_tests | tests | tests at this nominal Mach number
trailing.alpha_top | deg | largest angle of attack tested at this nominal Mach number
trailing.onset_tunnel | deg | angle of attack at which the measured pressure falls below the limit, with straight lines between the tests
trailing.onset_simulated | deg | the same in the simulation
trailing.early | deg | onset in the tunnel minus onset in the simulation
trailing.section | - | number of the measuring station looked at alone
trailing.apart_before | Cp | largest difference between simulation and readings at the tests below the onset in the simulation
trailing.early_other | deg | smallest and largest value of the same with the other limits and falls, where both pressures reach them
scenarios.model.outcome | - | the run of test 2565 with the SST model: open, separated or attached
other_ramp | - | CFL number of the pseudo-time step, first and largest value: of this run, then of the run of this report; given only if they differ
free_stream.n | runs | scenario runs of HiSA whose stored free stream was read back
free_stream.n_ok | runs | of these, with the free stream of their condition

# flat plate
x_station | - | position on the plate
cf | - | skin-friction coefficient at that station
cf_nasa_same_grid | - | the same from NASA's codes on the same grid
nasa_finest | - | the same from NASA's codes on their finest grid
diff_percent_same_grid | % | difference from NASA's codes on the same grid
diff_percent_nasa_finest | % | difference from NASA's codes on their finest grid
largest_diff_percent_finest | % | the larger of the two differences from the finest grids
largest_diff_percent_same_grid | % | the larger of the two differences on the same grid
cd_rel_change_last_1000 | - | relative change of the drag over the last 1000 iterations
settings | as in the solver input | setting of the run
compared | settings | settings compared with those of a wing run
"""

FIELDS = {}
for _line in TEXT.splitlines():
    if _line.strip() and not _line.startswith("#"):
        _n, _u, _d = (x.strip() for x in _line.split("|", 2))
        assert _n not in FIELDS, _n
        FIELDS[_n] = dict(unit=_u, definition=_d)

LABEL = re.compile(r"\d|g\d|CFL3D|FUN3D|USM3D|rho=[\d.]+")                    # keys of maps over stations, grids, codes, correlations
MAPS = {"status_counts", "source_counts", "branch_count", "settings", "limits", "u_D", "distance"}  # everything below these is one field
SKIP = {"values", "fields", "files", "config", "figures"}                       # `values` has its own units, the others hold no results


def lookup(block, path):
    """The entry for a number at `path` (keys only) in `block`, or None."""
    keys = [k for k in path if not LABEL.fullmatch(k)]
    cut = next((i for i, k in enumerate(keys) if k in MAPS), None)
    keys = keys if cut is None else keys[:cut + 1]
    name = keys[-1] if keys else block
    parent = keys[-2] if len(keys) > 1 else block
    return next((FIELDS[k] for k in (f"{block}.{name}", f"{parent}.{name}", name) if k in FIELDS), None)


def undocumented(J):
    """Paths of the numbers of validation.json that have no unit and definition."""
    out = set()

    def walk(v, block, path):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, block, path + [str(k)])
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x, block, path)
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and lookup(block, path) is None:
            out.add(".".join([block, *path]))
    for b, v in J.items():
        if b not in SKIP:
            walk(v, b, [])
    return sorted(out)

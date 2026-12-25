# Flow layers of the web page

Turns a finished HiSA case into three layers for the 3D view: the sonic surface, the surface flow lines and the tip vortex.
Every layer is a CFD solution at one stored condition, never the surrogate. Output: `app/data/flow/` in the format of
app/REPORT_SCHEMA.md (section "app/data/flow/"), pictures in `report/figures/flow_*.png`.

## Make and add cases

Run from Git Bash on the laptop. The work is done on the machine that holds the case; case folders are only read. The scripts reach the two
machines through `tools/vm`, with their addresses and keys in `env/vm.env` and `env/vm2.env` (see `env/vm.env.example`).

    analysis/flow/make_all.sh                    # make what is missing, write index.json, check everything
    analysis/flow/make_all.sh <case_id> ...      # make these cases again
    analysis/flow/make_all.sh --force            # make all cases again
    analysis/flow/make_all.sh --index            # after changing the order or a label in cases.txt
    analysis/flow/make_all.sh --test             # tests, on machine 2

To add a case, write one line in `cases.txt` (machine, case folder, label) and run `make_all.sh`. The first line is the case
the page shows first. A case that has not converged is left out with a message; run the script again when it has.
All five cases of the list are made. Look at the four pictures of a new case in `report/figures/` before its files are used on the page. A case
takes 1 to 2 minutes on one core.

## Files

| file | content |
| --- | --- |
| `make_all.sh`, `cases.txt` | the command and its list |
| `extract.py` | one case folder in, `<case_id>.bin` and `<case_id>.json` out |
| `draw.py` | the pictures, drawn from the finished files |
| `check.py` | contract check and the tables below, plain Python |
| `m6flow/case.py` | reads the solution and sorts it into the block (i round the section, j along the span, k away from the wall) |
| `m6flow/sonic.py`, `friction.py`, `vortex.py` | the three layers |
| `m6flow/shocks.py`, `stats.py` | shock positions, numbers for the caption |
| `m6flow/checks.py` | comparisons with second methods, stored in the case file |
| `m6flow/contract.py`, `pack.py` | the format: check, write and read |
| `tests/` | flows whose answer is known exactly |

## How the layers are made

**Sonic surface.** The places where the Mach number passes 1 are taken on the grid lines, and a smooth surface is fitted to
them: at every point the sphere that fits the neighbouring places best. (Planes in place of spheres left notches on strongly
curved parts.) A plain contour shows steps at the shock, because the rows of cells are up to 0.14 m apart along the span. Inside the
boundary layer the Mach number falls to zero, so there is a second sheet of Mach 1 close to the wing. It is left out: the
surface ends at the edge of the layer. Where the layer is thicker than 10 mm the flow has separated or is about to; there
the surface follows the shear layer and is cut 8 mm above the wing. At most 25,000 triangles.

**Surface flow lines.** The wall shear stress is projected into each face of the wing and followed with a fourth-order
Runge-Kutta method. Steps end on the edges of the faces, are at most a quarter of a face long, and are shorter where the
direction turns or neighbours converge. Lines are placed where the gap between the lines already there is largest. They end
at a trailing edge, at a separation line, at a sharp fold of the surface, or where they would come too close to another
line. They are drawn 0.8 mm above the wing so that they do not flicker. OpenFOAM writes the wall shear stress of this
solver with the opposite sign; the sign is taken from the velocity in the first cell. The air at the wall stands still, so
`time` uses a chosen speed: ten friction velocities, about the speed at y+ = 15.

**Tip vortex.** Streamlines through rings round the vortex core 9 mm behind the tip trailing edge, followed in both
directions by the stream tracer of VTK (Runge-Kutta 4-5). Its default point locator loses the thin cells near the wall and
ends lines there; the cell locator is used. The core is looked for in a window round the tip trailing edge, and the script
stops if the centre it finds lies at the edge of this window. `p0_core` is the lowest total pressure at the centre 46 mm behind
the trailing edge. One root chord behind it the vortex may have left the window, and in a larger one the wake of the wing can
carry more vorticity than the vortex. `p0_core_one_chord` is therefore read from the drawn lines, which start round the core.

The meaning of every number in `stats` is written in `definitions` of the same file.

## What was made and how far it can be trusted

<!-- written by check.py, do not edit -->
|  | M 0.8395, 3.06°, g3 | M 0.8372, 6.06°, g2 | M 0.695, 3°, g2 | M 0.93, 3°, g2 | M 0.9108, 5.93°, g2 |
| --- | --- | --- | --- | --- | --- |
| case | `hisa_g3_m08395_a0306_tun` | `hisa_g2_m08372_a0606_tun` | `hisa_g2_m06950_a0300_swp` | `hisa_g2_m09300_a0300_swp` | `hisa_g2_m09108_a0593_swp` |
| label on the page | Test 2308: Mach 0.84, 3.1° | Test 2565: Mach 0.84, 6.1° | Mach 0.70, 3.0°: thin pocket | Mach 0.93, 3.0°: shock far aft | Mach 0.91, 5.9°: separated |
| cells of the grid, iterations | 958,320, 1,550 | 368,640, 2,000 | 368,640, 950 | 368,640, 1,900 | 368,640, 2,700 |
| both files, MB | 0.80 | 0.88 | 0.47 | 0.84 | 0.81 |
| triangles of the sonic surface | 24,749 | 24,749 | 5,011 | 24,750 | 24,750 |
| surface lines, vortex lines | 390, 50 | 421, 50 | 354, 50 | 488, 50 | 505, 50 |
| `sonic_area_percent`, upper side | 52.5 | 61.9 | 3.6 | 82.2 | 91.6 |
| `sonic_area_lower_percent` | 0.2 | 0.0 | 0.0 | 71.2 | 49.4 |
| `mach_max` | 1.63 | 1.69 | 1.32 | 1.61 | 1.68 |
| `sonic_height_max_chord` (`_m`) | 0.54 (0.29 m) | 0.68 (0.44 m) | 0.02 (0.01 m) | 2.42 (1.11 m) | 2.24 (1.04 m) |
| `sonic_eta_max` | 1.08 | 1.03 | 1.00 | 1.64 | 1.40 |
| `cf_reversed_percent` | 0.5 | 32.7 | 0.0 | 23.4 | 35.6 |
| `shock_merge_eta` | 0.80 | none | none | none | none |
| `p0_core`, `p0_core_one_chord` | 0.83, 0.97 | 0.67, 0.88 | 0.89, 0.98 | 0.61, 0.89 | 0.53, 0.80 |
| sides of the cells 0.08 and 0.81 m behind the tip, mm | 6 x 16 x 18; 46 x 60 x 120 | 9 x 22 x 27; 59 x 77 x 162 | 9 x 22 x 27; 59 x 77 x 162 | 9 x 22 x 27; 59 x 77 x 162 | 9 x 22 x 27; 59 x 77 x 162 |

Checks. Three numbers are median / 95th percentile / maximum.

|  | M 0.8395, 3.06°, g3 | M 0.8372, 6.06°, g2 | M 0.695, 3°, g2 | M 0.93, 3°, g2 | M 0.9108, 5.93°, g2 |
| --- | --- | --- | --- | --- | --- |
| **Sonic surface**: Mach-1 crossings to surface, cells | 0.02 / 0.08 / 0.73 | 0.02 / 0.12 / 1.17 | 0.01 / 0.07 / 1.21 | 0.03 / 0.15 / 1.09 | 0.03 / 0.20 / 2.35 |
| the same, mm | 0.1 / 1.0 / 9.3 | 0.1 / 1.1 / 14.1 | 0.1 / 0.3 / 1.3 | 0.2 / 5.7 / 22.9 | 0.2 / 2.9 / 17.9 |
| front edge to the line Cp = Cp*, cells | 0.07 / 0.13 / 0.18 | 0.02 / 0.14 / 0.16 | 0.01 / 0.09 / 0.21 | 0.03 / 0.15 / 0.19 | 0.02 / 0.11 / 0.14 |
| rear edge to the line Cp = Cp*, cells | 0.23 / 0.41 / 0.56 | 0.30 / 0.50 / 0.53 | 0.21 / 0.24 / 0.35 | none | none |
| rows without a rear edge (layer above 10 mm) | 0 | 21 | 0 | 24 | 8 |
| contour of VTK to surface, mm | 0.1 / 1.3 / 79.6 | 0.1 / 2.6 / 16.9 | 0.1 / 0.5 / 1.3 | 0.2 / 6.1 / 24.5 | 0.2 / 3.3 / 42.0 |
| **Surface lines**: step halved, mm | below 0.001 / 0.014 / 0.055 | 0.001 / 0.391 / 0.391 | below 0.001 / 0.003 / 0.059 | 0.021 / 0.297 / 0.465 | 0.022 / 0.332 / 0.410 |
| stream tracer of VTK, mm | 0.1 / 2.4 / 8.4 | 1.0 / 37.0 / 73.5 | 0.1 / 1.8 / 2.4 | 6.5 / 20.2 / 28.8 | 10.2 / 20.8 / 51.1 |
| smallest distance of two lines on one side, mm | 3.7 | 3.4 | 3.7 | 3.7 | 3.5 |
| smallest height above the drawn wing, mm | 0.62 | 0.55 | 0.60 | 0.69 | 0.55 |
| length that runs upstream, % | 0.1 | 14.7 | 0.0 | 10.8 | 17.4 |
| **Tip vortex**: step halved, down; upstream, mm | 0.01 / 0.01 / 0.02; below 0.01 / 0.01 / 0.05 | 0.02 / 0.03 / 0.04; 0.01 / 1.82 / 14.19 | 0.01 / 0.03 / 0.03; 0.01 / 0.02 / 0.09 | 0.01 / 0.04 / 2.91; 0.01 / 0.92 / 5.60 | 0.03 / 0.09 / 0.12; 0.01 / 0.46 / 5.47 |
| own integration, down; upstream, mm | 0.01 / 0.01 / 0.01; below 0.01 / 0.01 / 0.04 | 0.02 / 0.03 / 0.04; 0.01 / 1.69 / 7.96 | 0.01 / 0.02 / 0.03; 0.01 / 0.02 / 0.08 | 0.01 / 0.04 / 2.27; 0.01 / 4.83 / 106.58 | 0.03 / 0.07 / 0.50; 0.01 / 0.34 / 4.58 |
| lines that reach the end, down; upstream | 50 of 50; 49 of 50 | 50 of 50; 46 of 50 | 50 of 50; 47 of 50 | 50 of 50; 49 of 50 | 50 of 50; 49 of 50 |
| **Reader**: angle of shear and first-cell velocity, largest, ° | 6.9 | 6.6 | 8.7 | 3.7 | 8.5 |
<!-- end of the part written by check.py -->

How to read the checks:

- **Crossings to surface**: distance of the drawn surface from the places where the solution passes Mach 1. 95 % of them
  lie within a fifth of a cell. Single ones are one or two cells away; the farthest one, at Mach 0.91, lies in the wake of the
  wing, where the cells are very thin.
- **Contour of VTK to surface**: the plain contour shows the steps that the fit takes out. The largest value of the main case
  belongs to a few points at the nose near the root, at the edge of the boundary layer, where the surface is not meant to be.
- **Edge to the line Cp = Cp\***: the sonic line on the wall itself cannot be seen, because the velocity is zero there. The
  edge of the surface is compared with the line on the wing where the pressure is the one of Mach 1. In the main case it
  ends a quarter of a cell ahead of that line at the shock, on average. In the two cases with large separation it does
  not come down to the wing behind the shock, so there is nothing to compare.
- **Step halved, second method**: distance between the same line computed twice. The tracer of VTK moves the shear from the
  faces to their corners first, which smooths it; in separated flow the lines then differ by centimetres.
- **Own integration** of the vortex lines shares no code with VTK. Lines that pass through separated flow are sensitive:
  a few of them change visibly with the method.

## Limits

- The vortex is spread by the grid. The cells grow quickly behind the wing (last row of the first table), so the recovery
  of the total pressure downstream is to a good part numerical.
- `shock_merge_eta` is defined by the rules in `m6flow/shocks.py`. Other sensible rules give values that differ by a few
  hundredths. Say "about 0.8", not more.
- Near the root the rows of cells are far apart. The start of the supersonic pocket at the nose is not resolved there.
- On grid g2 separation lines follow the shape of the cells, which shows as small steps.
- The crest of the two large supersonic pockets lies about 1 m above the wing, where the cells are large. The fit rounds it off
  by a fraction of a cell, so `sonic_height_max_chord` is slightly low there.
- At Mach 0.91 and 5.93° the sonic surface is ragged near the tip. That is in the solution on grid g2, not made by the fit.
- Cp on the sonic surface is almost constant (exactly Cp\* where no total pressure is lost). It carries no information
  worth a colour scale.
- If the flow is subsonic everywhere, the layer "sonic" is missing in the case file.
- Compared with solutions only. Nothing here was compared with a measurement.

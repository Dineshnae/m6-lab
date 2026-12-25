# m6lab: post-processing, verification and validation

Python 3.12. Needs numpy, scipy, pandas, matplotlib, pyvista. Runs headless.
On the VM: `source ~/m6/venv/bin/activate`, then `cd ~/m6/repo && uv pip install -e . --no-deps` (done once).

| Module | Contents |
|---|---|
| `ref` | constants, free-stream calculator, planform (`x_le`, `chord(y, 'sharp'|'blunt')`), stations |
| `exp` | tunnel data: `load_tmr_dat`, `load_csv` (SPEC 8.2), `convert_tmr`, tap positions, flags |
| `refdata` | NASA Cp curves, for code-to-code comparison |
| `io` | OpenFOAM and SU2 surface readers, `surface.npz`, histories, case ids, JSON |
| `post` | `forces`, `y_plus_stats`, `cut`, `at_taps`, `shock_position`, `section_cn` |
| `vv` | `celik_gci`, `gci3`, `eca_hoekstra`, `dpw_extrapolate`, `iterative_uncertainty`, `metrics`, `compare_taps` |
| `plots` | `cp_stations`, `history`, `grid_convergence` |
| `cli` | the `m6lab` command |

## Command line

```
m6lab case --case-dir <HiSA run folder> --exp <csv or case_2308.dat> \
      --grid data/grids/g2/surface.npz --out data/cases/<case_id>
m6lab case --case-dir <folder written by cfd/su2/su2_to_case.py> --exp ... --out <another folder>
m6lab compare --case data/cases/<case_id> --exp data/exp/agard_ar138_m6.csv --test 2308 \
      --reference data/raw/ref_tmr_om6/CFL3D_OM6_A3p06_CP.dat --u-num 0.01
m6lab grid data/cases/<g4> data/cases/<g3> data/cases/<g2> data/cases/<g1> --out report/grid    # finest first
m6lab exp-convert case_2308.dat case_2565.dat --out <csv>
```

`case` writes case.json, surface.npz, sections.csv, taps.csv, history.csv and history.png. If the `--grid` file does not
exist it is created from the solver file. If it exists, faces are matched by centre and the data stored in its order.
It stops if the grid's leading edge is more than 5e-4 chord off our planform line (see `--chord aligned` below); the
offset per station is in case.json under `tap_alignment`.
`compare` stops if the case is more than 0.002 in Mach or 0.05 deg in alpha from the test. For a labelled scenario run add
`--allow-condition-mismatch`.
`grid` stops if the cases differ in solver, model, schemes or free stream. grid_convergence.json holds `case_status`,
`warnings`, and per coefficient `celik.status`, `celik.valid`, `eca_hoekstra.reliable_order` and `iterative` (U_it / U_h
against 0.1). Copy these labels into every report table; do not quote p or GCI when `valid` is False.
`compare` writes metrics_test<N>.json and the Cp figure. Without `--u-num` the numerical uncertainty is taken as 0 and
the output says so.

## Conventions

- x downstream, y span, z up, metres. `--axes mirror_y` or `y_up` converts other files; faces are re-oriented.
- Normals point out of the wing. `cf` is the shear force ON the wing divided by q_inf. OpenFOAM's `wallShearStress`
  has the opposite sign, and the reader negates it.
- `faces` is (n, 4) with -1 in the last column for a triangle.
- `forces(surface, alpha)` is the independent force check. Coefficients use the TMR area and length.
- Taps: `x_c` is the report's X/L (blunt chord). `x_c_sharp` = 0.99433 x_c is the same physical position on our wing.
  Sections and figures use the sharp chord.
- `taps.csv` has `cp` (same streamwise position, the main result) and `cp_position` (nearest point in x and z).
  They differ mainly at the nose taps.
- Face data are moved from the face centre to the cut plane with a limited surface gradient, never across the
  trailing edge. Node data are interpolated linearly.
- On a grid that is not our wing, use `--chord aligned`: taps then keep their distance from that grid's own leading edge.
- Shock = steepest compression for 0.05 < x/c < 0.95: over a fixed 0.02 c window on dense cuts, between neighbouring
  taps on tap data. Resolution at the taps is half the tap spacing, 0.020 to 0.025 c.
- In `vv`, index 0 is always the finest grid.

## Using it from Python

```python
from m6lab import exp, io, post, ref, vv
grid = io.read_grid_surface("data/grids/g2/surface.npz")
s = io.read_case_surface("data/cases/<id>/surface.npz", grid)
post.forces(s, alpha_deg=3.06)                      # CL, CD, CDp, CDv, CMy
sections = post.cut_stations(s)
taps = exp.load_csv("data/exp/agard_ar138_m6.csv", tests=2308)
vv.compare_taps(taps, post.at_taps(sections, taps), mach=0.8395)
```

Tests: `python -m pytest` in the repo root. Set `M6LAB_DATA` to a copy of data/raw to run the two real-data checks.

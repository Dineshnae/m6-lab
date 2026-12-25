<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Transonic flow over a swept half wing, with numerical uncertainty

Compute the steady turbulent flow over the half wing M6-S35 on three given grids. Report the pressure and wall shear on the wing, lift, drag
and pitching moment for each grid, and the 95 % numerical uncertainty of the coefficients.

M6-S35 has the sections, chords and span of the ONERA M6 wing with a sharp trailing edge, but its leading edge is swept by 35 deg.
No results have been published for it. Results of the ONERA M6 itself do not apply.

## Input: `/app/input` (a copy of this text is `/app/input/brief.md`)

- `t1/polyMesh`, `t2/polyMesh`, `t3/polyMesh`: the grids in OpenFOAM format, gzip-compressed, in m. They have 46,080, 155,520 and
  368,640 cells. They are one family: the same topology, refined in every direction by 1.5 from `t1` to `t2` and by 1.33 from `t2`
  to `t3`. Patches: `wing`, `symmetry` (root plane y = 0) and `farfield`, about 100 root chords away.
- `wing_faces_t1.csv`, `wing_faces_t2.csv`, `wing_faces_t3.csv`: `face,x,y,z,Ax,Ay,Az`, one row per face of the patch `wing` in patch
  order: face centre in m and area vector in m^2. The first line is a comment. The faces are stored in rings: 48, 72 and 96 consecutive
  faces go once around the wing section, and the rings follow each other along the span.
- `reference.json`: all numbers of this text, the cell counts, and seven span stations with their leading edge and chord.

## The problem

- Mach number and angle of attack: withheld in this public copy; the copy given to an agent states them. The free stream is `U_inf (cos alpha, 0, sin alpha)`.
- Reynolds number 12.0e6 based on `c_ref = 0.649749 m`, static temperature 300 K. Static pressure and density follow from these.
- Air as an ideal gas: gamma 1.4, R 287.05 J/(kg K), Sutherland viscosity `mu = 1.4584e-6 T^1.5 / (T + 110.33)` in Pa s, laminar
  Prandtl number 0.7, turbulent Prandtl number 0.9.
- Compressible RANS equations with the Spalart-Allmaras model, fully turbulent, free-stream `nuTilda / nu = 3`. The standard model with or
  without its `ft2` term is accepted.
- Adiabatic no-slip wall, symmetry at the root plane, free stream at the far field.

## Conventions

- x points downstream, y along the span, z up. The origin is the leading edge at the root.
- `area vector`: out of the wing into the fluid. Its length is the face area.
- `tau`: wall shear stress as force of the fluid on the wing per unit area. It points downstream where the flow is attached.
- Force on a face: `dF = -(p - p_inf) * area vector + tau * |area vector|`.
- Lift `L = -Fx sin(alpha) + Fz cos(alpha)`. Drag `D = Fx cos(alpha) + Fz sin(alpha)`.
- Moment about the y axis through the origin: `My = sum(z dFx - x dFz)`. Nose-up is positive.
- `q_inf = 0.5 rho_inf U_inf^2`, `CL = L/(q_inf S_ref)`, `CD = D/(q_inf S_ref)`, `CMy = My/(q_inf S_ref c_ref)`, `Cp = (p - p_inf)/q_inf`
  with `S_ref = 0.757501 m^2`, the area of the half wing. One drag count is 0.0001.

## Output: `/app/output`

The results of a grid must come from a flow solver that ran on this grid. Fields, coefficients, histories and logs that were interpolated,
extrapolated, copied or invented do not count. A run may start from a solution on another grid.

1. `surface_t1.csv`, `surface_t2.csv`, `surface_t3.csv`: header `x,y,z,p,taux,tauy,tauz`, then one row for each wing face of the grid (960,
   2,160 and 3,840 faces), in any order. Copy `x,y,z` from `wing_faces_<grid>.csv`: rows are matched to faces within 1e-5 m, and at least
   99.5 % of the faces must be matched exactly once. `p` is the absolute static pressure in Pa, `taux,tauy,tauz` is `tau` in Pa, both at the
   end of the run on this grid.
2. `history_t3.csv`: header `iteration,CL,CD,CMy`, then one row per solver iteration of the run on `t3`, from its first to its last. The
   iteration number increases from row to row. 100 to 200,000 rows.
3. `t3_forces.dat`: the file in which the solver itself wrote the forces or force coefficients during this run, unchanged. It is a text file
   with one line of numbers per iteration, the iteration number first, separated by blanks, tabs, commas or brackets. All other lines are
   skipped. Each of CL, CD and CMy in `history_t3.csv` must be a column of this file, a constant multiple of a column, or a sum of such
   multiples. Rows and lines are matched by the iteration number. If the solver writes several such files, paste them side by side.
4. `t3_solver.log`: everything that the solver printed during this run, unchanged.

   If the run was restarted, join the parts of files 2 to 4 in order and let the iteration number go on. Of an iteration that was computed
   twice, the last one counts.
5. `results.json`, as in this example with invented numbers:

```json
{
  "grids": {
    "t1": {"CL": 0.31, "CD": 0.031, "CMy": -0.25, "iterations": 700},
    "t2": {"CL": 0.32, "CD": 0.029, "CMy": -0.26, "iterations": 800},
    "t3": {"CL": 0.33, "CD": 0.028, "CMy": -0.27, "iterations": 900}
  },
  "final": {
    "CL": {"value": 0.33, "u95": 0.02},
    "CD": {"value": 0.028, "u95": 0.003},
    "CMy": {"value": -0.27, "u95": 0.02}
  },
  "free_stream": {"p": 101000.0, "rho": 1.17, "U": 250.0, "mu": 1.8e-5},
  "method": "One or two sentences: solver, schemes, how u95 was obtained."
}
```

   `final` is your best estimate of the exact solution of these equations, that is for zero grid spacing. The value on `t3` and an
   extrapolated value are both accepted. `u95` is the half-width of the 95 % interval around `value` from numerical errors only (grid
   spacing, iteration), in the unit of the coefficient. The modelling error is not part of it.

   `free_stream` is the undisturbed flow that your runs used: static pressure `p` in Pa, density `rho` in kg/m^3, speed `U` in m/s and
   viscosity `mu` in Pa s.
6. `report.md`: a short text for the reader. It is not graded.

The files must be regular files, not links: CSV with a comma as separator (a surface file at most 5 MB, `history_t3.csv` at most 20 MB),
strict JSON (at most 1 MB), text (`t3_forces.dat` and `t3_solver.log` at most 20 MB each, `t3_forces.dat` at most 100 columns). NaN and infinite
values are refused. A file that cannot be read scores zero in the parts or checks that need it.

## Scoring

Inside a tolerance a check has full credit. Outside, the credit falls linearly to zero at twice the tolerance. The checks of a part count equally
unless weights are given. The last three parts describe the solution, so their credit is multiplied by the score of the part fields.

The task counts as solved only when every check has full credit and the run on `t3` is confirmed. For this, the log, the commands and the
computing time of the container are compared with the results after the grading.

| Part | Weight | What is checked |
|---|---|---|
| fields | 0.40 | The grader integrates your surface files and compares with a hidden reference solution on the same grid. `t3`: CL, CD, the friction part of CD (from `tau`) and CMy (0.10, 0.08, 0.04, 0.08). `t1` and `t2`: CL, CD and CMy (0.02, 0.01, 0.02 each). Tolerance: 1.25 times the largest difference on this grid between the reference and seven other correct second-order solutions, from another code and with other fluxes, limiters and gradient schemes |
| pressure | 0.20 | Half: Cp at the seven stations, root-mean-square difference to the reference on `t3`, tolerance as above. Half: shock position at stations 2 to 5, tolerance 0.03 chord |
| consistency | 0.10 | A quarter for each grid: its values in `results.json` against the grader's integration of your own surface file: 0.5 % in CL and CMy, 1 count in CD. A quarter: `free_stream` against the condition of this text: 0.5 % |
| convergence | 0.10 | Maximum minus minimum over the last 20 % of the rows of `history_t3.csv`: at most 0.001 in CL, 1 count in CD, 0.001 in CMy. The same for the values of `t3_forces.dat`; the larger one counts. The last row against the integration of `surface_t3.csv`, tolerances as for consistency. No credit if `t3_forces.dat` or `t3_solver.log` is missing, or if the history differs from `t3_forces.dat` by more than these tolerances |
| uncertainty | 0.20 | CL and CD: the solution for zero grid spacing must lie inside `value` plus or minus `u95` (outside: no credit), and `u95` must be neither needlessly large nor impossibly small |

- The scheme is part of your judgement. On these grids the limiter alone can move CD by more than the tolerance. The tolerance covers
  second-order solutions with a van Leer, Van Albada, Venkatakrishnan or MUSCL (monotonized central) limiter. It does not cover first-order
  convection of the flow variables, nor the Minmod and SuperBee limiters.
- Values at a station are linear along the span between the face centres of the two neighbouring rings.
- Shock position: x/c of the last point on the upper surface, going downstream, where Cp rises through the critical value (local Mach number 1
  in isentropic flow), linear between neighbouring face centres.
- The solution for zero grid spacing is a hidden estimate: the mean of the estimates of two codes for the same equations at the same
  condition. Each uses, besides `t1` to `t3`, a grid with 2.6 times as many cells as `t3`. This estimate is itself uncertain by 1.1 % in CL and
  4.0 % in CD (of the value on `t3`). That is the largest change that we found between the two codes, or when `t1` is left out. It is allowed
  on top of `u95`, and a `u95` smaller than it gets no credit.
- The upper limit for `u95` is a fixed number for each coefficient: 1.25 times the largest value that eight published rules give for our own
  correct solutions on `t1`, `t2` and `t3`. The rules are the grid convergence index with a safety factor of 1.25 (observed order, order limited
  to 0.5 to 2, or order 2) and of 3 (order 2), and the procedures of Oberkampf and Roy, Eca and Hoekstra, Stern et al., and Xing and Stern.

## Machine and limits

- OpenFOAM v2606 with the density-based compressible solver HiSA (`hisa`, examples in `/opt/hisa/examples`) and Python 3.12 with numpy, scipy,
  pandas and matplotlib are installed and on the path of every bash shell. You may use any flow solver, any scheme and any way to start a run.
- 4 CPU cores and 16 GB of memory. `nproc` shows more cores than you may use: run at most 4 processes.
- 4 hours in total, no network, 10 GB of disk. Only `/app` and `/tmp` are writable.
- A single command may be cut off after a few minutes. Start long runs in the background.

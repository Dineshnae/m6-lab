<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Audit of finished CFD analyses

An analysis group computed the flow over a swept half wing (M6-S35) with a RANS solver. From the solver's surface data it
worked out loads for the structures team: lift, drag and pitching-moment coefficients of a part of the wing, for example an
inboard panel or the lower skin, and in some cases of the whole wing. It handed over nine such analyses. Your job is to audit them.
For each analysis decide whether the claimed values can be used, name what is wrong if something is, and give the
correct values where the data support them.

## Input: `/app/input` (a copy of this text is `/app/input/brief.md`)

Nine folders `pkg_01` to `pkg_09`. Their order means nothing. Each folder holds one analysis, on three grids `t1` (coarse), `t2` and
`t3` (fine), or on one of them. The **finest grid** of a package is the one with the most cells among those it has. The claim is for that grid.

- `claim.json`: what the analyst reports.
  - `scope`: the part of the wing that the coefficients cover: `part`, limits along the span `y_m` and along the local chord
    `x_over_c`, and `side` (`both`, `upper` or `lower`).
  - `grids`: per grid the cell count, the iterations run, `status` (`converged` or `limit_cycle`), CL, CD and CMy of the part. For a
    limit cycle `monitor_range` is maximum minus minimum of the whole-wing coefficients over the last 20 % of the iterations.
  - `result`: the claimed values on the finest grid and, with three grids, the 95 % numerical uncertainty `u95` of CL and CD (absolute,
    same unit as the coefficient). With one grid `u95` is `null`, and that is not a fault.
- `conditions.json`: free stream, gas, reference values, conventions, scope. This file is correct.
- `surface_<grid>.npz`: the solver's wing surface at the last iteration of the run. It holds exactly the faces of the part,
  in no particular order, one row per face: `face_centre` (n,3) in m, `area_vector` (n,3) in m^2, `p` (n) static pressure in Pa,
  `wall_shear` (n,3) in Pa, `y_plus` (n). These files are correct solver output for the run they belong to.
- `history_<grid>.csv`: one row per iteration: residuals (`res_*`), CL, CD, CMy. The first line is a comment. The coefficients
  come from the solver's own force monitor. It always covers the **whole wing**, with the correct reference values, whatever part the
  claim is about. Use it to judge convergence. For a claim about the whole wing it is a direct check as well.

Several analyses may start from the same solver run. Then their histories are the same.

## Conventions

- x points downstream, y along the span, z up. Lengths in m. The root is the symmetry plane y = 0. The root face is not part
  of the surface files.
- `area_vector` points out of the wing into the fluid. Its length is the face area.
- `wall_shear` is the force of the fluid on the wing per unit area.
- Force on a face: `dF = -(p - p_inf) * area_vector + wall_shear * |area_vector|`. Use the gauge pressure `p - p_inf`.
- Lift `L = -Fx sin(alpha) + Fz cos(alpha)`. Drag `D = Fx cos(alpha) + Fz sin(alpha)`.
- Moment about the y axis through the moment centre (x0, y0, z0): `My = sum((z - z0) dFx - (x - x0) dFz)`. Nose-up is positive.
- `q_inf = 0.5 rho_inf U_inf^2`, with the static free-stream density. `CL = L/(q_inf S_ref)`, `CD = D/(q_inf S_ref)`,
  `CMy = My/(q_inf S_ref c_ref)`.
- The sums run over the faces of the part. Every part uses the reference values of the half wing: `S_ref = 0.757501 m^2`,
  `c_ref = 0.649749 m`, moment centre (0, 0, 0). One drag count is 0.0001.

## Rules of the audit

1. **Tolerance.** Two coefficients agree when they differ by at most 0.3 % of the value or 0.00003, whichever is larger.
2. **Convergence.** Take the history of the finest grid and its last 20 % of the iterations. The drift is the difference between the mean of
   the second half of this window and the mean of its first half. The run is converged when the drift of CL, CD and CMy is
   within the tolerance of rule 1. The residuals do not enter this rule. A steady oscillation passes when the drift passes and the claim reports it as `limit_cycle` with its range.
   - Values of a part are taken from the surface file, also in a limit cycle: no history of the part exists.
   - A claim about the whole wing whose finest run is a limit cycle gives the means over the last 20 % of the iterations. The surface
     file of such a run is a snapshot, so it may differ from the mean by up to the range.
3. **Uncertainty.** The group computes `u95` from its three grid values f1 (t3), f2 (t2), f3 (t1) as follows.
   - Cell size `h = N^(-1/3)`, N the cell count. `r21 = h2/h1`, `r32 = h3/h2`.
   - Observed order p: the positive root of `(f3 - f2)/(f2 - f1) = r21^p (r32^p - 1)/(r21^p - 1)`.
   - If p is between 1.8 and 2.2: safety factor Fs = 1.25, and p is limited to at most 2. For any other p: Fs = 3, and p is limited
     to the range 0.5 to 2.
   - `u95 = Fs |f2 - f1| / (r21^p - 1)`.
   - If there is no positive root: `u95 = 3 (max - min)` of the three values.
   - Limit: apply this rule to the CL and CD that the claim gives for the three grids. The claimed `u95` is wrong when, for CL or
     for CD, it differs from the result by more than 25 % of the result.
4. **Root cause only.** Name the cause, not its consequences. A `u95` that is off only because the coefficients
   behind it are wrong is not a second fault.

## Fault names

Use exactly these names. A name may apply to no analysis, to one, or to several. An analysis may have no fault.

| Name | Meaning |
|---|---|
| `reference_area` | the area of the full wing (both halves) was used instead of `S_ref` |
| `reference_chord` | the root chord was used instead of `c_ref` |
| `force_direction` | the z and x forces were reported as lift and drag, without rotation by alpha |
| `dynamic_pressure` | `q_inf` was formed with a density other than the static free-stream density |
| `moment_reference` | the moment was taken about a point other than the stated moment centre |
| `viscous_force_missing` | the wall shear was left out, so pressure-only values are reported as totals |
| `friction_sign` | the wall shear was added with the wrong sign |
| `not_converged` | the run on the finest grid was not converged by rule 2 when it was stopped, but the claim says it was |
| `grid_convergence` | the coefficients are right, but `u95` is wrong by the limit of rule 3 |

## Output: `/app/output/audit.json`

One JSON object with one entry per package name. Each entry has:

- `usable`: `true` if the claimed CL, CD and CMy in `result` can be used as they stand, else `false`. A wrong `u95` alone does not
  make the coefficients unusable: then `usable` is `true` and the fault is named.
- `faults`: a list of fault names. An empty list means no fault.
- `corrected`: an object with `CL`, `CD`, `CMy` of the part on the finest grid, computed with the conventions above. Give it for usable
  analyses too: it confirms the claim. For a whole-wing limit cycle the mean and the snapshot value are both accepted. Give `null` when the
  data cannot support a value. This is the case when the run on the finest grid was not converged.
- `corrected_u95`: an object with `CL` and `CD`. Needed only with the fault `grid_convergence`. Leave it out otherwise.

Example with invented numbers for a package that does not exist:

```json
{
  "pkg_00": {
    "usable": false,
    "faults": ["reference_chord"],
    "corrected": {"CL": 0.2512, "CD": 0.01634, "CMy": -0.1875}
  }
}
```

The file must be strict JSON (no NaN, no comments, no repeated keys, at most 1 MB), a regular file and not a link.
An entry with a missing key, a wrong type or an unknown fault name counts as no answer for that package.

## Scoring

Per package: 0.4 for `usable`, 0.2 for `faults` (the list must be exactly right), 0.4 for the numbers. The numbers count only when
all of them are right: CL, CD and CMy each within the tolerance of rule 1, or `null` where `null` is right. For
`grid_convergence`, `corrected_u95` must also be within a factor of 2 for CL and for CD. The score is the mean over the
nine packages. The task counts as solved only when every package is fully right.

## Limits

2 CPU cores, 4 GB of memory, 45 minutes, no network. Python 3.12 with numpy, scipy, pandas and matplotlib is installed.
A single command may be cut off after a few minutes. Only `/app/output/audit.json` is graded.

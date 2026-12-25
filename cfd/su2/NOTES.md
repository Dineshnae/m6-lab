# SU2 cross-check: how it works and what was measured

SU2 v8.6.0, RANS with Spalart-Allmaras, on the project grids. Measured on 2026-12-23 and 24 on the VM with 4 cores, while
other jobs shared the machine. This is a code-to-code check. It does not validate anything.

State: the NASA case has converged on g1 and g2. The scripts are ready to be frozen for the production runs (section
"Production runs"). g3 has not been run.

## Files

| File | Purpose |
|---|---|
| `template.cfg` | SU2 config with tokens |
| `make_case.py` | writes a case folder; stops if markers, length unit or axes of the mesh are wrong |
| `run_case.sh` | runs one segment through the queue; run it again to continue |
| `monitor.py` | used by `run_case.sh`: stop rules, time limit, history merge, `run_summary.json` |
| `su2_to_case.py` | converts a run to the SPEC 8.1 record |
| `compare_nasa_cp.py` | section Cp against NASA's CFL3D file |
| `compare_cases.py` | difference between two records on the same grid (limiter study) |

## Development runs

```
tools/vm push cfd/su2 m6/repo/cfd
tools/vm run 'python3 ~/m6/repo/cfd/su2/make_case.py --grid g1 --set nasa --tag sens --out ~/m6/runs/dev_su2/my_case'
tools/vm q su2_my_case 4 'bash ~/m6/repo/cfd/su2/run_case.sh ~/m6/runs/dev_su2/my_case 4 --max-seconds 540'
```

- **Stop rule "converged":** over the last 500 iterations CL range <= 1e-4, CD range <= 0.1 count, CMy range <= 1e-4, and at
  least 1000 iterations.
- **Stop rule "limit_cycle"** (new): the ranges are not met, but over three consecutive windows of 500 iterations the means of
  CL, CD and CMy agree within the same tolerances, the CL and CD ranges stay within a factor of 2, and CL crosses its mean at
  least 4 times per window. Same definition as `cfd/hisa/monitor.py`. The first 100 iterations after a restart are left out,
  because a restart begins at CFL 5 again. In settled runs that moved CD by up to 0.7 count for that long.
- `--init-from FILE` starts from another case's `restart_flow.dat` on the same grid.
- `monitor.py summary <case>` labels a stored run again without running anything.
- `m6lab` accepts only the tags nasa, tun, swp, sens and scn (with a suffix, for example scn_c1).

| Ending | Status in `run_summary.json` | Exit code | Next call |
|---|---|---|---|
| a stop rule is met | converged or limit_cycle | 0 | does nothing |
| time limit, iteration cap, SIGTERM | not_converged | 0 | continues |
| SU2 killed, machine lost | not_converged | 1 or none | continues from the last restart file (written every 250 iterations) |
| divergence, SU2 error | failed | 1 | refuses |

## Conventions

- **Axes.** In 3D, SU2 takes z as the lift axis. AOA turns the free stream in the x-z plane: (cos, 0, sin). The grid has x
  downstream, y span and z up, so this is SPEC section 5 with no rotation. CMy is nose-up positive.
- **Units.** `grid.su2` is in root chords. Area 1.15315084119231, length 0.801672958512342, moment centre at the origin.
  The Reynolds length is given in root chords: 1.0 for the NASA case, 0.797134 for 0.64607 m. SU2 treats a root chord as
  a metre, so its printed density and pressure are not physical. `case.json` holds the physical values.
- **Gas.** R 287.05. Sutherland with As 1.4584e-6, Ts 110.33 K, written as MU_REF at 300 K. Pr 0.72 (NASA), Prt 0.9.
  HiSA's laminar Pr works out at 0.6903, because OpenFOAM's sutherland model ignores the input value. **Measured on g1:** Pr 0.6903
  instead of 0.72 changes CL by +2e-6, CD by -0.006 count and CMy by -2e-6 (`g1_pr` against the reviewer's `g1_cont`, both
  restarted from `g1_va`, means over iterations 501 to 1001). That is far below the stop tolerance, so 0.72 stays.
- **Model.** SA_OPTIONS (NEGATIVE, WITHFT2), as in NASA's runs. The HiSA model has no negative branch. Without NEGATIVE,
  restarted from the converged g1 run, CL changed by 7e-6 and CD by 0.03 count.

## Numerics, and two changes from the cited cloudHPC settings

Kept: Roe with MUSCL, Green-Gauss gradients, FGMRES with ILU(0), CFL from 5 to 20, limiter never frozen. Turbulence advection is
first order (SU2 default).

1. **CFL ramp.** With a reduction factor of 0.1, SU2's controller sees the stalled residual and holds CFL at 5. g1 was then
   still drifting after 4157 iterations. With factors (1.0, 1.02) CFL rises to 20 and stays there.
2. **Limiter: Van Albada (edge) instead of Venkatakrishnan-Wang K 0.05.** SU2's own M6 regression case
   `rans_turb_ONERAM6_nk.cfg` uses it, it has no tuning constant, and it met the stop rule.

First limiter tests on g1, NASA case. Only the Van Albada run is converged:

| Limiter | CFL | Iterations | CL | CD | CMy | State |
|---|---|---|---|---|---|---|
| Venkatakrishnan-Wang K 0.05 | 5-20, pinned at 5 | 4157 | 0.25524 | 0.02048 | -0.17702 | drifting |
| Venkatakrishnan-Wang K 0.05 | 20 fixed | 2210 | 0.25502 | 0.02049 | -0.17675 | nearly steady |
| Venkatakrishnan-Wang K 0.2 | 20 fixed | 2090 | 0.25762 | 0.01922 | -0.17842 | nearly steady |
| Nishikawa R3 | 20 fixed | 1981 | 0.25816 | 0.02047 | -0.17990 | nearly steady |
| **Van Albada edge** | 5 to 20 | 2655 | 0.26084 | 0.01899 | -0.18289 | converged |
| none, restarted from row 1 | 5 to 20 | 1000 | - | - | - | diverged |

Second-order turbulence advection (`--muscl-turb`, restarted): mean CL 0.26144, CD 0.01908, so +0.0006 and +0.9 count.
It ended in a small cycle (CD range 0.27 count).

### How much the limiter decides (finished 2026-12-24)

Same `case.cfg` except for the limiter line, run until the forces were steady. A limit cycle is given as the mean of its last
500 iterations.

| Grid | Limiter | State, iterations | CL | CD | CDp | CDv | CMy |
|---|---|---|---|---|---|---|---|
| g1 | Van Albada | converged, 2655 | 0.26084 | 0.018994 | 0.01391 | 0.00509 | -0.18289 |
| g1 | Venkatakrishnan-Wang 0.05 | limit cycle, 10702, CD range 0.40 count | 0.25493 | 0.020483 | 0.01557 | 0.00491 | -0.17667 |
| g2 | Van Albada | converged, 2910 | 0.26606 | 0.017768 | 0.01257 | 0.00520 | -0.18737 |
| g2 | Venkatakrishnan-Wang 0.05 | limit cycle, 6805, CD range 0.23 count | 0.26226 | 0.018591 | 0.01353 | 0.00507 | -0.18336 |

| Venkatakrishnan-Wang minus Van Albada | g1 | g2 | g3, estimate |
|---|---|---|---|
| CL | -0.0059 (-2.3 %) | -0.0038 (-1.4 %) | about -0.9 % |
| CD | +14.9 counts | +8.2 counts | about +4 counts |
| CMy | +0.0062 | +0.0040 | about +0.0025 |
| Cp over the wing, RMS (area weighted) | 0.030 | 0.023 | - |
| Largest shock shift at stations 2 to 5 (`m6lab.post.shock_position`) | 0.008 c | 0.005 c | - |

- The effect shrinks between g1 and g2 with order 2.1 in CD and 1.5 in CL and CMy. The g3 column continues that trend. It is an
  estimate from two grids, not a measurement.
- **Quote this beside every SU2 comparison:** on g2 an SU2 value carries a limiter sensitivity of about 8 counts in CD and 1.4 %
  in CL. A difference of that size between SU2 and HiSA cannot be put down to one of the codes.
- Van Albada is also the option closest to NASA's values, and that was known when it was chosen. So agreement with NASA on
  g1 is partly a result of the choice and is not independent evidence.
- The limiter was chosen on g1 alone (tests on 2026-12-23, 08:47 to 09:41 UTC). The HiSA runs of this case ended at 13:44 UTC or
  later. It stays fixed for g3 and for the variant wing.

## Results at the NASA numerical case

| Quantity | g1 (`dev_su2/g1_va`) | g2 (`dev_su2/g2_va`) |
|---|---|---|
| CL, CD, CMy | 0.26084, 0.018994, -0.18289 | 0.26606, 0.017768, -0.18737 |
| CDp, CDv | 0.013909, 0.005085 | 0.012568, 0.005200 |
| Window ranges (500 iterations) | CL 5.9e-5, CD 0.094 count, CMy 6.1e-5 | CL 8.9e-5, CD 0.077 count, CMy 9.8e-5 |
| Iterations, wall time on 4 cores | 2655, 303 s | 2910 in two segments, 1014 s |
| Peak memory, all ranks | 1.10 GB | 2.40 GB |
| y+ at the first node | 0.19 to 2.71, mean 1.71 | 0.29 to 2.18, mean 1.27 |
| Density residual, drop from its peak | 2.8 orders, then flat | 3.2 orders, then flat |
| Section Cp against CFL3D on its 1.08M / 69M / 135k grid, RMS | 0.027 / 0.039 / 0.057 | 0.022 / 0.024 / 0.066 |

- g2 still drifted slightly when it stopped. Remaining change, extrapolated: about -5e-5 in CL and -0.02 count in CD.
- NASA codes at 135k cells: CL 0.2586 to 0.2632, CD 0.0183 to 0.0213, CMy -0.1812 to -0.1854. g1 is inside all three ranges, with the
  limiter caveat above. The grids are not the same.
- The residual stalls with every limiter tried, so "converged" means steady forces only.

## Production runs

**Settings:** all defaults of `make_case.py`; nothing has to be passed. Limiter VAN_ALBADA_EDGE, CFL 5 to 20 with factors
(1.0, 1.02), Pr 0.72, SA (NEGATIVE, WITHFT2), cold start, 4 ranks, both stop rules above. Run each case in one segment: a
restart costs 100 to 500 iterations.

**Freeze** (integrator, on both machines). The last line must print
`19af32c7db8ee44394aaf22e38c3adc5d22a70caa2f143f9ed62652352b46e2a`. Every run stores this value of its script folder in
`run_summary.json`, and the converter copies it to `provenance.repo_snapshot`.

```
F=~/m6/frozen/su2_v1; mkdir -p $F; cd ~/m6/repo/cfd/su2
cp -p template.cfg make_case.py run_case.sh monitor.py su2_to_case.py $F; chmod -R a-w $F
cd $F; find . -type f | LC_ALL=C sort | xargs sha256sum | sha256sum
```

**One case**, from Git Bash in the project folder. For machine 2 put `VM_ENV=env/vm2.env` in front of each `tools/vm`:

```
ID=su2_g3_m08400_a0306_nasa; G=g3; OPT="--grid g3 --set nasa"; CAP="--max-iter 6000 --max-seconds 21600"
tools/vm run "python3 ~/m6/frozen/su2_v1/make_case.py $OPT --out ~/m6/runs/campaign/$ID"
tools/vm q $ID 4 "bash ~/m6/frozen/su2_v1/run_case.sh ~/m6/runs/campaign/$ID 4 $CAP"
# when the job has ended and run_summary.json says converged or limit_cycle:
tools/vm run "source ~/m6/venv/bin/activate; cd ~/m6/runs/campaign/$ID && python ~/m6/frozen/su2_v1/su2_to_case.py . record && m6lab case --case-dir record/$ID --exp ~/m6/repo/data/exp/agard_ar138_m6.csv --grid ~/m6/data/grids/$G/surface.npz --out ~/m6/repo/data/cases/$ID"
```

| ID | Machine | OPT | CAP | Expected on 4 cores, next to another 4-core job |
|---|---|---|---|---|
| su2_g1_m08400_a0306_nasa | 2 | `--grid g1 --set nasa` | `--max-iter 4000 --max-seconds 1500` | 2655 iterations, 5 to 7 min, 1.1 GB |
| su2_g2_m08400_a0306_nasa | 2 | `--grid g2 --set nasa` | `--max-iter 5000 --max-seconds 4500` | about 2900 iterations, 17 to 22 min, 2.4 GB |
| variant wing, condition c1 (private: id and options are in the private table of the machine) | 2 | `--grid s35_t3 --set tun --mach <M> --alpha <a> --re 1.2e7 --re-length-m 0.649749 --tag scn_c1` | `--max-iter 5000 --max-seconds 4500` | 2900 to 3500 iterations, 17 to 27 min, 2.4 GB |
| su2_g3_m08400_a0306_nasa | 1 | `--grid g3 --set nasa` | `--max-iter 6000 --max-seconds 21600` | 3400 to 4500 iterations, 0.9 to 1.5 h, at most 2 h, about 6.2 GB |

- g1 and g2 times are measured. The other two are scaled from them (0.97 to 1.21 s per iteration on g3) and are estimates.
- **Variant wing:** its record is private, so it goes to `~/m6/bench/hidden/cases/$ID` instead of `data/cases`. `m6lab` does not accept the
  underscore in `s35_t3`. Add `--case-id su2_s35t3_<condition>_scn_c1 --chord aligned` to the `m6lab` command and put the real id
  back into the new `case.json`, as `campaign/runner.py` does for HiSA:
  `sed -i 's/"case_id": "su2_s35t3_/"case_id": "su2_s35_t3_/' case.json`.
- **g1 and g2 exist already** as `g1_va` and `g2_va`, made with exactly the files that the frozen copy writes (`case.cfg` and
  `case_meta.json` are identical). They can be adopted. Repeating them costs under 30 minutes and is cleaner: one segment, and the
  record names the script version.
- **After a divergence** (none seen with these settings): make a second case folder with `--cfl-max 10` added and start it with
  `--init-from <first folder>/restart_flow.dat.old1`. The steady state does not depend on the CFL number, the path does.
  `--cfl-max 10` itself has not been tested.
- Delete `restart_flow.dat.old1` and `.old2` when a case is finished.

### What to expect from target V5 (written 2026-12-24 02:20 UTC, before any SU2 run on g3)

| NASA case | SU2, Van Albada (fixed) | SU2, Venkatakrishnan-Wang | HiSA |
|---|---|---|---|
| g1: CL, CD in counts | 0.26084, 189.9 | 0.25493, 204.8 | 0.25939, 220.8 |
| g2 | 0.26606, 177.7 | 0.26226, 185.9 | 0.26636, 194.3 |
| g3 | expected 0.269 to 0.270, 168 to 172 | expected 0.267 to 0.268, 170 to 176 | 0.26996, 180.0 |

- V5 allows 8 counts on g3. The expected CD difference is **-8 to -12 counts, so V5 will probably be missed by a small margin.** CL
  should agree within 0.5 %. Two ways to continue the g1-to-g2 trend give this range: the difference between the codes (it falls with
  order 2.15, giving -8.4), and SU2 alone with assumed orders 2 and 1 (-9.8 and -12.4).
- With the other limiter the expected difference is -4 to -10 counts, so that choice could decide the verdict. **The limiter
  must not be changed for that reason.** If V5 is missed, the honest statement is: missed with the settings fixed beforehand; the
  limiter alone moves CD by several counts at this grid size.
- The report counts a run for V5 only with the status `converged`. SU2's CD tolerance is five times tighter than HiSA's (0.1
  against 0.5 count), and g1 passed it narrowly (0.094). If g3 ends as `limit_cycle` with ranges inside HiSA's rule
  (CL 0.1 %, CD 0.5 count, CMy 0.5 %), it is as steady as a HiSA run that counts. Decide how to treat that before g3 is run.

## Output files, and how they differ from HiSA

- SU2 stores its solution at **nodes**. `surface_nodes.npz` is the primary file: `points` (m, SPEC axes), `node_id`,
  `faces` (-1 pads triangles), `cp`, `cf` (3 components), `y_plus`. Use it for section cuts (`m6lab.io.read_su2_nodes`).
- `surface.npz` has the same keys and face order as the HiSA record, but its values are averages of the 3 or 4 face nodes.
  That smears the leading and trailing edges and the shock.
- **y+** is taken at the first node. A cell-centred code reports it at the cell centre, half as far away. Halve ours before comparing.
- Forces integrated from the surface file, which is what `m6lab` and the report use, are lower in CD than SU2's own: by 0.56
  count on g1 and 0.34 count on g2 (CL +3e-5 and +2e-5). The cause is the face averaging. Both values are in `case.json`.
- `history.csv` has total forces at every iteration. SU2 cannot write the pressure and friction parts there; they are sampled
  every 250 iterations in `forces_split.csv` in the run folder.
- `WRT_RESTART_COMPACT= NO` is required. The header of `surface_flow.csv` was checked: Pressure_Coefficient,
  Skin_Friction_Coefficient_x/y/z and Y_Plus are there.

## Checks of the scripts

With the real solver on 4 cores (jobs `su2_fix_check`, `su2_fix_shear`, `su2_fix_kill`):

| Check | Result |
|---|---|
| New scripts against `g1_va` | first 1648 iterations identical in every digit |
| SIGTERM to `run_case.sh` | SU2 saved, exit 0, all 323 iterations kept, `not_converged` |
| Run interrupted twice, then continued | converged; CL -8e-6 and CD -0.03 count from the uninterrupted run |
| Flow condition of the variant case on g1 (standard wing) | converged, 2905 iterations, 442 s |
| Sheared wing on a g1-size grid (same file as `s35_t2`), NASA condition | converged, 2455 iterations, 383 s |

Without a solver, with a stand-in program, also from a read-only copy: convergence, limit cycle, divergence and refusal to
continue, SIGTERM, SIGKILL, loss of the monitor. All gave the status and exit code in the table above.
Replayed on the stored histories, the new limit-cycle rule leaves `g1_va` and `g2_va` alone. It would have stopped the
Venkatakrishnan-Wang runs after 3570 instead of 10702 iterations (g1) and 4400 instead of 6805 (g2), with CL within 3e-5 and CD
within 0.02 count of the final means.

Earlier, on the 43,008-cell tutorial mesh: Open MPI's `mpirun` starts N separate serial runs; the script sees more than one SU2
banner, stops and returns 1. A correct run shows one banner, N processes in the case folder and "Cores: N" at the end of the log.

## Known problems

- **`tools/vm kill` on a running SU2 job is not proven with the real solver.** Before the last repair SU2 was ended before it had
  saved, and the case went back to the last restart file (at most 250 iterations lost, nothing broken). `run_case.sh` now starts
  the launcher in its own session, so that only its own SIGTERM, which works, reaches SU2. This was tested with the stand-in only.
- If the whole job is ended with SIGKILL, SU2 goes on without its monitor. A second start is refused while it runs.
- The density residual does not fall more than about 3 orders.
- Weighted least-squares gradients and running without a limiter both diverged. Do not use them.
- Not tested: g3, 8 cores with this case, high incidence.
- `forces_split.csv` iteration numbers are approximate (up to a few poll intervals late).
- `dev_su2/cases_unconverged` holds a g2 record from before convergence. Do not use it. `dev_su2/cases` has the final four.

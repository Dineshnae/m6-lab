# cfd: grids, solver set-ups, one case by hand

| Folder | What it is |
|---|---|
| [`mesh/`](mesh/NOTES.md) | makes the grids g1 to g4 of the ONERA M6 wing with NASA's grid generator, converts them for OpenFOAM and SU2 and checks them. Numbers and known problems: [`mesh/MESH_REPORT.md`](mesh/MESH_REPORT.md) |
| [`hisa/`](hisa/NOTES.md) | the main solver, HiSA (built on OpenFOAM): case template, case maker, run script, the rule that ends a run, measurements |
| [`su2/`](su2/NOTES.md) | the second solver, SU2, with the same parts. `sst_variant.py` writes a copy of this set-up with another turbulence model, SST |
| [`verification/flatplate/`](verification/flatplate/NOTES.md) | HiSA on NASA's flat plate: skin friction against the results of two NASA codes |

The notes in these folders were written during the work, for two rented machines. Their commands start with `tools/vm`, which sends a command to such a machine over ssh (settings: [`env/vm.env.example`](../env/vm.env.example)). This page gives the steps for one case directly on a Linux machine. For many cases with a queue see [`campaign/README.md`](../campaign/README.md).

## One case, step by step

All commands run in the project folder, on Ubuntu 24.04 (x86-64). Results go to the folder `~/m6`.

### 1. Software, NASA's files and a grid

```bash
bash env/setup_vm.sh            # OpenFOAM, HiSA, SU2 and a Python environment in ~/m6/venv; needs sudo for apt
bash tools/fetch_nasa.sh        # NASA's grid generator and reference results, into data/raw
chmod +x cfd/mesh/*.sh          # only needed if the files came without their execute bit
cfd/mesh/make_grids.sh g1       # 155,520 cells, into ~/m6/data/grids/g1; takes seconds
```

g1 is the coarsest of the four grids and good for a first try. The data set and the comparison with the tunnel tests use g2 (368,640 cells).

### 2. HiSA

```bash
python3 cfd/hisa/make_case.py --grid g1 --mach 0.84 --alpha 3.06 --re 14.6e6 --re-length root --tag nasa --out ~/m6/runs/first
bash cfd/hisa/run_case.sh ~/m6/runs/first/hisa_g1_m08400_a0306_nasa --cores 4
```

`make_case.py` writes the case folder below `--out` and prints its path. `run_case.sh` runs the solver, ends it when lift, drag and pitching moment are steady, and writes `run_summary.json`. Read `status` in that file: exit code 0 only means that the solver ended and all files were written. `--max-seconds 540` ends the run earlier; the same command goes on from there.

This is the case for which NASA publishes the results of its codes. Our run took 2,250 iterations and 24 minutes on 4 cores and gave CL 0.2594, CD 0.02208 and CMy -0.1842. For wind tunnel test 2308 replace the condition with `--mach 0.8395 --alpha 3.06 --re 11.72e6 --re-length mac --tag tun`.

### 3. SU2

```bash
python3 cfd/su2/make_case.py --grid g1 --set nasa --out ~/m6/runs/first/su2_g1_m08400_a0306_nasa
bash cfd/su2/run_case.sh ~/m6/runs/first/su2_g1_m08400_a0306_nasa 4 --max-iter 4000 --max-seconds 1500
```

Here `--out` is the case folder itself, and the number of cores comes right after the folder. Our run took 2,655 iterations, 5 minutes on 4 cores and 1.1 GB of memory and gave CL 0.2608, CD 0.01899 and CMy -0.1829. For test 2308 write `--set tun`.

The same with the SST model. The first command writes the changed scripts to a new folder:

```bash
python3 cfd/su2/sst_variant.py ~/m6/runs/first/su2_sst
python3 ~/m6/runs/first/su2_sst/make_case.py --grid g1 --set nasa --tag scn_sst --out ~/m6/runs/first/su2_g1_m08400_a0306_scn_sst
bash ~/m6/runs/first/su2_sst/run_case.sh ~/m6/runs/first/su2_g1_m08400_a0306_scn_sst 4 --max-iter 4000 --max-seconds 1500
```

### 4. Records like those in `data/cases`

```bash
. ~/m6/venv/bin/activate; export PYTHONPATH=src
F=~/m6/runs/first; EXP=data/exp/agard_ar138_m6.csv; GRID=~/m6/data/grids/g1/surface.npz
python -m m6lab case --case-dir $F/hisa_g1_m08400_a0306_nasa --exp $EXP --grid $GRID --out $F/records/hisa_g1_m08400_a0306_nasa
python cfd/su2/su2_to_case.py $F/su2_g1_m08400_a0306_nasa $F/su2_records
python -m m6lab case --case-dir $F/su2_records/su2_g1_m08400_a0306_nasa --exp $EXP --grid $GRID --out $F/records/su2_g1_m08400_a0306_nasa
```

A record holds the loads, the pressure on the wing, the sections at the seven tap stations and the values at the taps. `python -m m6lab compare` sets a case against one tunnel test ([`src/m6lab/README.md`](../src/m6lab/README.md)).

### Flat plate

`tools/fetch_nasa.sh` puts NASA's files into the project folder, `setup_case.sh` looks for them in `~/m6/data/raw`. So give it the folder:

```bash
REF=$PWD/data/raw/ref_tmr_flatplate bash cfd/verification/flatplate/setup_case.sh 69x49 ~/m6/runs/first/plate_69x49
bash cfd/verification/flatplate/run_segment.sh ~/m6/runs/first/plate_69x49 1 600 14000      # 1 core, at most 600 s, up to iteration 14,000
~/m6/venv/bin/python cfd/verification/flatplate/post.py ~/m6/runs/first/plate_69x49
```

On this grid the project got a skin friction of 2.6987e-3 at x = 0.97, 0.14 % above FUN3D and 1.09 % below CFL3D. If the time was too short, call
`run_segment.sh` again.

### What was tried

The commands of this page were run on 25 December 2026 in an empty home folder on one of the project's machines, except for `env/setup_vm.sh`, which had
installed the software there before, and the download: NASA's files were copied in, and `tools/fetch_nasa.sh` only checked them. The new grid g1 was equal to
the one of the project. HiSA, SU2 and SU2 with the SST model were started on one core for 5 to 10 iterations only, and step 4 used copies of finished runs. The numbers above are those of the project's full runs.

## What was frozen, and what the notes still say

The production runs did not use `hisa/` and `su2/` themselves. They used read-only copies on the machines, `~/m6/frozen/hisa_v1` of 23 December 2026 and `~/m6/frozen/su2_v1` of 24 December 2026. [`campaign/PLAN.md`](../campaign/PLAN.md), section 5, holds the time and the fingerprint of each copy. The two folders, with their `NOTES.md`, are left as they were on 24 December 2026. One file was added on 25 December, `su2/sst_variant.py`.

- **`su2/`**: the five files that a run uses are the frozen ones. On Linux this command must print `19af32c7db8ee44394aaf22e38c3adc5d22a70caa2f143f9ed62652352b46e2a`:
  `(cd cfd/su2 && sha256sum ./make_case.py ./monitor.py ./run_case.sh ./su2_to_case.py ./template.cfg | sha256sum)`
- **`hisa/`**: the folder `template`, `monitor.py` and `check_surface.py` are the frozen files. `make_case.py` and `run_case.sh` were changed on 24 December 2026, so the fingerprint in the plan does not fit this folder. [`hisa/NOTES.md`](hisa/NOTES.md), section 6, lists every difference and why no result depends on it.

These statements in the notes are out of date:

| Where | What it says | What is true now |
|---|---|---|
| `su2/NOTES.md`, "State" | "The scripts are ready to be frozen for the production runs", "g3 has not been run" | they were frozen on 24 December 2026, and the run on g3 has converged ([record](../data/cases/su2_g3_m08400_a0306_nasa/case.json)). It is used in the [validation report](../report/VALIDATION_REPORT.md), target V5 |
| `su2/NOTES.md`, "What to expect from target V5" | an estimate from before that run: V5 missed by a small margin in the drag | the drag is inside its limit; V5 is missed by the position of the shock |
| `su2/NOTES.md`, "Known problems" | "Not tested: g3, ... high incidence" | both were run since: g3, and tunnel test 2565 at 6.06 degrees ([record](../data/cases/su2_g2_m08372_a0606_scn/case.json)) |
| `su2/NOTES.md`, "Files" | `sst_variant.py` is missing | added on 25 December 2026 |
| `hisa/NOTES.md`, sections 1 and 2 | `run_case.sh` "only inside a queue job" | this was a rule for machines on which several jobs ran. The script itself does not use the queue |
| `hisa/NOTES.md`, section 3 | runs with `--grad-u "Gauss linear"` "test" whether the gradient scheme keeps the nose laminar | they are finished. With that scheme the boundary layer is turbulent from the nose, but the flow of test 2565 still separates (validation report, "Scenario runs") |

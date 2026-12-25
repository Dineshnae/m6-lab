# Campaign: how the simulations were run

All HiSA runs of this project, more than 100 of them, were made on two rented machines with 8 cores each, in the order that
[`PLAN.md`](PLAN.md) fixes. The plan was written before the campaign; every later change to it carries its time and its reason, and
[`docs/plan/plans_recorded.txt`](../docs/plan/plans_recorded.txt) holds the hash of each version.

| File | What it is |
|---|---|
| [`PLAN.md`](PLAN.md) | which runs, in which order, what is compared with what, and all amendments |
| [`cases.csv`](cases.csv) | the planned runs. Written by `make_cases.py` from the design and the wind tunnel table |
| [`runs.csv`](runs.csv) | what happened: every finished run with its start field, options, solver jobs, iterations, core-hours, status, loads and iterative uncertainty |
| [`runs_scenario.csv`](runs_scenario.csv) | the same for the scenario runs (`PLAN.md`, block S): a failed wind-tunnel case repeated with another gradient scheme, another start, a finer grid, a second solver and a second turbulence model, and the standard test with the angle changed by 0.3 degrees and with the second turbulence model. They explain a failure and never enter a score, a table of results or the data set |
| [`design_train.csv`](design_train.csv) | the 40 training points (scrambled Sobol sequence plus the corners of the range), written by `make_design.py` |
| [`design_hidden.sha256`](design_hidden.sha256) | salted hash of the 12 hidden test points. The points themselves are not published |
| `laneq.py`, `prelane.py` | the lanes that did the work: each takes the next case from a shared list, picks a start field, runs the solver, and continues a run that does not meet the acceptance rule |
| `index_map.py` | start field for a finer grid: cell values are carried over by grid index, because mapping by position failed near the wall |
| `accepted.py` | which finished runs count. It asks the one rule in `src/m6sur/own_dataset.py` (text: [`surrogate/m6/RULES.md`](../surrogate/m6/RULES.md)) |
| `runner.py`, `test_runner.py` | functions used by the lanes, and an unattended runner with crash recovery. The runner is tested with a stand-in solver but was not used for this campaign, because the lanes were already at work when it was ready |

## Run it yourself

One case by hand, without a queue: [`cfd/README.md`](../cfd/README.md). The lanes below are for many cases. They need a Linux machine with
8 cores and about 40 minutes on 4 cores for one run on the sweep grid g2 (368,640 cells). They look for these things in the home folder:

| Path | What the lanes expect there |
|---|---|
| `~/m6/venv` | the Python environment, made by [`env/setup_vm.sh`](../env/setup_vm.sh) together with the solvers |
| `~/m6/data/grids/<grid>` | the grids, made by `cfd/mesh/make_grids.sh` |
| `~/m6/frozen/hisa_v1` | a copy of `cfd/hisa`. The lanes run this copy, so a change in the project folder cannot reach a running campaign |
| `~/m6/bin/m6q` | the job queue: a script of this project around the program task-spooler (`tsp`) |
| `~/m6/runs/campaign` | the list of cases, the case folders and the logs of the lanes |

Set them up once, on that machine and in the project folder:

```bash
bash env/setup_vm.sh                                       # solvers, Python environment, task-spooler; needs sudo for apt
bash tools/fetch_nasa.sh                                   # NASA's grid generator, into data/raw
chmod +x cfd/mesh/*.sh && cfd/mesh/make_grids.sh g1 g2     # stops if one of them is there already: then name only the other
mkdir -p ~/m6/frozen ~/m6/bin ~/m6/runs/campaign
cp -r cfd/hisa ~/m6/frozen/hisa_v1
install -m 755 tools/remote/m6q ~/m6/bin/m6q
tsp -S 8                                                   # 8 slots, one for each core; needed again after a restart of the machine
```

Then write the list and start two lanes with 4 cores each:

```bash
printf '%s\n' hisa_g2_m08400_a0306_nasa hisa_g2_m08395_a0306_tun > ~/m6/runs/campaign/lane_list.txt
for n in 1 2; do nohup python3 campaign/laneq.py ~/m6/runs/campaign/lane_list.txt --cores 4 > ~/m6/runs/campaign/lane$n.log 2>&1 & done
~/m6/bin/m6q list                                          # which jobs run and which wait
```

A line of the list is a `case_id` of [`cases.csv`](cases.csv). A lane takes the next line, makes the folder `~/m6/runs/campaign/<case_id>`, gives
the solver run to the queue and continues a run that does not meet the acceptance rule. If the start field that the table names does not
exist, it maps one from a coarser grid at the same condition or starts from the free stream; the log says which. With an empty list a lane
waits for new lines. `touch ~/m6/runs/campaign/STOP_LANES` ends each lane after its current case; delete that file before the next start.

From another computer `tools/vm` sends commands over ssh: `tools/vm run '<command>'`, `tools/vm install-queue` for the queue script and
`tools/vm q <name> <cores> '<command>'` for a job. It needs the address, user and key of the machine in `env/vm.env`, see
[`env/vm.env.example`](../env/vm.env.example).

The commands in the two blocks were run on 25 December 2026 in an empty home folder on one of the project's machines, with a queue of its own
and a stand-in in place of the solver. Not run again: `env/setup_vm.sh`, which had installed the software there before, and the download of NASA's files.

The copy that the campaign used has the fingerprint in `PLAN.md`, section 5. A copy made today has another one: two scripts in
`cfd/hisa` were changed later, and files were added ([`cfd/hisa/NOTES.md`](../cfd/hisa/NOTES.md), section 6, says why no result depends on that).

`runs.csv` names the start field of every run. A start field or another pseudo-time step changes the path to the steady state, not the
equations: two repeats of test 2308 with other step sizes agreed with the first run within 0.04 % in CL, 0.04 count in CD and 0.06 % in
CMy (`PLAN.md`, section 5).

## What is left out of this copy

The 12 hidden test points of the surrogate and the runs behind the benchmark tasks. They would give away the answers. `PLAN.md` once
named two of them; they were taken out on 24 December, marked in the text, and the hashes of the earlier versions in `plans_recorded.txt`
belong to the full texts. `make_design.py`
and `make_cases.py` read them from private files, and the hash above lets anyone check later that the points were not changed.

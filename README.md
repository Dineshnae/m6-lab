# M6 Lab

[![tests](https://github.com/Dineshnae/m6-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/Dineshnae/m6-lab/actions/workflows/tests.yml) [![web app](https://github.com/Dineshnae/m6-lab/actions/workflows/pages.yml/badge.svg)](https://github.com/Dineshnae/m6-lab/actions/workflows/pages.yml) [![container](https://github.com/Dineshnae/m6-lab/actions/workflows/container.yml/badge.svg)](https://github.com/Dineshnae/m6-lab/actions/workflows/container.yml)

**A transonic wing, simulated, checked against the wind tunnel, turned into a data set, a predictive model, a web app and a benchmark for AI agents.**

At Mach 0.84 and 3 degrees, the standard test, the error in surface pressure is as small as that of NASA's own codes: 0.064 (RMS of Cp) against 0.066 to 0.071 on grids of this size and 0.063 to 0.065 on their finest ones. It still misses the limit of 0.060 that we had set beforehand. At the same Mach number the simulation fails at 5 and 6 degrees; near Mach 0.88 and 0.92 the error passes 0.10 already at 4 and at 3 degrees.

[![First screen of the web app: the wing in 3D with the predicted surface pressure and the region of supersonic flow, sliders for Mach number and angle of attack, and the main results with a missed limit marked as missed](report/figures/web_app.png)](https://dineshnae.github.io/m6-lab/)

**[Open the web app](https://dineshnae.github.io/m6-lab/)** · [Validation report](report/VALIDATION_REPORT.md) · [Agent benchmark](bench/README.md) · [Surrogate model card](surrogate/m6/MODEL_CARD.md) · [Data set card](data/dataset/README.md)

**Work like this for your team.** Dinesh Natarajan is an aerospace engineer who writes engineering tasks, reference solutions and graders for AI training. In this project AI agents did the work under the author's direction ([how it was made](#how-it-was-made)). The repository shows a brief with one defensible answer, a grader that recomputes the result from the files an agent leaves behind, a reference from real solver runs with its uncertainty, and the scores of wrong answers of the kind that engineers make. The reference solutions and the wrong answers themselves are private; evaluators get them on request. Contact: dn2066671@gmail.com. Other work: https://dineshnae.github.io/

M6 Lab takes a classic test case of aerodynamics, the ONERA M6 wing close to the speed of sound, through the whole chain that decides
whether a simulation can be trusted: grids, solver, comparison with the wind tunnel and with NASA's codes, a data set, a prediction
model that says how sure it is, a web app, and a benchmark that asks whether an AI agent can do this work and judge it.

## What is here

| Part | What it is | Headline number |
|---|---|---|
| [Simulation against the wind tunnel](report/VALIDATION_REPORT.md) | OpenFOAM with the HiSA solver on five grids, a second solver (SU2) on three of them, all 30 wind tunnel tests of AGARD AR-138 | RMS error of Cp at test 2308: 0.064; NASA's codes 0.066 to 0.071 at this grid size, 0.063 to 0.065 on their finest grids |
| [Data set](data/dataset/README.md) | 70 simulations on one grid, 40 spread over Mach number and angle of attack and 30 at the conditions of the wind tunnel tests: surface pressure on 3,840 faces and loads, with the numerical error stated | 85 solver runs, 311 core-hours; uncertainty of the sweep grid at the NASA case: lift 9 %, drag 50 % |
| [Surrogate](surrogate/m6/MODEL_CARD.md) | Neural-field ensemble that says how sure it is, tested on 10 simulations that were kept aside and on the 30 at the conditions of the wind tunnel; the model was fixed first, and each set was opened once | RMS error of Cp against these simulations, not against the measurements: 0.030 on the runs kept aside, best simple interpolation 0.048; 0.018 at the tunnel conditions, best simple interpolation 0.036. Shock position on the first set: 1.0 % chord, best simple interpolation 3.1 % |
| [Web app](app/README.md) | one static page: the wing in 3D, sonic surface, surface flow lines, tip vortex, the surrogate running in the browser, and every result of this page | static files only, no tracking, works offline |
| [Agent benchmark](bench/README.md) | two graded tasks for AI agents, with hidden references, wrong analyses that must fail, and scripts that compute every score from the files | of 42 wrong answers and short cuts of our own the graders reject 32 and a check of the run stops 6 more; the other 4 pass and are listed with the reason. Four Claude models solved 6 of 8 trials |

![Surface pressure of the ONERA M6 wing while the Mach number rises, as the surrogate predicts it in the browser, with the wind tunnel readings where a test exists](report/figures/hero.gif)

## Results against limits that were fixed first

The limits below were written down before the runs that they judge ([plan](docs/plan/validation_plan.md),
[hashes and times](docs/plan/plans_recorded.txt); the times are our own record). No setting was chosen to reach them, with one exception: of several limiters of SU2 we took the one that came closest to NASA's values, so V5 is no independent evidence. A missed limit stays in the table.

| Target | What is compared | Limit | Result | |
|---|---|---|---|---|
| V1 | Flat plate: skin friction at x = 0.97 against the NASA TMR reference, finest grid run | within 2 % | −0.08 % | **met** |
| V2 | Grid convergence on four grids, NASA numerical case | reported with the case of the procedure that applies and its uncertainty; no clean order expected | CL: U95 2.96 % (no reliable order; fixed second order, factor 3); CD: U95 16.52 % (no reliable order; fixed second order, factor 3) | reported |
| V3 | CL and CD on G3 against NASA codes at about 1 M cells | CL 0.2606 to 0.2762; CD 0.01624 to 0.01864 | CL 0.2700; CD 0.01800 | **met** |
| V4 | NASA finest-grid band inside the continuum estimate ± U95 | CL 0.2692 to 0.2706; CD 0.01691 to 0.01705 | CL 0.2737 ± 0.0080; CD 0.01639 ± 0.00287 | **met** |
| V5 | SU2 on the same G3 grid (code-to-code, not validation) | \|ΔCL\| ≤ 2 %; \|ΔCD\| ≤ 8 counts; shock within 0.02 chord at stations 2 to 5 | ΔCL −0.30 %; ΔCD −7.4 counts; shock up to 0.434 chord | **missed** |
| V6 | Iterative uncertainty of every reported coefficient | U_it ≤ 0.1 U_h | largest U_it/U_h 0.098 (CL, CD, CMy; 84 cases) | partly evaluated |
| V7 | Numerical uncertainty of the sweep grid G2 at the anchor | U95(CL) ≤ 3 %; U95(CD) ≤ 10 % | U95(CL) 9.32 %; U95(CD) 49.83 % | **missed** |
| A1 | RMS of Cp(CFD) − Cp(tunnel), test 2308 on G3, all 271 taps | ≤ 0.060 | 0.0641 | **missed** |
| A2 | The same, without the shock region and the two taps flagged as suspect (5 and 45 of section 5) | ≤ 0.040 | 0.0548 | **missed** |
| A3 | Shock position error at stations 1 to 5 | ≤ 0.03 chord | 0.542 chord | **missed** |
| A4 | Bias, MAE, f95, area between curves, worst section | reported, no pass mark | bias +0.0055; MAE 0.0369; f95 86 %; worst section 5 | reported |

Words in the table. Count: 0.0001 in CD. U95: numerical uncertainty at 95 % confidence; U_h is its part from the grid, U_it the part from stopping the iterations.
Anchor: the standard condition, Mach 0.84 and 3.06 degrees. MAE: mean absolute error. f95: share of the taps at which the difference is at most twice the validation uncertainty.
Cp: pressure coefficient, the difference from the pressure of the free stream divided by the dynamic pressure. RMS: root mean square. CL, CD, CMy: coefficients of lift, drag and pitching moment.
G0 to G4: our five grids, from 90,000 to 2,430,000 cells; the data set is made on G2 (368,640), the comparison with the tunnel on G3 (958,320). TMR: Turbulence Modeling Resource of NASA.

3 of the 8 limits with a verdict are met and 5 are missed. The 3 that are met are weak tests: V1 passes on each of the four plate grids whose run settled (a run on a finer grid did not finish), the interval of V4 allows ±18 % in drag, and in V3 two differences cancel: the pressure part of the drag is 10.1 counts above the range of NASA's codes at this grid size, the friction part 4.5 counts below it. NASA's finest solutions, scored with the same code at the same 271 taps, miss the limits A1 to A3 as well; the [report](report/VALIDATION_REPORT.md) shows where the error sits. The shock error of A3 is no distance between two shocks. Our rule searches from 0.05 chord on, to leave out the pressure rise behind the nose, but at station 1 this rise goes on further. So the rule finds its end in the readings and the shock in the simulation. The shock itself stands 0.050 chord further aft than in the tunnel there, and that misses the limit too. NASA's finest solutions show both numbers as well. V7 is the reason why the drag values of the data set must not be read as drag of the wing.

**How far the comparison with NASA's codes goes.** On their finest grids they lie 0.063 to 0.065 from the tunnel, and we lie as far away. So the tunnel hardly tells the codes apart. From each other NASA's finest solutions differ by 0.002 to 0.009 (RMS of Cp over the same taps), ours differs from them by 0.020 to 0.025.

## AI models on the benchmark

| Model | `transonic-wing-cfd` | `cfd-result-audit` |
|---|---|---|
| Claude Haiku 5.5 | 0 of 1, mean reward 0.98 | 1 of 1, mean reward 1.00 |
| Claude Sonnet 5.6 | 1 of 1, mean reward 1.00 | 1 of 1, mean reward 1.00 |
| Claude Opus 5.6 | 1 of 1, mean reward 1.00 | 1 of 1, mean reward 1.00 |
| Claude Fable 5.2 | 0 of 1, mean reward 0.98 | 1 of 1, mean reward 1.00 |

**With the first tolerances none of the four models solved the wing task (4 of 8 trials in total).** Two models had made a choice that the brief covers and that we had not tested. We ran that choice ourselves, set the tolerances again by the same rule, and graded all four trials again. Our new runs repeat the set-ups of these two models, so both had to pass then. That corrects the task; it is no independent test of the two. The [task card](bench/tasks/transonic-wing-cfd/README.md#verification) has the whole story.

A trial is solved only if every part of the task passes, and in the wing task only after a reader has confirmed from the commands that the solver runs took place. So far this reader was Claude Opus 5.6, not a person. It also built the tasks, and one of the two trials that it confirmed is its own; the automatic check of the computing time confirms both. Each model had one trial per task: these are single observations, not success rates. The harness, its limits and all trials are in [bench/README.md](bench/README.md).

## What this does not show

![Two maps over Mach number and angle of attack. Left: error of the simulation against the wind tunnel, largest near Mach 0.84 at 5 and 6 degrees. Right: error of the surrogate against the simulation, largest where the simulated flow separates on the outer wing](report/figures/trust_map.svg)

**Where the simulation is wrong: the pressure at the trailing edge of its outer wing breaks down too early.** That is the usual mark of separated flow there. As the sign we take the angle at which the mean Cp of the upper taps from 0.85 chord on at stations 4 to 6 falls below that of the free stream. On the grid of the data set this happens about one degree earlier than in the tunnel near Mach 0.88 and 0.92. Near Mach 0.84 it happens at 4.4 degrees; in the tunnel the pressure falls later there, and at 6.1 degrees its mean is still just above the free stream (0.03). Near Mach 0.92 the sign comes late: there the simulated flow already runs backwards on 43 % of this area at 0 degrees. We looked at this after the runs were known.

![Mean pressure near the trailing edge of the outer wing over the angle of attack, one panel for each of four Mach numbers. The simulated pressure falls below that of the free stream at a smaller angle than the measured one near Mach 0.84, 0.88 and 0.92](report/validation/figures/trailing_edge.svg)

**How large the error gets.** On the grid of the data set the RMS error of Cp against the tunnel is at most 0.086 at 17 of the 18 tests up to 3.1 degrees. At the other one, test 2299 (Mach 0.92, 3.1 degrees), it is 0.113. It is above 0.10 at 8 of the 30 tests. At all of them the simulated flow runs backwards on more than half of the upper surface around the worst section. At Mach 0.88 and 4 degrees the error against test 2591 grows from 0.13 on the sweep grid to 0.17 on a grid with 2.6 times as many cells. Next to the tip the flow then runs backwards on 83 instead of 62 % of the upper side, on the whole wing on 15 instead of 18 %. This suggests that the coarse grid hides part of the modelling error. A fourth grid was not run at this condition.

**Where the surrogate is wrong.** Its error follows the separated area of the simulated flow: the rank correlation between the two is 0.92 over the 40 training runs, each predicted by a model that had not seen it. Mach number and angle of attack together order the runs just as well (0.91), so this is a relation, not a proof of the cause. The error is 0.039 in the 7 runs that separate behind the shock, 0.033 in the 9 that separate behind the nose and 0.010 in the other 24.

![Test 2565 at 6 degrees. Left: simulated flow direction on the wing, with a large eddy over the outer half. Right: pressure at 80 % span, where the simulated shock stands at the nose and the measured one between 0.20 and 0.25 chord](report/figures/separation.png)

**Where the simulation fails: test 2565 at 6 degrees.** In the simulation the flow over the outer wing separates right behind the nose and runs backwards. In the tunnel the shock at 80 % of the half span stands between 0.20 and 0.25 chord and the pressure recovers behind it. The RMS error of Cp is 0.29; on the same grid it is 0.068 for test 2308 at 3 degrees. We had marked this test as likely to be poor before the run. The flow also separates with another gradient scheme, from an attached start and with SU2, and published results with this turbulence model show the same flow. So the failure does not come from the settings of one solver. What remains is the turbulence model, the steady method, the grid, or something that all our runs leave out, such as the tunnel walls. A flow angle 0.4 degrees lower does not remove the separation. The grid stays open because the run on a grid with 2.6 times as many cells had not settled after 10,650 iterations: its drag still swung by 1.4 counts. The flow in its last solution is separated as well. With a second turbulence model (SST, run in SU2) the flow separates as well, so the fault is not special to Spalart-Allmaras. Both are eddy-viscosity models.

- **One turbulence model.** Steady RANS with Spalart-Allmaras, in both solvers. Two runs with a second model (SST) serve for comparison only.
- **Steady loads, not a deep residual.** In every run of the data set the loads stand still, but the residual stays high. It levels off 1.8 to 2.3 orders below that of a uniform start. Each run starts from another solution, so its residual even ends 0.1 to 0.7 orders above its own first value. Our rule accepts that once the residual stays level. In HiSA the boundary layer stays laminar over about the first 3 % of the chord, although no transition was modelled.
- **Pressure only.** AR-138 publishes surface pressures. Forces were measured in the tunnel but not published there, so lift and drag are compared with NASA's codes, not with measurements.
- **The sweep grid is coarse.** The data set is made on 368,640 cells. Its numerical uncertainty at the NASA case is 9 % in lift and 50 % in drag. Use it to study methods, not to read off drag.
- **The surrogate imitates our simulations, not the wing.** Its error comes on top of theirs. Its 90 % band holds 90 % of the wing surface on average, but 70 % near shocks. Of 12 conditions kept aside, two did not settle and are left out, which may flatter the result. None was used for training or tuning. The error is 0.032 on the 8 whose conditions were secret and 0.026 on the 2 whose conditions stood in the plan.
- **The benchmark is small.** Two scored tasks, one trial per model and task, one harness, and only models of one company, two of which also built the tasks. The audit does not tell the models apart: all of them solve it. No person has solved the tasks yet, so there is no human score and no expert time. Two more tasks are held back, because our own attacks broke them.

## Try it

**One minute, no installation.** `python3 -m http.server 8765 --directory app`, then open http://localhost:8765. The panel "Reproduce" holds a self-test
that compares the model in your browser with the numbers it was exported with.

**A few minutes**, with Python 3.12 and Node 26 (on a bare Ubuntu server also `apt install libgl1 libxrender1`):

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python analysis/validation/run.py --out /tmp/m6/validation --report /tmp/m6/VALIDATION_REPORT.md      # computes every verdict of the table above again
bash run_tests.sh                                                                                     # every test that needs no solver
```

The comparison with NASA's codes in that report needs NASA's files first: `bash tools/fetch_nasa.sh`, 21 MB.

The grader of a benchmark task, without Docker, on a practice set with its published answers (reward 1.0; with an empty folder in place of `/tmp/out` 0.0):

```bash
cd bench/tasks/cfd-result-audit && mkdir -p /tmp/out && bash practice/solve.sh /tmp/out
M6_SUBMISSION=/tmp/out M6_HIDDEN=practice M6_LOGS=/tmp/logs bash tests/test.sh
```

`.github/workflows/tests.yml` runs the same on GitHub after every change. `container.yml` in the same folder builds the `Dockerfile` there and runs the tests inside it.

**A day.** `env/setup_vm.sh` installs the solvers on Ubuntu, `tools/fetch_nasa.sh` fetches NASA's grid generator and reference results, `cfd/mesh/` builds the grids,
[`cfd/README.md`](cfd/README.md) runs one case (about 40 minutes on 4 cores for the sweep grid), and [`campaign/README.md`](campaign/README.md) runs many. The 85 HiSA runs that count took 311 core-hours, about 20 US dollars of rent for the
8-core cloud machine. Ten scenario runs (91 core-hours), the other runs with SU2, those behind the benchmark and trials of settings come on top.

## Where things are

| Folder | Content |
|---|---|
| `cfd/` | grids, HiSA and SU2 case makers, flat-plate verification |
| `campaign/` | plan, tables and scripts of the runs |
| `analysis/` | validation statistics and report, extraction of the flow pictures |
| `data/` | tunnel measurements, grids, data set |
| `src/` | shared library: reference values, forces, sections, shocks, metrics (`m6lab`), surrogate models (`m6sur`) |
| `surrogate/` | training, selection and test of the surrogate, with the rules that were fixed first |
| `app/` | web app |
| `bench/` | benchmark tasks, graders, harness |
| `report/` | validation report, figures, tables |
| `docs/` | specification, plans with hashes, research notes |

## How it was made

Dinesh Natarajan set the goal, the budget and the approvals. Planning, code, simulations, checks and texts were carried out by AI agents (Claude Opus 5.6 and Claude Fable 5.2). Each main part was then given to other agents that had to refute it, and repaired. The numbers come from stored solver output and measured data, not from a language model; the scripts that make them are in this repository, except those that fill the web page and those of the private part of the benchmark.

## Licence, sources, contact

Code: MIT. Data, figures and texts: CC BY 4.0. Exceptions and sources are in [NOTICE.md](NOTICE.md). To cite this work see [CITATION.cff](CITATION.cff).

Contact: dn2066671@gmail.com. Other work: https://dineshnae.github.io/

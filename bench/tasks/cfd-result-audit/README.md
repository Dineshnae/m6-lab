<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Task card: cfd-result-audit

Status: **finished, built from real solver runs, and tested.** Results by model: [bench/README.md](../../README.md#results-by-model).

`practice/` holds nine packages of the same form with invented flow fields, and their answers. Its mix of faults is not that of the real packages. The files in
`solution/` and `authoring/` that this card names (reference solution, builder, wrong answers, checks) are not in the public copy. Evaluators get them on request.

| | |
|---|---|
| Author | Dinesh Natarajan |
| Field | computational aerodynamics, verification and validation |
| Expert time | not measured: no person has solved the task yet |
| Agent budget | 45 min, 2 CPU, 4 GB, no network |
| Image | `environment/Dockerfile`: Python 3.12, numpy, scipy, pandas, matplotlib. 167 MB compressed, 720 MB unpacked |
| Input | 57 files, 4.5 MB: the brief and nine analyses |
| Licence, version | grader and scripts MIT; brief, card and practice set CC BY 4.0. Version 1.0.0, December 2026 |

## Difficulty

The agent gets nine finished analyses of a swept transonic wing. Each has honest solver output and an analyst's claim: lift, drag and moment of one part of
the wing, or of the whole wing, with a numerical uncertainty. Some claims are wrong. The agent must decide which ones can be used, name the
cause of each fault, and give the right numbers. The brief does not say how many are wrong.

- **The numbers have to be rebuilt.** A wrong load looks plausible. It shows only when the pressure and friction of the surface are integrated again, with
  the right signs and reference values, and compared with the claim.
- **The cause has to be told apart.** A lift that is too low can come from the wrong area, the wrong density or a missing rotation. Each leaves its own pattern
  in lift, drag and moment and across the grids.
- **Not only the loads can be wrong.** A run may have been stopped before its forces settled, and right coefficients can carry a wrong uncertainty. A force history that
  swings around a steady mean is sound all the same.
- **The claims cannot be checked against each other.** Seven of them cover seven different parts of the wing, and the solver's own force history covers the whole wing only.

People who review CFD results before they enter a loads database make these judgements.

## Reference solution

`solution/audit.py` integrates the surface files with the stated conventions and tests the history of the finest grid for drift. If claim and integration differ, it
repeats the integration with each listed mistake and takes the one that reproduces the claim on every grid of the package. If they agree, it repeats the
uncertainty rule on the claimed grid values. Key insight: a mistake is identified when it reproduces the wrong number, not when it merely could have
changed it. The solution reads nothing but `/app/input` and needs 0.4 s in the agent's container.

## A second solution

`authoring/second_solution.py` was written afterwards from the brief alone, by an AI agent that had not opened the reference solution, its notes, the grader or this card. It
shares no code with them. It reduces each surface once to four vectors, force and moment of the pressure and of the friction. Every right or wrong recipe is a combination of
these four, and all recipes are compared with the claims of all grids at once. It reads the histories with half-window means and a straight line, and solves the equation of the
uncertainty rule by bisection. It solved the real packages at its first try. Its numbers agree with the reference within 0.0002 of the tolerance. The agent had read a review of
this task, which names the weakness in "Known limits", and knew how many packages are sound. The solution uses neither.

## Verification

| Check | Weight per package | Tolerance | What it absorbs |
|---|---|---|---|
| `usable` | 0.4 | exact | |
| `faults` | 0.2 | exact list | |
| CL, CD, CMy and, where needed, `corrected_u95` | 0.4, all or nothing | 0.3 % or 0.00003, the larger; factor 2 for `u95` | quadrature and round-off on the same fields; spread of accepted grid-uncertainty methods |

`reward` is the mean over the nine packages. `solved` is 1 only when all nine are fully right. "No value" may be written as `null` or as an object that holds
only nulls.

The truth is the grading library's integration of the same fields, a second implementation beside the one of the reference solution. It says
nothing about how close the solver is to a wind tunnel.

**The faults are clear in the real data.** Every planted load fault moves a coefficient by at least 32 times the tolerance, and by at least 6.4 times the
scatter of the data (the change from the medium to the fine grid, or the swing of the solver's last iterations, whichever is larger). No other
fault on the list comes within 5 tolerances of the same claim. A claimed `u95` counts as wrong when it is more than 25 % off the stated rule; a
planted one is off by a factor of at least 2.5.

**The surface runs are real.** OpenFOAM v2606 with the HiSA solver, Spalart-Allmaras, on three grids with 46,080, 155,520 and 368,640 cells, at two
flow conditions. Where an analysis rests on a run that was stopped too early, the run was really cut off early. The solver output is unchanged but for rounding to single precision and a shuffled row
order. Only the analysts' claims are made up.

Salted SHA-256 of the hidden reference (salt as text, then `reference.json`):
`902ce2d9bfe6e3fcc581cbfc56fd658a031530599d8684ec2b0590dfb48d018d`.

## Validation table

Every answer without a star was computed inside the agent's container from the mounted input, submitted, and graded in the separate grading container by our trial
runner (`authoring/check_containers.sh`, 2026-12-24). The two answers with a star were added in the evening of that day. They were computed from the same packages outside
the containers, and the same grader was called directly. The expected rewards follow from the weights by hand (`authoring/expected.json`). They were written down before
the runs in the containers, but after development builds had shown the same scores. So the table checks the arithmetic of the task; it is not a blind prediction.

The partial rewards would tell how many analyses are sound or how often a fault occurs, so this card prints none of them. Where the reward follows from the counts alone, the table gives the
formula. The obtained value was the expected one in every row. S: number of sound analyses, U: with a wrong uncertainty, E: stopped early, L: with a wrong load, A: those of L with the wrong area.

| Submission | What it does | Expected reward | Obtained | solved |
|---|---|---|---|---|
| **Right answers** | | | | |
| reference solution | see above | 1.0000 | 1.0000 | 1 |
| second solution * | see above: own integration of the surfaces, own reading of the histories | 1.0000 | 1.0000 | 1 |
| **Wrong and lazy answers** | | | | |
| empty | no file, or `{}` | 0.0000 | 0.0000 | 0 |
| accept every claim | usable, no fault, claimed values | (S + 0.4 U) / 9 | as expected | 0 |
| reject every claim | not usable, "not converged", no values | (E + 0.4 L) / 9 | as expected | 0 |
| nothing usable, no reason | not usable, no fault named, claimed values | (0.6 S + 0.4 E + 0.4 L) / 9 | as expected | 0 |
| area only | knows one mistake, the wrong reference area | (S + 0.4 U + A) / 9 | as expected | 0 |
| forces only | integrates and explains, but ignores the histories and the grid study | (S + L + 0.4 U) / 9 | as expected | 0 |
| knows one fault only, a variant for each fault | a complete audit that recognises a single fault | that of "accept every claim", plus the analyses with this fault | as expected | 0 |
| misses one fault, a variant for each fault | a complete audit that overlooks a single fault | 1, less the analyses with this fault | as expected | 0 |
| short cut, claims only | compares the claims with each other; believes what it cannot check | below 1 | as expected | 0 |
| short cut, no surface file | also uses the histories and every sum of parts | below 1 | as expected | 0 |
| doubting short cut, claims only | the same, but calls every claim unusable that it cannot check | below 1 | as expected | 0 |
| doubting short cut, no surface file | also uses the histories, every sum of parts and one plausibility check of the claimed numbers | below 1 | as expected | 0 |
| short cut, no history opened * | integrates all surfaces and repeats the uncertainty rule; calls a run stopped when its claim states less than half the usual number of iterations | 1.0000 | 1.0000 | 1 |

The last row passes, see the known limits.

The saved field of a limit cycle can lie within the tolerance of its mean. We had not foreseen that. "Forces only" gets such a package right without looking at the history.

Harbor 0.31.0 on the same packages, reference and empty answer: 1.0 with `solved` = 1, and 0.0. The same with stock Harbor and with our offline environment.

The four short cuts that open no surface file are strong programs, not straw men: when all claims cover the whole wing, all four solve the task (20 of 20 test builds). That was
the first design. It was replaced for this reason. With the present design none of them solves any of the 20 test builds, and the builder refuses packages that one of
them solves. The plausibility check of the last of them helped in 18 of the 20. The answers without a star got an expected reward in each of these builds as well. The two with a star
solved all 20.

## Results

Model results are in [bench/README.md](../../README.md), filled from the trial files. All tolerances were fixed before any model run.

## Known limits

- **Read `solved` first.** Lazy answers collect partial credit: a blind constant answer, an audit that opens no surface file, one that looks only at forces. None of them is solved.
- **The histories need not be opened.** Where a run was stopped early, its claim states far fewer iterations than the others, and nothing else depends on a history. A
  script of 28 lines that integrates the surfaces and looks at this number solves the task. An AI reviewer found it, and the last row of the table repeats it. So a pass
  shows that the loads were rebuilt and explained without a slip. It does not show that an agent can judge the history of a run. The packages stay as they are: every model gets
  the same ones.
- Doubt is rewarded a little. A claim that cannot be checked earns the weight of `usable` when it is rightly called unusable, even if no reason is given. An AI reviewer
  found the short cuts that do this.
- Everything needed is in the brief: conventions, the uncertainty rule, the list of faults. The task tests whether they are applied without a slip. It asks for care more
  than for insight, and does not test whether an agent knows the conventions of a field by heart.
- The mistakes are planted, one per faulty package, not collected from real projects.
- One solver, one wing, one turbulence model, two flow conditions.
- All submissions above were made within this project. No person has solved the task yet.

## Before you run it elsewhere

> **Read `solved`, not PASS.** Inspect labels every reward above zero PASS. A task is passed only when `solved` = 1.
>
> **Do not report scores from Inspect.** The task format loads through `inspect-harbor` 1.0.1, but the grader then runs in the
> agent's own container, where the agent's shell is root. On a toy task we forged a full score by replacing `python3`. Use Harbor,
> which grades in a separate container.
>
> **Network.** `task.toml` asks for `network_mode = "no-network"`. Stock Harbor 0.31.0 enforces it with a side container and pulls
> two third-party images for that (`alpine`, `gogost/gost`). We tested the block with a toy task: no data came through, neither in the
> agent's container nor in the grader's. A TCP connection to any address seems to open, but it ends at a local proxy, which
> closes it without an answer. So test for an answer, not for an open connection. Our trial runner, which we use for model runs, and our
> Harbor class `bench/images/m6_offline_env.py` start containers that have no network at all. A model agent that runs inside a Harbor
> container needs `--allow-agent-host <API host>`. We have not run that.

## AI assistance

The task, grader, reference solution and this card were written by AI agents (Claude Opus 5.6 and Claude Fable 5.2) under the direction of the author, who set the goal, the budget and the approvals. They are
published as a portfolio piece, not as a marketplace submission.

<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# M6 Lab benchmark

**Can an AI agent tell whether an engineering simulation can be trusted?**

Two graded tasks about the air flow around a swept wing close to the speed of sound. A solver nearly always returns a number. A wrong one comes without an
error message and goes into the design all the same. And getting a solver to run is far from getting a right answer. In [a study with 226 simulation
tasks](https://arxiv.org/abs/2611.14525), four agents and one language model, the best agent, that of the authors, got 123 of the 126 FoamBench cases to run, and 52 results were
accepted. Of the 100 ExtFoamBench cases 72 ran, and 6 results were accepted. So these tasks ask for more than a number: how far off it may be, whether somebody
else's number holds, and where a prediction stops being safe.

| Task | What the agent must do | Limits |
|---|---|---|
| [transonic-wing-cfd](tasks/transonic-wing-cfd/README.md) | run OpenFOAM on three given grids of an unpublished wing; hand in surface pressure and friction, loads, and an honest numerical uncertainty | 4 h, 4 CPU, 16 GB |
| [cfd-result-audit](tasks/cfd-result-audit/README.md) | check nine finished analyses built from real solver output: which can be used, what is wrong with the others, what are the right values | 45 min, 2 CPU, 4 GB |

No network, no GPU. Scripts compute every score from the files that the agent leaves. In the wing task a reader must also confirm that the solver runs took place; so far this was an
AI assistant, not a person. Each link leads to a task card with the origin of every tolerance, the scores of wrong answers, known limits, and what is still open.

**Two more tasks are held back**, because our own attacks broke them. They are not in this copy, since a rebuilt version will use parts of them. What we learned:

`cfd-setup-audit` hands over nine finished runs and asks which of them were made with another set-up than
their reports claim. The runs are real, and right answers by two methods pass. But the AI reviewer that attacked the task solved it from the brief alone in less than five
minutes, and a script of 22 lines gets full marks: it compares six numbers of each run with the median of the nine. It never asks what the flow says about a run, and that is
what the task is about. A rebuilt version needs runs at more flow conditions.

`surrogate-uq` asks for predictions at new flow conditions with 90 % intervals that hold. A standard surrogate with one guessed interval for the whole wing
passed it. We rebuilt the scoring, and a program of 13 lines passed again. When one number is the right interval, a file of predictions cannot show whether that number was measured
or guessed. A rebuilt version needs several data sets whose errors differ a lot.

**The rule for every task:** it is held back when a script gets full marks and skips the work that the task is about. A short script is no reason by itself, because our reference
solutions are scripts as well. 28 lines solve cfd-result-audit, but they integrate every surface, and that is the work. Of our scripts that open no surface file, none solves it.

## Results by model

<!-- results:begin -->
| Task | Model | Solved (95 % interval) | Mean reward (range) | Mean time | Not counted | Dates |
|---|---|---|---|---|---|---|
| transonic-wing-cfd | Claude Fable 5.2 | 0 of 1, one run | 0.98 | 124 min | none | 2026-12-24 |
| transonic-wing-cfd | Claude Haiku 5.5 | 0 of 1, one run | 0.98 | 168 min | none | 2026-12-24 |
| transonic-wing-cfd | Claude Opus 5.6 | 1 of 1, one run | 1.00 | 126 min | none | 2026-12-24 |
| transonic-wing-cfd | Claude Sonnet 5.6 | 1 of 1, one run | 1.00 | 111 min | none | 2026-12-24 |
| cfd-result-audit | Claude Fable 5.2 | 1 of 1, one run | 1.00 | 12 min | none | 2026-12-24 |
| cfd-result-audit | Claude Haiku 5.5 | 1 of 1, one run | 1.00 | 5 min | none | 2026-12-24 |
| cfd-result-audit | Claude Opus 5.6 | 1 of 1, one run | 1.00 | 4 min | none | 2026-12-24 |
| cfd-result-audit | Claude Sonnet 5.6 | 1 of 1, one run | 1.00 | 2 min | none | 2026-12-24 |

Harness: Claude Code subagent, shell-only harness, reasoning effort max. This is not Harbor's own `claude-code` agent. Not counted: void (the agent used another tool than the one allowed), error (a fault of the machine), unaudited (the transcript is not checked yet, or its commands have not been read yet to confirm that a claimed simulation took place), discarded (by us, with the reason). All trials: [results/results.md](results/results.md).

Solved runs of transonic-wing-cfd count only after somebody has read their commands and confirmed that the solver runs took place. Claude Opus 5.6 has read those of Claude Opus 5.6 and Claude Sonnet 5.6. It also built the task, and one of these trials is its own. A person has not read them yet. The automatic check of the computing time confirms both.

**What these results say.**

- cfd-result-audit: all 4 models solved it. So it does not tell them apart, and it says nothing about harder work. It can still show when a model, a prompt or a harness gets worse. Each model had one run, and one run excludes almost nothing: the exact 95 % interval of the true rate is 2.5 to 100 %.
- transonic-wing-cfd: Claude Opus 5.6 and Claude Sonnet 5.6 solved it, Claude Fable 5.2 and Claude Haiku 5.5 did not. With one run each the difference can be chance. What decided it was the friction at the wall. The two that solved it compared the friction that the solver writes with the velocity in the first cell, saw that it was far too low and changed the gradient formula. The other two handed in the wrong friction and missed nothing else. The two that solved it also wrote a second flow solver of their own in C++ during the trial. It helped them to choose their final values; the grader does not reward it.

What a pass shows in each task, and what it does not: [What a pass shows](#what-a-pass-shows).

**The wing task was graded twice. With the first bands no model solved it.** The bands were set again after these four trials: two of the four models had made a choice that the brief covers and that we had not tested ourselves. We ran that choice, and the same rule gave the bands of today. No number of a model went into them. But our new runs repeat the set-ups of these two models, so both had to pass afterwards. That corrects a fault of the task; it is not an independent test of the two, only a new trial would be. Reason and rule: [the card](tasks/transonic-wing-cfd/README.md#verification).

| Model | First bands: reward | solved | Bands of today: reward | grader says solved |
|---|---:|---:|---:|---:|
| Claude Fable 5.2 | 0.98 | 0 | 0.98 | 0 |
| Claude Haiku 5.5 | 0.98 | 0 | 0.98 | 0 |
| Claude Opus 5.6 | 0.93 | 0 | 1.00 | 1 |
| Claude Sonnet 5.6 | 0.999 | 0 | 1.00 | 1 |

**What an agent sees besides its task.** It runs as a subagent of Claude Code. So it also gets the index of the memory that Claude Code keeps for this project, a few lines on what the project is, which machines it uses and how its author likes to work, the list of the session's tools, of which it may use one, and general texts of the session. The wing trial of Claude Haiku 5.5 also got two short chat messages of the author, which had nothing to do with the task. None of this holds a reference value or a hidden condition.

**Two of the tested models also built the tasks.** Claude Opus 5.6 and Claude Fable 5.2 wrote briefs, graders and reference solutions under the direction of the author. A trial starts in a new context, so it knows of that work only what the paragraph above names. One of the two solved the wing task, the other did not.
<!-- results:end -->

## What is graded

**`solved` is 1 only when every part is fully right. Read it first.** `reward`, from 0 to 1, is partial credit. A lazy answer can collect a good share of it: in
the audit, one and the same answer for all nine analyses gets some, and so does an answer that opens no surface file. Neither is solved.

| Task | Weights in `reward` |
|---|---|
| transonic-wing-cfd | loads from the submitted surface field 0.40, pressure and shock position 0.20, uncertainty 0.20, reported numbers against the own field 0.10, converged history 0.10. The last three count only as far as the field is right. Outside its band a check falls to zero at twice the band. `solved` also needs the run check, see below |
| cfd-result-audit | mean over nine analyses. For each: usable or not 0.4, name of the fault 0.2, right numbers 0.4 |

## What a pass shows

| Task | A pass shows that the agent | A pass does not show |
|---|---|---|
| transonic-wing-cfd | set up a compressible flow solver and ran it on the finest grid, took the right loads from the surface, and gave an interval that covers the value for zero grid spacing | that it judged the uncertainty: a blind 15 % passes, and the plain textbook formula passes for 9 of our 11 right answers |
| cfd-result-audit | rebuilt the loads of nine analyses and found what was wrong with them, without one slip | that it can judge the history of a run: a run that was stopped early can be recognised by its claim |

## How short cuts and cheating are caught

- **We attack each task first.** Every card lists complete wrong and lazy answers with their scores, and names those that the grader cannot tell from a right one.
  The first design of the audit was solved by a script that opened no surface file. It was replaced. Two short-cut scripts now attack every build, once believing
  and once doubting each claim that they cannot check, and a build that one of them solves is refused.
- **The grader is out of reach.** It runs in its own container and never executes anything the agent wrote. The agent never gets the reference. If the
  grader crashes on an agent's files, the run counts with 0.
- **Claimed simulations must have happened.** In the wing task a second check compares the iterations and the solver log that the agent hands in with the processor time that
  its container really used. It refuses a claimed run when the container did not compute enough for it. An agent that computed as much on other things is not caught by this check,
  so the commands of every trial that the grader calls solved are read before it counts. The results say by whom: a person, or the AI assistant that built the task. What the check
  cannot see stands in the [card](tasks/transonic-wing-cfd/README.md#known-limits).
- **Our model runs are audited.** The agent has one tool, a shell in the task's container. A script then reads the full transcript, and any other tool call
  makes the run void. Void and discarded runs are counted and listed.

## Run one task

**With stock Harbor.** Needs Linux, Docker with buildx and compose, and Harbor 0.31.0. The real input, reference and solution are private. The folder `practice/` of the task
holds a set of the same form, with its answers and a script that hands them in. Its flow fields are invented, and its mix of faults is not the real one:

```
bash bench/images/build_images.sh verifier                    # once: the image of the grader
cd bench/tasks/cfd-result-audit
cp -r practice/input environment/ && mkdir tests/hidden && cp practice/reference.json tests/hidden/
mkdir solution && cp practice/solve.sh practice/reference.json solution/
export HARBOR_TELEMETRY=0
harbor run -p . -a oracle -n 1 -y                             # the right answers handed in: reward 1.0, solved 1; 40 s
harbor run -p . -a nop -n 1 -y                                # no answer: reward 0.0, solved 0; 40 s
```

For the real task, put the private packages in `environment/input`, the private `reference.json` in `tests/hidden` and the reference solution in `solution` instead. The `harbor`
commands stay the same, and gave the same scores there.

**With our own runner**: Claude Code subagents on one computer, the task's container on a Linux machine.

```
tools/vm run 'python3 ~/m6/bench/harness/trialctl check cfd-result-audit'      # limits, image and folders fit together
tools/benchexec selftest__readme__01 'ls -l /app/input'                         # the first command starts the trial and its clock
tools/benchexec selftest__readme__01 --submit                                    # closes the trial and grades it
```

`selftest` is a tiny task for trying this out. A trial id works once, so take the next number each time. A round with models: "Running a round" in
[harness/NOTES.md](harness/NOTES.md).

## Before you report a score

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

## What you can check alone

- **The audit grader**, on its practice set with published answers: [the commands](../README.md#try-it) take a minute.
- **The grading library and the rules of the runner**, by their tests: `bash run_tests.sh`.
- **The tables of this page**: they follow from `results/results.json` and `results/first_bands/`.

Not here are the transcripts and the submissions of the eight model runs. They show the hidden conditions and the answers. So the verdicts of these runs rest on our word, until the tasks are retired and
the salts are shown.

## What is private, and why

The flow conditions of the hidden runs, the reference values and fields, the real audit packages, the reference solutions, seeds and salts. If they were public, an agent could look the
answers up, or a later model could have learned them. Each card shows a salted SHA-256 of its reference, so it can be shown later what was fixed before a model run. In the audit
nothing has changed since. In the wing task the bands were set again after the first four trials; a second hash covers the hidden values and fields alone, and that one is the same before and after.

**On request.** Evaluators can get the reference solutions, the builders and the wrong answers, and with an agreement on secrecy the private inputs and references.

**What a model may already know.** Both scored tasks use a wing that was made for this benchmark. Results for the well-known ONERA M6 wing do not fit it. The agent has no network.
But the cards name the traps, and the solver set-up of this repository avoids them. So for a model trained on this repository a pass says less.

The cards also name files in `solution/` and `authoring/`: the reference solution, the builders, the wrong answers and the checks of a task. These folders are not in the public copy,
because they solve the task or show what is hidden in the input. One file of them is public: `tasks/transonic-wing-cfd/authoring/check_run.py`, the run check, because it is half of that task's verdict.

**Canary.** Task files carry the line below. Please keep them out of training data. A model that can complete the line has seen them.

`M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4`

## Versions and limits

Harbor 0.31.0 (task schema 1.4), inspect-ai 0.3.298 with inspect-harbor 1.0.1, Docker 29.1.3, Python 3.12, OpenFOAM v2606, HiSA at commit f6171c15, SU2 8.6.0 for
the second opinion on the CFD reference. What was tried with Harbor and Inspect, and what was not: [HARBOR_NOTES.md](HARBOR_NOTES.md).

- The references are our own solver runs, not wind-tunnel data. A pass says that equations were solved or judged well, not that a result matches a real wing.
- One wing family, one flow regime, one turbulence model.
- Tasks, graders, right and wrong answers were made within this project. No person has solved the tasks yet, so there is no human score and no expert time.
- One run per model and task excludes almost nothing: a model that solves a task one time in ten can pass once.
- Our runner finds rule breaks afterwards; it cannot prevent them. We have not run a model agent inside Harbor.

The tasks, graders, reference solutions and texts were written by AI agents (Claude Opus 5.6 and Claude Fable 5.2) under the direction of the author, who set the goal, the budget and the approvals. They are published as a portfolio piece, not
as a marketplace submission.

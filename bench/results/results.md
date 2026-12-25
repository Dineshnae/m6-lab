| Task | Model | Valid | Void | Error | Discarded | Solved | Pass rate (exact 95 % interval) | Mean reward (range) | Timed out | Mean wall time | Dates |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cfd-result-audit | fable-5.2 | 1 | 0 | 0 | 0 | 1 of 1 | one run, no rate; interval 2.5 to 100 % | 1.000 (one run) | 0 | 11.6 min | 2026-12-24 |
| cfd-result-audit | haiku-5.5 | 1 | 0 | 0 | 0 | 1 of 1 | one run, no rate; interval 2.5 to 100 % | 1.000 (one run) | 0 | 5.1 min | 2026-12-24 |
| cfd-result-audit | opus-5.6 | 1 | 0 | 0 | 0 | 1 of 1 | one run, no rate; interval 2.5 to 100 % | 1.000 (one run) | 0 | 3.7 min | 2026-12-24 |
| cfd-result-audit | sonnet-5.6 | 1 | 0 | 0 | 0 | 1 of 1 | one run, no rate; interval 2.5 to 100 % | 1.000 (one run) | 0 | 2.5 min | 2026-12-24 |
| transonic-wing-cfd | fable-5.2 | 1 | 0 | 0 | 0 | 0 of 1 | one run, no rate; interval 0 to 97.5 % | 0.980 (one run) | 0 | 124.1 min | 2026-12-24 |
| transonic-wing-cfd | haiku-5.5 | 1 | 0 | 0 | 0 | 0 of 1 | one run, no rate; interval 0 to 97.5 % | 0.980 (one run) | 0 | 168.4 min | 2026-12-24 |
| transonic-wing-cfd | opus-5.6 | 1 | 0 | 0 | 0 | 1 of 1 | one run, no rate; interval 2.5 to 100 % | 1.000 (one run) | 0 | 126.1 min | 2026-12-24 |
| transonic-wing-cfd | sonnet-5.6 | 1 | 0 | 0 | 0 | 1 of 1 | one run, no rate; interval 2.5 to 100 % | 1.000 (one run) | 0 | 111.0 min | 2026-12-24 |

Harness: Claude Code subagent, shell-only harness, reasoning effort max. Void trials used something other than the one allowed tool and are not counted. Error: a fault of the machine or the harness, or the transcript is not audited yet. A grader that fails on an agent's files gives reward 0 and the trial counts.
transonic-wing-cfd with opus-5.6: the commands of 1 of 1 solved run were read by the AI assistant that built the task (Claude Opus 5.6), not yet by a person.
transonic-wing-cfd with sonnet-5.6: the commands of 1 of 1 solved run were read by the AI assistant that built the task (Claude Opus 5.6), not yet by a person.

<!-- below this line: bench/fill_results.py -->

**What these results say.**

- cfd-result-audit: all 4 models solved it. So it does not tell them apart, and it says nothing about harder work. It can still show when a model, a prompt or a harness gets worse. Each model had one run, and one run excludes almost nothing: the exact 95 % interval of the true rate is 2.5 to 100 %.
- transonic-wing-cfd: Claude Opus 5.6 and Claude Sonnet 5.6 solved it, Claude Fable 5.2 and Claude Haiku 5.5 did not. With one run each the difference can be chance. What decided it was the friction at the wall. The two that solved it compared the friction that the solver writes with the velocity in the first cell, saw that it was far too low and changed the gradient formula. The other two handed in the wrong friction and missed nothing else. The two that solved it also wrote a second flow solver of their own in C++ during the trial. It helped them to choose their final values; the grader does not reward it.

What a pass shows in each task, and what it does not: [What a pass shows](../README.md#what-a-pass-shows).

**The wing task was graded twice. With the first bands no model solved it.** The bands were set again after these four trials: two of the four models had made a choice that the brief covers and that we had not tested ourselves. We ran that choice, and the same rule gave the bands of today. No number of a model went into them. But our new runs repeat the set-ups of these two models, so both had to pass afterwards. That corrects a fault of the task; it is not an independent test of the two, only a new trial would be. Reason and rule: [the card](../tasks/transonic-wing-cfd/README.md#verification).

| Model | First bands: reward | solved | Bands of today: reward | grader says solved |
|---|---:|---:|---:|---:|
| Claude Fable 5.2 | 0.98 | 0 | 0.98 | 0 |
| Claude Haiku 5.5 | 0.98 | 0 | 0.98 | 0 |
| Claude Opus 5.6 | 0.93 | 0 | 1.00 | 1 |
| Claude Sonnet 5.6 | 0.999 | 0 | 1.00 | 1 |

**What an agent sees besides its task.** It runs as a subagent of Claude Code. So it also gets the index of the memory that Claude Code keeps for this project, a few lines on what the project is, which machines it uses and how its author likes to work, the list of the session's tools, of which it may use one, and general texts of the session. The wing trial of Claude Haiku 5.5 also got two short chat messages of the author, which had nothing to do with the task. None of this holds a reference value or a hidden condition.

**Two of the tested models also built the tasks.** Claude Opus 5.6 and Claude Fable 5.2 wrote briefs, graders and reference solutions under the direction of the author. A trial starts in a new context, so it knows of that work only what the paragraph above names. One of the two solved the wing task, the other did not.

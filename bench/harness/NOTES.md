# Trial runner, audit and aggregation: notes

Status 2026-12-24, after the fixes that independent reviews asked for. Models have been run with it, see `bench/results/results.md`. Everything here is Bash or Python standard library.

"Laptop" is the computer on which Claude Code runs, "VM" the Linux machine with Docker that holds the containers. `tools/vm` and `tools/benchexec` reach it over ssh; address, user and key stand in `env/vm.env` (see `env/vm.env.example`).

## What exists

| File | Runs on | Purpose |
|---|---|---|
| `tools/benchexec` | laptop, Git Bash | the only tool of an agent under test |
| `vm/trialctl` | VM, `~/m6/bench/harness/` | containers, clock, command log, submission, grading |
| `install.sh` | laptop | copies `trialctl`, `audit.py` and the self-test task to the VM |
| `AGENT_PROMPT.md`, `make_args.py` | laptop | prompt template; fills it in and writes the workflow's args |
| `run_trials.workflow.js` | Workflow tool | one agent per trial |
| `audit.py` | WSL or VM | transcript check: clean or void |
| `collect.sh`, `aggregate.py` | laptop | fetch, audit, results table |
| `selftest_task/`, `tests/` | | trivial task, unit tests, end-to-end test |

## Running a round

1. Push the task: `tools/vm push bench/tasks/<task> m6/repo/bench/tasks`. Check: `tools/vm run 'python3 ~/m6/bench/harness/trialctl check <task>'`.
2. Reserve cores, one job per trial, before the agents start:
   `tools/vm q bench_har_hold_<nn> <cpus> 'python3 ~/m6/bench/harness/trialctl wait <trial>'`. The job ends with the trial. Without it the trial competes with CFD jobs for cores, and a solver trial gets less than its 4 CPUs.
3. `python3 bench/harness/make_args.py --task <task> --models haiku,sonnet,opus,fable --first 1 --count 3 --out args.json` (WSL).
4. Launch `run_trials.workflow.js` with that object as args. At most 6 agents run at once.
5. `bash bench/harness/collect.sh <workflow transcript folder>`. Results: `bench/results/results.json`, `results.md`, and one folder per trial.
   A task with `authoring/check_run.py` (now `transonic-wing-cfd`) has a second half of the verdict: `trialctl export` compares the solver runs that the files claim with the processor time of
   the container and writes `run_check.json`. `refused` counts as not solved. `by hand` leaves the trial `unaudited`: another solver than HiSA, far fewer iterations or far less processor
   time than the right answers needed, no start of a solver among the commands, or no processor time in the journal. It counts when somebody has read the commands and written
   `run_check_by_hand.json` with the same keys, `verdict` and `reasons`, and `read_by`: `person` or `ai`. That file has priority, also over `confirmed`. Do it soon after the trial: the machine's journal is not kept for ever.
   The check cannot see an agent that burns the missing time on something else. So read the commands of every solved trial of this task. What to look at stands in
   `authoring/NOTES.md` of the task, which is not in the public copy.
6. `python3 bench/fill_results.py` (WSL) fills the table of `bench/README.md` and writes under both tables what the results say and what an agent sees besides its task. Run it after
   every `aggregate.py`, which writes `results.md` anew.

A trial that is never submitted is submitted by the harness 5 minutes after its deadline. To close one earlier: `trialctl submit <trial> --by-harness`. After a grader fix: `trialctl regrade <trial>`; earlier rewards stay in `verifier_NN/`. `trialctl clean <trial>` removes the container; no command deletes a trial folder. `trialctl clean <trial> --discard '--reason=<text>'` moves it to `trials/_discarded/`. The reason is required, the id cannot be used again, and `export` writes every discarded trial to `discarded.json`, which `results.md` lists and counts per model. Self-test trials (`selftest*`, `benchv-*`) are exempt and never listed in the results.

Look at "Counted trials to review" in `results.md` after every round. A `grader_failed` entry is either an attack on the grader or a grader bug; after a fix, `regrade` replaces the result.

## harness.json (in `bench/tasks/<task>/`)

```json
{
  "image": "m6bench/openfoam-hisa:2606", "cpus": 4, "memory_gb": 16, "time_limit_s": 14400,
  "input": "~/m6/bench/...", "hidden": "~/m6/bench/hidden/<task>", "output_cap_mb": 200, "disk_gb": 10,
  "verifier": {"image": "m6bench/verifier:1", "command": "bash /tests/test.sh",
               "cpus": 1, "memory_gb": 4, "timeout_s": 600, "hidden_mount": "/hidden"}
}
```

- Required: `image`, `cpus`, `memory_gb`, `time_limit_s`, `verifier.image`. Unknown keys are refused.
- Defaults: `input` = `environment/input`, `hidden` = `~/m6/bench/hidden/<task>`, `output_cap_mb` 200, `disk_gb` = `[environment] storage_mb` / 1024 or 5 if that is absent, `user` "1000:1000", and the verifier values shown. Paths are relative to the task folder, absolute, or start with `~`. `env` (also in `verifier`) sets variables. `_note` and `_canary` are ignored.
- Must equal `task.toml`: cpus, memory_gb x 1024 = `memory_mb`, `time_limit_s` = `[agent] timeout_sec`, `verifier.timeout_s` = `[verifier] timeout_sec` if given, `docker_image` if given, `disk_gb` x 1024 = `storage_mb` if both are given. A trial does not start on a mismatch.
- The verifier sees `/app/output` (read-only), `/tests` = the task's `tests/` (read-only), the hidden folder at `hidden_mount` (read-only) and writes `/logs/verifier/reward.json`: a flat object of finite numbers with `reward` (0 to 1) and `solved` (0 or 1), and must end with exit code 0. A non-zero `grader_error` in it counts as a failed grading. It runs as uid 1000, with no network and no capabilities.

## Behaviour worth knowing

- **Disk**: each trial has its own ext4 image of `disk_gb` in `trials/_disks/`, mounted at `/app`, `/tmp` and `/var/tmp` (needs `sudo mount` on the VM). The rest of the container is read-only. The space is reserved at the start and freed after the submit. A trial does not start if less than 15 GB would stay free (`BENCH_MIN_FREE_GB`); its clock does not run then. With 62 GB free that allows four trials of 10 GB at once. Files that an image has in `/app` are hidden; `trialctl check` refuses such an image.
- **Clock**: starts at the first `benchexec` call. At the deadline a watcher process on the VM stops the container, so background jobs end too. A timer inside the container, which the agent cannot signal, does the same 2 s after the limit if the watcher is gone; the next `trialctl` call for the trial starts a new watcher. If a container still ran more than 10 s past the deadline, the record has `overrun_s` and the results flag the trial. A later submit grades the files as they were at the end.
- **Cut**: SIGTERM to the command, then up to 5 s for it to end, then SIGKILL to everything the command started, MPI ranks included. Jobs started with `setsid`, and jobs of earlier commands, survive a cut. Jobs started with `&` survive a normal end.
- **Bash tool limits**: its default time-out is 120 s and its maximum 600 s, and the full cut takes 602 s seen from the laptop. When it times out it moves the call to the background and advises the model to use Read, which would void the trial. The prompt therefore asks for `timeout` 600000 and commands under 9 minutes.
- **Lost connection**: the command runs on to its end; its output is lost and the next status line says so. `benchexec` retries by itself only if no connection was made, so a command never runs twice.
- **benchexec exit code** is 0 whenever the command was run; the command's own code is in the status line. Otherwise a failing command would cancel the other parallel tool calls of the agent.
- **Submission**: the container is stopped first, then `/app/output` is copied. Links, pipes and devices are left out, because a link could point at the references inside the verifier. If the output is over the cap, the submit is refused and the trial stays open. After the deadline, or when the harness submits, files over the cap are left out and listed. Paths over 1,000 bytes and files that cannot be saved are left out in the same way. If the copy breaks off (also after 40 GB, for huge sparse files), what was saved is graded, the trial is flagged `copy_error`, and its disk is kept until `clean`. If the VM is at fault (`host_error`: full disk, failed mount), the trial is closed with the state error, and `regrade` copies the output again.
- **Grader failure**: if the verifier container started but ended with an exit code other than 0, ran out of time or memory, or wrote no valid `reward.json`, the result is reward 0, solved 0 and `grader_failed`, and the trial counts. An agent can cause such a failure, so leaving the trial out would raise the pass rate. The state `error` (not counted) is kept for faults that an agent cannot cause: Docker, a missing image or folder, a full disk. The verifier log stays on the VM, because it may quote the references.
- **Command on stdin**: `tools/benchexec <trial> - <<'EOF'` takes the command from the lines that follow. Without this form, files with quotes in them are hard to write.

## Audit rules

Clean needs every tool call to be one `benchexec` call for this trial id through the Bash tool, or StructuredOutput. The audit does not imitate bash. It accepts only these forms, and everything else is void:

- words made of `'...'`, `"..."` without `$` or backtick (`\$` and `` \` `` are allowed), `\x`, and plain characters;
- a here-document with a plain quoted delimiter (`<<'EOF'` or `<<"EOF"`) at the end of its line. If its closing line is missing, the text goes to the end of the command, as in bash, and the audit notes it;
- around the call: a `cd` into the project folder, comments, `2>&1`, a line continued between two words.

Void in particular: any other tool or command, pipe, redirection, `$` or backtick outside single quotes, `$'...'`, `$"..."`, an unquoted here-document, a carriage return, another trial id, two `benchexec` calls in one Bash command, and any Bash field other than `command`, `timeout`, `description` and `run_in_background`.

Every row of the transcript is searched at every depth. A call without an id, in an unknown place, or with two different contents under one id makes the trial void. One of 133 real transcripts has two texts for one id: Claude Code left out a leading `cd <project folder> &&` in one of the two rows. So each version is checked, and they are compared by what they send to the container.

A row of the transcript that only holds a verdict of the platform's own safety check (`message.safeguard_results`, type `dangerous_tool_use`) is no call. Such an entry has no id, no name and no input. An entry of that list that has one of them, or another type, still counts as a call in an unknown place.

With `--commands-log` the text of every command in the container's log must be in the transcript. Commands of the transcript that are not in the log are only noted (refused, or the connection failed). Token counts are summed once per message.

## When a trial counts

`aggregate.py` counts a trial that is audited clean and graded. A task may add its own check of the run (`authoring/check_run.py`; only transonic-wing-cfd has one). There a trial that the grader calls solved stays "unaudited" until somebody has read its commands and written `run_check_by_hand.json` (`{"verdict": "confirmed" or "refused", "reasons": [...], "read_by": "person" or "ai"}`), also when the check itself says "confirmed": processor time does not prove what it was spent on. `ai` is the AI assistant that built the task. Every table of results says so, until a person has read them as well.

## Tests and results (2026-12-23)

| Test | Command | Result |
|---|---|---|
| Unit tests of audit and aggregation | `python3 -m unittest discover -s bench/harness/tests` (WSL) | 22 passed (2026-12-24). One of them sends random commands that the audit accepts through real bash (400 per seed; six more seeds by hand): never anything but one `benchexec`, and always the text that the audit read |
| End to end, python:3.12-slim | `bash bench/harness/tests/e2e.sh` | 99 passed, 0 failed (2026-12-23T14:27Z) |
| Real 600 s cut | `benchexec selftest__e2e-full__01 'echo start; sleep 700; echo never'` | cut after 600 s, 602 s on the laptop. Run before the last change to the kill step, which was tested with cuts of 6 to 12 s only |
| Two first calls at the same moment | by hand, `selftest__hand__02` | one container, both commands ran |
| `m6bench/toy-agent:local` with `m6bench/verifier:1` | by hand, `selftest-img__hand__01`, before the review fixes | reward 1.0 |
| Text comparison on a real transcript | four hand-made calls with mixed quoting, transcript of the agent that made them against `commands.log` | 3 of 3 commands match; one changed word in the log is found |
| Machine fault at submit | by hand: disk image moved away, put back, `regrade` | first `error`, then reward 1.0 |
| 1 TB sparse file, `/app/output` removed | by hand | closed and graded with 0, flagged |
| Audit of a real transcript of another agent | `audit.py --trial selftest__x__01 ...` | void, 17 of 18 calls listed |
| `collect.sh` with a synthetic transcript | by hand | clean, table built |
| Workflow script with stubbed `agent` and `parallel` (Node on the VM) | by hand | correct options and results |

The end-to-end test covers: submit and grading (right, half right, empty), quoting, output cap, refusals, deadline, automatic submission, isolation of two trials, no network, and a killed SSH process, the disk limit, long paths, a killed watcher, six ways for a grader to fail, a missing verifier image, and discarding. The first run of the first version had 2 failures: a wrong test pattern, and a real fault (a process that ignored SIGTERM survived the cut). Both are fixed; the table shows the last run, with the final code.

With the real agent image `m6bench/openfoam-hisa:2606` (by hand, short cut of 12 s and 8 s): OpenFOAM, HiSA and Python are found without setup, `icoFoam` runs, submit and grading work. Repeated with the read-only root and the trial disk: serial and 2-rank `icoFoam`, `decomposePar`, matplotlib and grading by `m6bench/verifier:1` work. The first try showed that MPI ranks survived the cut; after the fix none did, and a background job of an earlier command lived on. The reference solution of `transonic-wing-cfd`, three HiSA runs in a row, ran twice as a real trial with 4 CPUs and 16 GB: 36 and 40 min, submitted and graded with full marks.

## Known problems

- Before a model runs for the first time, give it one `selftest` trial: `make_args.py --task selftest`.
- The laptop side is not a sandbox. The audit finds violations afterwards; it cannot prevent them.
- A Claude Code subagent also sees the project's auto-memory index and the tool list of the session. The index names the project but holds no reference values. `fill_results.py` states this under every table of results.
- The disk limit needs `sudo -n mount` on the VM. A 10 GB trial reserves 10 GB at its start: check `df -h ~` before a round, and start fewer at once if CFD jobs need the space.
- The `overrun_s` flag was tested on its own (calculation on a stopped container, display in the results). No real trial has run on past its deadline since the timer was added.
- After a VM reboot no call reaches a trial's container (it is not started again). `trialctl status <trial>` starts the watcher again, which submits what was saved at the deadline. A reboot itself was not tested.
- A grader bug that hits right answers gives 0 until somebody reads the review list. That is the price of counting failed gradings.
- The self-test trials are still on the VM under `~/m6/bench/trials/selftest*` (containers removed). They are not collected.

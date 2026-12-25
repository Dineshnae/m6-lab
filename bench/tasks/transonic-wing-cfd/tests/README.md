<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Verifier of transonic-wing-cfd

`test.sh` writes a zero reward, then runs `grade.py`. The grader reads seven files and executes nothing the agent wrote.
The files alone cannot prove that a solver ran on `t3`. `authoring/check_run.py` compares them with the CPU time of the agent's container. Count a trial
as solved only when `solved` = 1 and somebody has read its commands and confirms the runs, also when that check says "confirmed" (task card, "Verification").

| What | Path | Override |
|---|---|---|
| submission | `/app/output/{surface_t1.csv, surface_t2.csv, surface_t3.csv, history_t3.csv, t3_forces.dat, t3_solver.log, results.json}` | `M6_SUBMISSION` (folder) |
| hidden reference | `/hidden/reference.json`, `/hidden/reference_t3.npz`; if `/hidden` does not exist, `/tests/hidden/` | `M6_HIDDEN` (folder) |
| results | `/logs/verifier/reward.json`, `details.json` | `M6_LOGS` (folder) |

- Our trial runner mounts the hidden folder read-only at `/hidden` (`hidden_mount` in `harness.json`).
- Harbor builds the verifier from `tests/Dockerfile`: copy the two files to `tests/hidden/` first. `tests/hidden/` is git-ignored.
- Under Inspect the tests folder is copied into the agent's container after the agent has finished. Isolation is weaker there.

`reward.json` keys: `reward`, `solved`, `fields`, `pressure`, `consistency`, `convergence`, `uncertainty` (each 0 to 1), `grader_error`.
`reward` = 0.40 `fields` + 0.20 `pressure` + `fields` x (0.10 `consistency` + 0.10 `convergence` + 0.20 `uncertainty`).
`grader_error = 1` means that the grader or its set-up failed; such a trial is not a result.
`details.json` gives every check with its score and its error in units of the band. It is for the owner of the task. It names no reference
value, but together with the submission the hidden values can be calculated from it. Do not publish it.

`m6grade/` is a frozen copy of `bench/common/m6grade` made by `bench/common/vendor.py`; its hashes are in `m6grade.lock.json`.

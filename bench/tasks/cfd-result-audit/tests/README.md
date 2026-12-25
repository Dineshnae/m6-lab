<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Verifier of cfd-result-audit

`test.sh` writes a zero reward, then runs `grade.py`. The grader reads two files and executes nothing the agent wrote.

| What | Path | Override |
|---|---|---|
| submission | `/app/output/audit.json` | `M6_SUBMISSION` (folder) |
| hidden reference | `/hidden/reference.json`; if `/hidden` does not exist, `/tests/hidden/reference.json` | `M6_HIDDEN` (folder) |
| results | `/logs/verifier/reward.json`, `details.json` | `M6_LOGS` (folder) |

- Our trial runner mounts the hidden folder read-only at `/hidden` (`hidden_mount` in `harness.json`).
- Harbor builds the verifier from `tests/Dockerfile`: copy `reference.json` to `tests/hidden/` first. `tests/hidden/` is git-ignored.
- Under Inspect the tests folder is copied into the agent's container after the agent has finished. Isolation is weaker there.

`reward.json` keys: `reward`, `solved`, `usable`, `faults`, `numbers` (each 0 to 1), `grader_error`. `grader_error = 1` means that
the grader or its set-up failed. The score is then 0, and it counts, because an agent could cause the failure. Our runner lists such
trials for review. `details.json` names the fault of every package. Do not publish it.

`null` and an object that holds only nulls both mean "no value". An object with some numbers and some nulls is a wrong type, and the package scores 0.

`m6grade/` is a frozen copy of `bench/common/m6grade` made by `bench/common/vendor.py`; its hashes are in `m6grade.lock.json`.

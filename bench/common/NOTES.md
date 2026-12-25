<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Notes: shared grading library m6grade

Python 3.12, numpy and scipy only. The sign conventions are stated once, in the docstring of `m6grade/__init__.py`.

| Module | Content |
|---|---|
| `readers.py` | `read_json`, `read_csv`, `read_npy`, `read_npz`. Every problem raises `SubmissionError`. Links, pipes, pickles, NaN, oversize files and zip bombs are refused |
| `forces.py` | `loads`: CL, CD, CMy with pressure and friction parts |
| `match.py` | `match_faces`: submitted rows to reference faces |
| `cuts.py` | `station_cut`: value against x/c, upper and lower. Needs the patch face order of the project's grids: rings of `n_ring` faces (72 on g1). Match the rows first |
| `shock.py` | `shock_position`: steepest compression or "no shock" |
| `history.py` | `history_stats`: mean, range, drift, crossings over the last 20 % |
| `gridconv.py` | `order3`, `celik_gci`, `monotone_order`, `gci3` (bounded order), `eca_hoekstra` |
| `scoring.py` | `band_score`, `interval_score` |
| `reward.py` | `run_grader`: zeros first, then the scores. `grader_error = 1` marks a failure of the grader itself |

Tests of version 1.0.1 (on the VM, 66 passed, none skipped, 2026-12-23):

    cd ~/m6/repo && source ~/m6/venv/bin/activate && PYTHONPATH=src python -m pytest -p no:cacheprovider bench/common/tests

They include the reference tests of vv-method.md section 11, a cross-check against `m6lab` (skipped when it is absent) and station cuts on
the real g1 surface (skipped when it is absent).

Version 1.0.1: an `.npy` header with a negative size, a size above `max_items` beside a zero, more than 32 dimensions or a bool as size
raised an uncaught error in `read_npy`, which would have counted as a grader failure. It is now a rejected submission.

Vendoring: `python3 bench/common/vendor.py bench/tasks/<task>` copies the library to `tests/m6grade/` and writes `tests/m6grade.lock.json`.
`--check` compares. Run it again after every change here.

Limits
- `eca_hoekstra` returns U for a constant series as 0 with Fs 3 and `est = "constant"`. Treat that as "no information".
- The readers use POSIX open flags. The tests need Linux.
- `shock_position` reports the steepest rise only. A double shock is not described.

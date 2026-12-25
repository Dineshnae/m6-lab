#!/usr/bin/env bash
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# A zero reward is written first, so a crash of Python itself is a score of 0 and not a missing file.
logs="${M6_LOGS:-/logs/verifier}"
mkdir -p "$logs"
printf '{"reward": 0.0, "solved": 0.0, "fields": 0.0, "pressure": 0.0, "consistency": 0.0, "convergence": 0.0, "uncertainty": 0.0, "grader_error": 1.0}\n' > "$logs/reward.json"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 "$(dirname "${BASH_SOURCE[0]}")/grade.py" || true

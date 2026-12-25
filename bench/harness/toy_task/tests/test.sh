#!/usr/bin/env bash
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# The zero reward is written first, so a crash of the grader is a score of 0 and not a missing file.
mkdir -p /logs/verifier
echo '{"reward": 0.0, "solved": 0}' > /logs/verifier/reward.json
python3 /tests/grade.py /app/output /logs/verifier/reward.json

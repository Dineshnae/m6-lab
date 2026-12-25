#!/usr/bin/env bash
# The whole surrogate in one command, on machine 1. Resumable: exit code 3 means "repeat the same command", 0 means done.
#   bash surrogate/m6/run_all.sh surrogate/m6/config.json [--time-limit 540] [--procs 2] [--until lock] [--reopen SET "reason"]
# From the laptop, as queue jobs of 2 cores and 10 minutes: see README.md.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[ -n "${VIRTUAL_ENV:-}" ] || . "$HOME/m6/venv/bin/activate"
export PYTHONPATH="$PWD/src" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
exec python surrogate/m6/pipeline.py "$@"

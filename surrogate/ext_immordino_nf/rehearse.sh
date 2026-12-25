#!/usr/bin/env bash
# Two single-thread streams over a list of members of the g2-size rehearsal set (make_rehearsal.py), stopping before SECONDS_MAX.
# stdin, one line per stream task: "<name> <seed> <fold,fold,..> [key=value ...]". Finished members are skipped, members in use
# by another stream or job are left to it, unfinished ones resume: the same list can be given to several jobs.
#   CODE=<code folder> bash rehearse.sh 560 < members.txt        (inside a 2-core queue job)
# Exit code 0: every task ended with "done" or "members left"; anything else: a task failed.
set -eu
cd "${CODE:-$HOME/m6/repo}"
[ -n "${VIRTUAL_ENV:-}" ] || . "$HOME/m6/venv/bin/activate"          # queue jobs start without the environment
END=$(( $(date +%s) + ${1:-560} )); export END PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
one() { name=$1; seed=$2; folds=${3//,/ }; shift 3; left=$(( END - $(date +%s) )); [ $left -gt 20 ] || { echo "no time left for $name s$seed"; return 0; }
  python -m m6sur.train_nf surrogate/ext_immordino_nf/g2_40.json --out ~/m6/runs/sur_nf/reh/$name --seeds $seed --folds $folds \
    --max-seconds $left ${1:+--set "$@"} 2>&1 | { grep -v -e "mirror map" -e "held-out rmse" || true; } | sed "s/^/$name /"
  code=${PIPESTATUS[0]}; [ $code = 0 ] || [ $code = 3 ]               # 3: members left
}
export -f one
xargs -P 2 -I{} bash -c 'one {}'

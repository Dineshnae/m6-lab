#!/usr/bin/env bash
# Two single-thread streams over a list of variants (stdin: "<name> <seed> [key=value ...]"), stopping before SECONDS_MAX.
# Finished variants are skipped and unfinished ones resume, so the same job can be submitted again.
#   bash surrogate/ext_immordino_nf/tune.sh 560 < variants.txt        (inside a 2-core queue job, from ~/m6/repo)
set -eu
END=$(( $(date +%s) + ${1:-560} )); export END PYTHONPATH=src OMP_NUM_THREADS=1
one() { case "$*" in *threads=2*) export OMP_NUM_THREADS=2;; esac
  name=$1; seed=$2; shift 2; left=$(( END - $(date +%s) )); [ $left -gt 20 ] || { echo "no time left for $name"; return 0; }
  python -m m6sur.train_nf surrogate/ext_immordino_nf/tune.json --out ~/m6/runs/sur_nf/tune/$name --seeds $seed \
    --max-seconds $left ${1:+--set "$@"} 2>&1 | grep -v "mirror map" | sed "s/^/$name /"
}
export -f one
xargs -P 2 -I{} bash -c 'one {}'

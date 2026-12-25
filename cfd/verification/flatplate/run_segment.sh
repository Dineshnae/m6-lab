#!/usr/bin/env bash
# One queued solver segment. Usage: run_segment.sh <case_dir> <cores> [stop_after_seconds] [end_iteration]
# Continues from the latest saved iteration. A timer creates STOP so the solver ends at its next regular write,
# which keeps every job inside the 10 minute rule; submit it again to continue.
set -euo pipefail
case_dir="$1"; cores="$2"; limit="${3:-480}"
set +eu; source /usr/lib/openfoam/openfoam2606/etc/bashrc; set -eu
export OMP_NUM_THREADS=1
cd "$case_dir"
rm -rf STOP processor*
if [ $# -gt 3 ]; then foamDictionary system/controlDict -entry endTime -set "$4" > /dev/null; fi
foamDictionary system/decomposeParDict -entry numberOfSubdomains -set "$cores" > /dev/null
if [ "$cores" -gt 1 ]; then
  if [ -n "$(foamListTimes)" ]; then t=(-latestTime); else t=(-time 0); fi
  decomposePar "${t[@]}" -copyUniform > log.decompose 2>&1
fi
( sleep "$limit"; touch STOP ) > /dev/null 2>&1 & timer=$!
trap 'pkill -P $timer 2>/dev/null || true; kill $timer 2>/dev/null || true' EXIT
n=$(find . -maxdepth 1 -name 'log.hisa.*' | wc -l)
log=$(printf 'log.hisa.%02d' "$n")
start=$(date +%s)
if [ "$cores" -gt 1 ]; then mpirun --bind-to none -np "$cores" hisa -parallel > "$log" 2>&1; else hisa > "$log" 2>&1; fi
echo "segment $log cores $cores wall $(( $(date +%s) - start )) s" | tee -a segments.log
if [ "$cores" -gt 1 ]; then
  reconstructPar -latestTime > log.reconstruct 2>&1
  t=$(foamListTimes -processor -latestTime | tail -1)
  [ -d "$t/uniform" ] || cp -r "processor0/$t/uniform" "$t/"
  rm -rf processor*
fi
grep -hE '^Time =|GMRES iteration: 0|ExecutionTime' "$log" | tail -3
tail -qn1 $(ls -td postProcessing/forceCoeffs/*/ | head -1)coefficient.dat

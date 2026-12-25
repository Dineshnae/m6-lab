#!/usr/bin/env bash
# Run one HiSA case made by make_case.py. Use it inside a queued job:
#   tools/vm q <job> 4 'bash ~/m6/repo/cfd/hisa/run_case.sh <case> --cores 4 --max-iter 4000'
# Options: --cores N  --max-iter N (added to the current iteration)  --max-seconds S (clean stop, can be continued)
#          --renumber  --keep-processors, and the monitor.py limits:
#          --window --cl-tol --cd-tol --cm-tol --res-orders --min-iter
# A case that already has a solution is continued from its last time.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
set +eu
source /usr/lib/openfoam/openfoam2606/etc/bashrc
set -uo pipefail
export OMP_NUM_THREADS=1
die() { echo "run_case: $*" >&2; exit 1; }
CASE="$(cd "${1:?case folder}" && pwd)" || exit 1; shift
CORES=""; MAXIT=""; KEEP=0; RENUM=0; MON=()
while [ $# -gt 0 ]; do case "$1" in
  --cores) CORES=$2; shift 2;; --max-iter) MAXIT=$2; shift 2;;
  --keep-processors) KEEP=1; shift;; --renumber) RENUM=1; shift;;
  --window|--cl-tol|--cd-tol|--cm-tol|--res-orders|--min-iter|--max-seconds) MON+=("$1" "$2"); shift 2;;
  *) die "unknown option $1";; esac; done
cd "$CASE" || exit 1
[ -f conditions.json ] || die "not a case made by make_case.py"
[ -n "$CORES" ] || CORES=$(python3 -c 'import json;print(json.load(open("conditions.json"))["cores"])')
[ -n "$MAXIT" ] || MAXIT=$(python3 -c 'import json;print(json.load(open("conditions.json"))["max_iter"])')
rm -rf processor* STOP SOLVER_DONE stop_reason.txt

last=$(foamListTimes -latestTime 2>/dev/null | tail -1); last=${last:-0}
# mapped start: fill 0/ from the solution on another grid of the family, by grid index. OpenFOAM's mapFields is not used:
# it needed 1,229 s from g1 to g2 (index_map.py: about 1 s), and it maps by position, which puts thin wall cells into the
# wrong layer of a coarser curved surface. See NOTES.md section 7.
if [ "$last" = 0 ] && [ ! -f .mapped ] && [ "$(python3 -c 'import json;print(json.load(open("conditions.json"))["start"]["type"])')" = mapped ]; then
  MAPPER="${M6_INDEX_MAP:-$HERE/../../campaign/index_map.py}"
  [ -f "$MAPPER" ] || die "index_map.py not found; set M6_INDEX_MAP"
  "${M6_PYTHON:-$HOME/m6/venv/bin/python}" "$MAPPER" "$CASE" > log.map 2>&1 || die "mapping failed, see log.map"
  tail -n 1 log.map
fi
# the solver writes only every writeInterval iterations, so the end is rounded up to a write
WI=$(foamDictionary system/controlDict -entry writeInterval -value)
END=$(( (last + MAXIT + WI - 1) / WI * WI ))
foamDictionary system/controlDict -entry endTime -set $END > /dev/null || die "controlDict"
foamDictionary system/decomposeParDict -entry numberOfSubdomains -set "$CORES" > /dev/null

n=$(ls log.hisa.* 2>/dev/null | wc -l); LOG=log.hisa.$n
if [ "$CORES" -gt 1 ]; then
  # -copyUniform: without it uniform/pseudotimeState (the SER reference residual) may not reach the ranks
  if [ "$last" = 0 ]; then T=(-time 0); else T=(-latestTime); fi
  decomposePar "${T[@]}" -copyUniform > log.decomposePar 2>&1 || die "decomposePar failed"
  # --bind-to none: two jobs side by side would otherwise both be pinned to cores 0 to N-1
  RUN=(mpirun --bind-to none -np "$CORES"); PAR=(-parallel)
  [ $RENUM = 1 ] && { "${RUN[@]}" renumberMesh -overwrite -parallel > log.renumberMesh 2>&1 || die "renumberMesh failed"; }
else RUN=(); PAR=(); fi

python3 "$HERE/monitor.py" watch . "${MON[@]}" > log.monitor 2>&1 & MONPID=$!
t0=$(date +%s.%N)
"${RUN[@]}" hisa "${PAR[@]}" > "$LOG" 2>&1; rc=$?
wall=$(echo "$(date +%s.%N)-$t0" | bc)
touch SOLVER_DONE; wait $MONPID 2>/dev/null

if [ $rc = 0 ]; then
  if [ "$CORES" -gt 1 ]; then
    reconstructPar -latestTime > log.reconstructPar 2>&1 || rc=101
    lt=$(foamListTimes -processor -latestTime | tail -1)
    [ -d "$lt/uniform" ] || cp -r "processor0/$lt/uniform" "$lt/" 
  fi
  # keep only the last solution and the start fields
  lt=$(foamListTimes -latestTime | tail -1)
  for t in $(foamListTimes); do [ "$t" != "$lt" ] && rm -rf "./$t"; done
  rm -rf postProcessing/wingSurface
  postProcess -latestTime -dict system/surfaceSampling -fields '(p wallShearStress yPlus)' > log.surface 2>&1 || rc=102
  ls postProcessing/wingSurface/*/wing.vtp > /dev/null 2>&1 || rc=103
fi
python3 "$HERE/monitor.py" summary . "${MON[@]}" --cores "$CORES" --wall "$wall" --rc $rc
[ $KEEP = 1 ] || rm -rf processor*
rm -f STOP SOLVER_DONE
exit $rc

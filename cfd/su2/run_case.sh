#!/usr/bin/env bash
# Run one segment of an SU2 case made by make_case.py. Start it through the queue only:
#   tools/vm q su2_<name> <cores> 'bash ~/m6/repo/cfd/su2/run_case.sh <case_dir> <cores> [options]'
# Options
#   --max-iter N        total iteration cap over all segments (default: ITER of case.cfg)
#   --max-seconds S     stop this segment after S seconds of wall time (SU2 saves and exits); development: 540
#   --init-from FILE    start from another case's restart_flow.dat on the SAME grid (first segment only)
#   --window N --tol-cl X --tol-cd-counts X --tol-cm X --min-iter N   force-window stop (see monitor.py)
# Calling it again on the same folder continues from restart_flow.dat. It does nothing if the case has converged or runs in
# a limit cycle, and it refuses after a divergence: then make a new case folder with a lower --cfl-max and start it with
# --init-from <this case>/restart_flow.dat.old1 (or .old2, about 1000 iterations older).
# A SIGTERM (tools/vm kill) makes SU2 save its files and end; the case can be continued afterwards.
# Exit code: 0 SU2 ended by itself with its files saved (the status is in run_summary.json), 1 failed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASE="$(realpath "$1")"; N="$2"; shift 2
MAXIT=""; MAXSEC=1e9; INIT=""; MON=()
while [ $# -gt 0 ]; do
  case "$1" in
    --max-iter) MAXIT="$2" ;;
    --max-seconds) MAXSEC="$2" ;;
    --init-from) INIT="$(realpath "$2")" ;;
    --window|--tol-cl|--tol-cd-counts|--tol-cm|--min-iter) MON+=("$1" "$2") ;;
    *) echo "unknown option $1"; exit 2 ;;
  esac
  shift 2
done
SU2="${SU2_RUN:-$HOME/opt/su2/bin}/SU2_CFD"
LAUNCH="${SU2_MPIEXEC:-mpiexec.hydra}"      # SU2's MPICH is linked statically; Open MPI's mpirun would start N serial copies
export OMP_NUM_THREADS=1
cd "$CASE"
cfgval() { sed -n "s/^$1= *//p" case.cfg | head -1; }
[ -n "$MAXIT" ] || MAXIT="$(cfgval ITER)"
WRT="$(cfgval OUTPUT_WRT_FREQ)"
SCRIPTS=$(cd "$HERE" && find . -type f -not -path '*/__pycache__/*' | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-64)

exec 9> .lock; flock -n 9 || { echo "another run_case.sh works in $CASE"; exit 1; }

# a segment that was killed from outside left its history behind: merge what its last restart file holds
[ ! -f history.csv ] || python3 "$HERE/monitor.py" finish "$CASE" --cores "$N" --wrt-freq "$WRT" "${MON[@]}" > /dev/null

DONE=0; [ ! -f history_full.csv ] || DONE=$(tail -n 1 history_full.csv | cut -d, -f1)
STATUS=$(sed -n 's/^ "status": "\(.*\)",/\1/p' run_summary.json 2>/dev/null || true)
case "$STATUS" in
  converged|limit_cycle) echo "nothing to do, status $STATUS"; exit 0 ;;
  failed) [ "$DONE" = 0 ] || { echo "ERROR: the last segment broke down, restart_flow.dat may hold a bad state; see the head of run_case.sh"; exit 1; } ;;
esac
LEFT=$((MAXIT - DONE)); [ "$LEFT" -gt 0 ] || { echo "iteration cap $MAXIT reached"; exit 0; }

RESTART=NO
if [ "$DONE" -gt 0 ]; then
  [ -s restart_flow.dat ] || { echo "history present but no restart_flow.dat"; exit 1; }
  cp -p restart_flow.dat solution_flow.dat; RESTART=YES
elif [ -n "$INIT" ]; then
  cp "$INIT" solution_flow.dat; echo "$INIT" > start_from.txt; RESTART=YES
fi
sed -e "s/^ITER= .*/ITER= $LEFT/" -e "s/^RESTART_SOL= .*/RESTART_SOL= $RESTART/" case.cfg > run.cfg
SEG=$(( $( (ls history_seg*.csv 2>/dev/null || true) | wc -l) + 1 )); LOG=$(printf 'su2_seg%02d.log' "$SEG")
echo "segment $SEG: $N ranks, restart $RESTART, iterations done $DONE, cap $MAXIT, log $LOG"

# setsid: a queue kill signals every process of the job's session; mpiexec's helper would then end SU2 before it has saved
setsid "$LAUNCH" -n "$N" "$SU2" run.cfg > "$LOG" 2>&1 &
PID=$!
trap 'kill -TERM $PID 2>/dev/null || true' TERM INT
python3 "$HERE/monitor.py" watch "$CASE" --launcher-pid $PID --cores "$N" --max-seconds "$MAXSEC" --wrt-freq "$WRT" "${MON[@]}" &
MPID=$!

# SU2 must run as ONE job with N ranks: one banner in the log and N processes in this folder

for _ in $(seq 120); do
  sleep 1 || true; kill -0 $PID 2>/dev/null || break
  if grep -q "Begin Solver" "$LOG"; then break; fi
done
BANNERS=$(grep -c 'Release 8' "$LOG" || true)
echo "log shows $BANNERS SU2 banner(s)"
if [ "$BANNERS" -gt 1 ]; then echo "ERROR: $BANNERS separate serial runs instead of one parallel run"; kill -TERM $PID; wait || true; rm -f history.csv; exit 1; fi

# a signal interrupts "wait" while SU2 is still saving its files: wait again until both processes are gone
for P in $PID $MPID; do while kill -0 $P 2>/dev/null; do wait $P || true; done; done
RC=0; wait $PID || RC=$?
if grep -q "Exit Success" "$LOG"; then RC=0; elif [ "$RC" = 0 ]; then RC=1; fi
RANKS=$(python3 -c "import json;print(json.load(open('watch.json'))['ranks_seen'])" 2>/dev/null || echo unknown)
echo "SU2 exit code $RC, processes seen $RANKS of $N"
[ "$RANKS" = "$N" ] || echo "WARNING: rank count differs from the request"
# WRT_PERFORMANCE prints the core count when SU2 ends normally; ParMETIS runs only in a parallel job
LOGCORES=$(sed -n "s/^ *Cores: *\([0-9]*\).*/\1/p" "$LOG" | tail -1)
echo "SU2 log: cores ${LOGCORES:-not printed}, ParMETIS lines $(grep -c "Calling ParMETIS" "$LOG" || true)"
[ -z "$LOGCORES" ] || [ "$LOGCORES" = "$N" ] || { echo "ERROR: SU2 reports $LOGCORES cores, $N requested"; RC=1; }
python3 "$HERE/monitor.py" finish "$CASE" --cores "$N" --rc "$RC" --scripts "$SCRIPTS" --wrt-freq "$WRT" "${MON[@]}"
rm -f solution_flow.dat
[ "$RC" = 0 ]

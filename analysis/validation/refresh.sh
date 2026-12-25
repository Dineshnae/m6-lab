#!/usr/bin/env bash
# Remake report/validation/ and report/VALIDATION_REPORT.md on machine 2 from the files of this project folder and
# copy the result back. Python runs only on the machines, so this is the laptop's way to run analysis/validation/run.py.
#   campaign/sync.sh && analysis/validation/refresh.sh          normal use, after new cases have finished
#   analysis/validation/refresh.sh --test                       run the tests only, nothing is copied back
#   analysis/validation/refresh.sh --no-pull                    remake on the machine, leave the laptop's report as it is
#   analysis/validation/refresh.sh --now                        do not wait for the queue. For days on which every core is taken. It is
#                                                              one thread for 10 to 20 seconds, and it takes up to half a core from a
#                                                              solver run in that time (nice 19 does not prevent that here, see below)
# Everything happens in the folder ~/m6/runs/validation/stage on machine 2; other folders there are not touched.
# Without --now the work is one job of the queue with 1 core. It waits until a core is free, which can take longer than
# the ten minutes a tool call may last: start it in the background then.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export VM_ENV=env/vm2.env
STAGE='~/m6/runs/validation/stage'
MODE=run; PULL=1; NOW=0
for a in "$@"; do case "$a" in --test) MODE=test;; --no-pull) PULL=0;; --now) NOW=1;; *) echo "unknown option $a" >&2; exit 2;; esac; done

if [ "$MODE" = run ]; then                 # how every campaign run ended, also those that broke down and left no record
  analysis/validation/evidence/collect.sh lanes || echo "warning: the lists of ended runs could not be renewed; the report uses the ones of the last time" >&2
  analysis/validation/evidence/collect.sh boundary || echo "warning: the file on the boundary layer could not be renewed; the report uses the one of the last time" >&2
  export VM_ENV=env/vm2.env
fi

# An input that does not exist yet is left out; the report then says what is missing.
push() { if [ -e "$1" ]; then tools/vm push "$1" "$STAGE/$(dirname "$1")"; else echo "not there yet: $1"; fi; }
tools/vm run "mkdir -p $STAGE && rm -rf $STAGE/data/cases $STAGE/campaign $STAGE/analysis/validation $STAGE/src/m6lab $STAGE/report"
push analysis/validation
push src/m6lab
push docs/plan/validation_plan.md
push docs/plan/validation_plan.sha256
push docs/plan/plans_recorded.txt
push campaign/PLAN.md
push cfd/hisa/scheme_sensitivity.csv
push surrogate/m6/regimes.py                # a test compares the definition of separated flow with this file
push env/VM_VERSIONS.md
push cfd/verification
push app/data/report.json
push app/REPORT_SCHEMA.md
push data/interim/agard_check
push data/raw/ref_tmr_om6
push data/raw/exp_nasa_tmr
push data/grids
if [ "$MODE" = run ]; then
  push data/cases
  push campaign/cases.csv
  push campaign/far_field.csv
  for f in campaign/results_m1.csv campaign/results_m2.csv; do push "$f"; done
  push data/exp
fi

JOB="validation_$MODE"
ONE="export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1"                # the job has one core
if [ "$MODE" = test ]; then
  CMD="$ONE; source ~/m6/venv/bin/activate; cd $STAGE && python -m pytest analysis/validation/tests -q -x -p no:cacheprovider"
else
  CMD="$ONE; source ~/m6/venv/bin/activate; cd $STAGE && python analysis/validation/run.py && python analysis/validation/to_app.py"
fi
if [ "$NOW" = 1 ]; then
  # Linux shares the cores between sessions first (kernel.sched_autogroup_enabled = 1), so renice has no effect on programs of another session.
  tools/vm run "$CMD" || { echo "the run did not succeed; nothing was copied back" >&2; exit 1; }
else
  tools/vm kill "$JOB" >/dev/null 2>&1 || true
  tools/vm run "rm -f ~/m6/logs/$JOB.done ~/m6/logs/$JOB.log"
  tools/vm q "$JOB" 1 "$CMD"
  s=""
  for _ in $(seq 1 60); do
    s=$(tools/vm wait "$JOB" 540) || true     # it also returns an error while the job waits in the queue, because there is no log yet
    case "$s" in *FINISHED*) break;; esac
  done
  echo "$s"
  case "$s" in *"FINISHED exit=0"*) ;; *) echo "the job has not ended with success; nothing was copied back" >&2; exit 1;; esac
fi
if [ "$MODE" = run ] && [ "$PULL" = 1 ]; then
  # copy to a temporary folder first, then replace the generated parts, so that no figure of an earlier run is left over
  mkdir -p report/validation
  NEW=$(mktemp -d report/validation/.new_XXXXXX)
  trap 'rm -rf "$NEW"' EXIT
  tools/vm pull "$STAGE/report" "$NEW"
  for f in validation.json app_report_fragment.json tables figures; do
    [ -e "$NEW/report/validation/$f" ] || { echo "the copy from the machine is incomplete ($f); the old report stays" >&2; exit 1; }
  done
  for f in validation.json app_report_fragment.json tables figures; do
    rm -rf "report/validation/$f"
    mv "$NEW/report/validation/$f" "report/validation/$f"
  done
  mv -f "$NEW/report/VALIDATION_REPORT.md" report/VALIDATION_REPORT.md
  echo "updated report/VALIDATION_REPORT.md and report/validation/"
fi

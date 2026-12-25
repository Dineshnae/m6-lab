#!/usr/bin/env bash
# Makes the files of this folder on the laptop: runs collect.py on the machines through tools/vm, nothing is installed there.
#   analysis/validation/evidence/collect.sh            the four JSON files (they change only if the runs behind them change)
#   analysis/validation/evidence/collect.sh lanes      lane_runs_m1.csv and lane_runs_m2.csv: how every campaign run ended
#   analysis/validation/evidence/collect.sh boundary   boundary_layer.json: where the boundary layer becomes turbulent, from the stored
#                                                      solutions on machine 2 (one core, about 15 s, 2 GB). Once more after new scenario runs
# analysis/validation/refresh.sh calls the second form before every report. A file is replaced only if its script succeeded.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
HERE=analysis/validation/evidence
get() { # get <env file or -> <what> <file>
  if [ "$1" = - ]; then unset VM_ENV; else export VM_ENV="$1"; fi
  if [ "$2" = lanes ]; then
    { cat "$HERE/collect.py"; echo "#####TABLE"; cat campaign/cases.csv; } | tools/vm run \
      "python3 -c 'import sys; code, table = sys.stdin.read().split(\"\\n#####TABLE\\n\", 1); sys.argv = [\"-\", \"lanes\"]; exec(compile(code, \"collect.py\", \"exec\"), dict(__name__=\"__main__\", TABLE=table))'" > "$HERE/.new"
  else
    tools/vm run "python3 - $2" < "$HERE/collect.py" > "$HERE/.new"
  fi
  [ -s "$HERE/.new" ] && mv -f "$HERE/.new" "$HERE/$3" && echo "$HERE/$3"
}
trap 'rm -f "$HERE/.new"' EXIT
if [ "${1:-}" = lanes ]; then
  get - lanes lane_runs_m1.csv
  get env/vm2.env lanes lane_runs_m2.csv
elif [ "${1:-}" = boundary ]; then
  # the NASA case on every grid and both solvers; the tests at Mach 0.84 and 3 to 6 degrees; the scenario runs. A run that has not ended is left out.
  RUNS="$(for g in 1 2 3 4; do echo hisa_g${g}_m08400_a0306_nasa; done) $(for g in 1 2 3; do echo su2_g${g}_m08400_a0306_nasa; done)
    $(for t in m08395_a0306 m08359_a0408 m08447_a0506 m08372_a0606; do echo hisa_g2_${t}_tun; done)
    $(grep -o '^[a-z0-9]*_g[0-9]_m[0-9]*_a[0-9]*_scn[a-z_]*' campaign/cases.csv) su2_g2_m08372_a0606_scn su2_g2_m08372_a0606_scn_sst su2_g2_m08395_a0306_scn_sst"
  VM_ENV=env/vm2.env tools/vm run ". ~/m6/venv/bin/activate; export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1; cd ~/m6/runs/validation; timeout 115 nice -n 15 python3 - $(echo $RUNS)" \
    < "$HERE/boundary_layer.py" > "$HERE/.new"
  [ -s "$HERE/.new" ] && mv -f "$HERE/.new" "$HERE/boundary_layer.json" && echo "$HERE/boundary_layer.json"
else
  get env/vm2.env frozen frozen_setup.json
  get - limiter limiter_spread.json
  get - before-plan runs_before_plan.json
  get - plate flat_plate_schemes.json
fi

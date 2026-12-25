#!/usr/bin/env bash
# Make the flow layers of the web page (app/data/flow/) from the cases listed in analysis/flow/cases.txt.
#   analysis/flow/make_all.sh                 make what is missing, then write index.json and check the folder
#   analysis/flow/make_all.sh --force         make every case again
#   analysis/flow/make_all.sh <case_id> ...   make these cases again (they must be in cases.txt), then write index.json
#   analysis/flow/make_all.sh --index         only write index.json (after changing the order or a label in cases.txt)
#   analysis/flow/make_all.sh --test          run the tests on machine 2, nothing is copied back
# To add a case: one line in cases.txt, then this script. A case that has not finished is left out with a message.
# Runs from Git Bash on the laptop. The work is done on the machine that holds the case, in ~/m6/flow/ (nothing else is
# written there, case folders are only read): one core at the lowest priority, 1 to 3 minutes and about 2 GB for a g3 case.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
HERE=analysis/flow; OUT=app/data/flow; LIST=$HERE/cases.txt
FORCE=0; ONLY=0; TEST=0; WANT=()
for a in "$@"; do case "$a" in
  --force) FORCE=1;; --index) ONLY=1;; --test) TEST=1;; -*) echo "unknown option $a" >&2; exit 2;; *) WANT+=("$a");; esac; done

vm() { VM_ENV=$1 tools/vm "${@:2}"; }
environment() { if [ "$1" = 1 ]; then echo env/vm.env; else echo env/vm2.env; fi; }
STAGED=" "
stage() {                                                   # the code and the modules it uses, once per machine and call
  case "$STAGED" in *" $1 "*) return;; esac
  local s='~/m6/flow/stage'
  vm "$1" run "mkdir -p $s && rm -rf $s/analysis $s/campaign $s/cfd"
  vm "$1" push $HERE "$s/analysis"
  vm "$1" push campaign/index_map.py "$s/campaign"
  for f in foam_mesh.py quality_map.py su2_to_foam.py; do vm "$1" push cfd/mesh/$f "$s/cfd/mesh"; done
  STAGED="$STAGED$1 "
}
ENVIRONMENT='export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 LP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1; cd ~/m6/flow/stage'

if [ "$TEST" = 1 ]; then
  stage env/vm2.env
  vm env/vm2.env run "$ENVIRONMENT; nice -n 19 ~/m6/venv/bin/python -m pytest $HERE/tests -q -p no:cacheprovider"
  exit
fi

mkdir -p "$OUT"
FAILED=(); ENTRIES=()
while IFS='|' read -r machine id label <&3; do                  # the list has its own channel: remote commands read stdin
  machine=$(echo "$machine" | xargs); id=$(echo "$id" | xargs); label=$(echo "$label" | sed 's/^ *//; s/ *$//')
  case "$machine" in ''|'#'*) continue;; 1|2) ;; *) echo "cases.txt: machine must be 1 or 2, not '$machine'" >&2; exit 2;; esac
  make=0
  [ -s "$OUT/$id.json" ] && [ -s "$OUT/$id.bin" ] || make=1
  [ "$FORCE" = 1 ] && make=1
  for w in ${WANT[@]+"${WANT[@]}"}; do [ "$w" = "$id" ] && make=1; done
  if [ "$make" = 1 ] && [ "$ONLY" = 0 ]; then
    e=$(environment "$machine"); stage "$e"
    state=$(vm "$e" run "f=~/m6/runs/campaign/$id/run_summary.json; [ -f \$f ] && grep -o '\"status\": *\"[a-z_]*\"' \$f | head -1 | cut -d '\"' -f 4 || echo not finished" </dev/null)
    echo "== $id (machine $machine): $state"
    if [ "$state" != converged ]; then
      echo "   nothing made: only converged cases are used"
    elif vm "$e" run "$ENVIRONMENT; nice -n 19 ~/m6/venv/bin/python -W ignore $HERE/extract.py ~/m6/runs/campaign/$id --out ~/m6/flow/out --checks && nice -n 19 ~/m6/venv/bin/python -W ignore $HERE/draw.py ~/m6/flow/out $id --out ~/m6/flow/pictures 2>&1 | grep -v WARN" </dev/null; then
      for f in "$id.bin" "$id.json"; do vm "$e" pull "m6/flow/out/$f" "$OUT" </dev/null; done
      vm "$e" run "cd ~/m6/flow/pictures && rm -rf send && mkdir send && cp flow_${id}_*.png send/" </dev/null
      T=$(mktemp -d); vm "$e" pull m6/flow/pictures/send "$T" </dev/null; mkdir -p report/figures; mv -f "$T"/send/*.png report/figures/; rm -rf "$T"
    else
      FAILED+=("$id")
    fi
  fi
  if [ -s "$OUT/$id.json" ] && [ -s "$OUT/$id.bin" ]; then
    # the case file has one key per line, so its numbers can be copied without a JSON reader
    value() { sed -n "s/^ \"$1\": \(.*\),\$/\1/p" "$OUT/$id.json" | head -1; }
    ENTRIES+=("  {\"case_id\": \"$id\", \"mach\": $(value mach), \"alpha_deg\": $(value alpha_deg), \"grid\": $(value grid), \"label\": \"$label\", \"file\": \"$id.json\"}")
  else
    echo "left out: $id has no flow files yet"
  fi
done 3< <(tr -d '\r' < "$LIST")
[ ${#ENTRIES[@]} -le 8 ] || { echo "at most 8 cases are allowed, cases.txt has ${#ENTRIES[@]}; index.json was not changed" >&2; exit 1; }
[ ${#ENTRIES[@]} -gt 0 ] || { echo "no case has flow files; index.json was not written" >&2; exit 1; }
{ printf '{"schema": 1, "cases": [\n'; for i in "${!ENTRIES[@]}"; do [ "$i" -gt 0 ] && printf ',\n'; printf '%s' "${ENTRIES[$i]}"; done; printf '\n]}\n'; } > "$OUT/index.json.tmp"
mv "$OUT/index.json.tmp" "$OUT/index.json"
echo "wrote $OUT/index.json with ${#ENTRIES[@]} case(s)"
# contract check, and the tables of README.md; the laptop has Python in WSL only
if python3 -c '' 2>/dev/null; then PY=(python3); else PY=(wsl.exe -e python3); fi
"${PY[@]}" $HERE/check.py --readme | tail -1
[ ${#FAILED[@]} -eq 0 ] || { echo "not made: ${FAILED[*]}" >&2; exit 1; }

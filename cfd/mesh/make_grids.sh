#!/usr/bin/env bash
# Generate, check and convert grids of the M6 Lab family. Runs on the VM.
#   cfd/mesh/make_grids.sh g1 g2          (g3 and g4 through the queue, 1 core each)
# Result: ~/m6/data/grids/<id>/ with foam/, grid.su2, units.txt, checkMesh.log, READY (written last)
#         ~/m6/runs/dev_mesh/export/<id>/ with surface.npz and grid.json (copied to data/grids/<id>/ in the repo)
# INPUTS=<dir>, DEST=<dir>, EXPORT=<dir>, BUILD=<dir> override the defaults (for trials).
# Sheared wing M6-S35 (x' = x + 0.1229 y, applied to the points of grid.su2 straight after the generator):
#   cfd/mesh/make_grids.sh s35_t1 s35_t2 s35_t3 s35_r1   (inputs of nr8, g1, g2, g3)
# Any other sheared grid: SHEAR=<K> WING=<name> INPUT_ID=<level> make_grids.sh <new id>
# The s35_* ids carry their own settings: SHEAR, WING and INPUT_ID are refused for them. SHEAR=0 is refused.
# All settings, input files and READY marks are checked for every id before anything is built or cleared.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W=~/m6/runs/dev_mesh
PY=~/m6/venv/bin/python
INPUTS="${INPUTS:-$HERE/inputs}"
DEST="${DEST:-$HOME/m6/data/grids}"
EXPORT="${EXPORT:-$W/export}"
BUILD="${BUILD:-$W/build}"

die() { echo "$*" >&2; exit 1; }

# settings <id>: set inp, shear and wing, or stop
settings() {
  inp="${INPUT_ID:-$1}"; shear="${SHEAR:-}"; wing="${WING:-}"
  case "$1" in
    s35_t1|s35_t2|s35_t3|s35_r1)
      [ -z "$shear$wing${INPUT_ID:-}" ] || die "$1 has fixed settings: unset SHEAR, WING and INPUT_ID, or use another id"
      shear=0.1229; wing=M6-S35 ;;
  esac
  case "$1" in
    s35_t1) inp=nr8 ;;
    s35_t2) inp=g1 ;;
    s35_t3) inp=g2 ;;
    s35_r1) inp=g3 ;;
    g[0-9]) [ -z "$shear$wing" ] && [ "$inp" = "$1" ] || die "$1 is an unsheared M6 grid: use another id" ;;
  esac
  if [ -n "$shear" ]; then
    [ -n "$wing" ] || die "SHEAR needs WING=<name>"
    "$PY" -c 'import math, sys; k = float(sys.argv[1]); sys.exit(not (math.isfinite(k) and k != 0))' "$shear" 2>/dev/null \
      || die "SHEAR=$shear: a finite number other than 0 is needed"
  elif [ -n "$wing" ]; then die "WING needs SHEAR=<K>"; fi
  [ -f "$INPUTS/input_$inp.nml" ] || die "no input file $INPUTS/input_$inp.nml"
}

not_ready() {
  if [ -e "$DEST/$1/READY" ] && [ "${REPLACE:-0}" != 1 ]; then
    die "$DEST/$1 is already READY and may be in use; set REPLACE=1 to replace it"
  fi
}

[ $# -gt 0 ] || die "usage: make_grids.sh <id> [<id> ...]"
for id in "$@"; do settings "$id"; not_ready "$id"; done
set +eu; source /usr/lib/openfoam/openfoam2606/etc/bashrc; set -eu
"$HERE/build_generator.sh"

# timed <label> <log> <cmd...>: append {label: {wall_s, peak_rss_mb}} to stats.jsonl
timed() {
  "$PY" - "$@" <<'PYEOF'
import json, resource, subprocess, sys, time
label, log, cmd = sys.argv[1], sys.argv[2], sys.argv[3:]
t = time.time()
with open(log, "w") as fh:
    rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode
rec = {label: {"wall_s": round(time.time() - t, 2),
               "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024, 1)}}
with open("stats.jsonl", "a") as fh:
    fh.write(json.dumps(rec) + "\n")
print(rec)
sys.exit(rc)
PYEOF
}

for id in "$@"; do
  settings "$id"
  echo "=== $id"
  B="$BUILD/$id"; rm -rf "$B"; mkdir -p "$B"; cd "$B"
  cp "$INPUTS/input_$inp.nml" input.nml
  cp "$W/generator/om6_wing_section_sharp.dat" .
  val() { sed -n "s/^ *$1 *= *\([0-9.eE+-]*\).*/\1/p" input.nml; }

  timed generate gen.log "$W/generator/hcf_wing"
  grep -q "Congratulations" gen.log || { echo "generator failed"; tail gen.log; exit 1; }
  mv ./*.su2 grid.su2
  if [ -n "$shear" ]; then   # before anything is derived from the grid
    timed shear shear.log "$PY" "$HERE/shear_su2.py" grid.su2 "$shear" || { cat shear.log; exit 1; }
    cat shear.log
  fi
  timed measure lines.log "$PY" "$HERE/measure_lines.py" grid.su2 \
      --expect "$(val nr_gs),$(val nnodes_cylinder_input),$(val nre)" --json lines.json
  cat lines.log

  mkdir -p foam; cp -r "$HERE/system" foam/system
  timed convert convert.log "$PY" "$HERE/su2_to_foam.py" grid.su2 foam || { cat convert.log; exit 1; }
  cat convert.log
  timed renumber renumberMesh.log renumberMesh -case foam -overwrite
  grep -i "band\|profile" renumberMesh.log || true
  # checkMesh returns non-zero only on a crash; quality findings are read from its log
  timed checkmesh checkMesh.log checkMesh -case foam -allGeometry -allTopology
  "$PY" - > stats.json <<'PYEOF'
import json
d = {}
for ln in open("stats.jsonl"):
    d.update(json.loads(ln))
print(json.dumps(d))
PYEOF
  "$PY" "$HERE/finish_grid.py" --id "$id" --case foam --lines lines.json --checkmesh checkMesh.log \
      --nml input.nml --stats stats.json --out "$EXPORT/$id" ${shear:+--shear "$shear" --wing "$wing" --input-id "$inp"}
  cp lines.json "$EXPORT/$id/lines.json"

  D="$DEST/$id"
  not_ready "$id"   # again: another job may have installed it during the build
  mkdir -p "$D"; rm -f "$D/READY"; rm -rf "$D/foam"
  mv foam "$D/foam"; mv grid.su2 "$D/grid.su2"
  cp checkMesh.log input.nml gen.log lines.json "$EXPORT/$id/surface.npz" "$EXPORT/$id/grid.json" "$D/"
  cat > "$D/units.txt" <<TXT
foam/constant/polyMesh : metres. x downstream, y span (tip at positive y), z up, origin at the root leading edge.
grid.su2               : root-chord units, same axes. Multiply by 0.810491484086 for metres.
                         Markers WING3D, SYMMETRY, FARFIELD. In SU2 use REF_AREA and lengths in root chords,
                         or MESH scaling, and give the Reynolds number for the matching length.
surface.npz, grid.json : metres. Face order is that of patch wing in foam/constant/polyMesh.
TXT
  if [ -n "$shear" ]; then
    echo "wing                   : $wing, not the M6. All points sheared by x' = x + $shear y (inputs of level $inp)." >> "$D/units.txt"
  fi
  : > "$D/READY"
  echo "=== $id READY"
done

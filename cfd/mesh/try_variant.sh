#!/usr/bin/env bash
# try_variant.sh <input.nml> "key=value key=value" ... : checkMesh quality of generator variants
# (development study, below 1 M cells only; results in ~/m6/runs/dev_mesh/study/variants)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W=~/m6/runs/dev_mesh; PY=~/m6/venv/bin/python; base="$(realpath "$1")"; shift
set +eu; source /usr/lib/openfoam/openfoam2606/etc/bashrc; set -eu
mkdir -p "$W/study/variants"; cd "$W/study/variants"
for v in "$@"; do
  d="$(basename "$base" .nml)_$(echo "$v" | tr ' ' '_')"; mkdir -p "$d/system"
  sed -e '/^\//d' -e '/^!/d' "$base" > "$d/input.nml"
  for kv in $v; do
    sed -i "/^ *${kv%%=*} *=/d" "$d/input.nml"; echo " ${kv/=/ = }" >> "$d/input.nml"
  done; echo "/" >> "$d/input.nml"
  cp "$W/generator/om6_wing_section_sharp.dat" "$d/"; cp "$HERE"/system/* "$d/system/"
  ( cd "$d"; rm -f ./*.su2; "$W/generator/hcf_wing" > gen.log 2>&1 || true; mv -f ./*.su2 grid.su2
    "$PY" "$HERE/su2_to_foam.py" grid.su2 . > convert.log 2>&1
    checkMesh -allGeometry -allTopology > checkMesh.log 2>&1 || true
    echo "$v"
    echo "   $("$PY" "$HERE/quality_map.py" grid.su2 --brief 2>&1 | tail -1)"
    grep -E "Max skew|aspect ratio|Min volume|weight :|volume ratio :|determinant \(well|face tets" checkMesh.log | sed 's/^/   /' )
done

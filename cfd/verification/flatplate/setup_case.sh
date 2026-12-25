#!/usr/bin/env bash
# Build one case on the VM. Usage: setup_case.sh <grid: 35x25|69x49|137x97|273x193|545x385> <case_dir> [make_case.py options]
set -euo pipefail
grid="$1"; case_dir="$2"; shift 2
here="$(cd "$(dirname "$0")" && pwd)"
hisa_dir="${HISA_DIR:-$here/../../hisa}"
ref="${REF:-$HOME/m6/data/raw/ref_tmr_flatplate}/grids"
source "$HOME/m6/venv/bin/activate"
if [ "$grid" = 545x385 ]; then f="$ref/flatplate_clust2.p2dfmt.gz"; else f="$(ls "$ref"/*_"$grid".p2dfmt*)"; fi
mkdir -p "$case_dir"
python "$here/p3d_to_foam.py" "$f" "$case_dir"
python "$here/make_case.py" "$case_dir" "$hisa_dir" "$@"
set +eu; source /usr/lib/openfoam/openfoam2606/etc/bashrc; set -eu
cd "$case_dir" && checkMesh -constant > log.checkMesh 2>&1 || true
grep -E 'cells:|Max aspect|non-orthogonality Max|Failed|Mesh OK|\*\*\*' log.checkMesh || true

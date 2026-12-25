#!/usr/bin/env bash
# One-off study on the VM: effect of the generator inputs on spacing, at g2 size.
# Usage: study_surface.sh   (results in ~/m6/runs/dev_mesh/study)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W=~/m6/runs/dev_mesh; PY=~/m6/venv/bin/python
"$HERE/build_generator.sh"
mkdir -p "$W/study"; cd "$W/study"
gen() { # name, input
  mkdir -p "$1"; cp "$2" "$1/input.nml"; cp "$W/generator/om6_wing_section_sharp.dat" "$1/"
  (cd "$1" && "$W/generator/hcf_wing" > gen.log 2>&1; mv -f ./*.su2 grid.su2)
  "$PY" "$HERE/measure_lines.py" "$1/grid.su2" --json "$1/lines.json" | sed "s/^/[$1] /"
}
for lete in 4.5 3.0 2.0 1.0; do
  "$PY" "$HERE/design_inputs.py" --lete "$lete" --out "in_$lete" > "in_$lete.txt"
  gen "lete_$lete" "in_$lete/input_g2.nml"
done
# Generator defaults for the wall-normal direction, same size and y+ (the case grids.md warns about)
sed -e '/bl_height_factor/d' -e '/stretching_factor_radial_outer/d' in_1.0/input_g2.nml > in_default.nml
gen default_bl in_default.nml
sed -e 's/bl_height_factor = .*/bl_height_factor = 3.0/' -e '/stretching_factor_radial_outer/d' in_1.0/input_g2.nml > in_bl3.nml
gen bl3 in_bl3.nml

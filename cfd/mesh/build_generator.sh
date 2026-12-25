#!/usr/bin/env bash
# Build NASA's hcf_wing grid generator (CC0) in ~/m6/runs/dev_mesh/generator. Does nothing if already built.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIP="${ZIP:-$HERE/../../data/raw/grid_tmr/wing-release-072319.zip}"
SHA=b8005774fff3bcf2c86958af16cfb4c6d2329b7832a821446aa143f682d75819
D=~/m6/runs/dev_mesh/generator
if [ -x "$D/hcf_wing" ]; then exit 0; fi
echo "$SHA  $ZIP" | sha256sum -c -
mkdir -p "$D"
unzip -ojq "$ZIP" '*/hcf_wing_v5p0.f90' '*/om6_wing_section_sharp.dat' '*/readme_release.txt' -d "$D"
gfortran --version | head -1 | tee "$D/compiler.txt"
gfortran -O2 -o "$D/hcf_wing" "$D/hcf_wing_v5p0.f90"
echo "built $D/hcf_wing"

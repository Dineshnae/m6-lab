#!/usr/bin/env bash
# Fetches the files of NASA that scripts of this project read, and checks each of them by its sha256.
#
#   tools/fetch_nasa.sh [folder]            default folder: data/raw of this project
#   tools/fetch_nasa.sh --check [folder]    fetches nothing, only says which files are missing or differ
#
# Needs bash, curl, unzip and sha256sum (or shasum). About 21 MB in 20 files. A file that is there and right is not fetched again.
# A file that is there but differs is named and never overwritten. Exit code 0: all files are there and right. 1: at least one is not.
#
# Which script reads what:
#   grid_tmr            cfd/mesh/build_generator.sh: NASA's grid generator with the section of the wing
#   exp_nasa_tmr        analysis/validation, tests/test_real_data.py: wind tunnel tests 2308 and 2565 as NASA offers them
#   ref_tmr_om6         analysis/validation, tests/test_real_data.py, cfd/su2/compare_nasa_cp.py: results of NASA's codes for the wing
#   ref_tmr_flatplate   cfd/verification/flatplate: grids and results of the flat plate. setup_case.sh looks for them in
#                       ~/m6/data/raw/ref_tmr_flatplate; for another place set REF=<folder>/ref_tmr_flatplate
#
# NOT TESTED: a real download with this script from start to end. Tested were the list against the files that the project fetched on
# 23 December 2026 (sizes and sha256 are theirs), the script itself with copies of these files and a stand-in for curl (file there,
# missing or altered, address fails, wrong content, damaged archive), and every address with a HEAD request on 25 December 2026: all
# answered with status 200 and the size given here.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
check=0
if [ "${1:-}" = --check ]; then check=1; shift; fi
case "${1:-}" in -*) sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 2;; esac
DIR="${1:-$(dirname "$HERE")/data/raw}"

WING=https://tmbwg.github.io/turbmodels/Onerawingnumerics_val
PLATE=https://raw.githubusercontent.com/TMBWG/turbmodels/main/FlatPlate
# file in the folder, bytes, sha256, address. An address "zip:<file>:<name>" means: unpacked from that file of this list.
list() {
  cat <<EOF
grid_tmr/wing-release-072319.zip 125194 b8005774fff3bcf2c86958af16cfb4c6d2329b7832a821446aa143f682d75819 https://www.nasa.gov/wp-content/uploads/2026/04/wing-release-072319.zip
exp_nasa_tmr/case_2308.dat 22695 020c5fcc58060737024eb87d9404f56bc563f3f6f15e337675c47477fa91f0d0 $WING/case_2308.dat
exp_nasa_tmr/case_2565.dat 22695 6345287f200034492fe258bfa3748920e6b76661727b2eb22f74f1458747f95e $WING/case_2565.dat
ref_tmr_om6/combined_forces_pitchmom_maxmut.dat 4061 054428ae6363abebae6c395f71b51f4e326e85c4139d11bcce7fe506ed04427a $WING/SA/combined_forces_pitchmom_maxmut.dat
ref_tmr_om6/CFL3D_OM6_A3p06_CP.dat 441566 90ceb4e54351bd311b85067a1a203c58c7b4ce8ab2c95735d47e2f9309fc50cb $WING/SA/CFL3D_OM6_A3p06_CP.dat
ref_tmr_om6/FUN3D_OM6_A3p06_CP.dat 429763 781e2aaf5d19d0ad0ecb8086945aa944c28624ba0cb85804b4b7ac825e50d7c2 $WING/SA/FUN3D_OM6_A3p06_CP.dat
ref_tmr_om6/USM3D_OM6_A3p06_CP.dat 857891 f654e515597a39c646499c1bf6915551d77215f43cabdca3e688a59269bcf906 $WING/SA/USM3D_OM6_A3p06_CP.dat
ref_tmr_om6/CFL3D_OM6_A3p06_CPCF.dat 669596 d918ca18f0d9d6fc4b3f6cb74fadf278fc8d530bad9ce57ebc2c347c5f0f71de $WING/SA/CFL3D_OM6_A3p06_CPCF.dat
ref_tmr_om6/FUN3D_OM6_A3p06_CPCF.dat 683071 57796a17b6764dc367b7cd6b2573611f02e868692f136f6067b03b2437e1392f $WING/SA/FUN3D_OM6_A3p06_CPCF.dat
ref_tmr_flatplate/grids/flatplate_clust2_4levelsdown_35x25.p2dfmt 42622 41c409f49afca8affaafd4a0a49c6ba934eca9007da502fe0c20afbd091500b0 $PLATE/Grids/flatplate_clust2_4levelsdown_35x25.p2dfmt
ref_tmr_flatplate/grids/flatplate_clust2_3levelsdown_69x49.p2dfmt 164580 18c1d1c82cf91bdad89b2c2963129fc992fcd8b98fda4b3e79b7397ee52ba223 $PLATE/Grids/flatplate_clust2_3levelsdown_69x49.p2dfmt
ref_tmr_flatplate/grids/flatplate_clust2_2levelsdown_137x97.p2dfmt 646770 55ae965f2151e5644e3c7c1b6fecea7ce0a16cf4c34eae6997f27683a4e2ac44 $PLATE/Grids/flatplate_clust2_2levelsdown_137x97.p2dfmt
ref_tmr_flatplate/grids/flatplategrids-grids.zip 16445241 4b0a64c2c1648f696f92bf9a91e64e972e6c32e76e8daa70ffa65ed8dd641412 https://www.nasa.gov/wp-content/uploads/2026/02/flatplategrids-grids.zip
ref_tmr_flatplate/grids/flatplate_clust2_1leveldown_273x193.p2dfmt.gz 42020 40be4c0a92b75892189263a5c3efb63fa112030912480427e1e0787c6cb97955 zip:ref_tmr_flatplate/grids/flatplategrids-grids.zip:flatplate_clust2_1leveldown_273x193.p2dfmt.gz
ref_tmr_flatplate/grids/flatplate_clust2.p2dfmt.gz 506025 a2b2075ac51944ca2c845b9dfe12129337cee7abe15ec0cd77fc3576640ee889 zip:ref_tmr_flatplate/grids/flatplategrids-grids.zip:flatplate_clust2.p2dfmt.gz
ref_tmr_flatplate/sa/cf_convergence.dat 653 966a9f9c8036c3c6d8a1f2c4f1744b6a79f395f5986c8a2b37941803faf67695 $PLATE/SA/cf_convergence.dat
ref_tmr_flatplate/sa/drag_convergence.dat 591 c665787fdcd2257da8552973fe373e2f037e055d39e0d148c21f473d5a46bc39 $PLATE/SA/drag_convergence.dat
ref_tmr_flatplate/sa/flatplate_u+y+.dat 23881 acac7c1a7038a385b9032f79e0bf72e1d8f43f04e95477bcf995f44494c3715f $PLATE/SA/flatplate_u+y+.dat
ref_tmr_flatplate/sa/mut_0.97.dat 37737 939e494d5f9e1c19705849971c59d218b4ee3fb57497a0101136a8cb9a5846fb $PLATE/SA/mut_0.97.dat
ref_tmr_flatplate/sa/cf_plate.dat 43857 f2995d18cb4f5d603f63ecfe609044844ef45fb3af3a7373923048eb3d364577 $PLATE/SA/cf_plate.dat
EOF
}

sha() { if command -v sha256sum > /dev/null; then sha256sum < "$1"; else shasum -a 256 < "$1"; fi | cut -d ' ' -f 1; }
size() { wc -c < "$1" | tr -d ' '; }

if [ $check = 0 ]; then
  for t in curl unzip; do command -v "$t" > /dev/null || { echo "fetch_nasa: $t is not installed" >&2; exit 1; }; done
fi
ok=0; new=0; bad=0
while read -r file bytes want from; do
  f="$DIR/$file"
  if [ -e "$f" ]; then
    if [ "$(sha "$f")" = "$want" ]; then echo "ok       $file"; ok=$((ok + 1))
    else echo "DIFFERS  $file: $(size "$f") bytes, expected $bytes; not the file that this project used. It is left as it is. Delete it to fetch it again"; bad=$((bad + 1)); fi
    continue
  fi
  if [ $check = 1 ]; then echo "MISSING  $file"; bad=$((bad + 1)); continue; fi
  mkdir -p "$(dirname "$f")" || exit 1
  part="$f.part"
  case "$from" in
    zip:*) # by the full name in the archive, because "*" does not match "/" in every build of unzip
      from="${from#zip:}"; zip="$DIR/${from%%:*}"
      unzip -p "$zip" "$(unzip -Z1 "$zip" | grep -F "/${from#*:}")" > "$part"; rc=$?; from="to be unpacked from ${from%%:*}" ;;
    *) curl --fail --location --proto '=https' --silent --show-error --retry 2 --connect-timeout 20 --output "$part" "$from"; rc=$? ;;
  esac
  if [ $rc != 0 ]; then echo "FAILED   $file: exit code $rc, $from"
  elif [ "$(sha "$part")" != "$want" ]; then echo "REFUSED  $file: got $(size "$part") bytes, expected $bytes with sha256 $want. Not kept. $from"
  elif mv "$part" "$f"; then echo "fetched  $file"; new=$((new + 1)); continue; fi
  rm -f "$part"; bad=$((bad + 1))
done < <(list)

echo "$((ok + new)) of $((ok + new + bad)) files are there and right, $new of them fetched now, $bad missing or different. Folder: $DIR"
[ $bad = 0 ]

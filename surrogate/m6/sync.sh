#!/usr/bin/env bash
# Laptop side, from the project folder. The machines cannot reach each other, so the laptop carries the files.
#   bash surrogate/m6/sync.sh in      code and tables to machine 1; finished g2 cases of machine 2 to machine 1
#   bash surrogate/m6/sync.sh hidden  finished hidden runs of machine 2 to ~/m6/bench/hidden/from_m2 on machine 1
#   bash surrogate/m6/sync.sh out     results, tables, figures, cards, dataset and app files from machine 1 to the laptop
# in: only files of this track are pushed; shared code that differs on machine 1 is named. Nothing is pushed if the campaign table has
# hidden rows; they belong in ~/m6/bench/hidden only. Run folders are only read. Cases go to
# ~/m6/runs/sur_m6/from_m2/<case_id>/ with what own_dataset.py needs: conditions, summary, history, start record, last wing surface,
# number of solver starts. _grid/ gets the summaries of the grid study for the cards.
# hidden: one stream from machine to machine. Nothing is stored on the laptop, only the number of runs is printed, messages of the tools
# are dropped. SOURCE and TARGET folders and M2 (env file of the sending machine) can be set to try it on made-up runs.
# out: nothing of ~/m6/bench/hidden is ever copied.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
case "${1:-}" in
in)
  if grep -q ',hidden,' campaign/cases.csv; then echo "campaign/cases.csv has hidden rows. Take them out first; nothing was pushed."; exit 1; fi
  tools/vm push src/m6sur/own_dataset.py m6/repo/src/m6sur
  tar -C surrogate/m6 --anchored --exclude=./LOCK.json --exclude=./results.json --exclude=./MODEL_CARD.md --exclude=./tables --exclude=./figures -czf - . |
    tools/vm run 'mkdir -p ~/m6/repo/surrogate/m6 && tar -C ~/m6/repo/surrogate/m6 -xzf -'      # results live on machine 1 and are never pushed back
  for f in campaign/design_train.csv campaign/cases.csv data/exp/agard_ar138_m6.csv; do tools/vm push $f m6/runs/sur_m6/inputs; done
  tools/vm run 'mkdir -p ~/m6/repo/report/validation/tables' && tools/vm push report/validation/tables/v7.csv m6/repo/report/validation/tables      # for the data card
  sha256sum $(find src/m6lab src/m6sur -name '*.py') tools/node_parity.mjs app/js/model.js surrogate/ext_immordino_nf/project_g2.json |
    tools/vm run 'cd ~/m6/repo && sha256sum -c --quiet 2>&1' && echo "the shared code is the same on machine 1" ||
    echo "WARNING: the shared code listed above differs on machine 1. Push it before a real run (it is not pushed from here)."
  pack='set -eu; o=~/m6/runs/sur_m6/to_m1; rm -rf "$o"; mkdir -p "$o/_grid"; cd ~/m6/runs/campaign
  for d in hisa_g2_*_swp hisa_g2_*_tun; do
    [ -f "$d/run_summary.json" ] || continue
    v=$(ls "$d/postProcessing/wingSurface" 2>/dev/null | sort -g | tail -1); mkdir -p "$o/$d"
    if [ -n "$v" ]; then mkdir -p "$o/$d/postProcessing/wingSurface/$v"; cp "$d/postProcessing/wingSurface/$v/wing.vtp" "$o/$d/postProcessing/wingSurface/$v/"; fi
    for f in conditions.json history.csv prelane.json run_summary.json; do [ ! -f "$d/$f" ] || cp "$d/$f" "$o/$d/"; done
    ls "$d" | grep -c "^log\.hisa\." > "$o/$d/solver_starts.txt" || true; echo 2 > "$o/$d/machine.txt"
  done
  for d in hisa_g?_m08400_a0306_nasa hisa_g?_m08395_a0306_tun; do
    [ -f "$d/run_summary.json" ] || continue; mkdir -p "$o/_grid/$d"; cp "$d/conditions.json" "$d/run_summary.json" "$o/_grid/$d/"
  done
  tar -C "$o" -czf - .'
  unpack='set -eu; t=~/m6/runs/sur_m6/from_m2; rm -rf "$t.new"; mkdir -p "$t.new"; tar -C "$t.new" -xzf -; rm -rf "$t.old"; [ ! -d "$t" ] || mv "$t" "$t.old"
  mv "$t.new" "$t"; rm -rf "$t.old"; echo "$(ls "$t" | grep -c ^hisa) finished cases of machine 2 are on machine 1"'
  VM_ENV=env/vm2.env tools/vm run "$pack" | tools/vm run "$unpack" ;;
hidden)
  source=${SOURCE:-m6/bench/hidden/runs} target=${TARGET:-m6/bench/hidden/from_m2}
  pack="exec 2>/dev/null; set -eu; umask 077; s=~/$source"'; o=$(dirname "$s")/to_m1; rm -rf "$o"; mkdir -p "$o"; trap "rm -rf $o" EXIT; cd "$s"
  for d in h[0-9][0-9]; do
    [ -f "$d/run_summary.json" ] || continue
    mkdir -p "$o/$d"; cp "$d/conditions.json" "$d/run_summary.json" "$o/$d/"
    v=$(ls "$d/postProcessing/wingSurface" | sort -g | tail -1); w=postProcessing/wingSurface/$v
    if [ -n "$v" ]; then mkdir -p "$o/$d/$w"; cp "$d/$w/wing.vtp" "$o/$d/$w/"; fi
    ls "$d" | grep -c "^log\.hisa\." > "$o/$d/solver_starts.txt" || true; echo 2 > "$o/$d/machine.txt"
  done
  tar -C "$o" -czf - .'
  unpack="exec 2>/dev/null; set -eu; umask 077; t=~/$target"'; rm -rf "$t.new"; mkdir -p "$t.new"
  tar -C "$t.new" -xzf - || { rm -rf "$t.new"; echo "copy failed, nothing was changed"; exit 1; }
  rm -rf "$t"; mv "$t.new" "$t"; echo "$(ls "$t" | wc -l) finished hidden runs of machine 2 are on machine 1"'
  VM_ENV=${M2:-env/vm2.env} tools/vm run "$pack" | tools/vm run "$unpack" ;;
out)
  mkdir -p data/dataset app/data_m6
  new=surrogate/m6/.new; rm -rf $new; mkdir $new
  tools/vm run 'cd ~/m6/repo/surrogate/m6 && tar -czf - results.json LOCK.json MODEL_CARD.md tables figures' | tar -C $new -xzf -
  rm -rf surrogate/m6/tables surrogate/m6/figures; cp -r $new/. surrogate/m6/; rm -rf $new
  tools/vm run 'cd ~/m6/data/dataset && tar -czf - .' | tar -C data/dataset -xzf -
  tools/vm run 'cd ~/m6/repo/app/data_m6 && tar -czf - .' | tar -C app/data_m6 -xzf - ;;
*) grep '^#' "$0" | sed 1d; exit 2 ;;
esac

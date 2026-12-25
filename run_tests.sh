#!/usr/bin/env bash
# Every test that needs no solver and no private file. The suites run side by side: about two and a half minutes on four cores, six on one.
set -u
cd "$(dirname "${BASH_SOURCE[0]}")"
export PYTHONPATH="$PWD/src" MPLBACKEND=Agg OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
logs=$(mktemp -d); trap 'rm -r "$logs"' EXIT
names=(); pids=()
suite() { names+=("$*"); "$@" > "$logs/${#names[@]}" 2>&1 & pids+=($!); }
for t in tests analysis/validation/tests analysis/flow/tests bench/common/tests bench/harness/tests campaign/test_runner.py; do
  suite python3 -m pytest -p no:cacheprovider "$t"          # -q stands in pyproject.toml; twice would hide the counts
done
suite node app/dev/test.mjs real
fail=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then r=passed; else r=FAILED; fail=1; fi
  echo "== $r: ${names[$i]}"
  if [ $r = passed ]; then tail -n 1 "$logs/$((i + 1))"; else cat "$logs/$((i + 1))"; fi
done
[ "$fail" = 0 ] && echo "all tests passed" || echo "some tests FAILED"
exit "$fail"

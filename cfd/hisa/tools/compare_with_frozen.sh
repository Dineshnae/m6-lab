#!/usr/bin/env bash
# Does this copy of cfd/hisa still write the same cases as the frozen production copy? (NOTES.md section 6)
#   tools/vm run 'bash ~/m6/repo/cfd/hisa/tools/compare_with_frozen.sh'        machine 1, a few seconds, no solver
# Writes only to a temporary folder. Steps: fingerprint of the frozen copy; list of differing files; the same cold, cap-50,
# warm and mapped case made by both copies and compared file by file; schemes of the production runs against this copy.
set -u
export PYTHONDONTWRITEBYTECODE=1
F=~/m6/frozen/hisa_v1; P="$(cd "$(dirname "$0")/.." && pwd)"; D=~/m6/runs/dev_hisa; C=hisa_g1_m08400_a0306_nasa
T=$(mktemp -d /tmp/hisa_compare.XXXX); trap 'rm -rf "$T"' EXIT
echo "frozen copy: $(cd $F && find . -type f | sort | xargs sha256sum | sha256sum | cut -c1-64)"
diff -rq -x __pycache__ $F "$P" | sed "s,$HOME,~,g"

A=(--grid g1 --mach 0.84 --alpha 3.06 --re 14.6e6 --re-length root --tag nasa --cores 4)
for w in frozen project; do
  [ $w = frozen ] && H=$F || H=$P
  python3 "$H/make_case.py" "${A[@]}" --out $T/$w/cold > /dev/null
  python3 "$H/make_case.py" "${A[@]}" --cfl-init 1.0 --cfl-max 50 --out $T/$w/cap50 > /dev/null
  python3 "$H/make_case.py" "${A[@]}" --start warm --from $D/${C}_base --out $T/$w/warm > /dev/null
  python3 "$H/make_case.py" "${A[@]}" --start mapped --from $D/${C}_base --out $T/$w/mapped > /dev/null
done
python3 - $T $C <<'PY'
import json, os, sys
T, C = sys.argv[1:]
def files(d):
    return sorted(os.path.relpath(os.path.join(r, n), d) for r, _, ns in os.walk(d) for n in ns)
read = lambda *p: open(os.path.join(*p), "rb").read()
def record(*p):
    d = json.loads(read(*p))
    for k in ("command", "created_utc"):
        d["provenance"].pop(k)
    return d
for kind in ("cold", "cap50", "warm", "mapped"):
    a, b = (os.path.join(T, w, kind, C) for w in ("frozen", "project"))
    fa, fb = files(a), files(b)
    diff = [f for f in fa if f != "conditions.json" and f in fb and read(a, f) != read(b, f)]
    print(f"{kind}: {len(fa)} files, same list: {fa == fb}, different: {len(diff)} {' '.join(diff)}; "
          f"conditions.json apart from command and time equal: {record(a, 'conditions.json') == record(b, 'conditions.json')}")
    for f in diff:
        x, y = read(a, f), read(b, f)
        print(f"   {f}: everything before boundaryField equal: {x[:x.rindex(b'boundaryField')] == y[:y.rindex(b'boundaryField')]}")
PY
for g in g1 g2 g3 g4; do for f in fvSchemes fvSolution; do
  d=$(diff -w $T/project/cold/$C/system/$f $D/scheme_inputs/hisa_${g}_m08400_a0306_nasa/system/$f | grep '^>' | sed 's,//.*,,' | tr -s ' ' | tr '\n' ' ')
  echo "production $g $f against this copy: ${d:-equal}"
done; done

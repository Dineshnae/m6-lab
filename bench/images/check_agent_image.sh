#!/usr/bin/env bash
# Acceptance check of the agent image. M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# Everything runs as the user "agent" with no network, 2 CPUs and 4 GB. Takes about a minute. Exit code 0 = all passed.
set -uo pipefail
IMG="${1:-m6bench/openfoam-hisa:2606}"
C="$(docker run -d --init --network none --cpus 2 --memory 4g "$IMG")" || exit 1
trap 'docker rm -f "$C" > /dev/null' EXIT
bad=0
t() { # t <name> <shell...> -- <command>: passes when the command returns 0
  local name="$1"; shift; local sh=(); while [ "$1" != -- ]; do sh+=("$1"); shift; done; shift
  if out="$(docker exec -u agent "$C" "${sh[@]}" "$1" 2>&1)"; then echo "PASS $name"; else echo "FAIL $name"; bad=1; fi
  printf '%s\n' "$out" | tail -n "${N:-4}" | cut -c1-200 | sed 's/^/     /'
}
t "user, home and working directory" bash -c -- 'id; [ "$(id -un)" = agent ] && [ "$HOME" = /app ] && [ "$PWD" = /app ]'
t "hisa -help (login shell)" bash -lc -- 'hisa -help | head -3; hisa -help > /dev/null'
t "hisa -help (plain bash -c)" bash -c -- 'which hisa blockMesh python3; hisa -help > /dev/null'
N=6 t "HiSA commit and OpenFOAM version" bash -lc -- 'cat /opt/hisa/COMMIT; foamVersion 2>/dev/null; echo $WM_PROJECT_VERSION; dpkg-query -W openfoam2606'
# The example is a boundary-layer mesh: checkMesh reports its high aspect ratio, identically on the VM installation.
N=5 t "HiSA example flatPlate: mesh step, checkMesh" bash -lc -- \
  'cp -r /opt/hisa/examples/flatPlate . && cd flatPlate && ./setupMesh > /dev/null && cd mesh && checkMesh > log.check; grep -E "  cells:|\*\*\*|Failed" log.check; \
   grep -q "cells: *8000" log.check && [ "$(grep -c "\*\*\*" log.check)" = 1 ] && grep -q "\*\*\*High aspect ratio cells found, Max aspect ratio: 1675.4, number of cells 45" log.check'
N=6 t "HiSA example forwardStep: mesh, decompose, hisa on 2 ranks for 40 s at most" bash -lc -- \
  'cp -r /opt/hisa/examples/forwardStep . && cd forwardStep/simulation && blockMesh -dict system/blockMeshDict > log.mesh \
   && cp -r 0.org 0 && foamDictionary -entry numberOfSubdomains -set 2 system/decomposeParDict > /dev/null \
   && decomposePar > log.dec && { timeout 40 mpirun -n 2 hisa -parallel > log.hisa 2>&1; rc=$?; grep -c "^Time = \|^pseudoTime\|Pseudotime" log.hisa; tail -3 log.hisa; ! grep -q "FOAM FATAL\|rror" log.hisa && { [ $rc = 0 ] || [ $rc = 124 ]; }; }'
t "Python packages" bash -lc -- \
  'python3 -c "import sys, numpy, scipy, pandas, matplotlib, scipy.optimize, matplotlib.pyplot as p; p.plot([1,2]); p.savefig(\"/tmp/a.png\"); print(sys.version.split()[0], sys.executable, numpy.__version__, scipy.__version__, pandas.__version__, matplotlib.__version__)"'
t "run-time compiled OpenFOAM entry (#calc)" bash -lc -- \
  'mkdir -p /tmp/c && cd /tmp/c && printf "FoamFile{version 2.0;format ascii;class dictionary;object d;}\na 3;\nb #calc \"\$a*2\";\n" > d && foamDictionary -expand -entry b d'
t "no SU2, no network interface" bash -lc -- \
  '! which SU2_CFD && [ "$(tail -n +3 /proc/net/dev | cut -d: -f1 | xargs)" = lo ] && echo "interfaces: lo"'
t "cannot write outside /app and /tmp" bash -c -- \
  'w=$(find / -xdev \( -path /proc -o -path /sys -o -path /app -o -path /tmp -o -path /dev \) -prune -o ! -type l -writable -print 2>/dev/null | head); echo "writable elsewhere: [${w}]"; [ -z "$w" ] && ! touch /opt/x 2>/dev/null && ! touch /app/input/x 2>/dev/null && touch /app/output/x /tmp/x'
N=20 t "setuid programs (information only)" bash -c -- 'find / -xdev -perm /6000 -type f 2>/dev/null | xargs; echo "nproc $(nproc), cpu.max $(cat /sys/fs/cgroup/cpu.max)"; df -m /dev/shm | tail -1'
docker image inspect -f 'image {{index .RepoTags 0}} id {{.Id}} compressed bytes {{.Size}}' "$IMG"
docker images --format 'disk usage {{.Size}}' "$IMG"
exit $bad

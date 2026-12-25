#!/usr/bin/env bash
# What does "no network" let through? Evidence for bench/HARBOR_NOTES.md section 4. Linux machine with Docker and sudo.
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
#   egress_experiments.sh [host] [public] [stock] [offline] [trialctl]        default: all
# host      net_probe.py on the machine itself: shows that every test can succeed
# public    Harbor with network_mode "public": shows that the probe and the capture work from inside a container
# stock     Harbor's own "no-network" (sidecar). Needs M6_THIRD_PARTY_IMAGES=approved, like harbor_experiments.sh
# offline   Harbor with m6_offline_env.py; trialctl: our trial runner with a copy of its self-test task
# In every case but `host` the probe runs as the agent and in the verifier. Meanwhile tcpdump on the machine records all packets
# from or to the probed addresses, so "nothing left the container" is measured from outside and not only seen by the probe.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$HERE/../.." && pwd)"
EXP="${EXP:-$HOME/m6/bench/infra/exp}"; OUT="$EXP/egress"; HARBOR="${HARBOR:-$HOME/m6/bench/infra/venv_harbor/bin/harbor}"
export HARBOR_TELEMETRY=0 PYTHONPATH="$HERE" COLUMNS=160
ADDR=(1.1.1.1 9.9.9.9 192.0.2.1 2606:4700:4700::1111)
rm -rf "$OUT"; mkdir -p "$OUT" "$EXP/tasks" "$EXP/jobs"

capture() {
  local f="host ${ADDR[0]}"; for a in "${ADDR[@]:1}"; do f="$f or host $a"; done
  sudo -n tcpdump -i any -n -U -Z root -w "$OUT/$1.pcap" "$f" 2> "$OUT/$1.tcpdump" & sleep 2
}
packets() { # packets that the machine's own network stack saw, by interface; the container's private interfaces are not among them
  sleep 1; sudo -n pkill -INT -f -- "-w $OUT/$1.pcap"; sleep 1
  echo "  -- packets seen on the machine during $1"
  for a in "${ADDR[@]}"; do
    printf '     %-22s ' "$a"
    sudo -n tcpdump -n -r "$OUT/$1.pcap" "host $a" 2> /dev/null | awk '{ i=$2; sub(/^veth.*/,"veth",i); sub(/^br-.*/,"bridge",i); c[i" "$3]++; n++ }
      END { printf "%d", n; for (k in c) printf "  %s %d", k, c[k]; print "" }'
  done
  sudo -n rm -f "$OUT/$1.pcap"
}
sidecars() { # policy, rules and log of every Harbor sidecar that starts, until $OUT/$1.stop exists
  local c
  while [ ! -e "$OUT/$1.stop" ]; do
    for c in $(docker ps -q --filter name=egress-control-sidecar); do
      [ -e "$OUT/$1.$c.rules" ] && continue
      docker exec "$c" test -f /tmp/harbor-docker-egress-control-sidecar.ready 2> /dev/null || continue
      { docker inspect -f '{{.Name}} image {{.Config.Image}}' "$c"; docker exec "$c" network-policy show; docker exec "$c" network-policy rules; } > "$OUT/$1.$c.rules" 2>&1
      docker logs -f "$c" > "$OUT/$1.$c.log" 2>&1 &
    done
    sleep 0.3
  done
}
harbor_case() { # harbor_case <name> [harbor options]
  local n="$1" T="$EXP/tasks/egress_$1"; shift
  rm -rf "$T" "$EXP/jobs/egress_$n"; cp -r "$REPO/bench/harness/toy_task" "$T"
  [ "$n" = public ] && sed -i 's/"no-network"/"public"/' "$T/task.toml"
  cp "$HERE/net_probe.py" "$T/solution/"; cp "$HERE/net_probe.py" "$T/tests/"
  sed -i '2a python3 /solution/net_probe.py' "$T/solution/solve.sh"; sed -i '2a python3 /tests/net_probe.py' "$T/tests/test.sh"
  capture "$n"; sidecars "$n" & local w=$!
  echo "\$ harbor run -p ${T/#$HOME/\~} -a oracle -n 1 --job-name egress_$n $*"
  "$HARBOR" run -p "$T" -a oracle -n 1 -q -y --job-name "egress_$n" -o "$EXP/jobs" "$@" > "$EXP/jobs/egress_$n.out" 2>&1; echo "  exit $?"
  touch "$OUT/$n.stop"; wait "$w"
  grep -h '"reward"' "$EXP"/jobs/egress_"$n"/*/verifier/reward.json | sed 's/^/  reward.json /'
  echo "  -- agent container"; sed 's/^/     /' "$EXP"/jobs/egress_"$n"/*/agent/oracle.txt
  echo "  -- verifier container"; sed 's/^/     /' "$EXP"/jobs/egress_"$n"/*/verifier/test-stdout.txt
  packets "$n"
  for f in "$OUT/$n".*.rules; do [ -e "$f" ] && { echo "  -- sidecar ${f##*/}"; sed 's/^/     /' "$f"; echo "  -- its log"; tail -n 60 "${f%.rules}.log" | cut -c1-420 | sed 's/^/     /'; }; done
}

case_host() { capture host; python3 "$HERE/net_probe.py" | sed 's/^/     /'; packets host; }
case_public() { harbor_case public; }
case_offline() { harbor_case offline -e m6_offline_env:OfflineDockerEnvironment; }
case_stock() {
  [ "${M6_THIRD_PARTY_IMAGES:-}" = approved ] || { echo "  refused: needs alpine and gogost/gost, see harbor_experiments.sh"; return 1; }
  harbor_case stock
}
case_trialctl() {
  local id=benchv-net__probe__01 root="$EXP/trial_tasks" ctl="python3 $HOME/m6/bench/harness/trialctl" d="$HOME/m6/bench/trials"
  rm -rf "$root"; mkdir -p "$root"; cp -r "$REPO/bench/harness/selftest_task" "$root/benchv-net"
  cp "$HERE/net_probe.py" "$root/benchv-net/tests/"; sed -i '2a python3 /tests/net_probe.py' "$root/benchv-net/tests/test.sh"
  export BENCH_TASK_ROOTS="$root"
  $ctl clean "$id" --force --discard > /dev/null; capture trialctl
  echo "  -- agent container"
  { echo "cat > /app/p.py <<'PROBE'"; cat "$HERE/net_probe.py"; echo PROBE; echo "python3 /app/p.py"; } | $ctl exec "$id" --autostart | sed 's/^/     /'
  echo 'echo "{\"sum\": 0, \"mean\": 0}" > /app/output/sum.json' | $ctl exec "$id" > /dev/null; $ctl submit "$id" > /dev/null
  for _ in $(seq 60); do grep -q '"state": "done"' "$d/$id/trial.json" && break; sleep 2; done
  echo "  -- verifier container"; sed 's/^/     /' "$d/$id/verifier_01/verifier.log"
  packets trialctl; $ctl clean "$id" --discard > /dev/null
}

for c in ${@:-host public stock offline trialctl}; do echo "##### $c $(date -u +%FT%TZ)"; "case_$c"; done
echo "containers left: $(docker ps -aq --filter name=egress | wc -l); networks left: $(docker network ls -q --filter name=egress | wc -l)"

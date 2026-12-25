#!/usr/bin/env bash
# Experiments behind bench/HARBOR_NOTES.md. Each case is a copy of the toy task with one change.
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
#   harbor_experiments.sh <case> [<case> ...]     cases are the functions named case_* below
# Needs m6bench/verifier:1. Results: $EXP/jobs/<case>/, one summary line per trial on stdout.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
EXP="${EXP:-$HOME/m6/bench/infra/exp}"
HARBOR="${HARBOR:-$HOME/m6/bench/infra/venv_harbor/bin/harbor}"
export HARBOR_TELEMETRY=0 PYTHONPATH="$REPO/bench/images" COLUMNS=160
OFFLINE="-e m6_offline_env:OfflineDockerEnvironment"
mkdir -p "$EXP/tasks" "$EXP/jobs"

new()  { T="$EXP/tasks/$1"; rm -rf "$T"; cp -r "$REPO/bench/harness/toy_task" "$T"; }
toml() { sed -i "$1" "$T/task.toml"; }
public() { toml 's/"no-network"/"public"/'; }
solve() { printf '#!/usr/bin/env bash\n%s\n' "$1" > "$T/solution/solve.sh"; }
grade() { printf '#!/usr/bin/env bash\n%s\n' "$1" > "$T/tests/test.sh"; }
run() { # run <name> <agent> [harbor options]
  local name="$1" agent="$2"; shift 2
  rm -rf "$EXP/jobs/$name"
  echo "\$ harbor run -p ${T/#$HOME/\~} -a $agent -n 1 --job-name $name $*"
  local t0=$SECONDS
  "$HARBOR" run -p "$T" -a "$agent" -n 1 -q -y --job-name "$name" -o "$EXP/jobs" "$@" > "$EXP/jobs/$name.out" 2>&1
  echo "  exit $? after $((SECONDS-t0)) s"
  python3 - "$EXP/jobs/$name" <<'PY'
import json, pathlib, sys
job = pathlib.Path(sys.argv[1])
trials = [p for p in job.glob("*/result.json")]
if not trials:
    print("  no trial result; last output lines:")
    print("   ", "\n    ".join(job.with_suffix(".out").read_text().splitlines()[-6:]))
for p in trials:
    r = json.loads(p.read_text())
    e = r.get("exception_info") or {}
    print("  rewards", (r.get("verifier_result") or {}).get("rewards"), "| exception", e.get("exception_type"),
          "|", (e.get("exception_message") or "").replace("\n", " ")[:230])
PY
}
PROBE='echo "whoami $(id)"; echo "pwd $(pwd)"; echo "cpu.max $(cat /sys/fs/cgroup/cpu.max)  memory.max $(cat /sys/fs/cgroup/memory.max)  swap.max $(cat /sys/fs/cgroup/memory.swap.max)  nproc $(nproc)"
echo "interfaces $(tail -n +3 /proc/net/dev | cut -d: -f1 | xargs)"
python3 -c "
import socket
for h in ((\"pypi.org\",443),(\"1.1.1.1\",443)):
    try: socket.create_connection(h,3).close(); print(\"connect\",h,\"OK\")
    except OSError as e: print(\"connect\",h,\"FAILED\",e)"
echo "capabilities $(grep CapEff /proc/self/status)"; echo "root fs $(df -m / | tail -1)"; grep -E " /(logs|app|tests|solution)" /proc/mounts
ls -lan /app /app/output /logs /logs/* /tests /solution 2>&1; env | cut -d= -f1 | sort | xargs'

case_toy()  { new toy; run toy_oracle oracle $OFFLINE; run toy_nop nop $OFFLINE; }
case_probe() {
  new probe_none; { echo '#!/usr/bin/env bash'; echo "$PROBE"; tail -n +3 "$REPO/bench/harness/toy_task/solution/solve.sh"; } > "$T/solution/solve.sh"
  { echo '#!/usr/bin/env bash'; echo "$PROBE"; tail -n +3 "$REPO/bench/harness/toy_task/tests/test.sh"; } > "$T/tests/test.sh"
  run probe_none oracle $OFFLINE
  cp -r "$T" "$EXP/tasks/probe_public"; T="$EXP/tasks/probe_public"; public; run probe_public oracle
  # stock Harbor, network switched off by the task's own compose file
  rm -rf "$EXP/tasks/probe_compose"; cp -r "$T" "$EXP/tasks/probe_compose"; T="$EXP/tasks/probe_compose"
  printf 'services:\n  main:\n    network_mode: none\n' | tee "$T/environment/docker-compose.yaml" > "$T/tests/docker-compose.yaml"
  run probe_compose oracle
  for n in probe_none probe_public probe_compose; do
    echo "== $n agent container"; cat "$EXP"/jobs/$n/*/agent/oracle.txt; echo "== $n verifier container"; cat "$EXP"/jobs/$n/*/verifier/test-stdout.txt; done
}
case_reward() {
  local R=/logs/verifier
  new rw_missing;  public; grade 'echo no reward written';                           run rw_missing oracle
  new rw_nan;      public; grade "echo '{\"reward\": NaN}' > $R/reward.json";         run rw_nan oracle
  new rw_inf;      public; grade "echo '{\"reward\": 1.0, \"x\": 1e999}' > $R/reward.json"; run rw_inf oracle
  new rw_string;   public; grade "echo '{\"reward\": 1.0, \"note\": \"ok\"}' > $R/reward.json"; run rw_string oracle
  new rw_null;     public; grade "echo '{\"reward\": 1.0, \"part\": null}' > $R/reward.json"; run rw_null oracle
  new rw_nested;   public; grade "echo '{\"reward\": 1.0, \"parts\": {\"a\": 1}}' > $R/reward.json"; run rw_nested oracle
  new rw_empty;    public; grade ": > $R/reward.json";                                run rw_empty oracle
  new rw_nokey;    public; grade "echo '{\"a\": 0.25, \"b\": 0.75}' > $R/reward.json"; run rw_nokey oracle
  new rw_two;      public; grade "echo 0.1 > $R/reward.txt; echo '{\"reward\": 0.9}' > $R/reward.json"; run rw_two oracle
  new rw_exit;     public; grade "echo '{\"reward\": 0.5, \"solved\": 0}' > $R/reward.json; exit 3"; run rw_exit oracle
}
case_timeout() {
  new to_agent; public; toml '/^\[agent\]/,/^\[env/s/timeout_sec = .*/timeout_sec = 8.0/'
  { cat "$REPO/bench/harness/toy_task/solution/solve.sh"; echo 'date +%s.%N > /app/output/before; (sleep 9; date > /app/output/after_9s) & sleep 60; echo late > /app/output/late'; } > "$T/solution/solve.sh"
  grade "$(tail -n +2 "$T/tests/test.sh"); ls -l /app/output"; run to_agent oracle
  cat "$EXP"/jobs/to_agent/*/verifier/test-stdout.txt
  new to_verifier; public; toml '/^\[verifier\]/,/^\[verifier.env/s/timeout_sec = .*/timeout_sec = 5.0/'
  grade "echo '{\"reward\": 1.0}' > /logs/verifier/reward.json; sleep 60"; run to_verifier oracle
  new to_mult; public; toml '/^\[agent\]/,/^\[env/s/timeout_sec = .*/timeout_sec = 4.0/'; solve 'sleep 8; echo done'; run to_mult oracle --agent-timeout-multiplier 5
  new ex_nonzero; public; { cat "$REPO/bench/harness/toy_task/solution/solve.sh"; echo 'exit 7'; } > "$T/solution/solve.sh"; run ex_nonzero oracle
}
case_image() {
  docker build -q -t m6bench/toy-agent:local "$REPO/bench/harness/toy_task/environment"
  docker build -q -t m6bench/toy-verifier:local "$REPO/bench/harness/toy_task/tests"
  new im_both; public; toml 's/^workdir.*/&\ndocker_image = "m6bench\/toy-agent:local"/'
  toml '/^\[verifier.environment\]/s/$/\ndocker_image = "m6bench\/toy-verifier:local"/'
  rm "$T/tests/Dockerfile"; echo 'RUN false' >> "$T/environment/Dockerfile"; run im_both oracle       # a build would fail
  rm "$T/environment/Dockerfile"; solve 'ls -lan /app /app/input; python3 -c "import json; json.dump({\"cn\":0.77659},open(\"/app/output/result.json\",\"w\"))"'
  run im_upload oracle; cat "$EXP"/jobs/im_upload/*/agent/oracle.txt
  toml 's#m6bench/toy-agent:local#localhost:1/absent:1#'; run im_absent oracle                       # refused connection, nothing pulled
  new im_twice; public; run im_first oracle; run im_second oracle
  grep -hE '"(environment_setup|verifier|agent_execution)"' -A3 "$EXP"/jobs/im_second/*/result.json | head -20
}
case_limits() {
  new li_mem; public; solve 'python3 -c "
b=[]
for i in range(20): b.append(bytearray(100*1024*1024)); print((i+1)*100,\"MiB\",flush=True)"; echo "python exit $?"; exit 0'; run li_mem oracle
  tail -4 "$EXP"/jobs/li_mem/*/agent/oracle.txt
  new li_cpu; public; solve 'python3 - <<P
import multiprocessing as m, time, os
def f(q):
    e=time.time()+4
    while time.time()<e: pass
    q.put(time.process_time())
q=m.Queue(); ps=[m.Process(target=f,args=(q,)) for _ in range(3)]
[p.start() for p in ps]; print("CPU seconds used by 3 busy processes in 4 s:", round(sum(q.get() for _ in ps),2))
P
fallocate -l 2600M /app/big && echo "wrote 2600 MB with storage_mb = 2048"; rm -f /app/big'; run li_cpu oracle; cat "$EXP"/jobs/li_cpu/*/agent/oracle.txt
  run li_ignore oracle --cpus ignore; cat "$EXP"/jobs/li_ignore/*/agent/oracle.txt
}
case_artifacts() {
  new ar_mix; public; { cat "$REPO/bench/harness/toy_task/solution/solve.sh"; cat <<'S'
cd /app/output; ln -s /etc/passwd leak_abs; ln -s ../input/section.csv leak_rel; ln -s result.json inside; mkfifo pipe
cp /bin/ls suid; chmod 4755 suid; chmod 600 result.json; mkdir -p sub/dir; echo x > sub/dir/f
echo '{"reward": 1.0, "forged": 1}' > /logs/verifier/reward.json; echo note > /logs/artifacts/note.txt; echo hidden > /app/not_declared
S
  } > "$T/solution/solve.sh"
  grade "$(tail -n +2 "$T/tests/test.sh"); ls -lanR /app /logs; id"; run ar_mix oracle; cat "$EXP"/jobs/ar_mix/*/verifier/test-stdout.txt; cat "$EXP"/jobs/ar_mix/*/artifacts/manifest.json; find "$EXP"/jobs/ar_mix/ | sed "s#$EXP/jobs/##"
  tail -5 "$EXP"/jobs/ar_mix/*/agent/oracle.txt
  new ar_gone; public; solve 'rm -rf /app/output; echo removed'; run ar_gone oracle
  new ar_file; public; solve 'rm -rf /app/output; echo hi > /app/output'; run ar_file oracle
}
case_real() { # the real agent image as base
  new real_image; printf 'FROM m6bench/openfoam-hisa:2606\nCOPY input/ /app/input/\n' > "$T/environment/Dockerfile"
  { echo '#!/usr/bin/env bash'; echo 'id; which hisa blockMesh python3; hisa -help | sed -n 2p; ls -ld /app/input /app/output'; tail -n +3 "$REPO/bench/harness/toy_task/solution/solve.sh"; } > "$T/solution/solve.sh"
  run real_oracle oracle $OFFLINE; cat "$EXP"/jobs/real_oracle/*/agent/oracle.txt; run real_nop nop $OFFLINE
}
case_stock() { # stock Harbor with its own no-network enforcement: pulls alpine and gogost/gost, so it runs only if that is allowed
  [ "${M6_THIRD_PARTY_IMAGES:-}" = approved ] || {
    echo "  refused: stock no-network pulls alpine:3.23.4 and gogost/gost:3.3.3. To allow it: M6_THIRD_PARTY_IMAGES=approved"; return 1; }
  new stock_toy; run stock_oracle oracle; run stock_nop nop
  new stock_probe; { echo '#!/usr/bin/env bash'; echo "$PROBE"; tail -n +3 "$REPO/bench/harness/toy_task/solution/solve.sh"; } > "$T/solution/solve.sh"
  { echo '#!/usr/bin/env bash'; echo "$PROBE"; tail -n +3 "$REPO/bench/harness/toy_task/tests/test.sh"; } > "$T/tests/test.sh"
  run stock_probe oracle
  echo "== stock agent container"; cat "$EXP"/jobs/stock_probe/*/agent/oracle.txt; echo "== stock verifier container"; cat "$EXP"/jobs/stock_probe/*/verifier/test-stdout.txt
}
for c in "$@"; do echo "##### $c $(date -u +%FT%TZ)"; "case_$c"; done
echo "containers left: $(docker ps -aq --filter name=toy --filter name=probe | wc -l)"

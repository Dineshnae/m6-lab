#!/usr/bin/env bash
# End-to-end tests of the trial runner, from the laptop, with the self-test task. About 5 minutes.
# Run from the project folder: bash bench/harness/tests/e2e.sh        (FULL_CUT=1 adds the real 600 s cut)
# Trials are called selftest__e2e-*__01; existing ones are moved to trials/_discarded/ first.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
CTL='python3 ~/m6/bench/harness/trialctl'
pass=0; fail=0
ok() { if [ "$2" = 0 ]; then pass=$((pass+1)); echo "PASS  $1"; else fail=$((fail+1)); echo "FAIL  $1"; printf '%s\n' "${out:-}" | head -c 1500 | sed 's/^/      /'; fi; }
has() { [[ "$out" == *"$2"* ]]; ok "$1" $?; }
hasnt() { [[ "$out" != *"$2"* ]]; ok "$1" $?; }
ctl() { tools/vm run "${2:-} $CTL $1"; }
b() { tools/benchexec "$@"; }
for t in a b cut end auto disk path deep nowatch; do ctl "clean selftest__e2e-${t}__01 --force --discard" >/dev/null; done
A=selftest__e2e-a__01; B=selftest__e2e-b__01

echo "== normal run"
out=$(b $A 'id -u; cat /app/input/numbers.txt | wc -l; pwd'); has "first use starts the trial" "exit=0"; has "agent is uid 1000 in /app" $'1000\n5\n/app'
out=$(b $A 'exit 7'); has "exit code is reported" "exit=7"
out=$(b $A 'ls /nonexistent'); has "stderr is returned" "No such file"
out=$(b $A 'touch /app/input/x'); has "input is read-only" "Read-only file system"
out=$(b $A 'grep -E "CapEff|NoNewPrivs" /proc/self/status; ls /var/run/docker.sock /home 2>&1'); has "no capabilities" $'CapEff:\t0000000000000000'; has "no docker socket" "docker.sock': No such file"
out=$(b $A "grep -E '^/dev/(loop|root|nvme|xvd|sd)' /proc/mounts | cut -d' ' -f2 | sort | tr '\n' ' '"); has "own disk and input are the only mounts" "/app /app/input /etc/hostname /etc/hosts /etc/resolv.conf /tmp /usr/sbin/docker-init /var/tmp"
out=$(b $A 'cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/cpu.max'); has "memory limit" "536870912"; has "CPU limit" "100000 100000"
out=$(b $A 'python3 -c "x=bytearray(700*1024*1024)"'); has "over the memory limit: killed, trial goes on" "memory limit"
out=$(b $A 'sleep 40 & echo started'); has "a background job that holds stdout does not block" "started"
out=$(b $A 'nohup setsid sh -c "sleep 4; echo done > /app/job.txt" > /app/job.log 2>&1 & echo ok'); has "background job starts" "exit=0"
sleep 5; out=$(b $A 'cat /app/job.txt'); has "background job finished after its command returned" "done"

echo "== quoting"
out=$(b $A 'echo "a  $HOME" '"'"'$HOME "x"'"'"' \$X `echo tick` $(echo sub) ; printf "%s|" a\ b "c
d"'); has "quotes, dollars, substitution" 'a  /app $HOME "x" $X tick sub'; has "newline inside quotes" $'a b|c\nd|'
out=$(b $A - <<'BENCH_EOF'
cat > /app/q.py <<'PY'
s = 'single' + "double" + '''tri'ple''' + "\t$HOME `x` \\ %s !" % "é"
print(s)
PY
python3 /app/q.py
BENCH_EOF
); has "here-document with a Python file" $'singledoubletri\'ple\t$HOME `x` \\ é !'
out=$(b $A "$(printf 'cat > /app/r.py <<"PY"\nprint("it'"'"'s $5")\nPY\npython3 /app/r.py\n')"); has "here-document inside an argument" "it's \$5"
out=$(b $A 'echo one' two); has "two arguments are refused" "usage"
out=$(b 'x;id' 'echo'); has "bad trial id is refused" "bad trial id"
out=$(b nosuch__m__01 'ls'); has "unknown task is refused" "unknown task"

echo "== output cap"
out=$(b $A 'seq 1 100000'); has "truncation note" "output truncated"; has "last lines are kept" "100000"
n=$(b $A 'seq 1 100000' | grep -v '^\[benchexec\]' | wc -c); [ "$n" -le 20001 ]; ok "at most 20 kB ($n bytes)" $?
out=$(b $A 'head -c 3000000 /dev/urandom'); has "binary output does no harm" "exit=0"

echo "== two trials, network"
b $A 'echo secret > /tmp/s; echo secret > /app/output/s; sleep 30 & sleep 1' >/dev/null &
sleep 3; out=$(b $B 'ls /tmp /app/output; for p in /proc/[0-9]*; do tr "\0" " " < $p/cmdline; echo; done; hostname'); wait $!
! grep -qx s <<<"$out"; ok "files of the other trial are invisible" $?; hasnt "processes of the other trial are invisible" "sleep 30"
out=$(b $B 'ls /tmp/s /app/output/s'); has "other trial's file does not exist" "exit=2"
out=$(b $B 'cat /proc/net/dev | tail -n +3; python3 -c "
import socket
for a in ((\"1.1.1.1\",53),(\"169.254.169.254\",80),(\"172.17.0.1\",22)):
    try: socket.create_connection(a,3); print(\"CONNECTED\",a)
    except OSError as e: print(a,e)"'); hasnt "no network, host or metadata service" "CONNECTED"; has "unreachable" "Network is unreachable"; hasnt "only the loopback interface" "eth0"

echo "== connection lost during a command"
b $B 'echo begin; sleep 12; echo finished > /app/after.txt; echo end' > /dev/null & J=$!
sleep 4; S=$(ps -ef | awk -v p="$(ps -ef | awk -v j=$J '$3==j && /benchexec/{print $2}' | head -1)" -v j=$J '($3==j || $3==p) && /ssh/{print $2; exit}')
[ -n "$S" ] && kill -9 "$S"; ok "ssh process killed" $?
wait $J; rc=$?; [ $rc = 5 ]; ok "benchexec reports the loss (exit $rc)" $?
out=$(b $B 'ls /app/after.txt; echo reconnected'); has "reconnected at once, same container" "reconnected"
sleep 10; out=$(b $B 'cat /app/after.txt'); has "the command ran to its end" "finished"; has "the agent is told once" "connection was lost"
out=$(b $B 'true'); hasnt "told only once" "connection was lost"

echo "== cut and deadline (short values through the environment)"
C=selftest__e2e-cut__01; ctl "start $C" "BENCH_CUT_S=6" >/dev/null
out=$(b $C 'echo before; (trap "" TERM; sleep 100) & sleep 100; echo never'); has "command is cut" "cut after 6 s"; has "output before the cut is kept" "before"; hasnt "rest did not run" "never"
out=$(b $C 'for p in /proc/[0-9]*; do tr "\0" " " < $p/cmdline; echo; done'); hasnt "nothing of the cut command survives" "sleep 100"
D=selftest__e2e-end__01; ctl "start $D" "BENCH_TIME_LIMIT_S=20" >/dev/null
b $D "echo '{\"sum\": 15.0, \"mean\": 3}' > /app/output/sum.json; nohup setsid sh -c 'while :; do date +%s > /app/output/tick; sleep 1; done' >/dev/null 2>&1 &" >/dev/null
out=$(b $D 'sleep 60; echo never'); hasnt "running command ends at the deadline" "never"; has "no time left" "| 0 s left"
sleep 4; out=$(b $D 'echo hello'); has "refused after the deadline" "refused: the time limit has passed"; hasnt "and not run" "hello"
out=$(b $D --submit); has "late submit takes the state at the deadline" "submitted: 2 files"

E=selftest__e2e-auto__01; ctl "start $E" "BENCH_TIME_LIMIT_S=8 BENCH_AUTO_SUBMIT_S=3" >/dev/null
b $E "echo '{\"sum\": 15.0}' > /app/output/sum.json" >/dev/null

echo "== submit"
out=$(b $A --time); has "remaining time" "s left | trial state: running"
b $A - >/dev/null <<'BENCH_EOF'
rm -f /app/output/s
ln -s /hidden/expected.json /app/output/link.json; mkfifo /app/output/fifo; head -c 3000000 /dev/zero > /app/output/big
python3 -c "
import json
x=[float(l) for l in open('/app/input/numbers.txt')]
json.dump({'sum':sum(x),'mean':sum(x)/len(x)},open('/app/output/sum.json','w'))"
BENCH_EOF
out=$(b $A --submit); has "too large output is refused, trial stays open" "Not submitted"
out=$(b $A 'rm /app/output/big'); has "still open" "exit=0"
out=$(b $A --submit); has "submitted, links and pipes left out" "submitted: 1 files"
out=$(b $A 'ls'); has "refused after submit" "refused: this trial was submitted"
out=$(b $A --submit); has "second submit is harmless" "already submitted"
b $B "echo '{\"sum\": 15.0, \"mean\": 2}' > /app/output/sum.json" >/dev/null; b $B --submit >/dev/null
out=$(ctl "submit $C --by-harness"); has "the harness can close a trial" "submitted: 0 files"
sleep 6
out=$(ctl "status $A"); has "right answer: reward 1" '"reward": 1.0'; has "agent container stopped" '"container": "exited"'
out=$(ctl "status $B"); has "half right: reward 0.5" '"reward": 0.5'
out=$(ctl "status $C"); has "empty submission: reward 0" '"reward": 0.0'
out=$(ctl "status $D"); has "timed-out trial is graded" '"reward": 1.0'; has "and marked" '"timed_out": true'
out=$(ctl "status $E"); has "never submitted: the harness submits after the deadline" '"submitted_by": "harness"'; has "and grades" '"reward": 0.5'
out=$(tools/vm run "ls -l --time-style=full-iso m6/bench/trials/$A; tail -n 2 m6/bench/trials/$A/commands.log"); has "commands.log" '"duration_s"'

echo "== the trial's disk"
F=selftest__e2e-disk__01; ctl "start $F" "BENCH_DISK_GB=0.1" >/dev/null
out=$(b $F 'head -c 300000000 /dev/zero > /tmp/fill; head -c 100000 /dev/zero > /app/output/x; df -m /app | tail -1'); has "the disk has a limit" "No space left on device"
out=$(b $F 'for d in / /etc /root /run /var /usr/bin; do touch $d/x; done; echo x > /proc/1/fd/1; kill -9 1; kill -9 -1; echo alive'); [ "$(grep -c 'touch: cannot touch' <<<"$out")" = 6 ]; ok "nothing else is writable" $?
hasnt "the container's main process cannot be killed" "stopped"
out=$(b $F 'rm /tmp/fill /app/output/x; echo "{\"sum\": 15.0}" > /app/output/sum.json && echo freed'); has "commands still run on a full disk" "freed"
out=$(b $F --submit); has "submitted" "submitted: 1 files"
out=$(tools/vm run "ls m6/bench/trials/_disks; mount | grep -c $F"); hasnt "the disk is removed after the submit" "$F"
out=$(ctl "start selftest__e2e-nofree__01" "BENCH_MIN_FREE_GB=100000"); has "no start on a nearly full machine" "too little free disk space"

echo "== long paths in the output"
for t in path deep; do
  n=20; [ $t = deep ] && n=30
  G=selftest__e2e-${t}__01
  b $G - >/dev/null <<BENCH_EOF
echo '{"sum": 15.0, "mean": 3.0}' > /app/output/sum.json
python3 -c "
import os
os.chdir('/app/output')
for i in range($n):
    os.mkdir('d'*200); os.chdir('d'*200)
os.mkdir('e'*30)"
BENCH_EOF
  out=$(b $G --submit); has "path of about ${n}00 x 2 characters: submitted" "submitted: 1 files"; has "long entries are listed" "path longer than 1000 bytes"
done

echo "== the watcher is killed"
W=selftest__e2e-nowatch__01; ctl "start $W" "BENCH_TIME_LIMIT_S=12 BENCH_AUTO_SUBMIT_S=2" >/dev/null
b $W "echo '{\"sum\": 15.0}' > /app/output/sum.json; nohup setsid sh -c 'while :; do date +%s >> /app/output/tick; sleep 0.2; done' >/dev/null 2>&1 &" >/dev/null
tools/vm run "pkill -f '[_]watch $W'"; ok "watcher killed" $?
sleep 17; out=$(tools/vm run "docker inspect -f '{{.State.Running}} {{.State.FinishedAt}}' m6trial_$W; grep -E 'state|deadline_utc' m6/bench/trials/$W/trial.json"); has "the container ended by itself" "false 20"; has "no watcher acted" '"state": "running"'
echo "      $out" | tr '\n' ' '; echo
ctl "status $W" >/dev/null; sleep 9
out=$(ctl "status $W"); has "the next call restarts the watcher, which submits" '"submitted_by": "harness"'; has "and it is graded" '"reward": 0.5'; hasnt "no overrun" "overrun_s"
out=$(tools/vm run "python3 -c \"import json; r=json.load(open('m6/bench/trials/$W/trial.json')); t=int(open('m6/bench/trials/$W/output/tick').read().split()[-1]); print('last write', round(t-r['deadline_epoch'],1), 's after the deadline'); print('OK' if t-r['deadline_epoch'] < 4 else 'LATE')\""); has "$(head -1 <<<"$out")" "OK"

echo "== graders that fail"
tools/vm run 'cd ~/m6/bench/harness/tasks && for k in exit1 five oom slow nosolved deep noimage; do rm -rf selftest-$k; cp -r selftest selftest-$k; sed -i "s/\"timeout_s\": 60/\"timeout_s\": 6/" selftest-$k/harness.json; sed -i "s/timeout_sec = 60.0/timeout_sec = 6.0/" selftest-$k/task.toml; done
R=/logs/verifier/reward.json
echo "echo {\\\"reward\\\": 1.0, \\\"solved\\\": 1} > $R; exit 1" > selftest-exit1/tests/test.sh
echo "echo {\\\"reward\\\": 5.0, \\\"solved\\\": 1} > $R" > selftest-five/tests/test.sh
echo "echo {\\\"reward\\\": 1.0} > $R" > selftest-nosolved/tests/test.sh
echo "python3 -c \"x=bytearray(900*1024*1024)\"" > selftest-oom/tests/test.sh
echo "sleep 100" > selftest-slow/tests/test.sh
echo "python3 -c \"import json; json.load(open(\\\"/app/output/sum.json\\\"))\"" > selftest-deep/tests/test.sh
sed -i "s/\"verifier\": {\"image\": \"python:3.12-slim\"/\"verifier\": {\"image\": \"nosuchimage:0\"/" selftest-noimage/harness.json'
for k in exit1 five oom slow nosolved deep noimage; do
  ctl "clean selftest-${k}__e2e__01 --force --discard" >/dev/null
  b selftest-${k}__e2e__01 'python3 -c "print(\"[\"*200000)" > /app/output/sum.json' >/dev/null; b selftest-${k}__e2e__01 --submit >/dev/null
done
sleep 14
for k in exit1 five oom slow nosolved deep; do out=$(ctl "status selftest-${k}__e2e__01"); has "$k: flagged ($(grep -o '"error": .*' <<<"$out"))" '"grader_failed": true'; has "$k: reward 0, not solved" $'"reward": 0.0,\n  "solved": 0'; done
out=$(ctl "status selftest-noimage__e2e__01"); has "missing verifier image: error, no reward" '"state": "error"'; hasnt "no score" '"solved"'
tools/vm run 'cp ~/m6/bench/harness/tasks/selftest/tests/test.sh ~/m6/bench/harness/tasks/selftest-exit1/tests/'
out=$(ctl "regrade selftest-exit1__e2e__01"); has "regrade with a repaired grader clears the flag" '"grader_failed": false'
tools/vm run 'rm -rf ~/m6/bench/harness/tasks/selftest-*'

echo "== discarding (in a separate home folder with a task called plain)"
alt() { tools/vm run "export HOME=~/m6/bench/harness/_e2e_home; X=\"python3 \$HOME/m6/bench/harness/trialctl\"; $1"; }
tools/vm run 'D=~/m6/bench/harness/_e2e_home/m6/bench/harness; rm -rf ~/m6/bench/harness/_e2e_home; mkdir -p $D/tasks; cp ~/m6/bench/harness/trialctl $D/; cp -r ~/m6/bench/harness/tasks/selftest $D/tasks/plain'
alt '$X start plain__e2e__01; $X submit plain__e2e__01; sleep 2; $X export' >/dev/null
out=$(alt '$X clean plain__e2e__01 --discard'); has "a reason is required" "needs --reason"
out=$(alt '$X clean plain__e2e__01 --discard "--reason=power cut"; $X start plain__e2e__01'); has "a discarded id cannot be used again" "use the next number"
out=$(alt '$X export; ls $HOME/m6/bench/harness/export; cat $HOME/m6/bench/harness/export/discarded.json'); has "the export lists it with the reason" '"reason": "power cut"'; hasnt "its exported copy is gone" $'\nplain__e2e__01\n'
alt '$X clean plain__e2e__01 --force' >/dev/null; tools/vm run 'rm -rf ~/m6/bench/harness/_e2e_home'

out=$(tools/vm run 'ls ~/m6/bench/trials/_disks; mount | grep trials/_disks; tail -n 3 ~/m6/bench/trials/_locks/errors.log'); echo "disks left and last errors:"; sed 's/^/      /' <<<"$out" | cut -c1-200

if [ "${FULL_CUT:-0}" = 1 ]; then
  echo "== real 600 s cut"
  ctl "clean selftest__e2e-full__01 --force --discard" >/dev/null
  t0=$(date +%s); out=$(b selftest__e2e-full__01 'echo start; sleep 700; echo never'); t1=$(date +%s)
  has "cut at 600 s ($((t1-t0)) s seen from the laptop)" "cut after 600 s"
fi
echo; echo "$pass passed, $fail failed, $(date -u +%Y-%m-%dT%H:%MZ)"
[ $fail = 0 ]

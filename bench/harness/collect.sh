#!/usr/bin/env bash
# After a round of trials: fetch the results, audit the transcripts, build the table. Project folder, Git Bash.
#   bash bench/harness/collect.sh <workflow transcript folder>      (the folder with agent-*.jsonl)
# Trials whose transcript is not in that folder keep the audit they have.
set -euo pipefail
WF="$(cd "$1" && pwd)"
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
R=bench/results; mkdir -p $R/trials
S=$(mktemp -d); trap 'rm -rf "$S"' EXIT
tools/vm run 'python3 ~/m6/bench/harness/trialctl export'
tools/vm pull m6/bench/harness/export "$S"
cp "$S/export/discarded.json" $R/discarded.json
for d in "$S"/export/*__*__*/; do
  t=$(basename "$d")
  [[ "$t" == selftest* && "${SELFTEST:-0}" != 1 ]] && continue      # SELFTEST=1 fetches and audits them too; the results never list them
  mkdir -p "$R/trials/$t"
  rm -f "$R/trials/$t"/{trial.json,reward.json,commands.log,run_check.json}; cp "$d"* "$R/trials/$t/"
done
# WSL has the only Python on this laptop. A Windows program cannot start in a folder with a long path, hence cd /c.
wsl_path() { sed -E 's#^/([a-zA-Z])/#/mnt/\1/#' <<<"$1"; }
P=$(wsl_path "$(pwd)"); W=$(wsl_path "$WF")
py() { (cd /c && MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-24.04 --cd "$P" -- python3 -B "$@" </dev/null); }
for d in $R/trials/*/; do
  t=$(basename "$d")
  if grep -qsF "\"description\":\"$t\"" "$WF"/agent-*.meta.json; then
    py bench/harness/audit.py --trial "$t" --find "$W" --commands-log "$d"commands.log --out "$d"audit.json || true
  fi
done
py bench/harness/aggregate.py

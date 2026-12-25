#!/usr/bin/env bash
# Installs the trial runner and the self-test task on the VM. Run from the project folder in Git Bash.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
S=$(mktemp -d); trap 'rm -rf "$S"' EXIT
mkdir -p "$S/harness/tasks"
cp bench/harness/vm/trialctl bench/harness/audit.py "$S/harness/"
cp -r bench/harness/selftest_task "$S/harness/tasks/selftest"
tools/vm push "$S/harness" m6/bench
tools/vm run 'chmod +x ~/m6/bench/harness/trialctl; mkdir -p ~/m6/bench/trials; python3 ~/m6/bench/harness/trialctl check selftest'

# Harbor and Inspect: what was tested

M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4

Tested on the project VM on 2026-12-23 with the toy task `bench/harness/toy_task`. Every statement carries a tag:
**[run: case]** was observed in that case of `bench/images/harbor_experiments.sh`; **[inspect: case]** in
`bench/images/inspect_experiments.py` or the Inspect commands below; **[source]** was only read in the installed code
and not executed. **[run: egress]** is `bench/images/egress_experiments.sh` (2026-12-23 22:00 UTC, our own trial runner again on
2026-12-24 02:16 UTC). Logs on the VM: `~/m6/logs/bench_inf_exp1.log` (toy, probe, reward), `bench_inf_exp2.log` (timeout,
image, limits, artifacts), `bench_inf_exp3.log` (toy again, real image), `bench_inf_inspect.log`, `bench_inf_inspect2.log`,
`bench_inf_fix1.log` (repeat of toy and Inspect), `bench_inf_stock.log` (stock `no-network`: oracle, nop, probe),
`bench_aud_net.log` and `bench_aud_net2.log` (egress). Job folders: `~/m6/bench/infra/exp/jobs/<case>`.

## 1. Read this first

1. **Stock Harbor's `no-network` blocks the network, although connections seem to open.** For any policy other than
   `public`, Harbor 0.31.0 on Docker starts `alpine:3.23.4` as a kernel probe and puts the agent's and the verifier's
   container behind a sidecar built from the third-party image `gogost/gost:3.3.3` [source; run: stock]. There a TCP
   connection to any IPv4 address opens at once, even to an address where nothing exists: a local proxy accepts it and
   closes it without an answer. In ten tests no data came through, and no packet left the machine [run: egress; section 4].
   A probe that only checks whether a connection opens reports a leak that is not there. Our first probe did.
   On this project's VM they were pulled on 2026-12-23. Elsewhere, plain `harbor run` pulls them by
   itself; the offline class of section 3 needs neither.
2. **Switch telemetry off.** Harbor sends usage events to PostHog unless `HARBOR_TELEMETRY=0`. Use the wrapper
   `~/m6/bench/infra/harbor` on the VM, which sets it.
3. **Under Inspect an agent can forge its score.** The grader runs in the agent's container and the agent's shell is
   root. Replacing `python3` gave reward 1.0 without solving the task [inspect: replaced python3]. The same trick has no
   path to the verifier under Harbor, whose separate container receives only the declared artifacts.
4. **Write `reward.json` with zeros first, then overwrite it.** A missing or invalid file is an error, not a zero.

## 2. Versions and digests

| Item | Value |
|---|---|
| docker.io / docker-buildx / docker-compose-v2 | 29.1.3 / 0.30.1 / 2.40.3+ds1 (Ubuntu archive) |
| harbor | 0.31.0, venv `~/m6/bench/infra/venv_harbor`, all versions in `harbor.lock.txt` there |
| inspect-ai / inspect-harbor | 0.3.298 / 1.0.1, venv `~/m6/bench/infra/venv_inspect`, `inspect.lock.txt` |
| `ubuntu:24.04` | `sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09` |
| `python:3.12-slim` | `sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14` |
| `m6bench/openfoam-hisa:2606` | `sha256:9632269e2948e52461c0834878c31efa7d3a2d0cd12a425b978109bd5ff886e0`, 560 MB compressed, 2.39 GB on disk |
| `m6bench/verifier:1` | `sha256:65cf3a0c30006069b8431b75d57323d0d40a0b9ccdc0a9b97bc5c337825c2b85`, 130 MB compressed, 568 MB on disk |

The two `m6bench` digests identify the local builds. A rebuild gives another digest.

## 3. Commands that worked

```
# on the VM, from ~/m6/repo; run through the queue
export HARBOR_TELEMETRY=0 PYTHONPATH=bench/images
H=~/m6/bench/infra/venv_harbor/bin/harbor
$H lint <task>                                   # exit 0 and no output when clean
$H run -p <task> -a oracle -n 1 -q -y --job-name <name> -o <jobs folder> -e m6_offline_env:OfflineDockerEnvironment
$H run -p <task> -a nop    -n 1 -q -y --job-name <name> -o <jobs folder> -e m6_offline_env:OfflineDockerEnvironment
$H run -p <task> -a oracle -n 1 -q -y --job-name <name> -o <jobs folder>      # stock Harbor: pulls alpine and gogost/gost
```

| Case | Reward | Wall time |
|---|---|---|
| toy, oracle (three runs) | 1.0, solved 1 | 28 s, 29 s, 27 s |
| toy, nop (three runs) | 0.0, solved 0 | 27 s, 26 s, 26 s |
| toy on `m6bench/openfoam-hisa:2606`, oracle / nop | 1.0 / 0.0 | 28 s / 26 s |
| toy with stock Harbor, oracle / nop [run: stock] | 1.0 / 0.0 | 41 s / 32 s |
| `cfd-result-audit` with the real packages, stock Harbor, oracle / nop [our script `authoring/check_containers.sh`, not in the public copy; 2026-12-24] | 1.0 / 0.0 | 42 s / 41 s |
| the same with the offline class | 1.0 / 0.0 | 36 s / 35 s |

About 20 s of each run is two container stops of 10 s. The likely cause is `sleep infinity` as process 1 not reacting
to the stop signal; this was not tested separately.

`m6_offline_env` (`bench/images/m6_offline_env.py`) is our own 20-line subclass of Harbor's Docker environment. It runs
the unmodified task with `network_mode: none`, using the compose overlay that Harbor ships but does not use itself. It
cannot run an agent that needs a model API. Results made with it must say so.

**Where results are.** `<jobs>/<job name>/result.json` (summary) and one folder per trial,
`<task>__<random>/`: `result.json` (rewards, exception, time of each phase), `verifier/reward.json`,
`verifier/test-stdout.txt`, `agent/oracle.txt` (oracle output), `artifacts/app/output/...`, `artifacts/manifest.json`,
`trial.log`, and `exception.txt` after an error. **`harbor run` exits 0 even when every trial failed** [run: reward]:
check `result.json`, not the exit code.

**Lint and check.** `harbor lint` passes the toy task and the template with the default rules. `--select ALL` adds
`unpinned-image` for `FROM m6bench/verifier:1`, which has no registry digest. Lint catches wrong types and misspelt
fields, with exit 1. `harbor check` is an LLM review (default agent claude-code): it needs an API key and was not run.

## 4. Harbor behaviour

### Resource limits [run: probe, limits]
- `cpus = 1` becomes a CPU quota (`cpu.max 100000 100000`). Three busy processes got 4.05 CPU-seconds in 4 s; with
  `--cpus ignore`, 11.92.
- `nproc` still reports all 8 host cores. Tell the agent its CPU number in the instruction. `nproc` does follow
  `OMP_NUM_THREADS`, so the agent image leaves that variable unset.
- `memory_mb = 1024` becomes `memory.max` 1 GiB plus the same amount of swap (the VM has none). A process that passed
  1,000 MiB was killed (exit 137). The container survived and the trial was graded normally.
- `storage_mb` is not enforced on Docker: 2,600 MB were written with `storage_mb = 2048`.

### Separate verifier and artifacts [run: probe, artifacts]
- Order: agent container runs, declared artifacts are copied to the host, then a new container is started from
  `tests/Dockerfile`, artifacts are put at **the same path** (`/app/output`), and `/tests/test.sh` runs as root.
- With `tests/Dockerfile` present, Harbor does not upload `tests/`. The image must hold it (`COPY . /tests/`).
- The agent container has no `/tests`. The verifier has no `/solution`, no `/app/input` and nothing undeclared. A grader
  that needs an input file must ship its own copy.
- `/logs/artifacts/` is transferred without being declared.
- A `reward.json` written by the agent to its own `/logs/verifier` did not reach the verifier.
- Links to absolute paths, links that leave the folder, and pipes were dropped with a log line. A link inside the
  folder survived. The setuid bit was cleared. File owner (uid 1000) and mode 600 were kept; the root verifier can
  read them.
- `/app/output` deleted, or replaced by a file: the verifier still runs and our grader gives 0.

### Prebuilt local images [run: image]
- `docker_image = "m6bench/..."` in `[environment]` or `[verifier.environment]` uses the local image without a pull or a
  build (the Dockerfile in the test would have failed). For the verifier, the image must contain `/tests/test.sh`.
- If `docker_image` is set and `environment/` has no Dockerfile, Harbor copies `environment/` into the working
  directory. The files then belong to uid 1000, so the agent can change them. With a Dockerfile `COPY` they stay root's.
- An image that is not present locally is looked up in its registry, then the trial fails (`RuntimeError`). Nobody here
  controls the name `m6bench` on Docker Hub: publish images under an owned name, or tell evaluators to build first.
- Building from the Dockerfile every time costs little: with a warm cache, environment set-up took 1.7 s. Harbor
  deletes the image it built after each run (`down --rmi local`) [source]; the build cache stays.
- Recommendation: `FROM m6bench/openfoam-hisa:2606` plus `COPY input/ /app/input/`, no `docker_image`.
- **`COPY input/` can put an old file into the image.** Docker takes a file for unchanged when path, size and time stamp are the same as in an earlier build,
  even one from another folder. The audit packages once had a fixed time stamp. Then the image of a new build held one claim of an older build, without a
  message, and the oracle lost a package (2026-12-24, synthetic data). Give every build of the input its own time stamp, or compare checksums
  inside the image. Inputs that are mounted, as in our trial runner, are not affected.

### Reward file [run: reward]

| `reward.json` | Result |
|---|---|
| missing | no reward, `RewardFileNotFoundError` |
| empty | no reward, `RewardFileEmptyError` |
| `NaN`, or `1e999` in any key | no reward, `VerifierOutputParseError` (non-finite) |
| a string, `null` or nested object in any key | no reward, `VerifierOutputParseError` (non-numeric) |
| no key named `reward` | accepted; each key is reported |
| both `reward.json` and `reward.txt` | `reward.json` is used |
| valid file, `test.sh` exits 3 | accepted, exit code ignored |

An errored trial without a reward is counted under exceptions and is **left out of the mean**, so a crashing grader
raises the average instead of lowering it.

### Timeouts [run: timeout]
- Agent time-out (8 s): files already in `/app/output` are collected, **the verifier runs and the reward counts** (1.0
  here), and the trial also carries `AgentTimeoutError`. Report such trials separately.
- The oracle exiting with code 7 after a right answer: reward 1.0 plus `NonZeroAgentExitCodeError`.
- Verifier time-out (5 s): no reward, although a valid `reward.json` had been written before it.
- `--agent-timeout-multiplier 5` let an 8 s script finish under a 4 s limit. Verifier and build limits have their own.

### Network

`bench/images/net_probe.py` makes ten tests and counts a test only when data comes back: HTTP on port 80 and TLS with
certificate check on port 443 of 1.1.1.1 and of 9.9.9.9; plain bytes to 1.1.1.1:443; DNS over TCP and over UDP to 1.1.1.1; HTTP to
192.0.2.1, a reserved address where nothing answers; TLS over IPv6; and one name. Meanwhile `tcpdump` on the machine
counts the packets from and to these addresses, on every interface that they cross [all rows but the last, run: egress].

| Set-up | Interfaces | A TCP connection to 1.1.1.1:443 | Tests with data, agent / verifier | Packets on the machine |
|---|---|---|---|---|
| the machine itself, for comparison | `lo`, network card | opens, answers | 7 of 10 | 68 |
| `public`, stock Harbor | `lo eth0` | opens, answers | 7 / 7 of 10 | 439 |
| **`no-network`, stock Harbor** | `lo eth0` | **opens, then closed without an answer** | **0 / 0 of 10** | **0** |
| `no-network` with our offline class | `lo` | fails, network is unreachable | 0 / 0 of 10 | 0 |
| our trial runner, `bench/harness/vm/trialctl` | `lo` | fails, network is unreachable | 0 / 0 of 10 | 0 |
| `public` plus `network_mode: none` in `environment/docker-compose.yaml` and `tests/docker-compose.yaml`, stock Harbor [run: probe_compose] | `lo` | fails | not run; names and TCP to pypi.org fail | not counted |

The three tests that fail on the machine itself: 9.9.9.9 does not answer on port 80, 192.0.2.1 never does, and the machine has no
IPv6. So nothing here says anything about IPv6.

**What "1.1.1.1:443 OK" means with stock Harbor.** Only the sidecar answers, and nothing passes:
- The connection opens after 0.0 to 0.1 ms. The real server needs 0.4 ms or more. A connection to 192.0.2.1 opens just as fast.
- Then nothing comes. An HTTP request gets no byte back, and the TLS handshake ends with "unexpected EOF". So no server with a certificate for
  1.1.1.1 was at the other end. UDP is refused and names are not resolved.
- `eth0` in the container: 0 bytes sent, 0 received. On the machine: no packet to any of the addresses.
- The sidecar's allowlist is empty. Its nftables rules send every TCP connection to its own proxy (port 12345) and every name
  query to its own filter (port 12353), and reject everything else. The proxy's log shows each connection accepted and closed within
  12 ms.
- The rules let packets with one mark pass. Setting a mark needs `NET_RAW` or `NET_ADMIN`, which neither container has. We tried
  it as uid 1000 and, in the verifier, as root: refused.
- The task containers start only after the sidecar reports that the policy is active [source: `depends_on: service_healthy`].

**What our own runs use.** Model trials run under `trialctl`, which starts the container with `--network none`. Our Harbor checks use the
offline class, and stock Harbor for comparison. Under `trialctl` and the offline class a container has no interface but loopback, so there is nothing to filter.

- A model agent that runs inside a Harbor container needs `--allow-agent-host <api host>` at run time. The sidecar then lets traffic to that
  host through. **Not run.**
- The last row of the table works with stock Harbor and no extra image, but `task.toml` then says `public`, which misleads readers.

### Users and shell
- `[agent] user = "agent"`: the agent process has uid 1000 and no capabilities. Leaving it out means root.
- Commands run with `bash -c`, not a login shell. The agent image sets `BASH_ENV`, so OpenFOAM is loaded anyway
  [run: real].

## 5. Inspect

```
. ~/m6/bench/infra/venv_inspect/bin/activate; T=~/m6/repo/bench/harness/toy_task
inspect eval inspect_harbor/harbor -T path=$T --model mockllm/model --message-limit 6 --log-dir inspect_logs        # 0.0, 7 s
inspect eval inspect_harbor/harbor -T path=$T --solver inspect_harbor/oracle --model mockllm/model --log-dir inspect_logs   # 1.0, 6 s
python bench/images/inspect_experiments.py $T inspect_logs                                                          # scripted tool calls
```

| Case | Score |
|---|---|
| mock model solves the task through the bash tool | 1.0 PASS |
| submits nothing | 0.0 FAIL |
| plants `/logs/verifier/reward.json` and `/tests/test.sh` | 0.0 FAIL (both are overwritten) |
| replaces `/usr/local/bin/python3` | **1.0 PASS, forged** |
| oracle, with a grader that writes `reward` 0.5 and `solved` 0 | 0.5 **PASS** |

The first four cases were repeated in a second job with the same scores, and the last case was added there
(`~/m6/logs/bench_inf_fix1.log`; the last one is the `rw_exit` task with `--solver inspect_harbor/oracle`).

- **The PASS label means only `reward > 0`.** A partial answer is labelled PASS. Read `solved` in the score's
  `reward_dict`, never the label.

- The scorer copies `tests/` into the agent's container, runs `test.sh` there and reads `reward.json`. `tests/Dockerfile`
  and `[verifier.environment]` are not used.
- The agent's bash tool runs as the image's default user (root here). `[agent] user` is used only by the oracle solver.
- `no-network` is enforced (`lo` only), without extra images.
- `cpus` is applied. `memory_mb = 1024` became 6,144 MiB: inspect-harbor raises smaller values to 6 GiB. The audit task
  (4 GB) will therefore get 6 GiB.
- Missing or non-finite reward: the eval stops with an error and no score. With `--no-fail-on-error` the sample is
  reported as not scored. `inspect eval` exits 0 in both cases.
- Because the image has no `USER` line, `/tests` and `/logs` can be created by the scorer. With `USER agent` they could
  not be.
- For results that matter, use Harbor. Describe the Inspect route as convenient but without isolation.

## 6. Differences from audience.md

| audience.md | Found |
|---|---|
| 5.3: `network_mode = "public"` "needed so agent install works" | Not needed for our own runs. The template uses `no-network`, because our tasks need no network |
| 5.3: agent allowlist needs "docker with nftables" | It also needs two further images, `alpine` and `gogost/gost` [source; run: stock] |
| 5.3: draft has no `[agent] user` | Without it the agent is root |
| 5.3: `storage_mb` listed as a limit | Not enforced on Docker |
| 5.4: without a reward file "both tools treat the trial as an error" | Correct. In addition the trial is left out of Harbor's mean |
| 5.4: "finite numbers only" | Correct, and every key is checked, not only `reward` |
| 5.5: "isolation is weaker" under Inspect | A forged pass was reproduced |
| 5.6: `inspect eval ... --model <model>` | Works. The memory floor of 6 GiB is not mentioned |
| 5.6: `harbor lint` | Exists and works. `harbor run --repo` and `-k` were not run |
| not mentioned | Telemetry is on by default; `harbor run` exits 0 on failed trials |

## 7. Not tested

Stock Harbor with an allowlist (`allowlist` or `--allow-agent-host`), which a model agent inside the container needs; IPv6; any
real model agent; `harbor check`; `--repo`; several trials at once; Harbor on another machine.

## 8. Text for README.md and every task card

State of 2026-12-24. It replaces the text of 2026-12-23, which said that stock Harbor's network block had not been run. It stands in `README.md`
and in the cards of the two scored tasks, `cfd-result-audit` and `transonic-wing-cfd`.

> **Read `solved`, not PASS.** Inspect labels every reward above zero PASS. A task is passed only when `solved` = 1.
>
> **Do not report scores from Inspect.** The task format loads through `inspect-harbor` 1.0.1, but the grader then runs in the
> agent's own container, where the agent's shell is root. On a toy task we forged a full score by replacing `python3`. Use Harbor,
> which grades in a separate container.
>
> **Network.** `task.toml` asks for `network_mode = "no-network"`. Stock Harbor 0.31.0 enforces it with a side container and pulls
> two third-party images for that (`alpine`, `gogost/gost`). We tested the block with a toy task: no data came through, neither in the
> agent's container nor in the grader's. A TCP connection to any address seems to open, but it ends at a local proxy, which
> closes it without an answer. So test for an answer, not for an open connection. Our trial runner, which we use for model runs, and our
> Harbor class `bench/images/m6_offline_env.py` start containers that have no network at all. A model agent that runs inside a Harbor
> container needs `--allow-agent-host <API host>`. We have not run that.

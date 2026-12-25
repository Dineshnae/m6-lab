# bench/images: notes

M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4

| File | Purpose |
|---|---|
| `agent/Dockerfile` | `m6bench/openfoam-hisa:2606`: OpenFOAM v2606 (package 2606.0~rc2-1), HiSA f6171c15, Python 3.12.3 |
| `verifier/Dockerfile` | `m6bench/verifier:1`: Python 3.12 with numpy, scipy, pandas |
| `*/requirements.txt` | all packages pinned with hashes, made from `requirements.in` with `uv pip compile` |
| `build_images.sh` | builds either image |
| `check_agent_image.sh` | acceptance check of the agent image |
| `m6_offline_env.py` | Harbor environment with `network_mode: none` |
| `harbor_experiments.sh`, `inspect_experiments.py` | the experiments behind `bench/HARBOR_NOTES.md` |

## Run
On a Linux machine with Docker and buildx, in the project folder:
```
bash bench/images/build_images.sh agent       # 5 min on 4 cores; needs a git clone of HiSA in ~/src/hisa, env/setup_vm.sh makes one
bash bench/images/build_images.sh verifier
bash bench/images/check_agent_image.sh        # needs the agent image; 1 min
docker run -d --init --network none --cpus 4 --memory 16g m6bench/openfoam-hisa:2606    # then: docker exec -u agent <id> bash -lc '...'
```
In this project the first three went through the queue of the machine, `tools/vm q <name> <cores> '<command>'`.

## Tested (log: `~/m6/logs/bench_inf_check.log`, exit 0)
With `--network none --cpus 2 --memory 4g`, as user `agent`: `hisa -help` in a login shell and in plain `bash -c`; HiSA
example `flatPlate`, mesh step (8,000 cells); example `forwardStep`, mesh, decomposition and `hisa` on 2 ranks until cut at
40 s; Python imports and a plot; `#calc`; no SU2; loopback interface only; no writable path outside `/app` and `/tmp`.
`checkMesh` reports 45 high-aspect-ratio cells in `flatPlate`. The VM's own OpenFOAM gives the same output, so this is the
example, not the image.

## Decisions
- The HiSA source is a build context named `hisa_src`, taken from the clone that `env/setup_vm.sh` made. Others can pass
  the public repository at the same commit (see the Dockerfile header). That remote form was not tested.
- The image has the compiler and OpenFOAM headers, so `#calc` and `coded` entries work. The larger
  `openfoam2606-dev` set is used only to build HiSA.
- Files above 1 MB in `agardB`, `basicFinner` and `modifiedFinner` (1.8 GB) are left out: nine mesh files and three STL
  surfaces. These three examples cannot be run in the image. Their dictionaries are kept and the files
  are listed in `/opt/hisa/examples/OMITTED_MESHES.txt`.
- No `USER` line. Harbor needs `[agent] user = "agent"`, plain Docker needs `-u agent`.
- OpenMPI core binding is off. Otherwise every container would bind its first rank to core 0.

## Known problems
- Stock Harbor enforces `no-network` with a side container and pulls two third-party images for it, `alpine` and `gogost/gost`. This was tested on
  23 December 2026: no data came through (`bench/HARBOR_NOTES.md`, section 4). The script pulls these images only if you say so:
  `M6_THIRD_PARTY_IMAGES=approved bash bench/images/harbor_experiments.sh stock`.
- Under Inspect the score can be forged (`inspect_experiments.py`, case "replaced python3"). Use Harbor for any reported score.
- `/dev/shm` (64 MB) is also writable, as in any container; OpenMPI uses it. It was left out of the write check.
- `nproc` shows the host's cores, not the limit.
- The build needs `dl.openfoam.com`. If the pinned package is removed there, the image cannot be rebuilt.
- The first agent build failed at the HiSA link step (library path missing). The Dockerfile sets it now.
- The OpenFOAM package is named `2606.0~rc2-1`: a release candidate by its version string, and the same one as on the VM.
- Licences: this folder holds only the recipe. A built agent image contains OpenFOAM and HiSA, which are under the GPL. Whoever passes such an image
  on must pass on their source code or offer it, as the GPL asks (section 6 of version 3).

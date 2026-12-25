# CFD machine: installed versions and activation (2026-12-23)

Installed by `env/setup_vm.sh` (on the machine: `~/m6/repo/env/setup_vm.sh`; re-running takes seconds).

The job queue has two parts. `env/setup_vm.sh` installs the program behind it, task-spooler (`tsp`), from Ubuntu. The script in front of it,
`tools/remote/m6q`, is not installed by it: it goes to `~/m6/bin/m6q` in a second step, from another computer with `tools/vm install-queue`
(settings: `env/vm.env.example`), or on the machine itself with the commands in [campaign/README.md](../campaign/README.md).
In this project solver runs go through the queue: `tools/vm q <name> <cores> '<cmd>'`. A single case also runs without it, see
[cfd/README.md](../cfd/README.md).

| tool | version | path |
|---|---|---|
| OpenFOAM ESI | v2606 (apt 2606.0~rc2-1, see OPENFOAM_CHOICE.md) | /usr/lib/openfoam/openfoam2606 |
| Open MPI (for OpenFOAM, HiSA) | 4.1.6 | /usr/bin/mpirun |
| HiSA | tag validated-v2606, commit f6171c1 | ~/OpenFOAM/ubuntu-v2606/platforms/linux64GccDPInt32Opt/bin/hisa, source ~/src/hisa |
| SU2 | v8.6.0 linux64-mpi | ~/opt/su2/bin |
| MPICH (for SU2) | 4.2.0 | /usr/bin/mpiexec.mpich |
| gcc / cmake / flex / bison | 13.3.0 / 3.28.3 / 2.6.4 / 3.8.2 | /usr/bin |
| gmsh | 4.12.1 | /usr/bin/gmsh |
| uv | 0.14.0 | ~/.local/bin/uv |
| Python venv | 3.12.3 | ~/m6/venv (full list: ~/m6/venv/requirements.lock.txt) |
| Node.js / npm | v26.15.1 LTS / 11.21.3 | ~/.local/bin |
| Xvfb / Mesa | 21.1.12 / 25.2.8 | system |

Python packages: numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, matplotlib 3.11.2, scikit-learn 1.10.0, pyvista 0.49.3,
vtk 9.7.3, meshio 5.3.5, h5py 3.16.0, pytest 9.2.0, tqdm 4.70.2, pyyaml 6.0.5, torch 2.16.0+cpu.
The setup script pins OpenFOAM's major version, HiSA, SU2, uv and Node.js. The Python packages are not pinned there.

SU2 zip sha256 (matches the digest published on the GitHub release):
`a569fc02eeb5730537fe3b351233c069f8e251c01b431f82bf3450da46781137`

## Activation
```bash
# OpenFOAM and HiSA (do not source under "set -eu")
source /usr/lib/openfoam/openfoam2606/etc/bashrc
mpirun --bind-to core -np 8 hisa -parallel

# SU2: use MPICH's launcher, not plain mpirun (that is Open MPI)
export SU2_RUN=$HOME/opt/su2/bin PATH=$HOME/opt/su2/bin:$PATH OMP_NUM_THREADS=1
mpiexec.mpich -n 8 SU2_CFD config.cfg

# Python
source ~/m6/venv/bin/activate

# Node.js, npm, uv
export PATH=$HOME/.local/bin:$PATH
```
Off-screen pyvista: works directly with `pv.OFF_SCREEN = True` (EGL; it prints a harmless "bad X server" warning),
or without the warning through `xvfb-run -a python script.py`.

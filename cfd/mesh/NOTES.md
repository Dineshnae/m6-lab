# cfd/mesh

`make_grids.sh` builds the grids into `~/m6/data/grids/<id>/` and writes the file `READY` there last. Ids: g1 to g4 for the M6 wing, g0 (a coarser fallback level, not for results), and s35_t1, s35_t2, s35_t3, s35_r1 for the sheared wing M6-S35 of the benchmark. Numbers and known problems: `MESH_REPORT.md`.

## Use a grid
- OpenFOAM: copy `foam/constant/polyMesh` (metres, binary; patches `wing`, `symmetry`, `farfield`). `foam/system` is for mesh utilities only.
- SU2: `grid.su2` in root-chord units, markers `WING3D`, `SYMMETRY`, `FARFIELD`. See `units.txt`.
- `surface.npz` holds the wing faces in the order of patch `wing`: `points`, `faces` (-1 in column 4 for a triangle), `centres`, `normals` (into the fluid), `areas`, plus `point_ids` and `owner`. The order holds only for this polyMesh. Do not renumber it again.
- Repo copies: `data/grids/<id>/` with `surface.npz`, `grid.json`, `lines.json`.

## Build
On a Linux machine with the software of `env/setup_vm.sh`, in the project folder:
```
bash tools/fetch_nasa.sh            # NASA's grid generator, into data/raw/grid_tmr
chmod +x cfd/mesh/*.sh              # only needed if the files came without their execute bit
cfd/mesh/make_grids.sh g1 g2        # g3 and g4 the same way; one core
```
A READY grid is not overwritten unless `REPLACE=1` is set. The small files for `data/grids/<id>/` of the project are in `~/m6/runs/dev_mesh/export/<id>/`.

In this project the commands were sent from another computer (`tools/vm`, see `env/vm.env.example`):
```
tools/vm push cfd/mesh m6/repo/cfd
tools/vm push data/raw/grid_tmr/wing-release-072319.zip m6/repo/data/raw/grid_tmr
tools/vm q mesh_g3_build 1 '~/m6/repo/cfd/mesh/make_grids.sh g3'
tools/vm pull m6/runs/dev_mesh/export/g3 data/grids
```

## Files
- `design_inputs.py`: writes `inputs/input_<id>.nml` (Python standard library only).
- `build_generator.sh`, `make_grids.sh`: build, generate, measure, convert, renumber, check, install.
- `measure_lines.py`: spacing, growth, counts from the .su2 file. `quality_map.py`: where non-orthogonal faces are. `wake_spacing.py`: lines behind the trailing edge.
- `su2_to_foam.py`, `foam_mesh.py`, `finish_grid.py`: conversion, mesh I/O, surface export with checks.
- `shear_su2.py`: x' = x + K y on the points of grid.su2. `shear_check.py <sheared> <unsheared>`: all checks of a sheared grid; outputs in `checks/`.
- `station_check.py <grid folder>`: non-orthogonal faces and chord spacing at the pressure stations. `shock_compare.py name=<case> ...`: shock position and slope on several grids. Both need `PYTHONPATH=~/m6/repo/src`; outputs in `checks/`.
- `family_report.py <dir> [ids]`: tables of the report. `study_surface.sh`, `try_variant.sh`: input studies.

## Measured
Total cells 155,520 / 368,640 / 958,320 / 2,430,000. Generator 0.25 to 3.7 s, conversion 1.2 to 20 s (g4 needs 8.1 GB), checkMesh 1.2 to 35 s, one core.

## Known problems
- 6.8 % of internal faces over 70 degrees, 98.3 % of them at the rounded tip. At most 1.7 % of the near-wall faces in the strips cut by stations 0.96 and 0.99. Limiting the surface-normal gradient changed Cp by 0.0003 rms or less on g1. Report the two outer stations with this caveat.
- g1 growth is 1.243 (median) with a maximum of 1.284.
- g2 has 3.5 % chord spacing at mid-chord and smears shocks: slopes are 7 to 47 % steeper on g3 and again 11 to 26 % steeper on g4. Shock position is within 0.012 c of g4 (fixed Cp level), but CD is 21 counts higher. NASA condition only.
- The shocks were compared in the HiSA runs of the campaign. A start on g2 from the solution on g1 with OpenFOAM's `mapFields` failed: the mapping took 1187 s, and the run diverged at iteration 3. The campaign carries the solution over by grid index instead (`campaign/index_map.py`, about 1 s).

## g0 and M6-S35
```
make_grids.sh g0 s35_t1 s35_t2 s35_t3 s35_r1        shear 0.1229 and inputs (nr8, g1, g2, g3) are set in the script
SHEAR=<K> WING=<name> INPUT_ID=<level> make_grids.sh <new id>      any other sheared grid; g0 to g9 refuse a shear, s35_* ids refuse SHEAR, WING and INPUT_ID, SHEAR=0 is refused
BUILD=, DEST=, EXPORT= to a scratch folder for a trial (a rebuild without BUILD= clears build/<id>)
```
- The shear is applied straight after the generator, so every product is of the sheared wing. `grid.json` has `wing`, `shear`, `planform` (measured), and `generator_inputs_before_shear` instead of `generator_inputs`.
- `s35_r1` is the reference grid of the benchmark. Results on it are the answers of the tasks and are not published, and the grid files of the sheared wing are left out with them. The script, the checks (`checks/`) and the numbers in `MESH_REPORT.md` are here: they describe geometry and grid quality and hold no flow answer.
- The unsheared nr8 grid needed by `shear_check.py` for s35_t1: build `nr8` with DEST set to a scratch folder.
- Known: at the leading edge the first line leans 35.0 degrees from the wall normal (30.0 on the M6) and the first node is 5.4 % closer to the wall (up to 5.9 % at the station next to the tip). The wetted area is 0.16 % larger than on the M6 grids; only the planform area is unchanged. checkMesh's aspect ratio jumps to 10,001 on s35_t3; it depends on the axes and the edge ratio rises only 5 %.
- SU2 8.6.0 reads g0 and the four sheared grids with correct orientation (read test, 2 iterations). All nine grids rebuild bit-identically with the current scripts.
- `tools/vm push cfd/mesh` replaces `inputs/` and `checks/` on the machine with the files of your own computer. Copy new ones back before the next push.

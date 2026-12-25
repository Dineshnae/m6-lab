# Licences and sources

| What | Licence |
|---|---|
| Our code, unless a line below says otherwise. This includes the graders and scripts in `bench/` and the surrogate itself, `app/data/model.json` | MIT, see [LICENSE](LICENSE) |
| Our data, figures and texts: `data/cases/`, `data/dataset/`, `data/grids/`, `report/`, `docs/`, the tables and figures in `surrogate/`, the numbers in `app/data/` except `model.json`; in `bench/` the briefs, cards, practice set and results. **Not included: the wind tunnel readings**, which are not ours. The table "Not ours" names the files | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| **`cfd/hisa/template/`: files of HiSA, changed by this project** | **GPL-3.0-or-later.** Origin, date and kind of the changes: next section. Licence text: [LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt) |
| The colour tables in `app/js/colormaps.js` | MIT. They are the Scientific colour maps vik, batlow and acton by Fabio Crameri ([doi:10.5281/zenodo.1243862](https://doi.org/10.5281/zenodo.1243862)), taken from the package [cmcrameri](https://github.com/callumrollo/cmcrameri). Copyright and permission: [LICENSES/MIT-cmcrameri.txt](LICENSES/MIT-cmcrameri.txt) |
| `app/js/vendor/three/` | MIT, three.js authors. Licence file, sources and hashes are in the folder |
| `app/css/fonts/` | SIL Open Font License 1.1, Archivo authors. Licence file in the folder |

## Files under the GPL, changed by this project

The 13 files in `cfd/hisa/template/` are the settings and start fields of our HiSA runs.

- **Origin.** 12 of them started from the ONERA M6 example that ships with [HiSA](https://gitlab.com/hisa/hisa): folder `examples/oneraM6/simulation`, tag `validated-v2606`, commit `f6171c1`. The file `system/surfaceSampling` has no counterpart there. We put it under the same licence.
- **Copyright of the originals.** "HiSA: High Speed Aerodynamic solver. Copyright (C) 2014-2017 Johan Heyns - CSIR, South Africa. Copyright (C) 2014-2017 Oliver Oxtoby - CSIR, South Africa." Our files do not repeat this header, so it stands here.
- **Changed by this project on 23 December 2026.** The files were rewritten as templates: marks such as `@P_INF@` stand where `cfd/hisa/make_case.py` writes a number. We also changed wall conditions, the gradient of the velocity, tolerances, gas constants and output, and took out the files of the k-omega model. Section 3 of [cfd/hisa/NOTES.md](cfd/hisa/NOTES.md) lists each setting beside the one that HiSA ships.
- **Licence.** GNU General Public License, version 3 or, at your option, any later version. There is no warranty.

Our notes name no example of SU2 or OpenFOAM as the start of `cfd/su2/template.cfg` or of the files in `cfd/mesh/system/`.

## Not ours

| Source | Used for | How it is handled |
|---|---|---|
| Schmitt and Charpin, AGARD AR-138, chapter B1 (1979) | pressures measured in the wind tunnel | The readings are in `data/exp/agard_ar138_m6.csv`, in `app/data/tunnel.csv` and in the column `cp_tunnel` of `tests_taps.csv` and `anchor_taps.csv` in `report/validation/tables/`. Two of the 30 tests come from NASA's digital files. We transcribed the other 28 from the scanned report and read each page twice. **Our CC BY licence does not cover these readings:** cite AR-138 for them. We found no open licence for the report, so its pages are not here |
| [NASA Turbulence Modeling Resource](https://tmbwg.github.io/turbmodels/) | wing geometry, grid generator, results of NASA's codes, flat-plate case | fetched by `tools/fetch_nasa.sh` or cited; not copied here. A few published values are quoted for comparison |
| [OpenFOAM v2606](https://www.openfoam.com/), [HiSA](https://gitlab.com/hisa/hisa), [SU2 8.6.0](https://su2code.github.io/) | the solvers | installed by `env/setup_vm.sh`. No source code of theirs is here. The changed example files of HiSA are described above |
| G. Immordino, dataset for the paper "Steady-State Transonic Flowfield Prediction via Deep-Learning Framework" by Immordino, Da Ronch and Righi ([doi:10.5281/zenodo.17104981](https://doi.org/10.5281/zenodo.17104981)), CC BY 4.0 | rehearsal of the surrogate before our own runs existed | cited in [surrogate/ext_immordino/](surrogate/ext_immordino/README.md) and [surrogate/ext_immordino_nf/](surrogate/ext_immordino_nf/README.md). Only tables and figures that we made from it are here, not the dataset |

OPENFOAM is a registered trade mark of OpenCFD Limited. This project is not approved or endorsed by OpenCFD, NASA, ONERA or NATO.

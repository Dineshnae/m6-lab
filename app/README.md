# M6 Lab web app

One static page: no build step, no framework, no server code, no trackers. Plain ES modules with relative paths; three.js and the
typeface are in the folder. The page asks only its own address for files.

## Look at it

    python3 -m http.server 8765 --directory app      # then http://localhost:8765/

ES modules and fetch need http. A double click on index.html therefore shows the texts of the frame and this command, not the results.

While results are missing or provisional, a yellow bar at the top says so. The bar scrolls away, the badge "not final" in the navigation stays. The bar is written into index.html, so no number appears
without it. When `status` in report.json becomes "final", add `hidden` to `#devbar` there; the tests ask for it.

## Files in data/

| File | Written by | If it is missing |
|---|---|---|
| mesh.json, model.json | the surrogate (`surrogate/m6/run_all.sh`) | no wing or no surrogate: a message in the stage and in the Explorer. Tiles, tables and charts still work |
| tunnel.csv | the same | no tunnel readings; the plots say so |
| cases.csv | the same | no runs on the two maps |
| cfd.json | the same | no CFD curves in the Explorer, which names the file; "Surrogate − CFD" stays disabled |
| reference.json | the same | the self-test in Reproduce fails |
| flow/index.json and its files | `analysis/flow/` | the flow control and the plan views name the file |
| report.json | results by generators, texts by hand | the yellow bar says so; the wing and the Explorer still work |

REPORT_SCHEMA.md describes report.json, flow/ and the columns that the page needs of cases.csv and cfd.json. The page also relies on this:

- **cases.csv**: columns `case_id, mach, alpha_deg, split` (train, test, tunnel), `status`, and optionally `accepted_by` and `surrogate_cv_rmse`. A run whose status is not
  `converged` is crossed out on the map, unless `accepted_by` names the rule that accepted it. `surrogate_cv_rmse` colours the map of errors. Never list a hidden run here.
- **tunnel.csv**: any text in `flag` marks a tap as suspect. `test` is "2308", not "Run 308". `x_c` must be on the chord of the mesh stations:
  the tunnel model has a blunt trailing edge and a chord 0.57 % shorter than the simulated wing.
- **model.json**: `envelope` is a list of `[mach, alpha]` corners (or has one under `polygon` or `hull`). Inside or outside always comes from
  `model.predict().inside`. "stand-in" or "dry run" in `dataset` or `notes` appears in the yellow bar. The file holds the surrogate that the rules select: POD + Gaussian processes
  as fitted, or a compressed copy of the neural-field ensemble. A copy has `compression` with its measured difference to the ensemble; the text above the self-test states it.
- **cfd.json**: `{"cases": [{"case_id", "mach", "alpha_deg", "set", "cp": {"dtype": "int16", "shape": [V], "scale": 0.0001, "offset": 0, "b64": "..."}}]}`,
  Cp at the vertices of mesh.json. With `set` "training" the comparison says that the surrogate has seen the run.
- **reference.json**: `{"cases": [{"mach", "alpha_deg", "cp": typed array}, ...]}`.

## Test

    node app/dev/test.mjs real               # unit tests, library hashes, the files in data/, every panel with full, empty and partly empty reports
    node app/dev/test.mjs release            # must pass before publishing; names everything that is invented, provisional or pending

No packages are needed. In the browser console `m6lab.view.measure(60)` gives the time per frame of the 3D view.

## Publish

A web host needs index.html, social.png, css/, js/ and data/. social.png is the preview picture that other sites show beside a link to the page.
Serve with gzip or brotli: mesh.json and model.json (4.5 MB together) shrink to 3.2 MB, three.js (0.76 MB) to 0.19 MB. The limit for model.json is 4.5 MB: with fewer digits
the browser copy would no longer meet its limits on the standard deviation (`src/m6sur/export_field.py`).

## Browser support

Needs import maps, `light-dark()` and WebGL2: by their published support tables Chrome 123, Firefox 120, Safari 17.5 or later.
Tested only in the Chromium pane of the authoring laptop. Without WebGL2 the plots, maps, loads and tables still work.

## Files

| File | Role |
|---|---|
| index.html, css/app.css | the frame of the page; every colour is a variable at the top of the style sheet |
| js/main.js | start-up, state, one update per frame |
| js/config.js | the data switch, ranges, tolerances, colour limits |
| js/data.js, physics.js, colormaps.js, typeset.js, lines.js | decoding, formulas, colour tables, symbols, preparation of flow lines |
| js/pair.js, coverage.js | which tests agree and fail, and what the bands of the surrogate held: rules without any drawing |
| js/model.js | the surrogate in the browser, for both forms of model.json |
| js/stage.js, view3d.js, flow3d.js, glide.js | the 3D stage: controls and captions, wing and camera, flow layers, the way of the camera from view to view |
| js/controls.js, explorer.js, condmap.js, cpplot.js | sliders and status, section plots, both maps, loads |
| js/panels/ | first screen, Validation, Benchmark, Surrogate, Reproduce, all from report.json |
| js/dom.js, chart.js, planform.js, panels/common.js | builders shared by the panels: numbers, markers, charts, tables |
| js/vendor/three/ | three.js 0.187.0 with licence, sources and hashes |
| dev/test.mjs, dom_stub.mjs | the tests |

## Only in the working copy

The generators and the invented data are not part of the public copy. They read files of the campaign and of the benchmark that are not all public.

| Address | Shows |
|---|---|
| `/?data=dev&report=dev` | the whole page filled with invented data, named in the yellow bar and in the badge |
| `/?data=dev&report=dev&flow=real` | the same with the real flow layers |
| `/?data=dev`, `/?report=dev`, `/?flow=dev` | one part invented, the rest real |

New data, step by step. Each generator replaces only its own fields of report.json; with `--check` it writes nothing and names what differs.

1. After a surrogate run: copy cases.csv, cfd.json, mesh.json, model.json, reference.json and tunnel.csv from app/data_m6/ to app/data/. They belong together as a set. Then `node app/dev/surrogate_to_report.mjs`.
2. After a validation run (`analysis/validation/to_app.py`): `node app/dev/validation_to_report.mjs`. It reads `report/validation/app_report_fragment.json` and, for how far the codes are apart, `report/validation/validation.json`. Do not copy the first over data/report.json:
   it holds old texts and old benchmark numbers.
3. After new runs at tunnel conditions, new flow files or new sections: `node app/dev/pair_to_report.mjs`. It makes the two curves of "Where it agrees, and where it fails".
4. After changes in the task cards or results of bench/: `node app/dev/bench_to_report.mjs`.
5. `node app/dev/make_sample_report.mjs`, then `node app/dev/test.mjs` (invented data) and `node app/dev/test.mjs real` must pass.
6. Open the page, run the self-test in Reproduce, and look at every section in both colour schemes and on a narrow window.

`node app/dev/make_dev_data.mjs` (needs data/raw/exp_nasa_tmr) and `node app/dev/make_dev_flow.mjs` rebuild dev_data/. It holds invented numbers and is never published, nor are pictures of it.

# Notes on the app

## The page
- **First screen**: from 1181 px width and about 740 px height the claim, the wing with its controls and all four results are in view at once. The wing takes the height that the rest leaves (`.stage` in app.css); below 860 px height the results are set smaller.
  The place of everything that arrives later is kept free, so nothing jumps while the page loads. The camera comes in from beside the first view and glides between the views (js/glide.js); it jumps for readers who want less motion.
- **Order**: claim, the live wing and four results on the first screen; directly below it the list `deliverables` of report.json; then Validation, Benchmark, Explorer, Surrogate, Reproduce.
- **Look**: the first screen, the navigation and the footer are dark in both themes; everything else follows the setting of the system or the button in the navigation, whose sign shows the other look. The choice is not stored. Every block is a card.
- **Sheets**: Validation, Benchmark and Surrogate have a row of tabs (`tabs` in js/panels/common.js). What stands against the work can be seen without opening a sheet: the number of missed targets and of known gaps is on the tab itself, and the first screen says how many targets are met and missed.
  A closed sheet has `hidden="until-found"`, so the search of the browser finds its text and opens it. Each sheet has an address, such as `#benchmark-gaps` or `#validation-targets`. Printed, all sheets are open; `keepDrawn` in js/dom.js draws what was never on the screen.
- **The claim** is one sentence made from target A1 and the row of test 2308, with the Mach number and the angle for which it holds. It says "matches" only if the limit is met. If it is missed, it compares
  the error with those of NASA's codes at the same taps (`anchor_context`), on their finest grids first. The lines below it give the numbers, the limit, and the tests of the same Mach number at which the simulation fails. While the result is pending they say only what is compared.
  `claim` in report.json replaces the sentence. An equal distance from the tunnel is not agreement between the codes, so the text below the seven section plots gives their distance from each other (`solution_distance`).
- **Agrees and fails**: js/pair.js calls a test failed if it has the Mach number of test 2308 and more than twice its RMS on the same grid. "Agrees" is the word for the other one, also while test 2308 misses its limit by a little: the tile and the lines say "missed".
  The two buttons above the wing set condition, flow layer and top view at once. The page says what happens at 6° (`failure_text`) and names a cause only if `failure_cause` is filled.
- **Nothing typed in**: numbers come from data files, method limits from `rules` in report.json, display limits from js/config.js.
- **Missing things**: a missing value reads "pending", a table without any result is one line, a column without entries is left out, a chart leaves out points without a number.
- **Tablet and phone** (up to 1180 px): headline, links and author, then the wing, the results and the lines under the claim. `arrange` in js/main.js puts the elements into this order, so that the Tab key goes the way of the eye.
- **Narrow screens** (up to 700 px): tables become lists, side information goes into drop-downs, the seven section plots form a row to swipe. All of this follows the width of the window without a reload (`byWidth` and `tuck` in js/panels/common.js). The score tables are lists up to 980 px, because the column "What was done" would be narrower than 180 px.
- **Where the surrogate comes from**: `origin()` in js/panels/first.js reads it from model.json. The sentence on the runs that train the surrogate appears only for the project's own dataset; until then the page calls it a stand-in.
- **Which surrogate runs**: the one that surrogate/m6/RULES.md selects. The neural field runs as a compressed copy (`src/m6sur/export_field.py`), because its networks are too slow for a moving slider and would need another library in the browser.
  Errors and band are those of the networks, from cross-validation. The text above the self-test says how far the copy is from them (`testNote()` in js/panels/reproduce.js): the self-test compares the browser with Python on the same table, not with the networks.
- **Files that fail**: each message names the file, where its content is missing (`app.lost`). The tunnel plots need tunnel.csv only, the plan view mesh.json, the Explorer the model. A page opened from disk keeps the line that says how to open it; the first line of js/main.js that runs removes it.

## Looks that carry meaning
| What | Look |
|---|---|
| upper and lower surface | blue and orange, used for nothing else |
| tunnel readings | always ink on the page: circles for the upper, squares for the lower surface |
| surrogate and CFD in one plot | surrogate broad and light with its band, CFD thin and dark (dashed on the lower surface) |
| methods | one colour (`--m-*` in app.css) and one marker (`METHODS` in js/dom.js) each: HiSA circle, SU2 square, POD + GP diamond, neural field up-triangle, linear down-triangle, nearest run plus, inverse distance star, spline bar, agent cross |
| yellow | the reader's own condition, and warnings |
| 45° hatching | outside the training range; the other way round: steady RANS doubtful |

- Outside the training range the stage, the sliders, the section plots, the loads and the map all say "Extrapolation"; curves are dashed, bands hatched, loads are cut to two figures without an interval.
- Fixed scales: Cp ± 1.6, differences ± 0.1. Values beyond them are marked with ≤ and ≥ or with arrowheads. The uncertainty scale is set once per session from the
  99th percentile over the training range, rounded up to 1, 2 or 5. The Cp axis is widened once so that the lowest value fits.
- The band of the pressures is the 90 % band everywhere: the standard deviation of the model times the ratio of its calibration factors (`bandOf` in js/physics.js). A model without factors gets ± 2 s.d. under that name. Outside the training range the band is not calibrated, so the read-outs and the table give no number for it.
- How much the band holds is said only from runs that the model has never seen (`surrogate_coverage`), with the share near shocks beside it. In cross-validation the share is right by construction, so the page does not show it.
- The ± of a load is never smaller than the error of the surrogate in cross-validation (`surrogate_load_error`). The title of the table gives the numerical uncertainty of the grid, which that ± leaves out.
- "Surrogate − CFD" says whether the surrogate was trained on the run (`set` in cfd.json).
- The tunnel's ± 0.02 is stated by AR-138 near Mach 0.84 only, so it is mentioned only there.
- There is no surrogate-minus-tunnel number anywhere: it would read as a validation of the surrogate against the experiment.

## Conditions
- A condition within 0.0005 in Mach and 0.005° of a stored one is moved onto it, and the status line says from where. Arrow keys step 0.005 and 0.1°, with Shift 0.001 and 0.01°, so they always leave a stored point.
- Sliders and map cover Mach 0.68 to 0.94 and α −0.5° to 6.5°. A typed value outside is set to the limit and the allowed range is shown.
- The region where the simulation misses the tunnel pressures is the polygon of `doubtful_region` in report.json. It comes from the tests and is shown on the map and in the presets.
- The shock region of target A2 is drawn from `a2_excluded_*`; without these fields the page applies the rule itself (`shockRegion` in js/cpplot.js).

## Benchmark
- Scores, limits, budgets and hashes are read from bench/ by dev/bench_to_report.mjs. It stops at a row of a task card that it does not know, and at a number in a text that is not in the row or sentence of the card that the text rests on.
- One table comes first, a row per task, with the number of known gaps. The gaps have a sheet of their own: every submission with the wrong verdict, with the reason. The lists of rows with the right verdict and the parts of the score are in closed folds at all widths.
- Results of models are a table until one model has three trials on a task (`MANY` in js/panels/benchmark.js). From then on the share solved is drawn with its interval, and all numbers are in a fold.
- Rows that would help to solve a task, or tell how the audit was put together, are counted but not shown (`HIDDEN` in the script).
- The tile on the first screen counts the trials that solved a task and says how many trials each model had.

## Flow layers
- They are CFD solutions at stored conditions. They appear only when Mach and α equal those of the solution; elsewhere the caption says so and offers "Go there". The first layer switched on moves the page to its condition.
- The sonic surface is on at first (`startLayers` in config.js), only if a real solution at the start condition exists and the browser does not ask to save data.
- Lines are ribbons of constant width on the screen with mitred joints. Pulses run with the `time` attribute; `slowdown` gives the factor in the caption.
- Surface lines have three levels (js/lines.js): while the wing is small every second or fourth line is drawn. The spacing comes from `settings.friction_spacing_m` of the flow file.
- While surface lines are on, the pressure colours and the legend are paler, so that the lines read on them.
- The camera takes the largest picture of the wing that touches neither the legend nor the buttons (`clear` in js/view3d.js). The label of the outermost station is hidden while the vortex lines run through it.
- The caption always says which solution the layers come from, and that the colours and the white line on the wing are the surrogate's. What each layer shows opens on request. Heights above one chord are given with one decimal, the place where the shocks join as a share of the span.
- Pause stops the pulses. With `prefers-reduced-motion` they stand still until "Play" is pressed.

## Measured on the authoring laptop (Intel UHD Graphics, 24 December)
- All three layers at 1440 x 900, with read-back, 60 frames per measurement, while other work ran on the laptop: the four real cases 9.1 to 19.0 ms per frame (12 measurements; test 2308 10.6 ms). The aim is 20 ms (50 frames per second).
- Mesh with 59,880 points: model 1.1 ms, from a new condition to the finished picture 33 ms (medians of 25). First paint 0.34 s from a local server. The real mesh (grid g2) has 3,841 points.

## Known limits
- Loads and pressures are checked for values that are not finite: the page then hides curves and loads and paints those points grey.
- cfd.json is loaded after the numbers are on the page; on a slow line the CFD curves come later.
- On a coarse mesh the white sonic line follows the triangles and looks slightly stepped. It is not smoothed.
- report.json holds texts that are not results (targets, reasons, weaknesses, versions, sources). They were copied from docs/plan and docs/research.

## Not tested
- A real phone, a real finger on the map, Firefox, Safari, a screen reader. The phone layout was checked at 390 and 360 px in the browser pane; roles, names and keyboard steps were checked in the page itself.
- A frame with `sandbox="allow-scripts"`: the browser pane does not load the files of such a frame. The tests make sure that the modules use nothing that a sandbox refuses: no storage, cookies, history, dialogs or parent window.
- This version on any host other than a local server. A host has to serve the .bin files of data/flow/ as data; without them the page says which file is missing and shows no flow layer.

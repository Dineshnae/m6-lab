# NOTES: validation report

One command reads everything that exists and remakes `report/validation/` and `report/VALIDATION_REPORT.md`:

    python analysis/validation/run.py                      on a machine with the Python environment, in the repository
    analysis/validation/refresh.sh                         on the laptop (runs it on machine 2 and copies the result back)
    analysis/validation/refresh.sh --now                   the same without waiting for the queue, about half a minute. It takes up to
                                                           half a core from a solver run for 10 to 20 seconds; `renice` does not prevent that

`refresh.sh` reaches machine 2 through `tools/vm` and needs its address and key in `env/vm2.env` (see `env/vm.env.example`).

It works on partial data. A target whose runs are missing gets "not evaluated" with the reason. Run it after every batch.
It needs the records in `data/cases/<case_id>/`. A run folder is not a record; `m6lab case` makes one from it in about 1.5 seconds.
Until then the report says "the run has ended (converged), but its record is not in the case folder".

## Files

| file | content |
|---|---|
| `run.py` | the command. `--set KEY=VALUE` changes an entry of `config.json`, `--development LABEL` marks trial data and then needs `--out` and `--report` |
| `config.json` | input paths; early runs that count, by name and with a reason |
| `comments.json` | the author's answers to the marked questions of the report |
| `report_template.md` | text of the report. No typed numbers: the generator stops on a digit that is not a name |
| `to_app.py` | fills the validation part of the web app's file, writes `report/validation/app_report_fragment.json` |
| `refresh.sh` | runs all this on machine 2 for the laptop; `--test` runs the tests there |
| `m6val/rules.py` | targets, limits, selection rules. Checked against the text and the sha256 of the plan |
| `m6val/inputs.py` | reads records, campaign tables, tunnel table, NASA's files; hashes every file; decides which run counts |
| `m6val/ladder.py`, `verify.py` | grid uncertainty, V1 to V7 |
| `m6val/validate.py` | A1 to A4, all other tests, NASA's solutions, input uncertainty |
| `m6val/results.py`, `fields.py` | one dictionary with all numbers (`validation.json`), unit and definition of each |
| `m6val/tables.py`, `figures.py`, `report.py` | tables, figures, the generator |
| `evidence/` | facts that no record holds, read from the machines by `collect.sh` and `collect.py`: the frozen set-up of both solvers, SU2 with two limiters, the runs of this wing made before the plan, the scheme files of the plate runs, and how every campaign run ended (`lane_runs_m*.csv`, renewed by `refresh.sh`) |
| `tests/` | the tests; `synth.py` invents complete case sets with known answers |

Every number of `validation.json` has a unit and a definition in its block `fields`. A number is looked up as `block.field`, then as
`parent.field`, then as `field`. Grid names, stations and case ids are labels of a map, not fields. A test checks that none is missing.

## How the plan was read

The plan was not changed. Where its words leave room, the reading is fixed here and both results are printed where they differ.

- **V1, "same schemes and settings".** All schemes and the turbulence model are compared: the files `fvSchemes` and
  `turbulenceProperties` of every plate run must have the sha256 of the frozen wing set-up. "Finest grid run" is the finest grid with a
  finished run. A finer run that has not finished is named in the note of V1.
- **A2, "shock region".** Taps within 0.05 chord of a measured shock. A surface without a shock has no such region. Read
  literally on every surface, the rule removes more taps; the note of A2 says so if that changes the verdict.
- **A3 and V5, shock position.** Judged with the steepest compression of each curve, as written. A section can have two
  compressions of similar strength. The error on the compression that is steepest in the measurement (V5: in HiSA) is
  printed beside it and never replaces the first.
- **Grid study of the shock position.** Follows the compression that is steepest on the finest grid. Without this a change of
  the steeper compression would count as a grid error of half a chord.
- **V4.** The interval is the value at zero cell size plus and minus U95 of the finest grid. The interval around the value of
  the finest grid is printed too.
- **V2, V4, V6, V7 with three grids.** "Partly evaluated", with what the verdict would be. Four grids are the plan.
- **V5.** An SU2 run may end as a limit cycle (next section). SU2 with another limiter changes CL and CD by as much as the limits
  of V5; both numbers stand beside the result.
- **V6.** "Every reported coefficient" is read as every HiSA run that counts, also the runs of the dataset, because appendix A
  lists their coefficients. U_h is the one of the NASA case on the same grid. U_it is the larger of the value in the record and the
  change still to come after the last iteration (rule of `campaign/PLAN.md`, amendment of 2026-12-24, 01:25 IST). If the changes
  shrink, the rest is summed up with their ratio. If they go on in one direction without shrinking, the ratio is set to its limit of
  0.95 and the value is called "at least". If they show no trend, this part cannot be formed. The records hold no iteration history
  of CDp, CDv and Cp at the taps. V6 therefore stays "partly evaluated", and u_num has no iterative part. Both are said in the
  report. It needs a change in the monitor and in m6lab.
- **Group marked in advance** (alpha of 5 degrees or more at Mach 0.84 or more): nominal Mach number, so test 2565
  (measured Mach 0.8372) belongs to it.
- **u_D = 0.0100** as in the plan; two other readings beside it.

## Which runs count

The word "converged" alone is not enough. The report prints these rules in appendix B and the reason of every refusal in appendix A.

- **Complete:** five coefficients, all 271 taps once each, seven sections, the iteration history.
- **The right run:** Mach number, angle of attack, grid and solver as in the case id; Reynolds number per metre (within 0.1 %) and
  temperature (within 0.5 K) as in `campaign/cases.csv`; the number of cells as in `data/grids`; turbulence model, schemes and template as
  in the frozen set-up. Only scenario runs may differ, and they enter no target.
- **Settled:** the record names a stopping rule at least as strict as the campaign's, its ranges meet it, and its iteration history shows no
  wider range (margin 5 %).
- **Below 0.5 degrees** absolute ranges decide, whatever the monitor says (`campaign/PLAN.md`, amendment of 2026-12-24, 08:49 IST).
- **SU2, for V5 only:** a limit cycle within the ranges of the HiSA runs counts. Its coefficients are means over the window, and half the
  range enters U_it (amendment of 2026-12-24, 08:10 IST).
- **Copies:** a record in a folder with another name is never used. Two different records of one case that both pass cancel each other.
  The two early runs that the amendment of 2026-12-23, 19:17 IST made results are admitted by name in `config.json`.
- **A1 to A4** need all 271 taps of test 2308 and the tunnel table whose sha256 was recorded. A test is matched with a run only if their
  Reynolds numbers per metre agree within 2 %.
- **Runs that broke down** leave no record. They are listed in appendix A from the campaign tables and the lists in `evidence/`.
- **The dataset has a stricter rule** (`surrogate/m6/RULES.md`, section 1): it also limits the iterative uncertainty. A run can count here
  and be missing there. On 24 December this held for one run, `hisa_g2_m08349_a0565_swp`.

## Rules in the code that protect the report

- Cases that `campaign/cases.csv` does not mark public are only counted. If the name of one would reach any output, the run stops
  before it writes anything and does not print the name.
- `run.py` stops if the plan no longer has its recorded sha256.
- The generator stops on a missing value, a typed number, an open placeholder or one of the claims of
  `docs/research/vv-method.md` section 10. The texts for the web page go through the same check.
- The check of claims is a list of wordings. It cannot judge what a sentence means. A person has to read the report before it is
  published, above all the author's comments.

## Open points

- No history of CDp, CDv and Cp at the taps, see V6.
- Scenario runs (block S of `campaign/PLAN.md`) have their own section in the report. It says how many of the planned runs have ended, and
  names the others. Make the report again when a run ends.
- SU2's limiter was chosen after comparing with NASA's values (`cfd/su2/NOTES.md`), so V5 is weak evidence. The report says so.
- The plan's text gives a wrong clock time for itself (about 13:15; the hash was recorded at 12:51 IST). Left as it is and
  listed in the report under known problems.
- All parts have been used on real runs by now: V5 on G3, the two other conditions of V7, the input uncertainty, scenario runs and all 30
  tunnel tests. The tests of the code use invented data, because there the right answer is known.

## Tests and trial

State of 24 December 2026, after the repair that followed the independent check. All of it ran on machine 2. Paths that begin with `~/m6/`
are on that machine; those files are not part of the public copy.

- **Tests:** 234, all pass, about 2.5 minutes on one core (`refresh.sh --test`). They use invented sets of runs with known answers: grid
  families of known order, known bias and noise at the taps, targets that must come out met, missed or not evaluated, partial data,
  records that must be refused, hidden cases, and texts at which the generator must stop.
- **Deliberate faults:** 58 wrong changes of the code, one at a time. The tests pass without a fault and notice all 58
  (`~/m6/runs/validation/recheck/mutate.py`).
- **Damaged input:** 47 cases made from the trial records, for example a wrong Mach number, a missing tap, a stray copy, a changed plan, a
  hidden case. Each gives the right status and names the reason (`~/m6/runs/validation/recheck/short.py`).
- **Trial on 14 early runs** (`~/m6/runs/validation/trial/`). Its numbers are not results. 13 records count. Of the 273 values that
  the report had before and after the repair, 3 differ: the time of creation, the largest ratio of V6 (0.018 before, 0.027 now,
  because slow drift is counted) and the number of values of V6 without an extrapolation. The pressure at every tap is unchanged.
- **Trial on 43 public campaign runs** (`~/m6/runs/validation/prod/`; records made only for this test). 42 count.
  `hisa_g2_m09300_a0000_swp` does not: its CL still drifts at zero lift, and the campaign continues it for the same reason.
- **Second calculation:** A1 to A4 of g3, the uncertainty from four grids and the numbers of test 2308 on g2 were computed a second time with
  short scripts that use neither this code nor m6lab, with the same result.
- `~/m6/runs/validation/tmp/synthetic/` is a layout check with invented numbers for all 30 tests.

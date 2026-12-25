"""Scenario runs: they stay out of every other number, and the rule of campaign/PLAN.md is applied by itself."""
import json

import pytest

from m6val import nose, scenarios

GL, ST, S5, S3, SU = ("hisa_g2_m08372_a0606_scn_gl", "hisa_g2_m08372_a0606_scn_st", "hisa_g2_m08447_a0506_scn_gl", "hisa_g2_m08395_a0306_scn_gl", "su2_g2_m08372_a0606_scn")
SST6, SST3, UP, DOWN = "su2_g2_m08372_a0606_scn_sst", "su2_g2_m08395_a0306_scn_sst", "hisa_g2_m08395_a0336_scn_ap", "hisa_g2_m08395_a0276_scn_am"
FROZEN = "cellLimited faceLeastSquares linear 0.6"
SOURCE = {GL: "hisa_g2_m08359_a0408_tun", ST: "hisa_g2_m08359_a0408_tun", S5: "hisa_g2_m08359_a0408_tun", S3: "hisa_g2_m08395_a0306_tun", UP: "hisa_g2_m08395_a0306_tun", DOWN: "hisa_g2_m08395_a0306_tun"}


def base(fake):
    """The tunnel, the runs of the report at three tests and the rows of the four HiSA scenario runs."""
    fake.tests_ = [(2308, 0.8395, 3.06), (2564, 0.8447, 5.06), (2565, 0.8372, 6.06)]
    fake.tunnel(bias=0.0)
    fake.grids()
    for _, m, a in fake.tests_:
        fake.case("g2", m, a, "tun", dcp=0.02)
    for cid, tag, opt in ((GL, "scn_gl", '--grad-u "Gauss linear"'), (ST, "scn_st", ""), (S5, "scn_gl", '--grad-u "Gauss linear"'), (S3, "scn_gl", '--grad-u "Gauss linear"')):
        fake.row(cid, "hisa", "g2", int(cid[9:14]) / 1e4, int(cid[16:20]) / 100, tag)
        fake.rows[-1].update(make_args=opt, start="warm", start_from=SOURCE[cid])
    fake.write_table()


def finish(fake, *ids, **kw):
    """Records of finished scenario runs, from the planned start. A run with the plain gradient carries it in its record."""
    for cid in ids:
        solver, tag, extra = cid.split("_")[0], "scn", cid.split("_scn")[1].strip("_")
        fake.case("g2", int(cid.split("_")[2][1:]) / 1e4, int(cid.split("_")[3][1:]) / 100, tag, solver, extra=extra, public=False, **dict(dict(dcp=0.05), **kw))
        if extra == "gl":
            fake.edit(cid, lambda js: js["numerics"].update(grad_U="Gauss linear"))
        if extra == "sst":
            fake.edit(cid, lambda js: (js["model"].update(turbulence="SST", variant="SU2 SST_OPTIONS V2003m"), js["provenance"].update(template_hash="5" * 64)))
        if cid in SOURCE:
            fake.edit(cid, lambda js, s=SOURCE[cid]: js.update(start={"type": "warm", "from": s}))


def flows(monkeypatch, **share):
    """Shares of reversed flow in place of the wing surfaces that the invented records lack. Runs that are not named are attached."""
    def state(inp, case):
        v = share.get(case.id, 0.0)
        return dict(share=v, whole=v / 2, separated=v >= nose.LIMIT, stations={k: [0.03, 0.9] if v >= nose.LIMIT else None for k in (3, 4, 5)})
    monkeypatch.setattr(nose, "state", state)


def runs(J):
    return {r["case_id"]: r for r in J["scenarios"]["runs"]}


def test_none_finished(fake, go):
    base(fake)
    J, text, _ = go(fake)
    s = J["scenarios"]
    assert set(runs(J)) == {GL, ST, S5, S3, SU, SST6, SST3} and s["n_planned"] == 7 and s["n_finished"] == 0
    assert s["reading"]["outcome"] == "open" and "No scenario run has ended yet." in text and f"`{SU}`: not finished yet" in text and "with SU2: not finished yet" in text
    plan = " ".join((fake.root / "campaign/PLAN.md").read_text(encoding="utf-8").split())
    assert s["rule"].startswith("if the flow at 2565") and s["rule"] in plan and s["rule"] in text


def test_a_scenario_run_changes_no_other_number(fake, go, monkeypatch):
    """The whole report with and without the five records. Only the parts that are about scenario runs may differ."""
    flows(monkeypatch)
    base(fake)
    fake.case("g2")
    fake.case("g3")
    fake.nasa()
    fake.results(("hisa_g2_m08395_a0306_tun", "converged", 900, 60, "", "2026-12-24T10:00:00Z"))
    far = fake.root / "campaign/far_field.csv"
    far.write_text("case_id,ok,d_mach,d_alpha_deg,d_p_rel\nhisa_g2_m08395_a0306_tun,yes,1e-8,1e-8,1e-8\n")
    before, text0, _ = go(fake)
    finish(fake, GL, ST, S5, S3, SU, CL=0.4, CD=0.05, shift=0.1, dcp=0.2)
    fake.results(("hisa_g2_m08395_a0306_tun", "converged", 900, 60, "", "2026-12-24T10:00:00Z"), (GL, "failed", 40, 60, "broke down", "2026-12-24T11:00:00Z"), (GL, "converged", 900, 60, "", "2026-12-24T12:00:00Z"))
    far.write_text(far.read_text() + f"{GL},yes,3e-3,1e-8,1e-8\n")
    after, text1, _ = go(fake)
    own = {"scenarios", "created_utc", "files", "fields"}
    pick = lambda J: {k: v for k, v in J.items() if k not in own | {"values"}} | {"values": {k: v for k, v in J["values"].items() if k not in ("created", "n_scenarios", "n_scenarios_planned")}}
    a, b = pick(before), pick(after)
    assert before["scenarios"]["n_finished"] == 0 and after["scenarios"]["n_finished"] == 5
    for c in [c for J in (a, b) for c in J["cases"]]:
        c["used_for"] = [u for u in c["used_for"] if u != "base of a scenario run"]
    assert {k: b[k] == a[k] for k in a} == dict.fromkeys(a, True)
    assert not any("scn" in json.dumps(b[k]) for k in ("targets", "tests", "cases", "cases_not_run", "failed_runs", "iterative", "anchor"))
    head = lambda t: t.split("### Scenario runs")[0].split("\n", 4)[4]                                          # without the line with the time
    assert head(text0) == head(text1)


@pytest.mark.parametrize("sep, outcome", [((ST,), "set-up"), ((GL, ST, SU), "model"), ((), "start"), ((GL,), "start"), ((GL, ST), "other"), ((ST, SU), "other")])
def test_reading_follows_the_rule(fake, go, monkeypatch, sep, outcome):
    flows(monkeypatch, **{c: 0.4 for c in (*sep, "hisa_g2_m08372_a0606_tun")})
    base(fake)
    finish(fake, GL, ST, SU)
    J, text, _ = go(fake)
    r = J["scenarios"]["reading"]
    assert r["outcome"] == outcome and r["text"] in " ".join(text.replace("\N{MINUS SIGN}", "-").split()) and all(q["settled"] and q["as_planned"] for q in runs(J).values() if "settled" in q)


def test_limit_of_separated_flow_is_the_one_of_the_plan(fake, go, monkeypatch):
    flows(monkeypatch, **{ST: 0.05, GL: 0.0499, SU: 0.0499})
    base(fake)
    finish(fake, GL, ST, SU)
    assert go(fake)[0]["scenarios"]["reading"]["outcome"] == "set-up"


@pytest.mark.parametrize("case", ["lost option in the record", "lost option in the run folder", "other limiter", "began from a uniform flow", "began from another run", "not settled", "missing"])
def test_no_reading_without_three_good_runs(fake, go, monkeypatch, case):
    """A run that lost its option or its start, changed something else, has not settled or is missing leaves the cause open, and the report says why."""
    flows(monkeypatch, **{ST: 0.4})
    base(fake)
    finish(fake, ST, SU, *(() if case in ("not settled", "missing") else (GL,)))
    word = "the run did not use the planned settings"
    if case == "lost option in the record":
        fake.edit(GL, lambda js: js["numerics"].update(grad_U=FROZEN))
    elif case == "lost option in the run folder":
        fake.layer(**{GL: (0.03, FROZEN)})
    elif case == "other limiter":
        fake.edit(GL, lambda js: js["numerics"].update(limiter="wMUSCL"))
    elif case == "began from a uniform flow":
        fake.edit(GL, lambda js: js.update(start={"type": "cold", "from": None}))
        word = f"the run began from a uniform flow and not from `{SOURCE[GL]}` as planned"
    elif case == "began from another run":
        fake.edit(GL, lambda js: js.update(start={"type": "warm", "from": "hisa_g2_m08372_a0606_tun"}))
        word = f"the run began from `hisa_g2_m08372_a0606_tun` and not from `{SOURCE[GL]}` as planned"
    elif case == "not settled":
        finish(fake, GL, status="max_iter")
        word = "not settled"
    else:
        word = "not finished yet"
    J, text, _ = go(fake)
    s = J["scenarios"]
    assert s["reading"]["outcome"] == "open" and word in s["reading"]["text"] and "the cause of the failure stays open" in text
    assert any(q.startswith(f"`{GL}`") for q in s["open"])
    if case == "not settled":
        assert runs(J)[GL]["settled"] is False and runs(J)[GL]["tunnel"]["rms"] > 0 and "not settled" in text            # shown, but not read


def test_the_attached_start_must_have_been_the_start(fake, go, monkeypatch):
    """A frozen-settings run that broke down is repeated from a uniform flow. Its settings are right, but it says nothing about the attached start."""
    flows(monkeypatch)
    base(fake)
    finish(fake, GL, ST, SU)
    assert go(fake)[0]["scenarios"]["reading"]["outcome"] == "start"
    fake.edit(ST, lambda js: js.update(start={"type": "cold", "from": None}))
    J, text, _ = go(fake)
    r = J["scenarios"]["reading"]
    assert r["outcome"] == "open" and "the frozen settings from an attached start: the run began from a uniform flow" in r["text"] and "depends on the start" not in r["text"]
    assert runs(J)[ST]["as_planned"] is False and runs(J)[ST]["tunnel"]["rms"] > 0


def test_options_of_the_pseudo_time_step_make_no_variant_but_are_named(fake, go, monkeypatch):
    """The rows may carry the ramp of the runs of the report. Another ramp than there is said in the text, and in the reading if it blurs the effect of the start."""
    flows(monkeypatch)
    base(fake)
    for r in fake.rows:
        if r["case_id"] in (GL, ST):
            r["make_args"] = (r["make_args"] + " --cfl-init 1.0 --cfl-max 50").strip()
    fake.write_table()
    finish(fake, GL, ST, SU)
    J, text, _ = go(fake)
    s = J["scenarios"]
    assert {k: runs(J)[k]["kind"] for k in (GL, ST, SU)} == {GL: "gauss", ST: "frozen", SU: "su2"} and s["reading"]["outcome"] == "start"
    assert s["ramp_text"] is None and "Another ramp" not in text and "cannot be told apart" not in s["reading"]["text"]
    fake.edit(ST, lambda js: js["numerics"].update(cfl_init=1.0, cfl_max=50))
    J, text, _ = go(fake)
    s = J["scenarios"]
    assert runs(J)[ST]["as_planned"] and runs(J)[ST]["other_ramp"] == [1.0, 50.0, 0.1, 20.0] and runs(J)[GL]["other_ramp"] is None
    assert f"`{ST}` (1 to 50 instead of 0.1 to 20)" in text and s["reading"]["outcome"] == "start" and "cannot be told apart" in s["reading"]["text"]


def test_a_quiet_limit_cycle_is_settled_and_a_noisy_one_is_not(fake, go, monkeypatch):
    flows(monkeypatch, **{ST: 0.4})
    base(fake)
    finish(fake, GL, ST)
    finish(fake, SU, status="limit_cycle", wobble=(1e-5, 1e-5, 1e-5))
    assert go(fake)[0]["scenarios"]["reading"]["outcome"] == "set-up"
    finish(fake, SU, status="limit_cycle", wobble=(5e-3, 1e-4, 1e-3))
    J, _, _ = go(fake)
    assert J["scenarios"]["reading"]["outcome"] == "open" and runs(J)[SU]["settled"] is False


def test_numbers_and_figure(fake, go, monkeypatch):
    flows(monkeypatch, **{ST: 0.4, "hisa_g2_m08372_a0606_tun": 0.6})
    base(fake)
    finish(fake, GL, ST, SU)
    fake.layer(**{GL: (0.0005, "Gauss linear"), ST: (0.03, FROZEN)})
    J, text, out = go(fake, figures=True)
    r = runs(J)[GL]
    assert r["test"] == 2565 and r["base"] == "hisa_g2_m08372_a0606_tun" and r["turbulent_from"] == 0.0005 and r["grad_U_file"] == "Gauss linear"
    assert r["change"]["rms"] == pytest.approx(0.03, abs=2e-4) and all(v == pytest.approx(0.03, abs=2e-4) for v in r["change"]["sections"].values())       # 0.05 against 0.02 in the run of the report
    assert r["tunnel"]["rms"] > J["scenarios"]["base"][0]["tunnel"]["rms"] > 0
    fig = next(f for f in J["figures"] if f["name"] == "scenario_cp")
    assert (out / "figures/scenario_cp.png").stat().st_size > 10_000 and set(fig["data"]) == {GL, ST, SU, "hisa_g2_m08372_a0606_tun"}
    assert (out / "tables/scenarios.csv").read_text().count("scn") == 7 and "Ended so far: 3 of 7 planned runs." in text


def test_a_run_at_its_iteration_limit_reads_well(fake, go, monkeypatch):
    """The first real run, SU2, ended that way. Shown with its state, not read, and the position in the layer with enough digits."""
    flows(monkeypatch, **{SU: 0.68})
    base(fake)
    finish(fake, SU, status="not_converged")
    fake.layer(**{SU: (0.0005, None)})
    J, text, _ = go(fake)
    r, row = J["scenarios"]["reading"], next(q for q in text.splitlines() if q.startswith("| 2565 | SU2"))
    assert r["outcome"] == "open" and "so it has not settled" in r["text"] and "((" not in r["text"] and "))" not in r["text"]
    assert "| not converged |" in row and "| 0.0005 |" in row and "Ended so far: 1 of 7 planned runs." in text


@pytest.mark.parametrize("separated", [True, False])
def test_an_unsettled_run_among_three_that_separate(fake, go, monkeypatch, separated):
    """The rule stays unapplied. Beside it the report says what all three runs show, but only if none of them looks attached."""
    flows(monkeypatch, **{GL: 0.6, SU: 0.7, ST: 0.65 if separated else 0.0})
    base(fake)
    finish(fake, GL, SU)
    finish(fake, ST, status="limit_cycle")
    fake.edit(ST, lambda js: js["convergence"].update(CL_window_range_pct=0.16, CD_window_range_counts=0.94))
    J, text, _ = go(fake)
    r = J["scenarios"]["reading"]
    assert r["outcome"] == "open" and "so it has not settled" in r["text"] and "By the rule" not in r["text"]
    assert ("Beside the rule" in r["text"]) == separated and ("from an attached start by 0.16 % in CL and 0.9 counts in CD (limits 0.1 % and 0.5 count)" in text) == separated


G3 = "hisa_g3_m08372_a0606_scn"


@pytest.mark.parametrize("share, status, outcome", [(0.5, "converged", "separated"), (0.049, "converged", "attached"), (0.5, "not_converged", "open"), (0.5, None, "open")])
def test_the_run_on_the_finer_grid_has_its_own_rule(fake, go, monkeypatch, share, status, outcome):
    """It is no part of the rule for the three runs on G2, it is held against the run of the report on G2, and the plan's words for it stand in the report."""
    flows(monkeypatch, **{GL: 0.6, SU: 0.7, ST: 0.65, G3: share, "hisa_g2_m08372_a0606_tun": 0.6})
    base(fake)
    fake.row(G3, "hisa", "g3", 0.8372, 6.06, "scn")
    fake.rows[-1].update(make_args="", start="mapped", start_from="hisa_g2_m08372_a0606_tun")
    fake.write_table()
    finish(fake, GL, ST, SU)
    if status:
        fake.case("g3", 0.8372, 6.06, "scn", public=False, dcp=0.05, status=status)
        fake.edit(G3, lambda js: js.update(start={"type": "mapped", "from": "hisa_g2_m08372_a0606_tun"}))
    J, text, _ = go(fake)
    s, flat = J["scenarios"], " ".join(text.replace("\N{MINUS SIGN}", "-").split())
    assert s["reading"]["outcome"] == "model" and s["reading"]["text"] in flat and s["n_planned"] == 8
    assert s["grid"]["outcome"] == outcome and s["grid"]["text"] in flat and s["grid"]["rule"] in flat and s["grid"]["rule"].startswith("if it separates, a grid with")
    assert ("does not remove the separation" in s["grid"]["text"]) == (outcome == "separated") and ("is withdrawn" in s["grid"]["text"]) == (outcome == "attached")
    r = runs(J)[G3]
    assert r["base"] == "hisa_g2_m08372_a0606_tun" and r["what"] == "HiSA, frozen settings, grid G3"
    if status:
        assert 0.02 < r["change"]["rms"] < 0.04 and s["grid"]["factor"] == pytest.approx(958320 / 368640)


@pytest.mark.parametrize("share, status, outcome", [(0.5, "converged", "separated"), (0.049, "converged", "attached"), (0.5, "not_converged", "open"), (0.5, None, "open")])
def test_the_run_with_the_other_turbulence_model_has_its_own_rule(fake, go, monkeypatch, share, status, outcome):
    """It is no part of the rule for the three runs with Spalart-Allmaras. Only the model may differ from the frozen settings of SU2."""
    flows(monkeypatch, **{GL: 0.6, SU: 0.7, ST: 0.65, SST6: share, "hisa_g2_m08372_a0606_tun": 0.6})
    base(fake)
    finish(fake, GL, ST, SU, SST3)
    if status:
        finish(fake, SST6, status=status)
    J, text, _ = go(fake)
    s, flat = J["scenarios"], " ".join(text.replace("\N{MINUS SIGN}", "-").split())
    assert s["reading"]["outcome"] == "model" and s["reading"]["text"] in flat and s["grid"]["outcome"] is None
    assert s["model"]["outcome"] == outcome and s["model"]["text"] in flat and s["model"]["rule"] in flat and s["model"]["rule"].startswith("if it separates, the failure is not special to")
    assert ("is not special to" in s["model"]["text"]) == (outcome == "separated") and ("comes from the Spalart-Allmaras model" in s["model"]["text"]) == (outcome == "attached")
    r = runs(J)[SST3]
    assert r["what"] == "SU2 with the SST model, otherwise its frozen settings" and r["as_planned"] and r["base"] == "hisa_g2_m08395_a0306_tun"


@pytest.mark.parametrize("change, words", [(lambda js: js["model"].update(turbulence="SA"), "did not use the SST model"), (lambda js: js["numerics"].update(limiter="NONE"), "did not use the planned settings")])
def test_a_run_with_the_other_model_must_differ_in_the_model_alone(fake, go, monkeypatch, change, words):
    flows(monkeypatch, **{SST6: 0.5})
    base(fake)
    finish(fake, SST6)
    fake.edit(SST6, change)
    J, _text, _ = go(fake)
    assert J["scenarios"]["model"]["outcome"] == "open" and words in J["scenarios"]["model"]["text"]


def test_runs_at_another_angle_are_held_against_the_test_of_their_note(fake, go, monkeypatch):
    flows(monkeypatch)
    base(fake)
    for cid, alpha, tag, word in ((UP, 3.36, "scn_ap", "higher"), (DOWN, 2.76, "scn_am", "lower")):
        fake.row(cid, "hisa", "g2", 0.8395, alpha, tag)
        fake.rows[-1].update(make_args="--cfl-init 1.0 --cfl-max 50", start="warm", start_from=SOURCE[cid], note=f"scenario: test 2308, angle of attack 0.3 degrees {word}")
    fake.write_table()
    finish(fake, UP)
    J, text, _ = go(fake)
    assert J["scenarios"]["angle_text"] is None and "An error of the flow angle" not in text                # one of two runs is no answer
    finish(fake, DOWN)
    J, text, _ = go(fake)
    r = runs(J)
    assert [r[c]["test"] for c in (UP, DOWN)] == [2308, 2308] and [r[c]["what"] for c in (UP, DOWN)] == ["HiSA, frozen settings, +0.3 degrees", "HiSA, frozen settings, -0.3 degrees"]
    assert all(r[c]["base"] == "hisa_g2_m08395_a0306_tun" and r[c]["tunnel"] and r[c]["change"] for c in (UP, DOWN))
    assert "With -0.3 degrees and +0.3 degrees the pressure" in J["scenarios"]["angle_text"] and "An error of the flow angle does little at test 2308." in text


def test_scenario_run_at_another_condition_is_only_listed(fake, go, monkeypatch):
    """The runs that the validation plan had foreseen would be shown too, without a test to hold them against."""
    flows(monkeypatch)
    base(fake)
    fake.case("g2", 0.8395, 3.36, "scn", dcp=0.03)
    fake.write_table()
    J, _text, _ = go(fake)
    r = runs(J)["hisa_g2_m08395_a0336_scn"]
    assert J["scenarios"]["grid"]["outcome"] is None and "How that run would be read" not in _text
    assert r["test"] is None and r["base"] is None and r["tunnel"] is None and sum(t.get("counted", False) for t in J["tests"]) == 3


def test_kind_of_a_run():
    assert scenarios.kind(dict(solver="su2")) == "su2" and scenarios.kind(dict(solver="su2", tag="scn_sst")) == "sst" and scenarios.kind(dict(solver="hisa", make_args="")) == "frozen"
    assert scenarios.kind(dict(solver="hisa", make_args='--grad-u "Gauss linear"')) == "gauss" == scenarios.kind(dict(solver="hisa", make_args='--cfl-init 1.0 --cfl-max 50 --grad-u "Gauss linear"'))
    assert scenarios.kind(dict(solver="hisa", make_args="--cfl-init 1.0 --cfl-max 50")) == "frozen" and scenarios.kind(dict(solver="hisa", make_args="--limiter wMUSCL")) == "other"

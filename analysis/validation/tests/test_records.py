"""Records that must not be trusted: another set-up, another condition, copies, gaps, runs that broke down, runs that have not settled.

Every test changes one thing in an invented record and checks that the run is refused with the right reason, and that the target it feeds says so."""
import csv
import io
import json
import runpy
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import target
from m6lab import ref

G3, TEST = "hisa_g3_m08400_a0306_nasa", "hisa_g3_m08395_a0306_tun"


def record(J, cid):
    return next(c for c in J["cases"] if c["case_id"] == cid)


def refused(J, cid, word, tid="V3"):
    """The record is listed, does not count, and record and target give the reason."""
    c = record(J, cid)
    assert not c["counted"] and word in c["reason"], c["reason"]
    t = target(J, tid)
    assert t["status"] == "not evaluated" and t["met"] is None and word in t["reason"], t["reason"]


# ---------------------------------------------------------------- condition, grid, set-up
@pytest.mark.parametrize("change, word", [
    (lambda j: j["condition"].update(mach=0.8395), "the condition in the record does not agree with the case id"),
    (lambda j: j["condition"].update(alpha_deg=3.0), "the condition in the record does not agree with the case id"),
    (lambda j: j["condition"].update(re=1.6e7), "the Reynolds number per metre is +9.6 % off the planned one"),
    (lambda j: j["condition"].update(re_length_m=ref.MAC_EXP), "the Reynolds number per metre is +"),
    (lambda j: j["condition"].pop("re"), "the record does not state its Reynolds number"),
    (lambda j: j["condition"].update(T_inf=250.0), "free-stream temperature 250 K instead of 300 K"),
    (lambda j: j["condition"].update(T_inf=None), "the record does not state the free-stream temperature"),
    (lambda j: j.update(n_cells=368640), "368,640 cells, but G3 has 958,320"),
    (lambda j: j.pop("n_cells"), "the record does not state its number of cells"),
    (lambda j: j.update(grid_id="g2"), "the grid in the record does not agree with the case id"),
    (lambda j: j.update(solver="su2"), "the solver in the record does not agree with the case id"),
    (lambda j: j["model"].update(turbulence="kOmegaSST"), "turbulence model kOmegaSST instead of SpalartAllmaras"),
    (lambda j: j["model"].pop("turbulence"), "turbulence model not stated"),
    (lambda j: j["numerics"].update(flux="HLLC"), "flux HLLC instead of AUSMPlusUp"),
    (lambda j: j["numerics"].update(limiter="upwind"), "limiter upwind instead of wVanLeer"),
    (lambda j: j["provenance"].update(template_hash="ffffffff00"), "another template (ffffffff instead of t0)"),
])
def test_a_record_with_another_condition_or_set_up_is_refused(fake, go, change, word):
    fake.grids()
    fake.case("g3")
    fake.write_table()
    fake.edit(G3, change)
    refused(go(fake)[0], G3, word)


def test_settings_of_the_path_may_differ(fake, go):
    """Relaxation and CFL number change the way to the steady state, not the discrete equations (m6lab.cli._same_setup)."""
    fake.case("g3")
    fake.write_table()
    fake.edit(G3, lambda j: j["numerics"].update(relax_nuTilda=0.3, cfl_max=10))
    J, _, _ = go(fake)
    assert record(J, G3)["counted"] and target(J, "V3")["met"] is True


@pytest.mark.parametrize("key, value, word", [("mach", "", "no number for mach"), ("re", "x", "no number for re"), ("re_length", "span", "the length of the Reynolds number is not known"),
                                              ("mach", 0.80, "its values do not agree with its id"), ("grid", "g2", "its values do not agree with its id")])
def test_a_broken_row_of_the_case_table_stops_only_its_case(fake, go, key, value, word):
    """The run is refused, because its record cannot be compared with the plan. Nothing else is lost, and Python does not stop."""
    fake.tunnel()
    fake.case("g3")
    fake.rows[-1][key] = value
    fake.case("g3", 0.8395, 3.06, "tun", dcp=0.02)
    fake.write_table()
    J, _, _ = go(fake)
    refused(J, G3, word)
    assert any(f"row {G3}: {word}" in p for p in J["problems"]) and target(J, "A1")["met"] is True


# ---------------------------------------------------------------- gaps
def _nan(q):
    return lambda t: t.assign(cp=t.cp.where(~((t.section == 3) & (t.tap == 10))))


@pytest.mark.parametrize("cid, change, word, tid", [
    (G3, lambda f: f.edit(G3, lambda j: j["coefficients"].pop("CD")), "case.json has no number for CD", "V3"),
    (G3, lambda f: f.edit(G3, lambda j: j["coefficients"].update(CD=float("nan"))), "case.json has no number for CD", "V3"),
    (G3, lambda f: f.edit(G3, lambda j: j["condition"].update(mach=None)), "the record has no condition", "V3"),
    (G3, lambda f: f.edit(G3, lambda j: j.pop("condition")), "the record has no condition", "V3"),
    (TEST, lambda f: f.edit_csv(TEST, "taps.csv", lambda t: pd.concat([t, t.iloc[:1]])), "taps.csv lists a tap twice", "A1"),
    (TEST, lambda f: f.edit_csv(TEST, "taps.csv", lambda t: t[~((t.section == 3) & (t.tap == 10))]), "taps.csv has 270 taps instead of 271", "A1"),
    (TEST, lambda f: f.edit_csv(TEST, "taps.csv", _nan("cp")), "taps.csv has no Cp at 1 tap(s)", "A1"),
    (TEST, lambda f: (f.root / "data/cases" / TEST / "taps.csv").unlink(), "taps.csv is missing", "A1"),
    (TEST, lambda f: f.edit_csv(TEST, "sections.csv", lambda t: t[t.eta != ref.STATIONS[6]]), "sections.csv has no curve at station 6", "A1"),
    (TEST, lambda f: f.edit_csv(TEST, "history.csv", lambda t: t.assign(CL=t.CL.where(t.iteration != 990))), "history.csv has gaps in its last iterations", "A1"),
])
def test_an_incomplete_record_is_refused(fake, go, cid, change, word, tid):
    fake.tunnel()
    fake.case("g3")
    fake.case("g3", 0.8395, 3.06, "tun", dcp=0.02)
    fake.write_table()
    change(fake)
    J, _, _ = go(fake, figures=True)
    refused(J, cid, word, tid)
    other = {"V3": "A1", "A1": "V3"}[tid]
    assert target(J, other)["met"] is True                                      # the other record still counts
    if "taps.csv" in word:
        assert target(J, tid)["note"] is None                                   # no number is formed from a curve with a gap, not even for information


def test_a_tap_with_a_wrong_number(fake, go):
    """271 taps, none twice, but one has a number that no tap of the tunnel table has. No value is made up for the one that is missing."""
    fake.tunnel()
    fake.case("g3", 0.8395, 3.06, "tun", dcp=0.02)
    fake.case("g2", 0.8395, 3.06, "tun", dcp=0.02)
    fake.write_table()
    for cid in (TEST, TEST.replace("g3", "g2")):
        fake.edit_csv(cid, "taps.csv", lambda t: t.assign(tap=t.tap.where(~((t.section == 3) & (t.tap == 10)), 99)))
    J, _, _ = go(fake)
    a = target(J, "A1")
    assert a["status"] == "not evaluated" and a["met"] is None and a["reason"] == "HiSA on G3 at test 2308: the record does not cover all taps"
    t = next(t for t in J["tests"] if t["test"] == 2308)
    assert t["counted"] is False and t["reason"] == "the record does not cover all taps" and t.get("rms") is None


def test_a_gap_on_one_grid_ends_the_grid_study(fake, go):
    for g in ("g1", "g2", "g3", "g4"):
        fake.case(g)
    fake.write_table()
    fake.edit("hisa_g1_m08400_a0306_nasa", lambda j: j["coefficients"].pop("CD"))
    J, _, _ = go(fake, figures=True)
    v = target(J, "V2")
    assert v["status"] == "not evaluated" and "G1, case.json has no number for CD" in v["reason"]
    assert target(J, "V7")["status"] == "partly evaluated" and target(J, "V7")["met"] is None and J["grid_study"]["kind"] == "provisional"


def test_a_file_that_is_cut_short(fake, go):
    fake.case("g3")
    fake.write_table()
    p = fake.root / "data/cases" / G3 / "case.json"
    p.write_text(p.read_text()[:300])
    fake.results((G3, "converged", 1000, 1200, "", "2026-12-24T00:00:00Z"))
    J, _, _ = go(fake)
    v = target(J, "V3")
    assert v["status"] == "not evaluated" and any(f"{G3}: unreadable record" in q for q in J["problems"])
    assert v["reason"] == "HiSA on G3 at the NASA case: the run has ended (converged), but its record cannot be read"


# ---------------------------------------------------------------- copies
@pytest.mark.parametrize("name", ["backup_of_g3", TEST + ".old", "a_copy"])
def test_a_forgotten_copy_is_never_used(fake, go, name):
    """The copy holds other numbers and its folder can sort before the right one. It neither replaces the record nor blocks it."""
    fake.tunnel()
    fake.case("g3", 0.8395, 3.06, "tun", dcp=0.02)
    fake.write_table()
    d = fake.root / "data/cases"
    shutil.copytree(d / TEST, d / name)
    fake.edit_csv(name, "taps.csv", lambda t: t.assign(cp=t.cp + 0.5))
    J, text, _ = go(fake)
    assert len(J["cases"]) == 1 and target(J, "A1")["met"] is True
    assert any("1 folder(s) hold a record whose case id is not the name of the folder" in q for q in J["problems"]) and "is not the name of the folder" in text


@pytest.mark.parametrize("name, counts", [("early", True), ("late", False)])
def test_an_early_run_in_the_folder_of_its_case(fake, go, name, counts):
    """campaign/PLAN.md made two early runs results. m6lab names their records with the suffix. The names are listed in config.json, others are refused."""
    fake.case("g3")
    fake.write_table()
    fake.edit(G3, lambda j: j.update(case_id=f"{G3}_{name}"))
    J, text, _ = go(fake)
    if counts:
        c = record(J, G3)
        assert c["counted"] and f"started as {G3}_early" in c["reason"] and "19:17 IST" in c["reason"] and target(J, "V3")["met"] is True
        assert f"{G3}_early" in text and not any(r["case_id"] == G3 for r in J["cases_not_run"])
    else:
        assert J["cases"] == [] and target(J, "V3")["status"] == "not evaluated"
        assert f"{G3}: the record in this folder is that of {G3}_late. It is not used, because config.json does not admit it" in J["problems"]


def _two_folders(fake, change):
    """The same case in two configured folders, the second one changed."""
    fake.tunnel()
    fake.case("g3", 0.8395, 3.06, "tun", dcp=0.02)
    fake.write_table()
    shutil.copytree(fake.root / "data/cases" / TEST, fake.root / "data/cases_b" / TEST)
    if change:
        change("data/cases_b")
    return f"cases={fake.root / 'data/cases_b'},{fake.root / 'data/cases'}"


def test_two_equal_records(fake, go):
    J, _, _ = go(fake, "--set", _two_folders(fake, None))
    assert target(J, "A1")["met"] is True and any("more than once with the same content" in n for n in J["notes"])


def test_two_different_records_that_both_pass(fake, go):
    """Nothing says which one is right, so none is used."""
    J, _, _ = go(fake, "--set", _two_folders(fake, lambda d: fake.edit_csv(TEST, "taps.csv", lambda t: t.assign(cp=t.cp + 0.5), folder=d)))
    refused(J, TEST, "different records of this case pass the rules", "A1")
    assert len(J["cases"]) == 1 and any("None is used" in q for q in J["problems"])
    assert target(J, "A1")["note"] is None and target(J, "A3")["note"] is None                # no number of either record is shown


def test_two_different_records_of_which_one_passes(fake, go):
    J, _, _ = go(fake, "--set", _two_folders(fake, lambda d: fake.edit(TEST, lambda j: j["convergence"].update(status="not_converged"), folder=d)))
    assert target(J, "A1")["met"] is True and any("passes the rules; it is used" in q for q in J["problems"])


# ---------------------------------------------------------------- runs without a record
def test_runs_that_broke_down_are_listed(fake, go):
    """A run that failed leaves no record. The campaign table is then the only place that knows of it."""
    fake.tunnel()
    fake.row("hisa_g2_m08386_a0206_tun", "hisa", "g2", 0.8386, 2.06, "tun")
    fake.row("hisa_g2_m08399_a0406_tun", "hisa", "g2", 0.8399, 4.06, "tun")
    fake.row(G3, "hisa", "g3", 0.84, 3.06, "nasa")
    fake.case("g2", 0.8395, 3.06, "tun")
    fake.write_table()
    fake.results(("hisa_g2_m08386_a0206_tun", "failed", 812, 900, "diverged after 812 iterations", "2026-12-24T01:00:00Z"),
                 (G3, "interrupted", 300, 700, "machine stopped", "2026-12-24T01:00:00Z"), (G3, "running", 100, "", "", ""),
                 ("hisa_g2_m08395_a0306_tun", "failed", 20, 30, "first attempt", "2026-12-23T23:00:00Z"),
                 ("hisa_g2_m08395_a0306_tun", "converged", 1000, 1200, "", "2026-12-24T00:00:00Z"),
                 ("hisa_g2_m07777_a0777_swp", "failed", 5, 5, "not public", "2026-12-24T01:00:00Z"))
    J, text, out = go(fake, figures=True)
    lost = next(t for t in J["tests"] if t["test"] == 2307)
    assert lost["status"] == "failed" and lost["reason"] == "the run failed (diverged after 812 iterations)"
    assert {(r["case_id"], r["status"], r["afterwards"]) for r in J["failed_runs"]} == {
        ("hisa_g2_m08386_a0206_tun", "failed", "not repeated so far"), (G3, "interrupted", "repeated; the new run has not finished"),
        ("hisa_g2_m08395_a0306_tun", "failed", "repeated; the record of the new run says converged")}
    assert "hisa_g2_m08386_a0206_tun | failed | 812 |" in text and "diverged after 812 iterations" in text and "No such run, by" not in text
    assert target(J, "V3")["reason"] == "HiSA on G3 at the NASA case: the run has not finished"
    assert {r["case_id"]: r["reason"] for r in J["cases_not_run"]}["hisa_g2_m08399_a0406_tun"] == "no run yet"
    assert "m07777" not in json.dumps(J) + text and len(pd.read_csv(out / "tables/failed_runs.csv")) == 3      # an id that is not public is never printed


def test_the_list_of_ended_runs(tmp_path, monkeypatch, capsys):
    """evidence/collect.py lanes: one row per attempt, only public ids, and the wall time of all starts of a run that was continued."""
    runs = tmp_path / "m6/runs/campaign"

    def run(name, summary=None, *clocks):
        (runs / name).mkdir(parents=True)
        if summary:
            (runs / name / "run_summary.json").write_text(json.dumps(summary))
        for i, t in enumerate(clocks):
            (runs / name / f"log.hisa.{i}").write_text("Time = 1\nExecutionTime = 1 s  ClockTime = 1 s\n" + "x" * 30000 + f"\nExecutionTime = 9 s  ClockTime = {t} s\n\nEnd\n")

    ended = lambda s, t: dict(status=s, iterations=900, stop_reason=f"{s} at iteration 890", run=dict(wall_time_s=t))
    run("hisa_g2_a", ended("converged", 20.4), 100, 20)                      # continued once: the summary knows the last start only
    run("hisa_g2_b", ended("converged", 50.0), 50)
    run("hisa_g2_b.failed1766500000", ended("converged", 7.0), 7)            # set aside by the lane script: not a result, whatever its summary says
    (runs / "hisa_g2_b.failed1766500000/stop_note.txt").write_text("stopped from outside,\nnot by the solver\n")
    (runs / "hisa_g2_b/stop_note.txt").write_text("a run that counts keeps its own note\n")
    run("hisa_g2_c")
    run("hisa_g2_c.partial1766500000")
    run("hisa_g2_secret", ended("converged", 1.0), 1)
    run("hisa_g2_unknown", ended("converged", 1.0), 1)
    table = "case_id,visibility\nhisa_g2_a,public\nhisa_g2_b,public\nhisa_g2_c,public\nhisa_g2_secret,hidden\n"
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["-", "lanes"])
    runpy.run_path(str(Path(__file__).parents[1] / "evidence/collect.py"), init_globals=dict(TABLE=table), run_name="__main__")
    table = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [r["notes"] for r in table if r["case_id"] == "hisa_g2_b"] == ["stopped from outside, not by the solver", "converged at iteration 890"]
    rows = [(r["case_id"], r["status"], r["wall_time_s"]) for r in table]
    assert sorted(rows) == [("hisa_g2_a", "converged", "120.0"), ("hisa_g2_b", "converged", "50.0"), ("hisa_g2_b", "failed", "7.0"),
                            ("hisa_g2_c", "interrupted", ""), ("hisa_g2_c", "running", "")]


def test_without_campaign_tables_the_report_says_so(fake, go):
    fake.write_table()
    _, text, _ = go(fake)
    a = text[text.index("Runs that broke down or were interrupted"):]
    assert "No such run, by" not in a and "Not known, because no campaign table was found." in a[:600]


def test_free_stream_read_back_from_the_solutions(fake, go):
    """campaign/far_field.csv: the report gives the number of runs and the largest difference, and a run with a leftover free stream is a problem."""
    ids = [fake.case(g) for g in ("g1", "g2", "g3")]
    fake.write_table()
    _, text, _ = go(fake)
    assert "read back from the far field" not in text
    head = "case_id,iteration,d_mach,d_alpha_deg,d_p_rel,d_T_rel,d_given_rel,ok\n"
    table = fake.root / "campaign/far_field.csv"
    table.write_text(head + f"{ids[0]},900,-1.0e-07,2.0e-06,3.0e-07,1e-7,1e-12,yes\n{ids[1]},900,2.5e-07,-1.0e-06,1.0e-07,1e-7,1e-12,yes\nnot_public,900,0.5,1,1,1,1,no\n")
    J, text, _ = go(fake)
    v = {k: J["values"][f"freestream.{k}"]["value"] for k in ("n", "n_ok", "mach", "alpha_deg", "p_percent")}
    assert v == dict(n=2, n_ok=2, mach=2.5e-07, alpha_deg=2.0e-06, p_percent=pytest.approx(3.0e-05))
    assert "from the far field of 2 stored solutions" in text and "2 agree. The largest difference is 2.5e−07 in Mach number" in text
    table.write_text(head + f"{ids[0]},900,2.0e-02,2.0e-06,3.0e-07,1e-7,1e-12,no\n")
    J, text, _ = go(fake)
    assert J["values"]["freestream.n_ok"]["value"] == 0
    assert f"{ids[0]}: the free stream in its stored solution is not that of its condition" in json.dumps(J)
    assert "Every cell:" not in text                                           # a table from before the cells were looked at
    more = head.strip() + ",t_min_rel,t_max_rel,cells_cold,cells_hot\n"
    table.write_text(more + f"{ids[0]},900,0,0,0,0,0,yes,0.6400,1.0800,0,3\n{ids[1]},900,0,0,0,0,0,yes,0.7000,1.1200,0,1\n")
    J, text, _ = go(fake)
    v = {k: J["values"][f"cells.{k}"]["value"] for k in ("n", "n_broken", "mach_max", "hot_max", "hot_percent")}
    assert v == dict(n=2, n_broken=0, mach_max=pytest.approx((5 * 0.36 / 0.64) ** 0.5), hot_max=3, hot_percent=pytest.approx(12))
    assert "0 of 2 have a cell colder" in text and "at most 3 cells of one run, and by 12 % in the worst cell" in text
    table.write_text(more + f"{ids[0]},900,0,0,0,0,0,yes,0.0040,1.0800,4,3\n")
    J, _, _ = go(fake)
    assert f"{ids[0]}: 4 cells of its stored solution are impossibly cold" in json.dumps(J)


# ---------------------------------------------------------------- settled or not
def test_near_zero_lift_absolute_ranges_decide(fake, go):
    """campaign/PLAN.md, 2026-12-24 08:49 IST. At zero lift a percentage of CL means nothing, so the word of the monitor does not count."""
    small = (1.0e-5, 5.0e-6, 1.0e-5)
    for g in ("g1", "g2", "g3", "g4"):                                         # with a grid study V6 uses every run that counts
        fake.case(g)
    good = fake.case("g2", 0.7233, 0.12, "swp", CL=0.0001, dCL=0.0, status="not_converged", wobble=small)
    wide = [fake.case("g2", 0.7233, 0.0, "swp", CL=0.0001, dCL=0.0, status="not_converged", wobble=w)
            for w in [(2.0e-4, 5.0e-6, 1.0e-5)]] + [fake.case("g2", 0.80, 0.0, "swp", CL=0.0001, dCL=0.0, wobble=(1e-5, 5e-6, 6e-4)),
                                                    fake.case("g2", 0.81, 0.0, "swp", CL=0.0001, dCL=0.0, wobble=(1e-5, 4e-5, 1e-5))]
    high = fake.case("g2", 0.82, 0.0, "swp", CL=0.0001, dCL=0.0, wobble=small)
    fake.edit(high, lambda j: j["convergence"].update(residual_ok=False))
    lift = fake.case("g2", 0.83, 0.5, "swp", CL=0.05, dCL=0.0, status="not_converged", wobble=small)       # from 0.5 degrees on the usual rule holds
    fake.write_table()
    J, _, _ = go(fake)
    c = record(J, good)
    assert c["counted"] and c["accepted_by"] == "absolute ranges" and "the monitor says 'not converged'" in c["reason"]
    for cid in wide:
        assert not record(J, cid)["counted"] and "the absolute ranges that decide near zero lift are not met" in record(J, cid)["reason"]
    assert not record(J, high)["counted"] and "the residual has to meet its condition" in record(J, high)["reason"]
    assert not record(J, lift)["counted"] and record(J, lift)["reason"].startswith("not converged")
    assert J["values"]["conv.n_absolute"]["value"] == 1


@pytest.mark.parametrize("change, word", [
    (lambda j: j["convergence"]["criteria"].update(cl_tol_pct=1e12), "by a weaker rule than that of the campaign (cl_tol_pct 1000000000000.0)"),
    (lambda j: j["convergence"]["criteria"].update(window=100), "by a weaker rule than that of the campaign (window 100)"),
    (lambda j: j["convergence"]["criteria"].update(residual_orders=1.0), "by a weaker rule than that of the campaign (residual_orders 1.0)"),
    (lambda j: j["convergence"].pop("criteria"), "by a weaker rule than that of the campaign"),
    (lambda j: j["convergence"].update(forces_ok=False), "does not say that the forces and the residual met their conditions"),
    (lambda j: j["convergence"].update(CD_window_range_counts=0.9), "the ranges in the record are wider than the rule allows"),
    (lambda j: j["convergence"].pop("status"), "status not stated"),
])
def test_the_word_converged_is_checked(fake, go, change, word):
    fake.case("g3")
    fake.write_table()
    fake.edit(G3, change)
    refused(go(fake)[0], G3, word)


@pytest.mark.parametrize("solver", ["hisa", "su2"])
def test_a_history_that_contradicts_the_stated_range(fake, go, solver):
    """The record claims small ranges, the stored history shows a drag that swings by six counts."""
    fake.case("g3")
    cid = G3 if solver == "hisa" else fake.case("g3", solver="su2", CL=0.2712, CD=0.0173)
    fake.write_table()
    fake.edit_csv(cid, "history.csv", lambda h: h.assign(CD=h.CD + 3e-4 * np.sin(h.iteration / 15)))
    refused(go(fake)[0], cid, "its iteration history shows a range of CD 6 counts", "V3" if solver == "hisa" else "V5")


def test_an_id_that_is_hidden_in_any_row_is_hidden(fake, go):
    cid = fake.case("g2", 0.7333, 1.23, "swp")
    fake.rows.append(dict(fake.rows[-1], visibility="hidden"))
    fake.write_table()
    J, text, _ = go(fake)
    assert "m07333" not in json.dumps(J) + text and J["cases"] == [] and cid


def test_grid_studies_against_the_tunnel_test_next_to_them(fake, go):
    """Three studies: at the NASA case the error shrinks from grid to grid, at Mach 0.88 it grows on the outer wing only, and at Mach 0.70 and 0 degrees
    no test is near enough. The made-up tunnel lies 0.01 above the truth, so the error of a run is what is added to it minus 0.01."""
    fake.tests_ = [(2308, 0.8395, 3.06), (2591, 0.8831, 4.07), (2551, 0.7101, 0.06)]
    for g in ("g1", "g2", "g3"):
        fake.case(g, cp_h=0.01)
        fake.case(g, 0.70, 0.0, "swp")
        cid = fake.case(g, 0.88, 4.0, "swp", cp_h=0.0)
        more = dict(g1=0.05, g2=0.10, g3=0.20)[g]
        fake.edit_csv(cid, "taps.csv", lambda d: d.assign(cp=d.cp + more * (d.section >= 5)))
    fake.write_table()
    fake.tunnel()
    J, text, out = go(fake, figures=True)
    fig = next(f for f in J["figures"] if f["name"] == "refinement_cp")
    assert not fig.get("skipped") and (out / "figures/refinement_cp.png").stat().st_size > 20000 and len(fig["data"]) == 6
    R = {q["test"]: q for q in J["refinement"]}
    assert set(R) == {2308, 2591}
    a, b = ([r["rms"] for r in R[n]["grids"]] for n in (2308, 2591))
    assert [r["grid"] for r in R[2591]["grids"]] == ["g1", "g2", "g3"] and a == sorted(a, reverse=True) and b == sorted(b)
    q = R[2591]
    assert q["d_mach"] == pytest.approx(0.0031) and q["d_alpha_deg"] == pytest.approx(0.07)
    inner, outer = ([r[k] for r in q["grids"]] for k in ("rms_inner", "rms_outer"))
    assert max(inner) - min(inner) < 1e-9 and inner[0] < 0.05 and outer[2] - outer[0] == pytest.approx(0.15, abs=0.02)
    T = pd.read_csv(out / "tables/refinement.csv")
    assert len(T) == 6 and list(T["grid"]) == ["G1", "G2", "G3"] * 2
    assert "Does a finer grid come closer to the tunnel?" in text and "Mach 0.88, alpha 4 deg" in text
    fake.tests_ = [(2551, 0.7101, 0.06)]
    fake.tunnel()
    J, text, _ = go(fake)
    assert J["refinement"] == [] and "Does a finer grid come closer to the tunnel?" not in text

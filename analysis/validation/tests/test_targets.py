"""Every target in three states: met, missed, not evaluated. Partial data and records that must not count."""
import json
import re

import numpy as np
import pandas as pd
import pytest
from conftest import HERE, target
from m6lab import ref
from m6val import verify
from m6val.verify import NO_TREND, SHORT, SHRINKING, STEADY, still_to_come


def status(J):
    return {t["id"]: t["status"] for t in J["targets"]}


def test_all_met(complete):
    _, J, text, _ = complete
    s = status(J)
    assert s == dict(V1="met", V2="reported", V3="met", V4="met", V5="met", V6="partly evaluated", V7="met", A1="met", A2="met", A3="met", A4="reported")
    assert {t["id"]: t["met"] for t in J["targets"]}["V6"] is None            # CDp and CDv have no history
    assert re.match(r"CL: U95 [\d.]+ % \(order 2\.00; power law with fitted order, factor 1\.25\); CD: U95 ", target(J, "V2")["value"])       # branch and bound
    assert target(J, "V7")["numbers"]["CL_percent"] == pytest.approx(100 * 1.25 * 0.0015 * 1.8755**2 / 0.26462, rel=0.01)
    assert "COMMENT IC-A1" in text.upper() and "**met**" in text
    assert J["grid_study"]["kind"] == "plan" and J["grid_study"]["all_grids"]["grids"] == ["g4", "g3", "g2", "g1", "g0"]


def test_all_missed(fake, go):
    fake.complete()
    for d in (fake.root / "data/cases").iterdir():
        for f in d.iterdir():
            f.unlink()
        d.rmdir()
    fake.rows.clear()
    for g in ("g1", "g2", "g3", "g4"):
        fake.case(g, CL=0.25, dCL=-0.004, CD=0.020, dCD=0.0009, u_it=2e-2)
    fake.case("g3", solver="su2", CL=0.265, CD=0.0215, shift=0.05)
    fake.case("g3", 0.8395, 3.06, "tun", dcp=0.1, shift=0.06)
    fake.write_table()
    fake.flat(cf=2.80e-3)
    J, _, _ = go(fake)
    s = status(J)
    assert s == dict(V1="missed", V2="reported", V3="missed", V4="missed", V5="missed", V6="missed", V7="missed", A1="missed", A2="missed", A3="missed", A4="reported")
    q = J["anchor"]["grids"]["g3"]["metrics"]["sections"]
    for k, e in target(J, "A3")["numbers"]["errors"].items():                 # 0.06 within the tap spacing at the measured shock
        assert abs(e - 0.06) <= 2 * q[k]["shock_exp"]["half_width"] + 1e-6, k
    assert "CL" in target(J, "V6")["reason"]


def test_v6_covers_the_runs_of_the_dataset(fake, go):
    """The report lists the coefficients of every case that counts, so one sweep run with a large iterative error is enough for "missed"."""
    for g in ("g1", "g2", "g3", "g4"):
        fake.case(g)
    good = fake.case("g2", 0.7126, 2.52, "swp")
    bad = fake.case("g2", 0.7467, 3.93, "swp", u_it=2e-3)
    slow = fake.case("g2", 0.8223, 1.03, "swp", u_it=2e-3, status="not_converged")
    fake.write_table()
    J, _, _ = go(fake)
    v = target(J, "V6")
    assert v["status"] == "missed" and bad in v["reason"] and good not in v["reason"]
    assert {good, bad} < set(v["case_ids"]) and slow not in v["case_ids"] and v["numbers"]["n_cases"] == 6


def test_change_still_to_come():
    """A decay with a known limit gives the known rest. A steady drift gives a lower bound. Noise and a short run give nothing."""
    n = np.arange(1, 1001)
    for x, rest in ((0.27 - 0.01 * np.exp(-n / 200), 0.01 * np.exp(-5)), (0.017 + 0.001 * np.exp(-n / 300), 0.001 * np.exp(-10 / 3))):
        v, kind = still_to_come(x)
        assert v == pytest.approx(rest, rel=1e-9) and kind == SHRINKING
    v, kind = still_to_come(0.27 + 1e-7 * n)                                  # 1e-5 per tenth of the run, ratio 1: 0.95 / 0.05 = 19 times the last change
    assert v == pytest.approx(19 * 1e-5, rel=1e-6) and kind == STEADY
    ripple = np.sin(n / 15)                                                   # its period fits the points so well that all four changes have one sign
    assert (np.diff(ripple[[599, 699, 799, 899, 999]]) < 0).all() and still_to_come(0.27 + 1e-4 * ripple) == (None, NO_TREND)
    assert still_to_come(0.27 + 1e-7 * n + 1e-6 * ripple)[1] == STEADY and still_to_come(np.full(1000, 0.27)) == (None, NO_TREND)
    assert still_to_come(np.exp(-n[:40] / 9)) == (None, SHORT)


def test_v6_does_not_ignore_a_steady_drift(fake, go):
    """Lift that still moves at a constant rate, slowly enough for the window rule: the record states a small error, the trend shows a large one."""
    for g in ("g1", "g2", "g3", "g4"):
        fake.case(g)
    cid = fake.case("g2", 0.7126, 2.52, "swp")

    def drift(h):
        h["CL"] = 0.27 + 2.5e-4 * h.iteration / 500                           # 2.5e-4 over the window, the rule allows 2.7e-4
        return h
    fake.edit_csv(cid, "history.csv", drift)
    fake.edit(cid, lambda j: (j["coefficients"].update(CL=0.2705), j["convergence"].update(CL_window_range=2.495e-4, CL_window_range_pct=0.0922)))
    fake.write_table()
    J, text, _ = go(fake)
    r = next(c for c in J["iterative"]["cases"] if c["case_id"] == cid)["CL"]
    assert r["trend"] == STEADY and r["still_to_come"] == pytest.approx(19 * 5e-5, rel=1e-6) and r["U_it"] == r["still_to_come"]
    assert target(J, "V6")["status"] == "missed" and f"{cid} CL" in target(J, "V6")["reason"]
    assert J["iterative"]["n_steady"] == 1 and "1 of the 15 values still changed in one direction" in text and "CL (at least)" in text


def test_v6_counts_the_change_still_to_come(fake, go):
    """A run that creeps towards its limit: the record says 1e-7, the change still to come is a sixth of the grid uncertainty."""
    for g in ("g1", "g2", "g3", "g4"):
        fake.case(g, dCL=-0.0005)
    slow = fake.case("g2", 0.7126, 2.52, "swp")
    p = fake.root / "data/cases" / slow / "history.csv"
    d = pd.read_csv(p)
    d["CL"] = 0.27 - 1e-3 * np.exp(-d.iteration / 1000)                        # within the rule: 0.09 % over the last 500 iterations
    d.to_csv(p, index=False)
    fake.write_table()
    J, text, _ = go(fake)
    r = next(c for c in J["iterative"]["cases"] if c["case_id"] == slow)["CL"]
    assert r["window_estimate"] == 1e-7 and r["still_to_come"] == pytest.approx(1e-3 * np.exp(-1), rel=1e-6) and r["U_it"] == r["still_to_come"]
    assert r["trend"] == SHRINKING and J["iterative"]["n_steady"] == 0
    assert target(J, "V6")["status"] == "missed" and f"{slow} CL" in target(J, "V6")["reason"]
    assert "| CL |" in next(line for line in text.splitlines() if line.startswith(f"| {slow} | G2 "))


def test_nothing_exists(fake, go):
    fake.write_table()
    J, text, out = go(fake)
    assert set(status(J).values()) == {"not evaluated"}
    assert all(t["reason"] for t in J["targets"]) and all(t["value"] is None and t["met"] is None for t in J["targets"])
    assert "not evaluated" in text and (out / "tables/targets.csv").exists()


def test_partial_ladder_is_provisional(fake, go):
    fake.tunnel()
    fake.nasa()
    for g in ("g1", "g2", "g3"):
        fake.case(g)
    fake.case("g1", solver="su2")
    fake.row("hisa_g4_m08400_a0306_nasa", "hisa", "g4", 0.84, 3.06, "nasa")
    fake.write_table()
    J, text, _ = go(fake)
    s = status(J)
    assert s["V2"] == "not evaluated" and "G4, no run" in target(J, "V2")["reason"]
    assert s["V4"] == s["V7"] == s["V6"] == "partly evaluated" and all(target(J, k)["reason"].count("provisional") == 1 for k in ("V4", "V6", "V7"))
    assert (target(J, "V4")["note"] or "").count("G1, G2, G3") == 0                # said once, in the reason
    assert target(J, "V7")["met"] is None and s["V3"] == "met"
    assert s["A1"] == "not evaluated" and s["V1"] == "not evaluated" and s["V5"] == "not evaluated"
    pair = {"hisa_g1_m08400_a0306_nasa", "su2_g1_m08400_a0306_nasa"}             # both codes are behind the numbers of V5
    row = next(line for line in text.splitlines() if line.startswith("| V5 | hisa"))
    assert set(target(J, "V5")["case_ids"]) == pair and all(i in row for i in pair)


def test_fallback_ladder_when_g4_is_switched_off(fake, go):
    for g in ("g0", "g1", "g2", "g3"):
        fake.case(g)
    fake.row("hisa_g4_m08400_a0306_nasa", "hisa", "g4", 0.84, 3.06, "nasa", enabled=0)
    fake.write_table()
    J, _, _ = go(fake)
    assert J["grid_study"]["kind"] == "fallback" and status(J)["V2"] == "reported"
    assert "recorded in campaign/PLAN.md before the first production run" in target(J, "V2")["note"]


@pytest.mark.parametrize("st", ["not_converged", "limit_cycle"])
def test_unconverged_case_is_shown_but_not_counted(fake, go, st):
    fake.tunnel()
    for g in ("g1", "g2", "g4"):
        fake.case(g)
    cid = fake.case("g3", status=st)
    fake.case("g3", 0.8395, 3.06, "tun", status=st)
    fake.write_table()
    J, text, _ = go(fake)
    s = status(J)
    words = st.replace("_", " ")
    assert s["V3"] == "not evaluated" and words in target(J, "V3")["reason"] and "over the last 500 iterations" in target(J, "V3")["reason"]
    assert s["A1"] == "not evaluated" and cid not in J["grid_study"]["main"]["case_ids"]
    a = target(J, "A1")                                                       # its numbers are shown with a label, never as a result
    assert a["value"] is None and a["met"] is None and "for information, not a result" in a["note"]
    e = J["anchor"]["grids"]["g3"]
    assert "metrics" not in e and e["information"]["rms"] > 0 and J["values"]["anchor.g3.rms"]["value"] is None
    assert "g3" not in J["anchor"]["curves"]                                  # the web app gets no curve of it
    row = next(c for c in J["cases"] if c["case_id"] == cid)
    assert row["counted"] is False and row["CL_window_range"] is not None and words in text
    grid = next(r for r in J["grid_study"]["available"] if r["grid"] == "g3")
    assert grid["status"] == st and not grid["counted"]


def test_hidden_records_leave_no_trace(fake, go):
    fake.tunnel()
    fake.case("g2")
    cid = "hisa_g2_m08123_a0222_swp"
    fake.case("g2", 0.8123, 2.22, "swp", public=False)
    fake.row(cid, "hisa", "g2", 0.8123, 2.22, "swp", visibility="hidden")
    fake.case("g2", 0.8124, 2.23, "swp", public=False)                         # a row that does not say "public" is treated as hidden
    fake.row("hisa_g2_m08124_a0223_swp", "hisa", "g2", 0.8124, 2.23, "swp", visibility="")
    fake.write_table()
    J, text, out = go(fake)
    everything = json.dumps(J) + text + "".join(p.read_text(encoding="utf-8") for p in (out / "tables").glob("*.csv"))
    assert not any(x in everything for x in ("08123", "0.8123", "08124", "0.8124"))
    assert any("2 record(s)" in n for n in J["notes"])


def test_a_hidden_name_stops_the_run(fake, go):
    cid = fake.case("g2")
    fake.row("hisa_g2_m08123_a0222_swp", "hisa", "g2", 0.8123, 2.22, "swp", visibility="hidden")
    fake.write_table()
    p = fake.root / "data/cases" / cid / "case.json"
    js = json.loads(p.read_text())
    js["start"] = {"type": "warm", "from": "hisa_g2_m08123_a0222_swp"}          # a source that must not be named
    p.write_text(json.dumps(js))
    J, _, out = go(fake)
    assert J["cases"][0]["start"] == dict(type="warm", source="another run")
    before = (out / "validation.json").read_bytes()
    (fake.root / "campaign/results_m1.csv").write_text(f"case_id,status,notes\n{cid},converged,started from hisa_g2_m08123_a0222_swp\n")
    with pytest.raises(SystemExit, match="hidden case") as e:
        go(fake)
    assert "08123" not in str(e.value) and (out / "validation.json").read_bytes() == before


def test_unconverged_tunnel_test_is_labelled(fake, go):
    fake.tunnel()
    fake.case("g2", 0.8372, 6.06, "tun", status="limit_cycle")
    fake.case("g2", 0.8386, 2.06, "tun")
    fake.write_table()
    J, text, out = go(fake, figures=True)
    t = {x["test"]: x for x in J["tests"]}
    assert t[2565].get("rms") is None and t[2565]["information"]["rms"] > 0 and "limit cycle" in t[2565]["reason"]
    assert J["values"]["tests.all.n"]["value"] == 1                           # no statistic holds it
    row = next(x for x in text.splitlines() if x.startswith("| 2565 |"))
    assert "for information, not a result" in row and "limit cycle" in row
    assert not any(x.startswith("2565,") for x in (out / "tables/tests_taps.csv").read_text().splitlines())


def test_other_wing_is_ignored(fake, go):
    fake.tunnel()
    fake.case("g2")
    cid = fake.case("g2", 0.81, 1.7, "scn")
    new = cid.replace("_g2_", "_s35_t1_")
    d = fake.root / "data/cases"
    (d / cid).rename(d / new)
    js = json.loads((d / new / "case.json").read_text())
    js.update(case_id=new, grid_id="s35_t1")
    (d / new / "case.json").write_text(json.dumps(js))
    fake.rows[-1].update(case_id=new, grid="s35_t1")
    fake.write_table()
    J, text, _ = go(fake)
    assert "s35" not in json.dumps(J["cases"]) and "s35" not in text and any("another wing" in n for n in J["notes"])
    assert not any("cannot be read" in q for q in J["problems"])


def test_unreadable_record_is_named_only_if_public(fake, go):
    good = fake.case("g2")
    fake.write_table()
    d = fake.root / "data/cases"
    (d / good / "case.json").write_text("{ broken")
    bad = d / "hisa_g2_m07777_a0333_swp"
    bad.mkdir()
    (bad / "case.json").write_text("{}")
    J, text, _ = go(fake)
    assert any(q.startswith(good) for q in J["problems"]) and "07777" not in text + json.dumps(J) and "1 record(s)" in " ".join(J["problems"])


def test_flat_plate_with_other_schemes_is_not_met(fake, go):
    fake.flat()
    fake.case("g2")
    fake.write_table()
    J, text, _ = go(fake)
    assert status(J)["V1"] == "met" and "The plate runs use the schemes and turbulence settings of the wing runs. 8 settings" in text and "have the same sha256" in text
    p = fake.root / "cfd/verification/flatplate/results.json"
    r = json.loads(p.read_text())
    for q in r["runs"]:
        q["settings"]["CFL_MAX"] = "200.0"                                    # only the path to the steady state
    p.write_text(json.dumps(r))
    J, text, _ = go(fake)
    assert status(J)["V1"] == "met" and "CFL limit 200 instead of 20" in text
    for q in r["runs"]:
        q["settings"]["LIMITER"] = "vanAlbada"
    p.write_text(json.dumps(r))
    J, text, _ = go(fake)
    v = target(J, "V1")
    assert v["status"] == "partly evaluated" and v["met"] is None and "limiter vanAlbada instead of wVanLeer" in v["reason"] and "NOT those of the wing" in text


@pytest.mark.parametrize("change, word", [(lambda e: [q.update(flux="HLLC") for q in e["cases"]], "flux HLLC instead of AUSMPlusUp"),
                                          (lambda e: [q["files"].update({"system/fvSchemes": "c" * 64}) for q in e["cases"]], "a scheme that is not in the result file"),
                                          (lambda e: e.update(cases=[]), "not shown that the plate runs used the schemes")])
def test_flat_plate_schemes_that_the_result_file_does_not_name(fake, go, change, word):
    """The result file names no flux and not every scheme: these come from the scheme files of the runs."""
    fake.flat()
    fake.write_table()
    p = fake.root / "analysis/validation/evidence/flat_plate_schemes.json"
    e = json.loads(p.read_text())
    change(e)
    p.write_text(json.dumps(e))
    J, _, _ = go(fake)
    v = target(J, "V1")
    assert v["status"] == "partly evaluated" and v["met"] is None and word in v["reason"]


@pytest.mark.parametrize("block", ["runs", "unconverged_runs_not_used"])
def test_unfinished_finer_plate_run_is_not_used(fake, go, block):
    fake.flat(unfinished=block)
    fake.write_table()
    J, text, _ = go(fake)
    v = target(J, "V1")
    assert v["status"] == "met" and v["numbers"]["grid"] == "137x137" and "the finer grid 273x273 has no finished run and is not used" in v["note"]
    assert "| 273x273 | 74529 | not used |" in text


@pytest.mark.parametrize("cf, met", [(2.7e-3 * 0.97, False), (2.7e-3 * 1.03, False), (2.7e-3 * 0.985, True)])
def test_v1_counts_a_difference_of_either_sign(fake, go, cf, met):
    fake.flat(cf=cf)
    fake.write_table()
    assert target(go(fake)[0], "V1")["met"] is met


@pytest.mark.parametrize("kw, met", [(dict(), True), (dict(CD=0.0200), False), (dict(CL=0.2500), False)])
def test_v3_needs_both_coefficients(fake, go, kw, met):
    fake.case("g3", **kw)
    fake.write_table()
    assert target(go(fake)[0], "V3")["met"] is met


@pytest.mark.parametrize("kw, met", [(dict(), True), (dict(dCD=0.0011), False), (dict(dCL=-0.0060), False)])
def test_v7_needs_both_coefficients(fake, go, kw, met):
    for g in ("g1", "g2", "g3", "g4"):
        fake.case(g, **kw)
    fake.write_table()
    v = target(go(fake)[0], "V7")
    n = v["numbers"]
    assert v["met"] is met and (n["CL_percent"] <= 3) + (n["CD_percent"] <= 10) == (2 if met else 1)


def test_v5_limits_hold_for_both_signs():
    ok = lambda cl, cd, *sh: verify.judge_v5(cl, cd, sh)
    assert ok(2.0, 8.0, 0.02, -0.02)[0] and ok(-2.0, -8.0, 0.0)[0]
    for cl, cd, sh, part in ((-2.1, 0, 0, "CL_ok"), (2.1, 0, 0, "CL_ok"), (0, -8.1, 0, "CD_ok"), (0, 8.1, 0, "CD_ok"), (0, 0, -0.021, "shock_ok"), (0, 0, 0.021, "shock_ok")):
        good, parts = ok(cl, cd, sh)
        assert not good and [k for k, v in parts.items() if not v] == [part]


def test_v5_numbers(fake, go):
    """SU2 9 counts below HiSA: a miss, in counts and with the sign. With the drag that SU2 prints itself it would be met, and the note says so."""
    fake.case("g3")
    fake.case("g3", solver="su2", CD=0.0170 - 9e-4, own=(0.0, 2e-4))
    fake.write_table()
    J, text, _ = go(fake)
    v = target(J, "V5")
    assert v["numbers"]["CD_counts"] == pytest.approx(-9.0, abs=1e-6) and v["met"] is False and v["numbers"]["CL_ok"] and v["numbers"]["shock_ok"]
    assert v["numbers"]["own_CD_counts"] == pytest.approx(-7.0, abs=1e-6) and "that each solver prints itself the verdict would be 'met'" in v["note"]
    assert "ΔCD −9.0 counts" in text


def test_limiter_spread_stands_beside_v5(fake, go):
    """campaign/PLAN.md: the effect of the limiter is quoted beside every comparison of the two codes."""
    fake.write_table()
    J, text, _ = go(fake)
    v = {k: J["values"][f"limiter.{k}"]["value"] for k in ("g1.CD_counts", "g2.CD_counts", "g1.CL_percent", "g2.CL_percent")}
    assert v == pytest.approx({"g1.CD_counts": 14.9, "g2.CD_counts": 8.2, "g1.CL_percent": -2.3, "g2.CL_percent": -1.4}, abs=0.05)      # the numbers of campaign/PLAN.md
    a, b = text.index("### Second solver on the same grid (V5)"), text.index("### Iterative error (V6)")
    part = text[a:b]
    assert "changes by −2.3 % on G1 and −1.4 % on G2, and CD by +14.9 counts on G1 and +8.2 counts on G2" in part and "| G1 | VAN_ALBADA_EDGE | VENKATAKRISHNAN_WANG" in part


WAVE = (1.0e-4, 1.5e-5, 2.0e-4)          # half ranges of CL (0.07 %), CD (0.3 count) and CMy (0.2 %) within the limits of the HiSA runs


def test_v5_counts_a_quiet_limit_cycle_of_su2(fake, go):
    """campaign/PLAN.md, 2026-12-24 08:10 IST: the run counts for V5, with the mean over the window and half the range as iterative uncertainty."""
    fake.case("g3")
    su2 = fake.case("g3", solver="su2", CL=0.2712, CD=0.0173, status="limit_cycle", wobble=WAVE)
    fake.write_table()
    J, text, _ = go(fake)
    r = next(c for c in J["cases"] if c["case_id"] == su2)
    assert r["counted"] and r["accepted_by"] == "rule for V5" and "counts for V5 only" in r["reason"]
    h = pd.read_csv(fake.root / "data/cases" / su2 / "history.csv").iloc[-500:]
    g = next(x for x in J["second_solver"]["grids"] if x["grid"] == "g3")
    for q in ("CL", "CD", "CMy"):
        assert g[q]["su2"] == pytest.approx(h[q].mean(), abs=1e-12) and abs(g[q]["su2"] - h[q].iloc[-1]) > 1e-6
        assert g[q]["U_it_su2"] == pytest.approx((h[q].max() - h[q].min()) / 2)
    v = target(J, "V5")
    assert v["met"] is True and "means over the last 500 iterations" in v["note"] and "shock position and Cp are those of its last iteration" in v["note"]
    assert "limit cycle" in next(x for x in text.splitlines() if x.startswith("| V5 |"))


@pytest.mark.parametrize("wobble", [(2.0e-4, 1.5e-5, 2.0e-4), (1.0e-4, 3.0e-5, 2.0e-4), (1.0e-4, 1.5e-5, 6.0e-4)])
def test_v5_refuses_a_limit_cycle_above_any_limit(fake, go, wobble):
    fake.case("g3")
    fake.case("g3", solver="su2", CL=0.2712, CD=0.0173, status="limit_cycle", wobble=wobble)
    fake.write_table()
    v = target(go(fake)[0], "V5")
    assert v["status"] == "not evaluated" and "limit cycle" in v["reason"] and "over the last 500 iterations" in v["reason"]


def test_limit_cycles_of_hisa_never_count(fake, go):
    fake.case("g3", status="limit_cycle", wobble=WAVE)
    fake.write_table()
    J, _, _ = go(fake)
    assert target(J, "V3")["status"] == "not evaluated" and not J["cases"][0]["counted"]


def test_development_runs_need_admission(fake, go, tmp_path):
    fake.case("g3", extra="trial", public=False)
    fake.write_table()
    J, _, _ = go(fake)
    assert J["cases"] == [] and status(J)["V3"] == "not evaluated"
    cfg = json.loads((HERE.parent / "config.json").read_text(encoding="utf-8"))
    cfg["admit_development_cases"]["hisa_g3_m08400_a0306_nasa_trial"] = "same settings"
    (tmp_path / "cfg.json").write_text(json.dumps(cfg))
    J, text, _ = go(fake, "--config", str(tmp_path / "cfg.json"))
    assert status(J)["V3"] == "met" and "admitted: same settings" in text


def test_development_mode_is_labelled(fake, go):
    fake.case("g3", extra="base", public=False)
    fake.write_table()
    J, text, _ = go(fake, "--development", "invented runs")
    assert J["development"]["label"] == "invented runs" and "DEVELOPMENT DATA" in text and status(J)["V3"] == "met"


def test_mixed_setups_are_refused(fake, go):
    for g in ("g1", "g2", "g3"):
        fake.case(g)
    fake.case("g4", limiter="vanAlbada")
    fake.write_table()
    J, _, _ = go(fake)
    assert status(J)["V2"] == "not evaluated" and "G4, not the frozen set-up: limiter vanAlbada instead of wVanLeer" in target(J, "V2")["reason"]
    (fake.root / "analysis/validation/evidence/frozen_setup.json").unlink()   # without it the runs are still compared with each other
    J, _, _ = go(fake)
    assert status(J)["V2"] == "not evaluated" and "share one setup" in target(J, "V2")["reason"] and any("frozen" in q for q in J["problems"])


def test_changed_plan_stops_the_run(fake, go):
    fake.write_table()
    p = fake.root / "docs/plan/validation_plan.md"
    p.write_text(p.read_text(encoding="utf-8").replace("<= 0.060", "<= 0.080"), encoding="utf-8")
    with pytest.raises(SystemExit, match="has changed"):
        go(fake)



def test_time_of_the_plan(fake, go):
    fake.write_table()
    J, text, _ = go(fake)
    t = (fake.root / "docs/plan/validation_plan.sha256").read_text().split("recorded ")[1].strip()
    assert J["plan"]["recorded_utc"] == t and f"was recorded on {t}" in text
    assert any("clock time in the text is wrong" in q for q in J["problems"])    # the plan's text names a later time than the record
    (fake.root / "docs/plan/validation_plan.sha256").unlink()
    J, text, _ = go(fake)
    assert J["plan"]["recorded_utc"] is None and "The time at which it was fixed is not recorded." in text


def test_convergence_rule_is_quoted(fake, go):
    """The residual of a run that starts from another solution begins low and can rise. The report must not say that it fell."""
    fake.case("g1")
    fake.case("g2", drop=2.1)
    fake.case("g3", drop=1.8, start=2.4)
    fake.case("g4", drop=1.9, start=2.5)
    fake.write_table()
    J, text, _ = go(fake)
    assert "over the last 500 iterations, CL stays within 0.1 %, CD within 0.5 counts and CMy within 0.5 %" in text
    assert ("In 3 of the 4 HiSA runs used here the residual did not reach 3 orders below that of a uniform start. It settled 1.8 to 2.1 orders below it and stayed level. "
            "1 run of these began with a uniform flow. 2 runs of these began with the solution of another run, 2.4 to 2.5 orders below a uniform start already. "
            "In all of them the residual rose by 0.6 orders to its final level.") in text
    assert len(J["values"]["conv.n_level"]["case_ids"]) == 3 and J["values"]["conv.level_min"]["value"] == 1.8
    r = {c["grid"]: c for c in J["cases"]}
    assert r["g3"]["residual_start_orders"] == pytest.approx(2.4, abs=0.01) and r["g1"]["residual_start_orders"] == pytest.approx(0.0, abs=0.01)


def test_known_runs_are_disclosed(fake, go):
    """The report quotes the plan word for word and lists the runs of this wing that existed when the plan was fixed."""
    fake.write_table()
    J, text, _ = go(fake)
    quote = re.search(r'The plan says: "([^"]+)"', text)[1]
    assert quote in re.sub(r"\s+", " ", (fake.root / "docs/plan/validation_plan.md").read_text(encoding="utf-8"))
    rows = J["before_plan"]
    first = next(r for r in rows if r["solver"] == "su2")
    assert first["when"] == "before" and first["CL"] == pytest.approx(0.284858) and "| 0.2849 | 0.01197 |" in text
    assert [r["when"] for r in rows if r["CL"] is None] == ["before"] * 5 + ["across"] and rows[-1]["when"] == "after"
    assert "no simulation of this wing had been run" not in text


def _second_compression(fake, cid, first, second, steeper):
    """Give section 2 of a record two compressions; `steeper` says which one is the steepest."""
    d = fake.root / "data/cases" / cid
    s = pd.read_csv(d / "sections.csv")
    i = (s.eta == ref.STATIONS[2]) & (s.surface == "upper")
    wa, wb = (0.010, 0.016) if steeper == "first" else (0.016, 0.010)
    s.loc[i, "cp"] = -1.1 + 0.35 * (1 + np.tanh((s.x_c[i] - first) / wa)) / 2 + 0.35 * (1 + np.tanh((s.x_c[i] - second) / wb)) / 2
    s.to_csv(d / "sections.csv", index=False)
    js = json.loads((d / "case.json").read_text())
    next(r for r in js["shocks"] if r["section"] == 2)["x_c"] = first if steeper == "first" else second
    (d / "case.json").write_text(json.dumps(js))


def test_grid_study_follows_one_compression(fake, go):
    """The steepest compression changes between the grids: the study must not take the jump for a grid error."""
    for g, x2, st in (("g1", 0.50, "first"), ("g2", 0.51, "second"), ("g3", 0.515, "second"), ("g4", 0.52, "second")):
        _second_compression(fake, fake.case(g), 0.15, x2, st)
    fake.write_table()
    J, text, _ = go(fake)
    r = J["grid_study"]["main"]["shocks"]["2"]
    assert r["other_compression_on"] == ["g1"] and r["steepest_x_c"][-1] == 0.15
    assert r["x_c"] == pytest.approx([0.52, 0.515, 0.51, 0.50], abs=0.006) and max(r["U95"]) < 0.12
    assert "G1 (x/c 0.150)" in text and J["grid_study"]["main"]["shocks"]["3"]["other_compression_on"] == []


def test_codes_with_different_steepest_compressions(fake, go):
    """V5 is judged with the steepest compression of each code; the difference on the same one is given beside it."""
    _second_compression(fake, fake.case("g3"), 0.15, 0.52, "second")
    _second_compression(fake, fake.case("g3", solver="su2"), 0.15, 0.53, "first")
    fake.write_table()
    J, _, _ = go(fake)
    v = target(J, "V5")
    q = J["second_solver"]["grids"][0]["shock"]["2"]
    assert v["met"] is False and v["numbers"]["shock_max"] == pytest.approx(-0.37) and q["other_compression"] is True
    assert q["difference_same_compression"] == pytest.approx(0.01, abs=0.004) and "at station 2 the codes differ" in v["note"]

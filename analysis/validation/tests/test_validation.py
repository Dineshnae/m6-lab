"""Test 2308 with a known bias and noise, input uncertainty, the other tests and NASA's score."""
import hashlib

import numpy as np
import pandas as pd
import pytest
from conftest import target
from m6lab import ref, vv
from synth import H, cp_true, taps

from m6val import rules, validate


def _anchor(J, g="g3"):
    return J["anchor"]["grids"][g]["metrics"]


def test_known_bias_and_noise(fake, go):
    noise = 0.015
    fake.tunnel(bias=-0.01, noise=noise)
    fake.case("g3", 0.8395, 3.06, "tun", cp_h=0.0)                             # simulation = truth, tunnel = truth - 0.01 + noise
    fake.write_table()
    J, _, out = go(fake)
    m = _anchor(J)
    assert m["all"]["n"] == 271 and m["all"]["bias"] == pytest.approx(0.01, abs=3 * noise / 271**0.5)
    assert m["all"]["rms"] == pytest.approx(np.hypot(0.01, noise), rel=0.08)
    assert target(J, "A1")["met"] is True and target(J, "A1")["value"] == pytest.approx(m["all"]["rms"])
    assert m["plan_A2"]["n"] == 271 - 2 - m["n_shock_taps"]                    # the two flagged taps and the shock taps
    t = pd.read_csv(out / "tables/anchor_taps.csv")
    assert len(t) == 271 and np.sqrt((t.E_g3**2).mean()) == pytest.approx(m["all"]["rms"], rel=1e-4)
    assert m["all"]["u_val_median"] == pytest.approx(0.01) and m["all"]["n_beyond"] == (t.E_g3.abs() > 0.02).sum() > 0
    assert all(v["u_val"] == pytest.approx(0.01) for v in m["places"].values())
    assert set(zip(t.section, t.tap)) >= {(5, 5), (5, 45)} and t.flag.notna().sum() == 2
    assert np.allclose(t.E_g3, t.cp_g3 - t.cp_tunnel, atol=1e-5) and t.E_g3.mean() == pytest.approx(m["all"]["bias"], abs=1e-6)      # simulated minus measured


def test_sign_of_the_largest_difference(fake, go):
    """E is the simulated minus the measured Cp, also where the report names the largest difference of a section."""
    fake.tunnel(bias=0.0)
    fake.case("g3", 0.8395, 3.06, "tun", cp_h=0.0, dcp=-0.03)
    fake.write_table()
    J, _, _ = go(fake)
    m = _anchor(J)
    assert m["all"]["bias"] == pytest.approx(-0.03, abs=1e-4) and all(s["largest"]["E"] == pytest.approx(-0.03, abs=2e-3) for s in m["share"].values())
    assert "Largest difference: -0.03" in J["anchor"]["grids"]["g3"]["worst_why"] or "Largest difference without the flagged taps: -0.03" in J["anchor"]["grids"]["g3"]["worst_why"]


def _branches(fake, cid, first, second, steeper):
    """Give every section of a record two compressions on the upper surface, at the taps and in the full curve."""
    wa, wb = (0.008, 0.014) if steeper == "first" else (0.014, 0.008)
    curve = lambda x: -1.1 + 0.35 * (1 + np.tanh((x - first) / wa)) / 2 + 0.35 * (1 + np.tanh((x - second) / wb)) / 2

    def fn(t):
        up = t.surface == "upper"
        for q in {"cp", "cp_position"} & set(t.columns):
            t.loc[up, q] = curve(t.x_c[up] * (0.99433 if "tap" in t else 1.0))
        return t
    fake.edit_csv(cid, "taps.csv", fn)
    fake.edit_csv(cid, "sections.csv", fn)
    return curve


def test_a3_is_judged_with_the_steepest_compression(fake, go):
    """The plan: position of the steepest pressure rise. If the two curves differ in which of two compressions is steeper, the large number counts."""
    cid = fake.case("g3", 0.8395, 3.06, "tun")
    curve = _branches(fake, cid, 0.25, 0.60, "second")
    fake.tunnel(final=True)
    p = fake.root / "data/exp/agard_ar138_m6.csv"
    t = pd.read_csv(p)
    up = (t.test == 2308) & (t.surface == "upper")
    first = lambda x: -1.1 + 0.35 * (1 + np.tanh((x - 0.25) / 0.008)) / 2 + 0.35 * (1 + np.tanh((x - 0.60) / 0.014)) / 2
    t.loc[up, "cp"] = first(0.99433 * t.x_c[up])
    t.to_csv(p, index=False)
    fake.write_table()
    J, _, _ = go(fake)
    v = target(J, "A3")
    assert v["met"] is False and v["value"] > 0.3 and max(abs(x) for x in v["numbers"]["same_branch"].values()) < 0.03
    assert "compared like with like the errors are" in v["note"] and curve(0.0) < 0
    assert v["numbers"]["counterpart"] and all(abs(q["other"]) < 0.06 and not q["nose"] for q in v["numbers"]["counterpart"].values())


def test_a2_is_judged_by_its_own_rule(fake, go):
    """The literal reading (every surface, shock or not) is given beside A2 and never decides."""
    fake.tunnel(bias=0.0)
    cid = fake.case("g3", 0.8395, 3.06, "tun", cp_h=0.0)

    def step(t):                                                               # a small rise near the nose of the lower surface, far from being a shock
        low = t.surface == "lower"
        for q in {"cp", "cp_position"} & set(t.columns):
            t.loc[low, q] += 0.025 * (1 + np.tanh((0.99433 * t.x_c[low] - 0.065) / 0.02))
        return t

    def error(t):                                                              # the simulation is wrong only there, where the literal reading leaves taps out
        t = step(t)
        for _, g in t[t.surface == "lower"].groupby("section"):
            g = g.sort_values("x_c")
            x, r = 0.99433 * g.x_c.to_numpy(), np.diff(g.cp) / np.diff(0.99433 * g.x_c)
            c = 0.5 * (x[1:] + x[:-1])
            t.loc[g.index[np.abs(x - c[np.argmax(np.where((c >= 0.05) & (c <= 0.95), r, -9))]) <= 0.05], ["cp", "cp_position"]] += 0.45
        return t
    p = fake.root / "data/interim/agard_check/prelim.csv"
    step(pd.read_csv(p)).to_csv(p, index=False)
    fake.edit_csv(cid, "taps.csv", error)
    fake.write_table()
    J, _, _ = go(fake)
    n = target(J, "A2")["numbers"]
    assert n["rms"] > rules.LIM["A2_rms"] >= n["rms_literal"] and target(J, "A2")["met"] is False and "changes the verdict" in target(J, "A2")["note"]


def test_shock_error_and_missing_uncertainties(fake, go):
    fake.tunnel(bias=0.0)
    fake.case("g3", 0.8395, 3.06, "tun", shift=0.08)
    fake.write_table()
    J, text, _ = go(fake)
    e = target(J, "A3")
    assert e["met"] is False and all(v > 0.03 for v in e["numbers"]["errors"].values())
    a = J["anchor"]["grids"]["g3"]
    assert not a["u_num_included"] and not a["u_input_included"]
    assert "NOT in u_val" in text and J["values"]["u_input.rms"]["value"] is None


def test_u_val_holds_every_part(complete):
    _, J, text, out = complete
    a = J["anchor"]["grids"]["g3"]
    assert a["u_num_included"] and a["u_input_included"]
    t = pd.read_csv(out / "tables/anchor_taps.csv")
    assert np.allclose(t.u_val_g3, np.sqrt(t.u_num_g3**2 + t.u_input_g3**2 + ref.U_D["u95"] ** 2), rtol=1e-4)
    # dCp/dM = 0.5 and dCp/dalpha = 0.02 per degree in the synthetic sensitivity runs
    want = np.hypot(0.5 * ref.U_MACH, 0.02 * ref.U_ALPHA_DEG)
    far = ~t.shock_region.astype(bool)
    assert np.allclose(t.u_input_g3[far], want, rtol=1e-3)
    # u_num of a pure h^2 family: Fs times the grid error over k
    assert t.u_num_g3.median() == pytest.approx(1.25 * 0.002 * H["g3"] ** 2 / vv.K_NUM, rel=0.02)
    assert "sensitivity" in text.lower()
    b = J["anchor"]["budget"]["g3"]                                            # the table of the parts adds up to the same u_val
    assert b["total"]["rms"] == pytest.approx(a["metrics"]["all"]["u_val_rms"]) and b["total"]["median"] == pytest.approx(a["metrics"]["all"]["u_val_median"])
    assert b["iterative"] is None and b["mach"]["median"] == pytest.approx(0.5 * ref.U_MACH, rel=1e-3) and 0 < b["grid_share_percent"] < 100
    assert "| iterative, u_it | no iteration history of Cp at the taps is stored |  | no | n/a |" in text


def test_other_tests_use_the_same_uncertainty_of_the_grid(complete):
    """u_val of the other tests: U95 of G2 divided by k, and the tunnel reading."""
    _, J, _, out = complete
    t = pd.read_csv(out / "tables/tests_taps.csv")
    want = np.hypot(1.25 * 0.002 * H["g2"] ** 2 / vv.K_NUM, ref.U_D["u95"])
    assert t.u_val.median() == pytest.approx(want, rel=0.02)
    r = next(x for x in J["tests"] if x["test"] == 2307)
    assert r["u_val_median"] == pytest.approx(want, rel=0.02) and r["rms_norm"] == pytest.approx(np.sqrt(((t.E / t.u_val) ** 2)[t.test == 2307].mean()), rel=1e-3)


def test_end_point_runs_count_near_a_shock(fake, go):
    """A change that shows only on one side of the condition: the central difference halves it, the end-point run does not."""
    fake.tunnel(bias=0.0)
    fake.case("g2", 0.8395, 3.06, "tun")
    for m, a in ((0.8375, 3.06), (0.8395, 3.11), (0.8395, 3.01)):
        fake.case("g2", m, a, "sens")
    plus = fake.case("g2", 0.8415, 3.06, "sens")
    for f in ("taps.csv", "sections.csv"):
        fake.edit_csv(plus, f, lambda t: t.assign(cp=t.cp + 0.04))
    fake.write_table()
    J, _, out = go(fake)
    t = pd.read_csv(out / "tables/anchor_taps.csv")
    s = t.shock_region.astype(bool)
    slope = lambda d: abs(d) * ref.U_MACH / 0.002
    alone = cp_true(t.section, t.x_c_sharp, t.surface, 0.8415) - cp_true(t.section, t.x_c_sharp, t.surface, 0.8395)
    assert np.allclose(alone, 0) and s.sum() > 10
    assert np.allclose(t.u_input_g2[~s], slope(0.02), rtol=2e-2) and np.allclose(t.u_input_g2[s], slope(0.04), rtol=2e-2)


def test_reversed_flow_is_given_in_percent():
    """A quarter of the strip is a quarter: 25 %."""
    t = _tunnel()
    r = validate.score(t, t.cp.to_numpy() + 0.01, 0.84)["main"]
    text = validate.section_why(3, r, r["share"], dict(reversed_strip=0.25))
    assert "The wall shear is reversed on 25 % of the upper surface around this section." in text
    assert "reversed" not in validate.section_why(3, r, r["share"], dict(reversed_strip=0.004))


def test_budget_says_which_runs_are_missing(fake, go):
    fake.tunnel()
    fake.case("g2", 0.8395, 3.06, "tun")
    fake.case("g2", 0.8495, 3.06, "sens")
    fake.case("g2", 0.8295, 3.06, "sens")
    fake.write_table()
    J, text, _ = go(fake)
    row = lambda s: next(line for line in text.splitlines() if line.startswith(s))
    assert "no pair of runs" in row("| angle of attack, ±0.03 deg") and "no pair" in row("| Mach number, ±0.001")
    b = J["anchor"]["budget"]["g2"]
    assert b["grid"] is None and b["mach"] is None and b["total"]["rms"] == pytest.approx(0.01)      # only the tunnel reading is known


def test_nasa_curves_score_as_the_truth(complete):
    _, J, _, _ = complete
    r = next(x for x in J["nasa"] if x["code"] == "CFL3D" and x["level"] == "L1")
    assert r["rms"] == pytest.approx(0.0, abs=5e-3)                            # the synthetic NASA curve is the truth


def test_every_test_is_listed_and_the_group_is_marked(complete):
    _, J, text, _ = complete
    t = {x["test"]: x for x in J["tests"]}
    assert set(t) == {2307, 2308, 2309, 2565} and all(x["counted"] for x in t.values())
    assert t[2565]["expected_poor"] and not t[2307]["expected_poor"]
    assert t[2307]["rms"] == pytest.approx(0.02 + 0.002 * H["g2"] ** 2, abs=2e-3)
    assert t[2307]["worst_why"] and "2307" in text


def test_missing_test_run_is_reported(fake, go):
    fake.tunnel()
    fake.case("g2", 0.8386, 2.06, "tun")
    fake.write_table()
    J, _, _ = go(fake)
    t = {x["test"]: x for x in J["tests"]}
    assert t[2307]["counted"] and t[2309]["status"] == "no run" and t[2309].get("rms") is None and "planned" in t[2309]["reason"]


def test_every_test_gets_the_metrics_of_the_plan(complete):
    """The plan: for the other tests the same metrics, per test and section, with no target."""
    _, J, text, out = complete
    for t in J["tests"]:
        assert t["n"] == 271 and abs(t["condition_difference"]["re_percent"]) < 0.01 and t["n_excluding"] < 271
        for k in map(str, ref.STATIONS):
            s = t["sections"][k]
            assert all(s[q] is not None for q in ("n", "rms", "bias", "mae", "f95", "rms_norm", "area", "shock_error")) and set(s["R"]) == {"rho=0", "rho=0.9"}
    d = pd.read_csv(out / "tables/tests_sections.csv")
    assert len(d) == 4 * 7 and set(d.taps.groupby(d.test).sum()) == {271} and {"MAE", "R, rho 0.9", "area between curves"} <= set(d.columns)
    a = J["anchor"]["grids"]["g2"]["metrics"]["sections"]["3"]
    b = next(t for t in J["tests"] if t["test"] == 2308)["sections"]["3"]
    assert b["area"] == a["area"] and b["R"].keys() == a["R"].keys()
    row = next(x for x in text.splitlines() if x.startswith("| 2307 |"))
    assert row.split("|")[4].strip() == "+0.00" and row.split("|")[6].strip() == "271"


def test_preliminary_label(fake, go):
    fake.tunnel()
    fake.write_table()
    J, text, _ = go(fake)
    assert J["tunnel_table"]["preliminary"] and "PRELIMINARY TUNNEL TABLE" in text
    fake.tunnel(final=True)
    J, text, _ = go(fake)
    assert not J["tunnel_table"]["preliminary"] and "PRELIMINARY" not in text


def test_transfer_check(complete):
    _, J, _, _ = complete
    t = J["anchor"]["transfer"]
    assert t["available"] and t["rms_difference"] == pytest.approx(0.0, abs=1e-6)


def test_recorded_table_hash(fake, go):
    fake.tunnel(final=True)
    fake.nasa()
    fake.case("g3", 0.8395, 3.06, "tun")
    fake.write_table()
    p, rec = fake.root / "data/exp/agard_ar138_m6.csv", fake.root / "docs/plan/plans_recorded.txt"
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    rec.write_text(f"{h}  data/exp/agard_ar138_m6.csv  recorded 2026-12-23T14:04:24Z\n")
    J, text, _ = go(fake)
    assert J["tunnel_table"]["recorded_unchanged"] is True and "has not changed since" in text
    assert target(J, "A1")["met"] is True and J["nasa"]
    rec.write_text(f"{'0' * 64}  data/exp/agard_ar138_m6.csv  recorded 2026-12-23T14:04:24Z\n")
    J, text, _ = go(fake)
    assert J["tunnel_table"]["recorded_unchanged"] is False and "HAS CHANGED since" in text and any("sha256" in q for q in J["problems"])
    for t in ("A1", "A2", "A3", "A4"):                                         # another table is another target
        v = target(J, t)
        assert v["status"] == "not evaluated" and v["met"] is None and v["value"] is None and "not the one whose sha256 was recorded" in v["reason"]
    assert J["nasa"] == []


@pytest.mark.parametrize("study", [False, True])
def test_a_verdict_needs_all_271_taps(fake, go, study):
    """Two taps are missing in the tunnel table, the ones with the largest error. That must not turn A1 into another target."""
    fake.tunnel(final=True, bias=0.0)
    p = fake.root / "data/exp/agard_ar138_m6.csv"
    t = pd.read_csv(p)
    lost = (t.section == 5) & t.tap.isin([5, 45])
    t[~(lost & (t.test == 2308)) & ~(lost & (t.test == 2307) & (t.tap == 5))].to_csv(p, index=False)
    fake.nasa()
    fake.case("g3", 0.8395, 3.06, "tun")
    fake.case("g2", 0.8395, 3.06, "tun")
    fake.case("g2", 0.8386, 2.06, "tun")
    if study:                                                                  # with a grid study the uncertainty per tap has another length
        for g in ("g1", "g2", "g3", "g4"):
            fake.case(g)
    fake.write_table()
    J, text, out = go(fake, figures=True)
    for a in ("A1", "A2", "A3", "A4"):
        v = target(J, a)
        assert v["status"] == "not evaluated" and v["met"] is None and v["reason"] == "only 269 of 271 taps of test 2308 are in the tunnel table"
    assert J["anchor"]["grids"] == {} and J["nasa"] == [] and "The comparison on G3 is not evaluated: only 269 of 271 taps" in text
    n = {x["test"]: x["n"] for x in J["tests"] if x.get("counted")}
    assert n == {2308: 269, 2307: 270}                                         # the other tests say how many taps they have
    assert next(x for x in text.splitlines() if x.startswith("| 2307 |")).split("|")[6].strip() == "270"
    if study:
        u = pd.read_csv(out / "tables/tests_taps.csv").u_val
        assert u.median() == pytest.approx(np.hypot(1.25 * 0.002 * H["g2"] ** 2 / vv.K_NUM, ref.U_D["u95"]), rel=0.02)


def test_gap_in_the_tunnel_table(fake, go):
    """A reading without a value is left out and named; its test has one tap less."""
    fake.tunnel(final=True)
    p = fake.root / "data/exp/agard_ar138_m6.csv"
    t = pd.read_csv(p)
    t.loc[(t.test == 2307) & (t.section == 3) & (t.tap == 10), "cp"] = np.nan
    t.to_csv(p, index=False)
    fake.case("g2", 0.8386, 2.06, "tun")
    fake.case("g3", 0.8395, 3.06, "tun")
    fake.write_table()
    J, _, _ = go(fake)
    assert any("test 2307 section 3 tap 10" in q for q in J["problems"]) and target(J, "A1")["met"] is True
    assert {x["test"]: x.get("n") for x in J["tests"]}[2307] == 270


def test_a_run_at_another_reynolds_number_is_not_matched(fake, go):
    """Mach number and angle of attack of test 2307, but the Reynolds number of the NASA case with the length of the tunnel: planned so by mistake."""
    fake.tunnel()
    cid = fake.case("g2", 0.8386, 2.06, "tun")
    fake.rows[-1].update(re=1.46e7)
    fake.edit(cid, lambda j: j["condition"].update(re=1.46e7))
    fake.write_table()
    J, _, _ = go(fake)
    assert J["cases"][0]["counted"] and not next(x for x in J["tests"] if x["test"] == 2307).get("rms")


def test_nasa_context_counts(complete):
    _, J, text, _ = complete
    v = J["values"]
    assert v["nasa.n_finest"]["value"] == 1 and v["nasa.n_meet_A1"]["value"] == 1 and v["nasa.n_meet_A2"]["value"] == 1
    assert v["targets.n_mark"]["value"] == 9 and v["targets.n_met"]["value"] == 8 and v["targets.n_open"]["value"] == 1


def _tunnel():
    t = taps()
    t["test"], t["x_c_sharp"], t["flag"], t["mach"] = 2308, 0.99433 * t.x_c, "", 0.84
    t.loc[(t.section == 5) & t.tap.isin([5, 45]), "flag"] = "suspect_tap"
    t["cp"] = cp_true(t.section, t.x_c_sharp, t.surface)
    return t


def test_places_of_the_error():
    """Every tap has one place, and an error put on known taps is found there."""
    t = _tunnel()
    shock = validate.post.shock_region(t, t.cp.to_numpy(), 0.84)
    p = validate.places(t, t.cp.to_numpy(), 0.84, shock)
    assert set(p) <= set(validate.PLACES) and (p == "flagged_taps").sum() == 2 and ((p == "shock_region") == (shock & (t.flag == "").to_numpy())).all()
    d = validate.by_place(np.ones(271), p)
    assert sum(v["n"] for v in d.values()) == 271 and sum(v["share"] for v in d.values()) == pytest.approx(1.0) and d["lower"]["rms"] == 1.0
    ahead = ((t.surface == "upper") & (t.x_c_sharp < 0.2) & (t.x_c_sharp > 0.03)).to_numpy() & (p != "flagged_taps") & (p != "shock_region")
    d = validate.by_place(np.where(ahead, 0.1, 0.0), p)
    assert d["upper_ahead"]["share"] == pytest.approx(1.0) and d["upper_behind"]["share"] == 0.0


def test_worst_section_without_the_flagged_taps():
    """Two bad taps make section 5 the worst one; without them it is the section with the larger general error."""
    t = _tunnel()
    E = np.where(t.section == 3, 0.05, 0.01) + np.where(t.flag == "suspect_tap", 0.8, 0.0)
    r = validate.score(t, t.cp.to_numpy() + E, 0.84)["main"]
    w = validate.worst_texts(r, None)
    assert r["worst_section"] == 5 and w["worst_clean"] == 3 and w["worst_clean_rms"] == pytest.approx(0.05)
    assert "% taps flagged as suspect (2 taps)" in w["worst_why"] and "same tap interval" in w["worst_clean_why"]

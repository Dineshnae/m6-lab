"""The web-app fragment: only validation fields change, missing values stay null, nothing is invented."""
import json

import pytest

import to_app


def _app(fake):
    return json.loads((fake.root / "app/data/report.json").read_text(encoding="utf-8"))


def test_complete(complete):
    fake, J, _, out = complete
    app = _app(fake)
    to_app.main(["--json", str(out / "validation.json"), "--app", str(fake.root / "app/data/report.json"), "--out", str(out / "app.json")])
    new = json.loads((out / "app.json").read_text(encoding="utf-8"))
    for k in app:
        if k not in to_app.OWN and k != "headline":
            assert new[k] == app[k], k
    assert {h["id"] for h, o in zip(new["headline"], app["headline"]) if h != o} == {"cp_rms_2308"}
    t = {x["id"]: x for x in new["validation_targets"]}
    assert t["A1"]["met"] is True and t["A1"]["value"] == pytest.approx(J["values"]["anchor.g3.rms"]["value"], abs=1e-4)
    assert t["V2"]["met"] is None and t["A4"]["met"] is None and t["V6"]["met"] is None
    assert [x["target"] for x in new["validation_targets"]] == [x["target"] for x in app["validation_targets"]]
    s = new["anchor_sections"]
    assert new["anchor_grid"] == "G3" and len(s) == 7 and len(s[0]["upper_x_c"]) == len(s[0]["upper_cp"]) > 50
    assert s[0]["upper_x_c"] == sorted(s[0]["upper_x_c"])
    assert [g["grid"] for g in new["grids"]] == ["G0", "G1", "G2", "G3", "G4"] and new["grids"][-1]["h"] == 1
    c = new["convergence"]
    assert (c[0]["coefficient"], c[0]["grid"], c[1]["coefficient"]) == ("CL", "G4", "CD") and any(e["grid"] == "G2" for e in c)
    assert next(q for q in new["solver_comparison"] if q["quantity"] == "CD")["met"] is True
    u = J["grid_study"]["main"]["coefficients"]["CD"]["U95"][1]
    assert next(q for q in new["solver_comparison"] if q["quantity"] == "CD")["u95"] == f"{1e4 * u:.1f} counts"
    assert all(q["u95"] for q in new["solver_comparison"])
    x = J["anchor"]["grids"]["g3"]["metrics"]["sections"]["3"]["shock_exp"]["x_c"]
    assert s[2]["a2_excluded_upper"] == pytest.approx([x - 0.05, x + 0.05], abs=1e-4) and s[2]["a2_excluded_lower"] is None
    assert [(q["label"], q["group"]) for q in new["anchor_context"]] == [("CFL3D, finest grid (Mach 0.84)", "NASA"), ("CFL3D, about 1 M cells (Mach 0.84)", "NASA")]
    assert new["anchor_context"][0]["rms"] == pytest.approx(J["nasa"][0]["rms"], abs=1e-4)
    note = new["uval_note"]
    assert "Mach number and angle of attack and the accuracy of the reading" in note and note.endswith("Not included: the iterative error of Cp, because the runs store no history of it.")
    assert new["flat_plate"][-1]["met"] is True and new["flat_plate"][0]["met"] is None
    assert len(new["tests"]) == 4 and all(isinstance(x["test"], str) for x in new["tests"])


def test_nothing_stays_null(fake, go):
    fake.app()
    fake.write_table()
    _, _, out = go(fake)
    new = to_app.main(["--json", str(out / "validation.json"), "--app", str(fake.root / "app/data/report.json"), "--out", str(out / "app.json")])
    assert all(t["value"] is None and t["met"] is None and t["note"] for t in new["validation_targets"])
    assert all(s["upper_cp"] is None and s["rms"] is None for s in new["anchor_sections"])
    assert all(h["value"] is None for h in new["headline"] if h["id"] in to_app.HEAD) and new["anchor_grid"] is None          # the other headline numbers are not the report's
    assert all(c["u95"] is None for c in new["convergence"]) and all(q["difference"] is None for q in new["solver_comparison"])


def test_development_data_is_refused(fake, go):
    fake.app()
    fake.case("g3", extra="base", public=False)
    fake.write_table()
    _, _, out = go(fake, "--development", "invented runs")
    args = ["--json", str(out / "validation.json"), "--app", str(fake.root / "app/data/report.json"), "--out", str(out / "app.json")]
    with pytest.raises(SystemExit, match="development"):
        to_app.main(args)
    assert to_app.main(args + ["--allow-development"])["validation_targets"][2]["met"] is True


def test_no_verdict_of_the_second_solver_without_a_shock_position(complete):
    fake, J, _, _ = complete
    J = json.loads(json.dumps(J))
    del J["second_solver"]["checks"]                                           # so it is if a position is missing at stations 2 to 5
    assert all(q["difference"] is None and q["met"] is None for q in to_app.fragment(J, _app(fake))["solver_comparison"])


def test_the_largest_shock_difference_comes_from_the_stations_of_the_target(complete):
    """V5 looks at stations 2 to 5. A larger difference at station 7 must not appear beside its verdict."""
    fake, J, _, _ = complete
    J = json.loads(json.dumps(J))
    g3 = next(g for g in J["second_solver"]["grids"] if g["grid"] == "g3")
    g3["shock"]["7"].update(su2=0.9, difference=0.5)
    row = next(q for q in to_app.fragment(J, _app(fake))["solver_comparison"] if q["quantity"].startswith("Shock position"))
    want = max((g3["shock"][k]["difference"] for k in "2345"), key=abs)
    assert row["difference"] == to_app.signed(want, "+.3f", "chord") and row["met"] is True


def test_a_forbidden_claim_does_not_reach_the_page(complete, tmp_path):
    fake, J, _, _ = complete
    J = json.loads(json.dumps(J))
    next(t for t in J["targets"] if t["id"] == "V5")["note"] = "SU2 confirms the result"
    (tmp_path / "v.json").write_text(json.dumps(J), encoding="utf-8")
    with pytest.raises(SystemExit, match="does not use"):
        to_app.main(["--json", str(tmp_path / "v.json"), "--app", str(fake.root / "app/data/report.json"), "--out", str(tmp_path / "app.json")])
    assert not (tmp_path / "app.json").exists()


def test_uval_note_names_what_is_missing(complete):
    fake, J, _, _ = complete
    J = json.loads(json.dumps(J))
    J["anchor"]["grids"]["g3"]["u_input_included"] = False
    note = to_app.fragment(J, _app(fake))["uval_note"]
    assert note.startswith("u_val combines the grid uncertainty of the simulation and the accuracy of the reading.")
    assert "Not included: the effect of the stated accuracy of Mach number and angle of attack; the iterative error" in note


def test_minus_sign():
    assert to_app.signed(-0.0801, "+.2f", "%") == "\N{MINUS SIGN}0.08 %" and to_app.signed(3.0, "+.1f", "counts") == "+3.0 counts"

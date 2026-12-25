"""The generator: it refuses missing values, typed numbers, open placeholders and forbidden claims."""
import hashlib
import re

import pytest

from m6val import fields, report
from run import HERE

J = dict(values=dict(a=dict(value=0.12345, unit="-", definition="d", status="ok", case_ids=[]),
                     b=dict(value=None, unit="-", definition="d", status="not evaluated: no run", case_ids=[]),
                     broken=dict(value=None, unit="-", definition="d", status="", case_ids=[])),
         targets=[dict(id="A1", status="met"), dict(id="V1", status="not evaluated")], figures=[dict(name="f", skipped="no data")], development=None)


def test_values_and_statuses():
    assert report.generate(J, "x {{a|.3f}} y", {}) == "x 0.123 y\n"
    assert report.generate(J, "{{b|.3f}}", {}) == "not evaluated: no run\n"


def test_reason_token():
    assert report.generate(J, "Not evaluated: {{why:b}}.", {}) == "Not evaluated: no run.\n"
    for t in ("{{why:a}}", "{{why:broken}}", "{{why:zzz}}"):                    # a value that exists, no status, unknown key
        with pytest.raises(report.ReportError):
            report.generate(J, t, {})


@pytest.mark.parametrize("t", ["{{nothing}}", "{{broken}}", "{{text:no.such}}", "{{table:no_table}}", "{{figure:g|x}}", "{{comment:IC-X|q}}", "{{#has:zzz}}a{{/has}}"])
def test_missing_values_are_refused(t):
    with pytest.raises(report.ReportError):
        report.generate(J, t, {})


@pytest.mark.parametrize("t", ["{{#has:a}}yes", "a{{/has}}", "{{#has:a}}x{{/true}}", "{{else}}"])
def test_broken_blocks_are_refused(t):
    with pytest.raises(report.ReportError):
        report.generate(J, t, {})


def test_blocks():
    t = "{{#has:a}}A{{#has:b}}B{{else}}nob{{/has}}{{else}}no{{/has}} {{#status:A1=met,missed}}M{{/status}}{{#true:development}}D{{else}}R{{/true}}"
    assert report.generate(J, t, {}) == "Anob MR\n"


@pytest.mark.parametrize("t", ["The RMS is 0.061.", "about 12 counts", "Mach 0.84", "| 3 |"])
def test_typed_numbers_are_refused(t):
    with pytest.raises(report.ReportError, match="typed"):
        report.generate(J, t, {})


def test_names_are_not_numbers():
    assert report.lint_template("G1 to G4, targets V1 and A4, U95 as a 95 % value, tests 2308, stations 1 to 5, SU2, AR-138, tap 45, `a1.csv`, {{x|.4f}}") == []


# Ways of making the claims that docs/research/vv-method.md section 10 and SPEC section 2 rule out. 44 of them come from the independent check, which
# found that an earlier list of patterns let 25 of them pass. A list of patterns knows wordings, not meaning: a person still has to read the report.
CLAIMS = """Our solver is a validated solver.
The solver has been validated.
HiSA is validated for transonic wings.
A validated simulation of the wing.
The simulations are validated against the tunnel.
The results are validated against experiment.
The solution is grid independent.
The solution is grid-independent.
The solution is mesh independent.
The result does not depend on the grid.
G3 lies in the asymptotic range.
The grids are asymptotic.
We observe second-order convergence.
The scheme converges with second order.
Lift is validated against experiment.
The experimental CL is 0.27.
The measured lift coefficient is 0.27.
CD agrees with the wind tunnel.
SU2 confirms the physics.
SU2 confirmed the result.
The result is confirmed by SU2.
SU2 validates HiSA.
The error is within experimental error.
The error is within the experimental uncertainty.
The error is within the measurement uncertainty.
The error is inside the accuracy of the experiment.
The model is accurate because |E| < u_val.
The model is accurate, since |E| is below u_val.
The tunnel walls cause the difference.
The difference is caused by tunnel effects.
This report is compliant with ASME V&V 20.
This report is ASME V&V 20 compliant.
This report complies with ASME V&V 20.
Certified for transonic flow.
This is the first M6 dataset.
The first validated M6 data set.
Good agreement with the tunnel.
Very good agreement with the tunnel.
The agreement is excellent.
Best agreement was found on G3.
The interval is guaranteed to hold the true value.
The surrogate is validated against experiment.
The accuracy of 0.02 holds at all Mach numbers.
No forces were measured.
robust and excellent""".splitlines()


@pytest.mark.parametrize("t", CLAIMS)
def test_forbidden_claims_are_refused(t):
    assert report.lint_claims(t), t
    assert report.lint_claims("The first sentence is harmless.\n" + t.replace(" ", "\n", 2)), "not found across line breaks"
    assert report.lint_claims("> " + t) and report.lint_claims("| a | " + t.replace("|", "/") + " |") or "|" in t


def test_a_forbidden_claim_stops_the_report():
    with pytest.raises(report.ReportError, match="forbidden"):
        report.generate(J, "The solver has been validated.", {})
    with pytest.raises(report.ReportError, match="forbidden"):                 # a comment is checked too
        report.generate(J, "{{comment:IC-A|Why?}}", {"IC-A": "Good agreement with the tunnel."})


@pytest.mark.parametrize("t", ["The tag of the solver is validated-v2606.", "A dataset with solver, code-to-code, not validation.", "The solver was never validated for this flow.",
                               "A surrogate that is not validated against anything.", "Validation compares the simulation with a measurement.",
                               "The comparison follows the method of ASME V&V 20.", "The difference between simulation and tunnel is 0.06.", "AR-138 publishes no forces."])
def test_honest_wordings_pass(t):
    assert report.lint_claims(t) == []


def test_names_of_folders_are_no_claims():
    """A folder can have any name. The same word outside a path is refused."""
    assert report.lint_claims("The record lies in /srv/work/robust/data/cases and `runs/validated/x.csv`.") == []
    assert report.lint_claims("The solver is `validated`.") and report.lint_claims("A robust and/or validated solver.") and report.lint_claims("Read /srv/work/x: the method is robust.")


def test_mark_lines_leave_no_gap():
    t = "- a\n{{#has:a}}\n- b\n{{else}}\n- c\n{{/has}}\n- d\n"
    assert report.generate(J, t, {}) == "- a\n- b\n- d\n"


def test_comments():
    t = "{{comment:IC-A|Why?}}"
    a = report.generate(J, t, {"IC-A": ""})
    assert "OPEN COMMENT IC-A" in a and "Why?" in a and "open" in a
    b = report.generate(J, t, {"IC-A": "Because."})
    assert "**Comment IC-A.** *Why?*" in b and "Because." in b and "open:" not in b and "OPEN COMMENT" not in b and report.open_comments({"IC-A": ""}, t) == ["IC-A"]


def test_real_template_has_no_typed_number():
    text = (HERE / "report_template.md").read_text(encoding="utf-8")
    assert report.lint_template(text) == []


def test_finished_report(complete):
    _, J, text, out = complete
    lines = text.splitlines()
    for a, b in zip(lines, lines[1:]):                                         # Markdown needs an empty line around a table
        assert a.startswith("|") == b.startswith("|") or not a.strip() or not b.strip(), (a[:80], b[:80])
    assert "{{" not in text and "None" not in text and "nan" not in re.findall(r"\w+", text)
    assert not report.lint_claims(text, J["plan_text"])
    assert re.search(r"^### 3\. Verification targets", text, re.M) and "V6. Iterative convergence: for every reported coefficient" in text
    assert "<!--" not in text                                                  # the comment of the template is not copied
    for f in J["figures"]:
        assert f.get("skipped") or (out.parent / f["png"]).exists() and (out.parent / f["svg"]).exists()
        if not f.get("skipped"):
            assert f["png"] in text
    for name in ("targets", "values", "files", "provenance", "tests", "anchor_sections"):
        assert (out / "tables" / f"{name}.csv").stat().st_size > 20


def test_every_number_has_a_unit_and_a_definition(complete):
    _, J, _, out = complete
    assert all(v["unit"] and v["definition"] for v in J["values"].values() if v["value"] is not None and not isinstance(v["value"], str))
    assert fields.undocumented(J) == []
    assert fields.undocumented(dict(J, extra={"g2": {"new_number": 1.0}})) == ["extra.g2.new_number"]
    assert J["fields"] == fields.FIELDS and "\nCDp,-,pressure part of the drag coefficient\n" in (out / "tables/fields.csv").read_text(encoding="utf-8")


def test_all_figures_are_drawn(complete):
    _, J, _, _ = complete
    assert [f["name"] for f in J["figures"] if f.get("skipped")] == ["trailing_edge", "boundary_layer", "scenario_cp", "refinement_cp"]
    # the first needs a pressure that falls near the trailing edge, the next two a wing surface, the last a grid study that moves away from the tunnel. The invented
    # records have none of these: test_trailing.py, test_nose.py, test_scenarios.py and test_records.py draw them


def test_provenance_names_cases_and_hashes(complete):
    fake, J, text, _ = complete
    row = next(line for line in text.splitlines() if line.startswith("| A1 to A4 |"))
    assert "hisa_g3_m08395_a0306_tun" in row and "hisa tag test" in row and "G2, G3" in row and re.search(r"prelim\.csv [0-9a-f]{12}", row)
    cid = "hisa_g3_m08395_a0306_tun"
    want = hashlib.sha256((fake.root / "data/cases" / cid / "case.json").read_bytes()).hexdigest()
    assert any(line.startswith(f"| {cid} | hisa tag test | G3 | A1 to A4") and f"| {want[:12]} |" in line for line in text.splitlines())
    assert {f["path"]: f["sha256"] for f in J["files"]}[f"data/cases/{cid}/case.json"] == want
    used = {i for v in J["values"].values() for i in v["case_ids"] if not i.startswith("AR-138")}
    listed = {c["case_id"] for c in J["cases"] if c["used_for"]}
    assert used <= listed                                                      # every number leads to a case with hashes


def test_numbers_have_a_real_minus_sign(complete):
    """A hyphen before a digit is left only in names, dates, ranges and in the quoted plan."""
    _, J, text, _ = complete
    body = text.replace(J["plan_text"], "")
    assert "\N{MINUS SIGN}" in body and not re.findall(r"(?:^|[ (|])-\d[^\n]{0,30}", body, re.M)

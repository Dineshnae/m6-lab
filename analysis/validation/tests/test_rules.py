"""The numbers in rules.py are those of the plan, and the expected-poor group is the one the plan names."""
import json
import re

import pytest
from synth import REPO

from m6val import rules

PLAN = REPO / rules.PLAN


@pytest.fixture(scope="module")
def plan():
    if not PLAN.exists():
        pytest.skip("no plan file here")
    return re.sub(r"\s+", " ", PLAN.read_text(encoding="utf-8"))


def test_plan_file_is_the_one_recorded():
    if not PLAN.exists():
        pytest.skip("no plan file here")
    from m6val.inputs import sha256
    assert sha256(PLAN) == rules.PLAN_SHA256


def test_limits_come_from_the_plan(plan):
    L = rules.LIM
    for text in ("skin friction at x = 0.97 within 2 %", f"CL must lie in [{L['V3_CL'][0]}, {L['V3_CL'][1]}]", f"CD in [{L['V3_CD'][0]}, {L['V3_CD'][1]}]",
                 f"(CL {L['V4_CL'][0]} to {L['V4_CL'][1]}, CD {L['V4_CD'][0]} to {L['V4_CD'][1]})", "|dCL| <= 2 %, |dCD| <= 8 counts, shock position at stations 2 to 5 within 0.02 chord",
                 "U_it <= 0.1 x grid uncertainty", "U95(CL) <= 3 %, U95(CD) <= 10 % at the anchor", "over all taps <= 0.060", "<= 0.040", "more than 0.05 chord from the steepest pressure rise in the data",
                 "at stations 1 to 5 <= 0.03 chord"):
        assert text in plan, text
    assert (L["V1_percent"], L["V1_x"], L["V5_CL_percent"], L["V5_CD_counts"], L["V5_shock"], L["V6_ratio"]) == (2, 0.97, 2, 8, 0.02, 0.1)
    assert (L["V7_CL_percent"], L["V7_CD_percent"], L["A1_rms"], L["A2_rms"], L["A2_shock_half"], L["A3_shock"]) == (3, 10, 0.060, 0.040, 0.05, 0.03)
    assert L["V5_stations"] == (2, 3, 4, 5) and L["A3_stations"] == (1, 2, 3, 4, 5)


def test_every_target_is_listed_once():
    assert [t[0] for t in rules.TARGETS] == ["V1", "V2", "V3", "V4", "V5", "V6", "V7", "A1", "A2", "A3", "A4"]


# What the target table of the report prints as limits, typed here from the plan and not built from LIM: a wrong text beside a right verdict is a wrong report.
LIMIT_TEXTS = dict(V1=["2 %"], V2=[], V3=["0.2606", "0.2762", "0.01624", "0.01864"], V4=["0.2692", "0.2706", "0.01691", "0.01705"], V5=["2 %", "8 counts", "0.02", "2", "5"],
                   V6=["0.1"], V7=["3 %", "10 %"], A1=["0.060"], A2=["0.040"], A3=["0.03"], A4=[])


def test_printed_limits_are_those_of_the_plan():
    assert set(LIMIT_TEXTS) == {t[0] for t in rules.TARGETS}
    for tid, _, limit in rules.TARGETS:
        assert re.findall(r"\d+(?:\.\d+)?(?: %| counts)?", re.sub(r"\bG\d|\bU95", "", limit)) == LIMIT_TEXTS[tid], (tid, limit)


def test_target_texts_are_those_of_the_web_page():
    """The page lists the same targets with the same limits."""
    p = REPO / "app/data/report.json"
    if not p.exists():
        pytest.skip("no app file here")
    page = {t["id"]: t["target"] for t in json.loads(p.read_text(encoding="utf-8"))["validation_targets"]}
    assert page == {t[0]: t[-1] for t in rules.TARGETS}


def test_expected_poor_group():
    tests = {2563: (0.8359, 4.08), 2564: (0.8447, 5.06), 2565: (0.8372, 6.06), 2584: (0.9181, 5.06), 2592: (0.8808, 5.07), 2541: (0.7019, 5.06), 2542: (0.6971, 6.09)}
    assert {k for k, v in tests.items() if rules.expected_poor(*v)} == {2564, 2565, 2584, 2592}

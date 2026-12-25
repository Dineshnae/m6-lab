"""Parts of the drag beside V3, HiSA with other schemes and the distances between the solutions."""
import csv
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from synth import REPO

from m6val import verify


def drag(**v):
    lvl = dict(CDp=[0.0118, 0.0122], CDv=[0.0052, 0.0055])
    return verify.drag_parts(SimpleNamespace(coeff=lambda q: v.get(q)), lvl)


def test_drag_parts_that_cancel():
    p, text = drag(CDp=0.0132, CDv=0.0048)
    assert p["CDp"]["outside_counts"] == pytest.approx(10.0) and p["CDv"]["outside_counts"] == pytest.approx(-4.0)
    assert p["CDp"]["outside_percent"] == pytest.approx(100 * 10 / 122) and p["CDv"]["outside_percent"] == pytest.approx(-100 * 4 / 52)
    assert "10.0 counts (8.2 %) above" in text and "4.0 counts (7.7 %) below" in text and "partly cancel" in text and "neither part would be within the limit" in text


def test_drag_parts_inside_or_on_one_side():
    p, text = drag(CDp=0.0120, CDv=0.0053)
    assert p["CDp"]["outside_counts"] == 0 and "cancel" not in text and text.count("inside the range") == 2
    assert "cancel" not in drag(CDp=0.0132, CDv=0.0056)[1]
    text = drag(CDp=0.0125, CDv=0.0048)[1]                                                             # 125 counts are within 5 % of 122, 48 not of 52
    assert "partly cancel" in text and "the friction part would not be within the limit" in text
    assert drag(CDp=0.0125) == (None, None)


def test_parts_in_the_table(complete):
    _, J, text, _ = complete
    d = J["code_to_code"]
    c = next(c for c in J["cases"] if c["case_id"] == d["case_id"])
    assert d["parts"]["CDp"]["counts"] == pytest.approx(1e4 * c["CDp"]) and c["CDp"] + c["CDv"] == pytest.approx(c["CD"]) and d["parts_text"] in text
    assert "pressure part of CD, counts" in text


def test_scheme_spread_is_read_from_the_table(complete):
    _, J, text, _ = complete
    with open(REPO / "cfd/hisa/scheme_sensitivity.csv", newline="") as f:
        want = {(r["grid"], r["scheme"]): float(r["dCD_counts"]) for r in csv.DictReader(f) if r["scheme"] != "production"}
    have = {(r["grid"], r["scheme"]): r["CD_counts"] for r in J["scheme_spread"]["rows"]}
    assert have == want and len(want) == 4
    v = sorted(abs(x) for x in want.values())
    assert f"{v[0]:.1f} to {v[-1]:.1f} counts lower" in J["scheme_spread"]["text"] and J["scheme_spread"]["text"] in text


def test_distances_between_solutions(complete):
    fake, J, text, _ = complete
    d = J["solutions"]
    cp = {}
    for r in d["rows"]:
        if r["case_id"]:
            cp[r["name"]] = pd.read_csv(fake.root / "data/cases" / r["case_id"] / "taps.csv").cp.to_numpy()
    rows = {r["name"]: r for r in d["rows"]}
    assert set(cp) == {"HiSA, G2", "HiSA, G3", "HiSA, G4", "SU2, G3"} and "CFL3D, finest grid" in rows
    for a in cp:
        for b in cp:
            if a != b:
                assert rows[a]["distance"][b] == pytest.approx(np.sqrt(((cp[a] - cp[b]) ** 2).mean()), abs=2e-6) and rows[a]["distance"][b] == rows[b]["distance"][a]
    assert "HiSA, G4" in text and "the finest grid" not in d["names"]


def test_ranges_of_nasa_name_their_grids(complete):
    _, J, text, _ = complete
    d = J["nasa_ranges"]
    assert d["finest"]["grid_size"] == [69206016, 69206016] and d["similar"]["grid_size"] == [960225, 1081344]
    assert d["text"] in text and "958,320 cells" in d["text"]

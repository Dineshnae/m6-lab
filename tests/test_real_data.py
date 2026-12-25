"""Checks on the downloaded NASA files. Skipped when data/raw is absent (it is not in the repo copy
on the VM unless pushed). M6LAB_DATA may point to another data/raw folder."""
import os
from pathlib import Path

import numpy as np
import pytest

from m6lab import exp, post, ref, refdata, vv

RAW = Path(os.environ.get("M6LAB_DATA", Path(__file__).resolve().parents[1] / "data" / "raw"))
D2308 = RAW / "exp_nasa_tmr/case_2308.dat"
CFL3D = RAW / "ref_tmr_om6/CFL3D_OM6_A3p06_CP.dat"
pytestmark = pytest.mark.skipif(not (D2308.exists() and CFL3D.exists()), reason="NASA data files absent")


def test_digital_tests(tmp_path):
    files = [D2308, D2308.with_name("case_2565.dat")]
    d = exp.convert_tmr(files, tmp_path / "a.csv")
    assert d.groupby("test").size().to_dict() == {2308: 271, 2565: 271}
    a = d[d.test == 2308]
    assert (a.surface == "upper").groupby(a.section).sum().tolist() == [23, 23, 23, 23, 31, 31, 31]
    assert (a.flag == "suspect_tap").sum() == 2
    r = exp.load_csv(tmp_path / "a.csv", 2565)
    b = d[d.test == 2565].reset_index(drop=True)
    assert np.array_equal(r.cp, b.cp) and r.alpha_deg[0] == 6.06 and r.mach[0] == 0.8372
    assert a.cp[(a.section == 7) & (a.surface == "upper")].min() == pytest.approx(-1.2913, abs=1e-4)


def test_nasa_curve_against_tunnel():
    """Reproduces an independent check of docs/research/experiment.md: CFL3D (69 M cells) against test 2308, x/L taken as is."""
    d = exp.load_tmr_dat(D2308)
    c = refdata.load_cp_curves(CFL3D)
    sim = np.empty(len(d))
    for (k, sf), g in d.groupby(["section", "surface"]):
        t = c[(c.section == k) & (c.surface == sf)].sort_values("x_c")
        sim[g.index] = np.interp(g.x_c, t.x_c, t.cp)
    m = vv.compare_taps(d, sim, 0.8395)
    assert m["all"]["rms"] == pytest.approx(0.063, abs=0.001)
    assert m["extended"]["rms"] == pytest.approx(0.050, abs=0.001)
    # the fact-check lists sections without the nose taps and without section 5 taps 5, 11 and 45
    keep = np.array([t != 1 and (s, t) not in exp.SUSPECT_TAPS_EXTENDED for s, t in zip(d.section, d.tap)])
    by = [float(np.sqrt(np.mean((sim - d.cp)[keep & (d.section == k)] ** 2))) for k in range(1, 8)]
    assert by == pytest.approx([0.077, 0.050, 0.052, 0.064, 0.022, 0.023, 0.048], abs=0.0015)
    assert max(abs(v["shock_error_same_branch"]) for v in m["sections"].values()) <= 0.041
    assert m["sections"][1]["shock_branch_switch"]           # station 1: the end of the pressure rise behind the nose is nearly as steep as the shock
    s = post.shock_table_taps(d, d.cp, ref.nasa_case().mach)
    assert s[s.surface == "upper"].is_shock.all() and not s[s.surface == "lower"].is_shock.any()

"""Where the boundary layer becomes turbulent, skin friction near the nose and the test for separated flow."""
import re
from types import SimpleNamespace

import numpy as np
import pytest
from m6lab import ref
from synth import REPO

from m6val import nose


def test_definition_is_that_of_the_surrogate():
    f = REPO / "surrogate/m6/regimes.py"
    if not f.exists():
        pytest.skip("the surrogate is not part of this copy")
    line = re.search(r"^LIMIT, SPAN, PATCH\b[^=\n]*= (.+?)(?:\s*#.*)?$", f.read_text(encoding="utf-8"), re.M)[1]
    assert eval(line)[:3] == (nose.LIMIT, nose.SPAN, nose.PATCH)


def test_first_stretch_of_reversed_flow():
    x = np.linspace(0, 1, 201)
    assert nose.first_reversed(x, np.ones_like(x)) is None
    assert nose.first_reversed(x, (x - 0.2) * (x - 0.6)) == pytest.approx([0.2, 0.6], abs=1e-3)
    v = np.where(abs(x - 0.1) < 0.002, -1.0, 1.0)                                  # one point: shorter than a hundredth of the chord
    assert nose.first_reversed(x, v) is None
    assert nose.first_reversed(x, np.where(x > 0.701, -1.0, v)) == pytest.approx([0.7025, 1.0], abs=1e-6)


def test_share_of_reversed_flow(monkeypatch):
    """A wing with one row of faces along the chord at each of 40 span positions. Reversed flow from 0.10 of the chord on, outboard of 0.80."""
    eta, t = np.meshgrid((np.arange(40) + 0.5) / 40, (np.arange(200) + 0.5) / 200, indexing="ij")
    eta, t = eta.ravel(), t.ravel()
    y = eta * ref.B_SEMI
    le, chord = y * (ref.x_over_c(1.0, y) * 0 + 1), ref.chord(y)
    x = np.array([np.interp(q, [ref.x_over_c(-1.0, w), ref.x_over_c(3.0, w)], [-1.0, 3.0]) for q, w in zip(t, y)])
    assert ref.x_over_c(x, y) == pytest.approx(t, abs=1e-9) and le.shape == chord.shape
    c = np.c_[x, y, 0 * x]
    s = SimpleNamespace(centres=np.r_[c, c], normals=np.r_[c * 0 + [0, 0, 1], c * 0 - [0, 0, 1]], areas=np.r_[chord, chord], cell_data={})
    back = (t > 0.10) & (eta > 0.80)
    s.cell_data["cf_x"] = np.r_[np.where(back, -1.0, 1.0), -np.ones(len(t))]                          # the lower side must not count
    monkeypatch.setattr(nose, "wing", lambda inp, case: s)
    monkeypatch.setattr(nose, "friction", lambda inp, case, k, name: (t[:200], np.where((t[:200] > 0.10) & (ref.STATIONS[k] > 0.80), -1.0, 1.0)))
    d = nose.state(None, None)
    k = (eta >= 0.5) & (eta < 0.95) & (t >= 0.02) & (t < 0.25)
    assert d["share"] == pytest.approx(chord[k & back].sum() / chord[k].sum()) and 0.1 < d["share"] < 0.4 and d["separated"]
    assert d["stations"][3] is None and d["stations"][5] == pytest.approx([0.10, 1.0], abs=0.006)


def test_nasa_friction_reader(tmp_path):
    f = tmp_path / "x_CPCF.dat"
    rows = lambda a: "\n".join(f"0 0 {z} 0.1 {a * (1 + x):.6f} 0 {a * (1 + x):.6f} {x}" for x in (0.5, 0.0, 1.0) for z in (0.01, -0.01))
    f.write_text(f'variables="X"\nZONE, t="CFL3D, SA-neg, L1, Struct, OM6,  eta=0.65"\n{rows(0.003)}\nZONE, t="CFL3D, SA-neg, L3, Struct, OM6,  eta=0.65"\n{rows(0.004)}\n')
    a, b = nose.nasa_friction(f, "L1")[3], nose.nasa_friction(f, "L3")[3]
    assert a["upper"][0].tolist() == [0.0, 0.5, 1.0] and a["upper"][1] == pytest.approx(0.003 * 2**0.5 * np.array([1, 1.5, 2])) and b["lower"][1][0] == pytest.approx(0.004 * 2**0.5)
    assert nose.band_mean(*a["upper"], (0.0, 0.5)) == pytest.approx(0.003 * 2**0.5 * 1.25)
    with pytest.raises(ValueError):
        nose.nasa_friction(f, "L2")


def test_place_where_the_ratio_passes_the_threshold():
    """The function of evidence/boundary_layer.py. The file itself needs the grids of the machine, so only the function is taken from it."""
    text = (REPO / "analysis/validation/evidence/boundary_layer.py").read_text(encoding="utf-8")
    space = dict(np=np, END=0.50)
    exec(text[text.index("def onset("):text.index("\ndef one(")], space)
    onset, x = space["onset"], np.linspace(0.001, 1, 400)
    r = 0.2 * np.exp(np.maximum(0, x - 0.02) * 40)
    assert onset(x, r, 1.0) == pytest.approx(0.02 + np.log(5) / 40, abs=2e-4)                          # known answer
    assert onset(x, r + 5, 1.0) == x[0]                                                                # turbulent from the first face on
    assert onset(x, np.full_like(x, 0.2), 1.0) is None
    r[(x > 0.2) & (x < 0.21)] = 0.5                                                                    # the layer falls back once: the last crossing counts
    assert 0.2 < onset(x, r, 1.0) < 0.215


def test_table_and_text(complete):
    fake, _, _, _ = complete
    from m6val import inputs, tables
    import run
    fake.layer(hisa_g3_m08400_a0306_nasa=(0.024, "x"), hisa_g4_m08400_a0306_nasa=(0.017, "x"), su2_g3_m08400_a0306_nasa=(0.0004, None), hisa_g2_m08372_a0606_tun=(0.02, "x"),
               hisa_g2_m08372_a0606_scn_gl=(0.0004, "Gauss linear"))
    try:
        inp = inputs.Inputs(fake.root, run.load_config(run.HERE / "config.json", []))
        d = nose.layer(inp)
    finally:
        fake.layer()
    assert [(r["solver"], r["grid"], r["condition"]) for r in d["rows"]] == [("hisa", "g3", "NASA case"), ("hisa", "g4", "NASA case"), ("su2", "g3", "NASA case"), ("hisa", "g2", "test 2565")]
    assert "2.4 % of the chord on G3 and at 1.7 % on G4" in d["text"] and "SU2, on the same grids" in d["text"] and "from the first cell" in d["text"]
    h, rows, spec = tables.boundary_layer(dict(boundary_layer=d))
    assert len(h) == len(spec) and all(len(r) == len(h) for r in rows) and rows[0][2] == 0.024


def test_figure():
    x = np.linspace(0, 0.12, 50)
    from m6val import figures
    run = lambda s, g, nasa=True: dict(case_id=f"{s}_{g}", solver=s, grid=g, nasa_case=nasa, x=x, ratio=0.2 + 400 * x, cut=(x, 0.004 + 0 * x))
    d = dict(free_stream=0.21, _runs=[run("hisa", "g3"), run("hisa", "g4"), run("su2", "g3"), run("hisa", "g2", False)], _nasa=[dict(code="CFL3D", level="L1", cut=(x, 0.005 + 0 * x))])
    fig, note, ids = figures.boundary_layer({}, dict(layer=d))
    assert ids == ["hisa_g3", "hisa_g4", "su2_g3"] and "0.21" in note and [len(a.lines) for a in fig.axes] == [4, 4]
    with pytest.raises(figures.Skip):
        figures.boundary_layer({}, dict(layer=dict(d, _runs=[])))

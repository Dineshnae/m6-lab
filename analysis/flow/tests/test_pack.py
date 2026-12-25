"""The two files of a case: writing, reading back, and the check of the contract."""
import json

import numpy as np
import pytest
from m6flow import contract, pack


def make(folder, cid="hisa_g9_test", broken=None):
    rng = np.random.default_rng(3)
    P = rng.uniform(-1, 1, (7, 3))
    T = np.array([[0, 1, 2], [2, 3, 4], [4, 5, 6]])
    lines = [(rng.uniform(-1, 1, (n, 3)), rng.uniform(0, 1, n), np.r_[0, np.cumsum(rng.uniform(0.1, 1, n - 1))]) for n in (4, 2, 9)]
    if broken == "time":
        lines[2][2][5] = 0.0
    if broken == "index":
        T[2, 2] = 7
    if broken == "value":
        lines[0][1][2] = np.nan
    out = pack.Bin()
    layers = {"sonic": pack.mesh_layer(out, "Sonic surface", P, T, rng.uniform(-1, 0, 7), "cp"),
              "friction": pack.line_layer(out, "Surface flow lines", lines, "cf", 1e-6)}
    meta = {"schema": 1, "case_id": cid, "mach": 0.84, "alpha_deg": 3.06, "grid": "g9", "solver": "HiSA",
            "turbulence_model": "SA", "bin": f"{cid}.bin", "layers": layers, "stats": {}}
    if broken == "json":
        meta["stats"]["mach_max"] = float("nan")
    pack.write(folder, meta, out)
    entry = {"case_id": cid, "mach": 0.84, "alpha_deg": 3.06, "grid": "g9", "label": "Test", "file": f"{cid}.json"}
    if broken == "mach":
        entry["mach"] = 0.85
    (folder / "index.json").write_text(json.dumps({"schema": 1, "cases": [entry]}))
    return P, T, lines


def test_round_trip(tmp_path):
    P, T, lines = make(tmp_path)
    assert contract.check(tmp_path) == []
    doc, data = pack.read(tmp_path, "hisa_g9_test")
    np.testing.assert_allclose(data["sonic"]["position"], P, atol=1e-5)
    np.testing.assert_array_equal(data["sonic"]["index"], T)
    assert doc["layers"]["sonic"]["index"]["dtype"] == "uint16"
    d = data["friction"]
    np.testing.assert_array_equal(d["offsets"], [0, 4, 6, 15])
    for k, (p, v, t) in enumerate(lines):
        m = slice(d["offsets"][k], d["offsets"][k + 1])
        np.testing.assert_allclose(d["position"][m], p, atol=1e-5)
        np.testing.assert_allclose(d["time"][m], t, atol=1e-4)
        np.testing.assert_allclose(d["scalar"][m], v, atol=1e-6)
    for layer in doc["layers"].values():
        assert all(layer[k]["offset"] % 4 == 0 for k in contract.ARRAYS[layer["kind"]])


@pytest.mark.parametrize("broken,word", [("time", "backwards"), ("index", "triangles"), ("value", "finite"), ("mach", "mach differs"),
                                         ("json", "NaN")])
def test_check_finds_what_is_wrong(tmp_path, broken, word):
    make(tmp_path, broken=broken)
    assert any(word in m for m in contract.check(tmp_path))


def test_check_finds_a_cut_file(tmp_path):
    make(tmp_path)
    f = tmp_path / "hisa_g9_test.bin"
    f.write_bytes(f.read_bytes()[:-40])
    assert any("end of the file" in m for m in contract.check(tmp_path))

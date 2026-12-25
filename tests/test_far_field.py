"""campaign/far_field.py must catch a run that kept the free stream of the solution it was started from. Made-up fields, no project data."""
import csv
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "campaign/far_field.py"
sys.path.insert(0, str(SCRIPT.parent))
import far_field  # noqa: E402

COLUMNS = ["case_id", "mach", "alpha_deg", "re", "re_length", "t_inf"]


def text(v):
    return b"( " + b" ".join(b"%.12g" % x for x in v) + b" )" if np.ndim(v) else b"%.12g" % v


def listed(x, binary):
    x = np.atleast_2d(np.asarray(x, float).T).T if np.ndim(x) == 1 else np.asarray(x, float)
    kind = {1: b"scalar", 3: b"vector", 9: b"tensor"}[x.shape[1]]
    if binary:
        body = struct.pack(f"<{x.size}d", *x.ravel())
    else:
        body = b"\n".join(text(r) if len(r) > 1 else b"%.17g" % r[0] for r in x)
    return b"nonuniform List<" + kind + b"> \n%d\n(" % len(x) + body + b")"


def field(name, given, faces, binary, inner=None):
    """A stored field: the cells (a list if given), a wing patch, then the far field with the given free stream as text and the face values as a list. A list with nine numbers per
    face stands between them, as in the solver's own files, and holds the bytes of ';' and ')'."""
    noise = np.full((len(faces), 9), struct.unpack("<d", b";)\n;);\n)")[0]) if binary else np.zeros((len(faces), 9))
    entries = b"".join(b"        %s %s;\n" % (k.encode(), text(v)) for k, v in given.items())
    return (b"FoamFile\n{\n    version 2.0;\n    format %s;\n    object %s;\n}\ninternalField %s;\nboundaryField\n{\n    wing\n    {\n        type x;\n        value uniform 1;\n    }\n"
            % (b"binary" if binary else b"ascii", name.encode(), b"uniform 0" if inner is None else listed(inner, binary))
            + b"    farfield\n    {\n        type characteristicFarfield;\n        UCoeff " + listed(noise, binary) + b";\n" + entries + b"        value " + listed(faces, binary) + b";\n    }\n}\n")


def run(folder, made_at, binary=True, faces_at=None, broken=None):
    """broken: temperature of one of the 200 cells, for a solution with a cell that has left the physics."""
    x, y = far_field.expected(*made_at), far_field.expected(*(faces_at or made_at))
    d = folder / "1200"
    d.mkdir(parents=True)
    (folder / "0").mkdir()
    wobble = 1 + 1e-7 * np.linspace(-1, 1, 50)
    (d / "U").write_bytes(field("U", x, y["U"] * wobble[:, None], binary))
    (d / "p").write_bytes(field("p", x, y["p"] * wobble, binary))
    inner = np.linspace(0.9, 1.1, 200) * x["T"]
    if broken is not None:
        inner[77] = broken
    (d / "T").write_bytes(field("T", x, y["T"] * wobble, binary, inner))


def table(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(rows)


@pytest.mark.parametrize("binary", [True, False])
def test_right_run_passes_and_leftover_free_stream_is_caught(tmp_path, binary):
    row = dict(zip(COLUMNS, ["a", "0.84", "3.06", "1.172e7", "mac", "300"]))
    here = (0.84, 3.06, 1.172e7, 0.64607, 300.0)
    run(tmp_path / "good", here, binary)
    good = far_field.compare(tmp_path / "good", row)
    assert good["ok"] and good["entries"] == 9 and good["state"] == "1200"
    for k, other in enumerate([(0.86, 3.06, 1.172e7, 0.64607, 300.0), (0.84, 3.56, 1.172e7, 0.64607, 300.0), (0.84, 3.06, 1.46e7, 0.810491484086, 310.0)]):
        run(tmp_path / f"left{k}", other, binary)
        assert not far_field.compare(tmp_path / f"left{k}", row)["ok"]
        run(tmp_path / f"faces{k}", here, binary, faces_at=other)      # boundary condition right, face values old
        assert not far_field.compare(tmp_path / f"faces{k}", row)["ok"]
    bad = far_field.compare(tmp_path / "left0", row)
    assert bad["mach"] == pytest.approx(0.02, abs=1e-6)
    pressure_only = (0.84, 3.06, 1.2e7, 0.64607, 300.0)                # same Mach number and angle, other Reynolds number: only the pressure shows it
    run(tmp_path / "re", pressure_only, binary)
    assert not far_field.compare(tmp_path / "re", row)["ok"]


@pytest.mark.parametrize("binary", [True, False])
def test_broken_cell_is_counted(tmp_path, binary):
    """One cell of 200 far colder or hotter than this flow can make it. The free stream is right, so only this count shows it."""
    row = dict(zip(COLUMNS, ["a", "0.84", "3.06", "1.172e7", "mac", "300"]))
    here, total = (0.84, 3.06, 1.172e7, 0.64607, 300.0), 300.0 * (1 + 0.2 * 0.84**2)
    run(tmp_path / "good", here, binary)
    good = far_field.compare(tmp_path / "good", row)
    assert good["n_cold"] == good["n_hot"] == 0 and good["coldest"] == pytest.approx(270 / total) and good["hottest"] == pytest.approx(330 / total)
    for t, key in ((110.0, "n_cold"), (390.0, "n_hot")):
        run(tmp_path / key, here, binary, broken=t)
        bad = far_field.compare(tmp_path / key, row)
        assert bad["ok"] and bad[key] == 1 and bad["n_cold"] + bad["n_hot"] == 1


def test_unfinished_run_is_not_read(tmp_path):
    (tmp_path / "x/0").mkdir(parents=True)
    (tmp_path / "x/processor0/500").mkdir(parents=True)
    assert far_field.compare(tmp_path / "x", {}) is None


def test_hidden_mode_names_no_condition(tmp_path):
    home = tmp_path / "home"
    hidden = home / "m6/bench/hidden"
    run(hidden / "runs/h01", (0.7771, 2.3459, 1.172e7, 0.64607, 300.0))
    run(hidden / "runs/h02", (0.8888, 1.2345, 1.172e7, 0.64607, 300.0))
    table(hidden / "cases_hidden.csv", [["secret_1", "0.7771", "2.3459", "1.172e7", "mac", "300"], ["secret_2", "0.8765", "1.2345", "1.172e7", "mac", "300"]])
    p = subprocess.run([sys.executable, str(SCRIPT), "--hidden"], capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin", "PYTHONPATH": ":".join(sys.path)})
    assert p.returncode == 1 and "2 runs read, 1 at their condition" in p.stdout
    for secret in ("0.77", "2.34", "0.87", "0.88", "1.23", "secret", "h01", "h02"):
        assert secret not in p.stdout + p.stderr

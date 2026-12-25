import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
if (HERE.parents[2] / "src" / "m6lab").exists():
    sys.path.insert(2, str(HERE.parents[2] / "src"))

import run  # noqa: E402
from synth import Fake  # noqa: E402


@pytest.fixture
def go():
    """Runs run.py on a synthetic root and returns (validation.json, report text, output folder)."""
    def f(fake, *extra, figures=False):
        out = fake.root / "report/validation"
        argv = ["--root", str(fake.root), "--out", str(out), "--report", str(fake.root / "report/VALIDATION_REPORT.md"), *extra] + ([] if figures else ["--no-figures"])
        run.main(argv)
        J = json.loads((out / "validation.json").read_text(encoding="utf-8"))
        return J, (fake.root / "report/VALIDATION_REPORT.md").read_text(encoding="utf-8"), out
    return f


@pytest.fixture
def fake(tmp_path):
    return Fake(tmp_path)


@pytest.fixture(scope="session")
def complete(tmp_path_factory):
    """One complete synthetic repository, computed once with figures: (fake, J, report, out)."""
    fake = Fake(tmp_path_factory.mktemp("complete")).complete()
    out = fake.root / "report/validation"
    run.main(["--root", str(fake.root)])
    J = json.loads((out / "validation.json").read_text(encoding="utf-8"))
    return fake, J, (fake.root / "report/VALIDATION_REPORT.md").read_text(encoding="utf-8"), out


def target(J, tid):
    return next(t for t in J["targets"] if t["id"] == tid)


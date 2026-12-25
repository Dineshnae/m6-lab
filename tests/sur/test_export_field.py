"""Compressed copy of the neural-field ensemble for the browser, made from a tiny ensemble. Runs on one core in seconds; needs torch."""
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(Path(__file__).resolve().parent)]
from m6sur import export as E  # noqa: E402
from m6sur import export_field as F  # noqa: E402
from m6sur.data import inside_hull, node_geometry  # noqa: E402
from m6sur.nfield import NeuralFieldEnsemble  # noqa: E402
from m6sur.podgp import LoadsGP  # noqa: E402
from test_export import write_dataset  # noqa: E402
from test_nfield import SMALL  # noqa: E402
from test_own_dataset import campaign, copy_of, finished, pipeline  # noqa: E402, F401  (campaign and finished are fixtures)

COARSE = {"STEP": (0.02, 0.7), "N_CHOICE": 60, "N_CHECK": 80}


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """Runs, three networks trained on the training runs, made-up out-of-fold predictions in another order, and the exported files."""
    d, rng = tmp_path_factory.mktemp("field"), np.random.default_rng(2)
    ds = write_dataset(d / "runs", "face", flip=True, ni=24, nj=30)
    Y, tr = np.load(ds.folder / "cp.npy"), ds.train_index
    Y[ds.test_index] = np.nan                                         # any use of the held-out runs would spread
    np.save(ds.folder / "cp.npy", Y)
    L, order = E.read_loads(ds), rng.permutation(tr)
    scale = L[tr].std(0)
    q = SimpleNamespace(ds=ds, Y=Y, L=L, order=order, scale=scale, out=d / "out", work=d / "work",
                        ensemble=NeuralFieldEnsemble(n_folds=1, **{**SMALL, "epochs": 6}).fit(ds.X[tr], Y[tr], ds), loads=LoadsGP(0).fit(ds.X[tr], L[tr] / scale))
    q.oof = {"case_ids": [ds.case_ids[i] for i in order], "mean": Y[order] + 0.03 * rng.normal(size=Y[order].shape), "sd": 0.01 + 0.02 * rng.random(Y[order].shape),
             "load_mean": L[order] * 1.02, "load_sd": np.tile(0.01 * scale, (len(order), 1))}
    with pytest.MonkeyPatch.context() as p:
        for k, v in COARSE.items():
            p.setattr(F, k, v)
        q.report = F.export(ds.folder, q.out, q.work, "synthetic", q.ensemble, q.oof, q.loads, scale, note="A note.", extra_reference=20)
    q.model, q.mesh = json.loads((q.out / "model.json").read_text()), E.RenderMesh(ds)
    area = node_geometry(q.mesh.points, q.mesh.faces)[1]
    q.w, q.full = area / area.sum(), F.VertexEnsemble(q.ensemble, q.mesh, q.model["calibration"])
    return q


def test_splines_give_cubics_exactly_and_nothing_outside_the_table():
    f = lambda m, a: np.stack([(m - 0.8) ** 3 * a**2, 1 + m * a**3], -1)
    axes = np.linspace(0.68, 0.94, 9), np.linspace(-0.5, 6.5, 7)
    knots, c = F.splines(axes, f(*np.meshgrid(*axes, indexing="ij")))
    X = np.r_[F.random_conditions(50, 3), [[0.68, -0.5], [0.94, 6.5]]]
    np.testing.assert_allclose(F.evaluate(knots, c, X), f(*X.T), atol=1e-10)
    assert np.isnan(F.evaluate(knots, c, [[0.6799, 3], [0.8, 6.501], [0.95, 7]])).all()


def test_error_falls_with_more_modes(made):
    axes, X = [np.linspace(a, b, n) for a, b, n in zip(*F.SLIDERS, (14, 11))], F.random_conditions(50, 4)
    for field, want in zip(made.full.field(np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 2)), made.full.field(X)):
        mean, modes, C = F.svd(field, made.w)
        np.testing.assert_allclose((modes.T * made.w) @ modes, np.eye(modes.shape[1]), atol=1e-5)
        knots, c = F.splines(axes, C.reshape(14, 11, -1))
        a = F.evaluate(knots, c, X)
        e = [np.sqrt((mean + a[:, :k] @ modes[:, :k].T - want) ** 2 @ made.w).max() for k in (0, 1, 2, 4, 8, 16, 32)]
        assert (np.diff(e) < 0).all() and e[-1] < 0.05 * e[0], e


def test_the_file_is_as_far_from_the_ensemble_as_it_says(made):
    m, X = made.model, F.random_conditions(COARSE["N_CHECK"], 1)
    (cp, sd), (want, width), c = F.Table(m).field(X), made.full.field(X), m["compression"]
    np.testing.assert_allclose(want, made.mesh.fields(made.ensemble.predict(X)[0]), atol=1e-6)             # the reference is the ensemble itself
    e, inside = np.sqrt((cp - want) ** 2 @ made.w), inside_hull(X, made.ds.X[made.ds.train_index])
    assert c["cp_rms"] == pytest.approx(np.sqrt((e**2).mean())) and c["cp_rms_pct"] == pytest.approx(100 * c["cp_rms"] / m["cv"]["cp_rmse"])
    assert c["n_inside"] == inside.sum() and c["cp_worst_inside"] == pytest.approx(e[inside].max())
    assert c["sd_rms_pct"] == pytest.approx(100 * np.sqrt(((sd - width) ** 2 @ made.w).sum() / (width**2 @ made.w).sum()))
    assert not c["limits_missed"] and all(c[k] <= v for k, v in F.LIMITS.items() if k != "bytes") and c["modes"] == c["modes_wanted"]
    assert sd.min() >= m["field"]["sd"]["least"] == m["calibration"]["sd_factor"] * m["calibration"]["floor"] > 0
    assert made.report["compression"] == c and made.report["n_modes"] == m["n_modes"] == c["modes"]["cp"]


def test_errors_and_calibration_are_those_of_the_ensemble(made):
    m, ds, A = made.model, made.ds, made.ds.weights / made.ds.weights.sum()
    mse = (made.oof["mean"] - made.Y[made.order]) ** 2 @ A
    assert m["cv"]["cp_rmse"] == pytest.approx(np.sqrt(mse.mean())) and m["kind"] == F.KIND and m["dataset"] == "synthetic" and "A note." in m["notes"]
    rows = {r["case_id"]: r["surrogate_cv_rmse"] for r in csv.DictReader(open(made.out / "cases.csv"))}
    assert len(rows) == 26 and all(rows[ds.case_ids[i]] == "" for i in ds.test_index)
    np.testing.assert_allclose([float(rows[c]) for c in made.oof["case_ids"]], np.sqrt(mse), rtol=1e-3)
    assert [r["case_id"] for r in m["train"]] == [ds.case_ids[i] for i in ds.train_index]
    ref = json.loads((made.out / "reference.json").read_text())
    assert ref["source"].startswith("m6sur.export_field.Table") and {c["inside"] for c in ref["cases"]} == {True, False}
    x = [[c["mach"], c["alpha_deg"]] for c in ref["cases"]]
    np.testing.assert_allclose([[c["loads"][k]["mean"] for k in E.LOADS] for c in ref["cases"]], made.loads.predict(x)[0] * made.scale)
    np.testing.assert_allclose([E.decode(c["cp"]) for c in ref["cases"]], F.Table(m).field(x)[0], atol=1e-6)


def test_the_browser_gives_the_same_numbers(made):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    for extra in ([], [str(made.work / "reference_extra.json")]):
        p = subprocess.run([node, str(ROOT / "tools/node_parity.mjs"), str(made.out), *extra], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout + p.stderr


def test_a_missed_limit_is_named_and_wrong_input_is_refused(made, tmp_path, monkeypatch):
    for k, v in {**COARSE, "LIMITS": {**F.LIMITS, "bytes": 60_000}}.items():
        monkeypatch.setattr(F, k, v)
    args = made.ds.folder, tmp_path / "out", tmp_path / "work", "synthetic", made.ensemble
    c = F.export(*args, made.oof)["compression"]                      # without loads
    m = json.loads((tmp_path / "out/model.json").read_text())
    assert (tmp_path / "out/model.json").stat().st_size <= 60_000 and c["modes"]["cp"] + c["modes"]["sd"] < sum(c["modes_wanted"].values())
    assert c["limits_missed"] and all(c[k] > F.LIMITS[k] for k in c["limits_missed"]) and m["loads"] is None
    assert f"Limits missed: {', '.join(c['limits_missed'])}" in m["notes"]
    with pytest.raises(ValueError, match="training runs"):
        F.export(*args, {**made.oof, "case_ids": [made.ds.case_ids[i] for i in made.ds.test_index]})


def test_the_pipeline_puts_the_selected_model_on_the_page(finished, tmp_path, monkeypatch):  # noqa: F811
    new, c = copy_of(finished, tmp_path / "copy")
    for k, v in COARSE.items():
        monkeypatch.setattr(F, k, v)
    p = pipeline.Pipeline(new / "config.json", procs=1)
    p.run("results")
    for model, form in (("nfield", "compressed copy"), ("podgp", "as fitted")):
        p.selected = model
        p.export()                                                    # stops if the browser does not give the same numbers
        e, m = json.loads((new / "out/results.json").read_text())["export"], json.loads((Path(c["app"]) / "model.json").read_text())
        assert (e["model"], e["is_selected_model"], e["form"]) == (model, True, form) and (e["compression"] is None) == ("field" not in m) == (model == "podgp")
        assert m["cv"]["cp_rmse"] == pytest.approx(p.r["cv"]["models"][model]["field"]["all"]["rmse"], rel=1e-4) and m["n_train"] == p.r["cv"]["n_runs"]

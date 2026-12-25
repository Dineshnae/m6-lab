"""Neural field on synthetic data. Runs on one core in seconds; needs torch."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m6sur import data as D  # noqa: E402
from m6sur import nfield as NF  # noqa: E402
from test_data import wing  # noqa: E402

RNG = np.random.default_rng(3)
X = np.c_[RNG.uniform(0.70, 0.92, 24), RNG.uniform(0, 6, 24)]
SMALL = dict(width=48, depth=3, n_freq=16, sigma=0.5, points_per_case=512, batch=1024, epochs=60, lr=1e-2, threads=1)


def field(P, N, m, a):
    """Smooth in space and condition, mirror-symmetric: upper(alpha) = lower(-alpha)."""
    return 0.4 * np.cos(4 * P[:, 0]) * (1 + P[:, 1]) - (0.1 * a + 2 * (m - 0.8) * a / 6) * N[:, 2] * np.sin(4 * P[:, 0])


@pytest.fixture(scope="module", params=["node", "face"])
def case(request):
    P, F = wing(nc=30, ns=20)
    mesh = {"points": P, "faces": F, "location": request.param}
    g = NF.Geometry(mesh)
    return mesh, g, np.stack([field(g.coords, g.normals, *x) for x in X])


def test_planform_and_features(case):
    _, g, _ = case
    pl = g.planform
    assert pl["le1"] == pytest.approx(0.5, abs=0.03)          # leading edge x = 0.5 y in wing()
    assert pl["te0"] - pl["le0"] == pytest.approx(0.8, abs=0.03)
    assert g.features.shape == (len(g.coords), 6) and np.abs(g.features).max() < 1.1


def test_steepness_of_linear_field():
    P, F = wing(nc=60, ns=20)
    g = NF.Geometry({"points": P, "faces": F, "location": "node"})
    s = g.steepness(3.0 * P[:, 0])[0]
    c = 0.8 - 0.3 * P[:, 1]
    mid = (np.abs(g.features[:, 0]) < 0.5) & (P[:, 1] > 0.1) & (P[:, 1] < 1.1)
    # df/ds = 3 * tx, times the chord
    tx = np.abs(g.normals[:, 2]) / np.hypot(g.normals[:, 0], g.normals[:, 2])
    assert np.allclose(s[mid], (3 * tx * c)[mid], rtol=0.03)


def test_fits_analytic_field_and_mirror_helps(case):
    _, g, Y = case
    fit = np.arange(24) >= 4
    net, hist, done = NF.train_net(g, X[fit], Y[fit], NF.Config(**SMALL))
    A = g.weights / g.weights.sum()
    err = np.sqrt((np.square(NF.predict_net(net, g.features, X[~fit]) - Y[~fit]) @ A).mean())
    sd = np.sqrt((np.square(Y[~fit] - Y[fit].mean(0)) @ A).mean())   # error of the mean field
    assert done and hist[-1]["loss"] < 0.05 * hist[0]["loss"]
    assert err < 0.2 * sd
    # the net has seen mirrored runs: at -alpha it gives the mirrored field
    q = NF.predict_net(net, g.features, X[~fit] * [1, -1])
    assert np.sqrt((np.square(q - g.mirror.apply(Y[~fit])) @ A).mean()) < 0.25 * sd


def test_interrupted_training_equals_uninterrupted(case, tmp_path):
    _, g, Y = case
    cfg = NF.Config(**{**SMALL, "epochs": 8})
    a, _, _ = NF.train_net(g, X, Y, cfg)
    ck = tmp_path / "c.pt"
    _, h, done = NF.train_net(g, X, Y, cfg, ck, stop_epoch=3)
    assert not done and len(h) == 3
    b, h, done = NF.train_net(g, X, Y, cfg, ck)
    assert done and len(h) == 8
    assert all(torch.equal(p, q) for p, q in zip(a.state_dict().values(), b.state_dict().values()))
    with pytest.raises(RuntimeError, match="another config"):
        NF.train_net(g, X, Y, NF.Config(**{**SMALL, "epochs": 9}), ck)


@pytest.fixture(scope="module")
def ensemble():
    P, F = wing(nc=30, ns=20)
    mesh = {"points": P, "faces": F, "location": "node"}
    g = NF.Geometry(mesh)
    Y = np.stack([field(g.coords, g.normals, *x) for x in X])
    folds = np.arange(24) % 3
    e = NF.NeuralFieldEnsemble(NF.Config(**{**SMALL, "epochs": 5}), n_folds=3, seeds=(0, 1)).fit(X, Y, mesh, folds=folds)
    return e, folds


def test_ensemble_round_trip_and_oof(ensemble, tmp_path):
    e, folds = ensemble
    m, s = e.predict(X[:3])
    assert m.shape == s.shape == (3, len(e.features)) and (s > 0).all()
    each = np.stack([NF.predict_net(q["net"], e.features, X[:3]) for q in e.members]).astype(float)
    assert np.allclose(m, each.mean(0), atol=1e-6) and np.allclose(s, each.std(0, ddof=1), atol=1e-6)
    e.save(tmp_path / "m")
    assert sorted(p.name for p in (tmp_path / "m").iterdir()) == ["config.json", "weights.npz"]
    r = NF.NeuralFieldEnsemble().load(tmp_path / "m")
    m2, s2 = r.predict(X[:3])
    assert np.array_equal(m, m2) and np.array_equal(s, s2)
    mo, _ = r.predict_oof(X, folds)
    k1 = np.stack([NF.predict_net(q["net"], e.features, X[1:2]) for q in e.members if q["fold"] == 1])
    assert np.allclose(mo[1], k1.mean(0)[0], atol=1e-6)


def test_onnx_matches_torch(ensemble, tmp_path):
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    e, _ = ensemble
    NF.export_onnx(e, tmp_path / "e.onnx")
    r = NF.check_onnx(e, tmp_path / "e.onnx", X[:3])
    assert r["max_abs_mean"] < 1e-5 and r["max_abs_sd"] < 1e-5
    NF.export_onnx(e, tmp_path / "one.onnx", members=[2])
    r = NF.check_onnx(e, tmp_path / "one.onnx", X[:3], members=[2])
    assert r["max_abs_mean"] < 1e-5 and r["max_abs_sd"] == 0


def test_config_rejects_unknown_keys():
    with pytest.raises(ValueError):
        NF.Config.from_dict({"witdh": 3})


def test_fingerprint_ignores_threads_only():
    F, Y = np.zeros((5, 6), np.float32), np.zeros((2, 5))
    a = NF.fingerprint(NF.Config(threads=1), X[:2], Y, F)
    assert a == NF.fingerprint(NF.Config(threads=4), X[:2], Y, F)
    assert a != NF.fingerprint(NF.Config(threads=1, batch=77), X[:2], Y, F) != NF.fingerprint(NF.Config(), X[:2], Y + 1, F)


def dataset_folder(tmp_path, location, **config):
    """Dataset folder with NaN in the test runs (any use of one would make the loss NaN), and a config file."""
    P, F = wing(nc=30, ns=20)
    d = tmp_path / "ds"
    d.mkdir()
    np.savez(d / "surface_mesh.npz", points=P, faces=F, location=location)
    g = NF.Geometry({"points": P, "faces": F, "location": location})
    Y = np.stack([field(g.coords, g.normals, *x) for x in X]).astype(np.float32)
    (d / "cases.csv").write_text("case_id,mach,alpha_deg\n" + "".join(f"c{i:02d},{m},{a}\n" for i, (m, a) in enumerate(X)))
    np.save(d / "cp.npy", Y)
    ds = D.Dataset(d)
    ds.assign_splits(n_test=4, n_folds=4, n_edge=2)
    Y[ds.test_index] = np.nan
    np.save(d / "cp.npy", Y)
    (tmp_path / "c.json").write_text(json.dumps({"dataset": str(d), "out": str(tmp_path / "o"),
                                                 "net": {**SMALL, "epochs": 4}, **config}))
    return ds, Y


def test_training_script_on_several_processes(tmp_path, monkeypatch):
    """Exit codes, two processes sharing the list, the ensemble to ship, and no reuse of members of older data."""
    pytest.importorskip("fcntl")
    from m6sur import train_nf
    ds, Y = dataset_folder(tmp_path, "face", folds=[0, 1, 2, 3, -1], seeds=[0, 1])
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[2] / "src"))
    c = str(tmp_path / "c.json")
    assert train_nf.main([c, "--max-seconds", "1"]) == train_nf.EXIT_LEFT       # no time to start a member
    assert train_nf.main([c, "--procs", "2"]) == 0
    runs = [json.loads((tmp_path / f"o/f{k}_s{s}/run.json").read_text()) for k in (0, 1, 2, 3, -1) for s in (0, 1)]
    assert all(r["finished"] and r["epochs_done"] == 4 for r in runs)
    assert len(runs[-1]["fit_runs"]) == len(ds.train_index) and len(runs[0]["fit_runs"]) == 15
    e = NF.NeuralFieldEnsemble().load(tmp_path / "o/ensemble")
    assert [(q["fold"], q["cfg"].seed) for q in e.members] == [(None, 0), (None, 1)]
    one = NF.NeuralFieldEnsemble.from_members([tmp_path / f"o/f-1_s{s}/model" for s in (0, 1)])
    assert np.array_equal(e.predict(X[:2])[1], one.predict(X[:2])[1]) and (e.predict(X[:2])[1] > 0).all()
    Y[ds.train_index[0]] += 0.01                                                # a run was recomputed
    np.save(ds.folder / "cp.npy", Y)
    with pytest.raises(RuntimeError, match="new output folder"):
        train_nf.main([c])


@pytest.mark.parametrize("location", ["node", "face"])
def test_training_script_resumes_and_never_reads_test_runs(tmp_path, monkeypatch, location):
    pytest.importorskip("fcntl")
    from m6sur import train_nf
    ds, Y = dataset_folder(tmp_path, location, folds=[0, 1], eval_every=1)
    c = str(tmp_path / "c.json")
    assert train_nf.main([c, "--out", str(tmp_path / "whole")]) == 0
    full = NF.train_net
    monkeypatch.setattr(NF, "train_net", lambda *a, **k: full(*a, **k, stop_epoch=3))       # stopped with logged held-out errors
    assert train_nf.main([c]) == train_nf.EXIT_LEFT
    assert json.loads((tmp_path / "o/f0_s0/run.json").read_text())["epochs_done"] == 3
    monkeypatch.setattr(NF, "train_net", full)
    assert train_nf.main([c]) == 0
    assert np.array_equal(*(np.load(tmp_path / o / "f1_s0/heldout.npz")["cp"] for o in ("whole", "o")))
    met = json.loads((tmp_path / "o/f0_s0/metrics.json").read_text())
    run = json.loads((tmp_path / "o/f0_s0/run.json").read_text())
    held = {ds.case_ids[i] for i in ds.train_index if ds.fold[i] == 0}
    assert set(met["runs"]) == held and not held & set(run["fit_runs"]) and np.isfinite(met["rmse"])
    assert not {ds.case_ids[i] for i in ds.test_index} & set(run["fit_runs"])
    e = NF.NeuralFieldEnsemble.from_members([tmp_path / f"o/f{k}_s0/model" for k in (0, 1)])
    assert [q["fold"] for q in e.members] == [0, 1]
    t = (tmp_path / "o/f0_s0/metrics.json").stat().st_mtime_ns
    train_nf.main([str(tmp_path / "c.json")])       # finished members are left alone
    assert (tmp_path / "o/f0_s0/metrics.json").stat().st_mtime_ns == t
    # adapter for m6sur.evaluate finds the member by its training problem
    monkeypatch.setenv("M6_NF_CONFIG", str(tmp_path / "c.json"))
    c = json.loads((tmp_path / "c.json").read_text())
    (tmp_path / "c.json").write_text(json.dumps({**c, "seeds": [0]}))
    fit = np.array([i for i in ds.train_index if ds.fold[i] != 0])
    ad = train_nf.Trained(seed=0).fit(ds.X[fit], Y[fit], dict(ds.mesh, weights=ds.weights))
    v = [i for i in ds.train_index if ds.fold[i] == 0]
    assert np.array_equal(ad.predict(ds.X[v])[0], np.load(tmp_path / "o/f0_s0/heldout.npz")["cp"].astype(float))
    with pytest.raises(RuntimeError, match="no trained member"):
        train_nf.Trained(seed=0).fit(ds.X[fit[1:]], Y[fit[1:]], ds.mesh)

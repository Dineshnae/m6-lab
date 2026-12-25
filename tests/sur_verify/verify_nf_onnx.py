"""Independent check of save, load and ONNX export of the neural field. Inference only, no training.

    python verify_nf_onnx.py SCRATCH          (machine 1, one core, under a minute, PYTHONPATH = code under test and this folder)
Three implementations are compared: the package (PyTorch, float32), the exported graph (onnxruntime, float32) and the documented formula
written again in numpy (float64), on the mesh points and on random points, at conditions inside and outside the training range.
"""
import sys
import time
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort

from m6sur import nfield as NF
from m6sur.data import Dataset
from verify_nf_stored import H, forward

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(21)
ds = Dataset(H / "sur_nf/reh/g2_40")
X = np.r_[ds.X[ds.test_index], np.c_[rng.uniform(0.6, 1.0, 12), rng.uniform(-8, 8, 12)]]          # 18 held-out runs, 12 random (some far outside)


def session(path):
    o = ort.SessionOptions()
    o.intra_op_num_threads = o.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


def state(net):
    return {k: v.detach().numpy() for k, v in net.state_dict().items()}


def compare(label, ens, path):
    s = session(path)
    n = len(ens.members)
    for where, F in (("mesh points", ens.features), ("7,001 random points", np.c_[rng.uniform(-1.2, 1.2, (7001, 3)), rng.normal(size=(7001, 3))].astype(np.float32)),
                     ("one point", ens.features[:1])):
        m, sd = ens.predict(X, F)
        d = np.zeros(5)
        for i, (x, a, b) in enumerate(zip(X, m, sd)):
            c = np.array([x], np.float32)
            p, q = s.run(["cp_mean", "cp_sd"], {"points": F, "cond": c})
            d[:2] = np.maximum(d[:2], [np.abs(p - a).max(), np.abs(q - b).max()])
            assert np.isfinite(p).all() and np.isfinite(q).all() and p.shape == q.shape == (len(F),)
            if i % 7:                                       # the numpy version is slow: every seventh condition
                continue
            each = np.stack([forward(state(e["net"]), F, c[0].astype(float)) for e in ens.members])
            t = each.std(0, ddof=1) if n > 1 else np.zeros(len(F))
            d[2:] = np.maximum(d[2:], [np.abs(p - each.mean(0)).max(), np.abs(q - t).max(), np.abs(a - each.mean(0)).max()])
        print(f"{label}, {where}, {len(X)} conditions: ONNX - PyTorch mean {d[0]:.1e} sd {d[1]:.1e}; ONNX - own formula mean {d[2]:.1e} sd {d[3]:.1e}; PyTorch - own formula mean {d[4]:.1e}")


for label, folder in (("rehearsal, 10 fold networks", H / "sur_nf/reh/a/ensemble"), ("dry run, 3 seeds", next((H / "sur_m6/dry_ext/work/nf").glob("cv_*")) / "ensemble")):
    e = NF.NeuralFieldEnsemble().load(folder)
    m, s = e.predict(X)
    e.save(out / "again")
    r = NF.NeuralFieldEnsemble().load(out / "again")
    m2, s2 = r.predict(X)
    print(f"\n{label}: members {[(q['fold'], q['cfg'].seed) for q in e.members]}")
    print("save and load: prediction identical", np.array_equal(m, m2) and np.array_equal(s, s2), "; settings equal", [q["cfg"] for q in e.members] == [q["cfg"] for q in r.members],
          "; planform equal", e.planform == r.planform, "; folds, seeds equal", (e.n_folds, e.seeds) == (r.n_folds, r.seeds))
    NF.export_onnx(e, out / "e.onnx")
    compare(label, e, out / "e.onnx")
    g = onnx.load(out / "e.onnx")
    print("operators:", sorted({n.op_type for n in g.graph.node}), "opset", g.opset_import[0].version, "ir", g.ir_version, f"; {(out / 'e.onnx').stat().st_size / 1e6:.2f} MB")
    NF.export_onnx(e, out / "one.onnx", members=[1])
    one = NF.NeuralFieldEnsemble(e.cfg, 1, (0,))
    one.members, one.features, one.planform = [e.members[1]], e.features, e.planform
    compare("   member 1 alone", one, out / "one.onnx")
    q, t = session(out / "e.onnx"), []
    for x in X:
        t0 = time.perf_counter()
        q.run(None, {"points": e.features, "cond": np.array([x], np.float32)})
        t.append(time.perf_counter() - t0)
    print(f"time per condition, one thread, {len(e.features)} points: median {1e3 * np.median(t):.1f} ms")
b = session(H / "sur_nf/reh/held_a/nfield.onnx")
e = NF.NeuralFieldEnsemble().load(H / "sur_nf/reh/a/ensemble")
m, s = e.predict(X)
d = [np.abs(np.array(b.run(None, {"points": e.features, "cond": np.array([x], np.float32)})) - [a, c]).max(1) for x, a, c in zip(X, m, s)]
print("\nstored graph held_a/nfield.onnx against the stored ensemble:", np.max(d, 0))

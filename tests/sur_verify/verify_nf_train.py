"""Independent check of the neural-field training: repeatability, resume, leakage, loss weighting, mirrored data, time per epoch.

Queue job, one core, about 5 minutes:
    python verify_nf_train.py CODE DATA STORED OUT [stage ...]
CODE: folder with src/m6sur (copy of the code under test) and project_g2.json. DATA: rehearsal dataset on the g2 faces.
STORED: member f0_s0 of the builder (trained in one uninterrupted call). OUT: new folder.
Stages run in the order given. Each prints its own result, and one that fails does not stop the others.
"""
import csv
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import traceback
from dataclasses import replace
from pathlib import Path

import numpy as np

CODE, DATA, STORED, OUT = (Path(p).expanduser().resolve() for p in sys.argv[1:5])
sys.path.insert(0, str(CODE / "src"))
import torch  # noqa: E402

from m6sur import data as D  # noqa: E402
from m6sur import nfield as NF  # noqa: E402
from m6sur import train_nf as TN  # noqa: E402

torch.set_num_threads(1)
OUT.mkdir(parents=True, exist_ok=True)
NET = json.loads((CODE / "project_g2.json").read_text())["net"]
ENV = dict(os.environ, PYTHONPATH=str(CODE / "src"), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
T0 = time.perf_counter()


def weights(folder):
    with np.load(Path(folder) / "weights.npz") as z:
        return {k.split("/", 1)[1]: z[k] for k in z.files if k != "features"}


def state(net):
    return {k: v.detach().numpy().copy() for k, v in net.state_dict().items()}


def same(a, b):
    """'identical' if every array agrees bit by bit, else the largest difference."""
    assert a.keys() == b.keys()
    if all(np.array_equal(a[k], b[k]) for k in a):
        return "bitwise identical"
    return "DIFFERENT, largest |difference| %.2e" % max(float(np.abs(a[k].astype(float) - b[k]).max()) for k in a)


def config(name, folds, seeds=(0,), dataset=DATA, eval_every=0, **net):
    p = OUT / f"{name}.json"
    p.write_text(json.dumps({"dataset": str(dataset), "out": str(OUT / name), "folds": list(folds), "seeds": list(seeds),
                             "eval_every": eval_every, "net": {**NET, **net}}))
    return p


def cli(conf, *args, kill_after=None):
    """The command line as the queue jobs use it. Returns exit code, output, wall seconds."""
    t = time.perf_counter()
    p = subprocess.Popen([sys.executable, "-m", "m6sur.train_nf", str(conf), *args], env=ENV, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    try:
        out, _ = p.communicate(timeout=kill_after)
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGKILL)
        out, _ = p.communicate()
    return p.returncode, [q for q in out.splitlines() if "mirror map" not in q], time.perf_counter() - t


def record(folder):
    return json.loads((Path(folder) / "run.json").read_text())


# ---------------------------------------------------------------- stages
def repro():
    """The project settings, all 64 epochs, one call: against the member the builder stored."""
    rc, out, sec = cli(config("whole", [0]))
    r, q = record(OUT / "whole/f0_s0"), record(STORED)
    print(f"exit {rc}, wall {sec:.1f} s, {out[-3:]}")
    print("training problem key", r["key"], "stored", q["key"], "same runs:", r["fit_runs"] == q["fit_runs"], "same settings:", r["net"] == q["net"])
    print("weights against the stored member (trained with eval_every 10):", same(weights(OUT / "whole/f0_s0/model"), weights(STORED / "model")))
    a, b = (list(csv.DictReader(open(p / "log.csv"))) for p in (OUT / "whole/f0_s0", STORED))
    print("loss of every epoch equal to the stored log:", [x["loss"] for x in a] == [x["loss"] for x in b], len(a), len(b))
    s, t = (np.array([float(x["seconds"]) for x in v]) for v in (a, b))
    print(f"TIME width {r['net']['width']}, {len(r['fit_runs'])} runs, batch {r['net']['batch']}, 1 thread: median {np.median(s):.3f} s per epoch "
          f"(quartiles {np.quantile(s, .25):.3f} {np.quantile(s, .75):.3f}), sum {s.sum():.1f} s; stored {np.median(t):.3f} s, sum {t.sum():.1f} s; "
          f"start-up and scoring of this call {sec - s.sum():.1f} s")


def resume():
    """The same member in pieces: stopped by --max-seconds, killed, stopped again, then finished."""
    c, d = config("cut", [0]), OUT / "cut/f0_s0"
    for args, kill in ((("--max-seconds", "16"), None), ((), 13), (("--max-seconds", "22"), None), ((), None)):
        rc, out, sec = cli(c, *args, kill_after=kill)
        ck = torch.load(d / "checkpoint.pt", weights_only=True)["epoch"] if (d / "checkpoint.pt").exists() else None
        print(f"  call {args} kill {kill}: exit {rc}, wall {sec:.1f} s, epoch in checkpoint {ck}, {out[-1:] if out else ''}")
    print("calls", record(d)["calls"])
    print("weights, pieces against one call:", same(weights(d / "model"), weights(OUT / "whole/f0_s0/model")))
    print("weights, pieces against the stored member:", same(weights(d / "model"), weights(STORED / "model")))
    with np.load(d / "heldout.npz") as a, np.load(STORED / "heldout.npz") as b:
        print("held-out predictions equal to the stored ones:", np.array_equal(a["cp"], b["cp"]), np.array_equal(a["index"], b["index"]))


CHILD = """
import sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from m6sur import data as D, nfield as NF
ds = D.Dataset(sys.argv[2])
geo, tr = NF.Geometry(ds), ds.train_index[:12]
cfg = NF.Config(width=32, depth=2, n_freq=16, sigma=.5, beta=2., points_per_case=1000, batch=700, epochs=150, lr=3e-3, threads=1, seed=1)
print("go", flush=True)
net, h, done = NF.train_net(geo, ds.X[tr], ds.Y[tr], cfg, sys.argv[3] if sys.argv[3] != "-" else None, save_every_s=0.0)
np.savez(sys.argv[4], **{k: v.numpy() for k, v in net.state_dict().items()})
print(len(h), done, flush=True)
"""


def kill():
    """SIGKILL at random moments while a checkpoint is written after every epoch. beta = 2, last batch of an epoch incomplete."""
    d, rng = OUT / "kill", np.random.default_rng(11)
    d.mkdir(exist_ok=True)

    def stamp(f):
        return f.stat().st_mtime_ns if f.exists() else 0

    def child(ck, out, wait=None):
        p = subprocess.Popen([sys.executable, "-c", CHILD, str(CODE / "src"), str(DATA), str(ck), str(out)], env=ENV, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
        while p.stdout.readline().strip() != "go":
            if p.poll() is not None:
                raise RuntimeError("child failed")
        if wait is not None:                                 # the clock starts at the first checkpoint that this call has written
            before = stamp(ck)
            while p.poll() is None and stamp(ck) == before:
                time.sleep(0.001)
            time.sleep(wait)
            p.send_signal(signal.SIGKILL)
        return p.communicate()[0], p.returncode

    print("uninterrupted:", child("-", d / "a.npz"))
    seen = []
    for w in rng.uniform(0.0, 0.16, 9):
        _, rc = child(d / "c.pt", d / "b.npz", w)
        ck = torch.load(d / "c.pt", weights_only=True)["epoch"] if (d / "c.pt").exists() else 0
        seen.append((round(float(w), 3), rc, ck, (d / "c.pt.tmp").exists()))
        if rc == 0:
            break
    print("(seconds, exit code, epoch in checkpoint, unfinished temporary file left):", seen)
    if not (d / "b.npz").exists():
        print("last call:", child(d / "c.pt", d / "b.npz"))
    with np.load(d / "a.npz") as a, np.load(d / "b.npz") as b:
        print("weights after the kills against the uninterrupted run:", same(dict(a), dict(b)))


def leak():
    """Held-out and test runs replaced by garbage, conditions included: the trained weights must not change by one bit."""
    ds = D.Dataset(DATA)
    geo, tr, k = NF.Geometry(ds), ds.train_index, 3
    held, test = tr[ds.fold[tr] == k], ds.test_index
    cfg = NF.Config.from_dict({**NET, "epochs": 4})

    def poisoned(name, garbage, nan, bump=None):
        p = OUT / name
        shutil.copytree(DATA, p)
        Y = np.load(p / "cp.npy")
        Y[garbage] = np.random.default_rng(1).uniform(-50, 50, (len(garbage), Y.shape[1]))
        Y[nan] = np.nan
        if bump is not None:
            Y[bump[0], bump[1]] += 1e-3
        np.save(p / "cp.npy", Y)
        rows = list(csv.DictReader(open(p / "cases.csv")))
        for i in garbage:
            rows[i].update(mach="0.30", alpha_deg="25")
        for i in nan:
            rows[i].update(mach="0.20", alpha_deg="-40")
        with open(p / "cases.csv", "w", newline="") as f:
            w = csv.DictWriter(f, rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        return D.Dataset(p)

    def train(data, fold, name, eval_every=0):
        out = OUT / "leak" / name
        try:
            TN.train_member(data, NF.Geometry(data), cfg, fold, out, None, None, eval_every)
        except Exception as e:                              # scoring garbage may fail, but the model is stored before that
            print("  scoring raised", repr(e))
        return weights(out / "model"), set(record(out)["fit_runs"])

    none = np.array([], int)
    clean, fit = train(ds, k, "clean")
    names = lambda i: {ds.case_ids[j] for j in i}
    print(f"fold {k}: {len(fit)} fitted, {len(held)} held out, {len(test)} test; overlap with held-out or test runs:", len(fit & (names(held) | names(test))))
    print("held-out fold garbage, test runs NaN, conditions of both changed, held-out error logged every epoch:",
          same(train(poisoned("p1", held, test), k, "p1", 1)[0], clean))
    print("normalisation stored in the network (Cp mean and sd, condition centre and half range):", clean["out"], clean["cond_mid"], clean["cond_half"])
    A = geo.weights / geo.weights.sum()
    fi = np.setdiff1d(tr, held)
    m = (np.asarray(ds.Y[fi], float) @ A).mean()
    s = np.sqrt((((np.asarray(ds.Y[fi], float) - m) ** 2) @ A).mean())
    print("the same from the fitting runs only, own formula:", m, s, (ds.X[fi, 0].min() + ds.X[fi, 0].max()) / 2, np.ptp(ds.X[fi, 0]) / 2, np.abs(ds.X[fi, 1]).max())
    print("control, one value of one FITTING run changed by 0.001:", same(train(poisoned("p2", none, none, (fi[5], 700)), k, "p2")[0], clean))
    a, fit = train(ds, -1, "all")
    print(f"fold -1: {len(fit)} runs fitted, overlap with test runs {len(fit & names(test))}; test runs NaN and moved:", same(train(poisoned("p3", none, test), -1, "p3")[0], a))
    print("control, fold -1 with the garbage of fold 3 (these ARE training runs there):", same(train(D.Dataset(OUT / "p1"), -1, "p4")[0], a))


def forward(w, F, cond):
    """The documented network, written again in numpy (double precision)."""
    a = F[:, :3].astype(float) @ w["B"].astype(float)
    c = (np.asarray(cond, float) - w["cond_mid"]) / w["cond_half"]
    h, j = np.c_[np.sin(a), np.cos(a), F, np.tile(c, (len(F), 1))], 0
    while f"hidden.{j}.weight" in w:
        z = h @ w[f"hidden.{j}.weight"].T.astype(float) + w[f"hidden.{j}.bias"]
        h, j = z / (1 + np.exp(-z)), j + 1
    return w["out"][0] + w["out"][1] * (h @ w["last.weight"].T.astype(float) + w["last.bias"])[:, 0]


def loss():
    """Learning rate zero: the logged loss is then an estimate of a fixed number, which is computed here from the formula in the notes."""
    ds = D.Dataset(DATA)
    geo, use = NF.Geometry(ds), ds.train_index[::5]
    X, Y = ds.X[use], np.asarray(ds.Y[use], float)
    A = geo.weights / geo.weights.sum()
    mir = np.array([np.argmin(np.abs(geo.coords - p * [1, 1, -1]).sum(1)) for p in geo.coords])       # own search for the mirrored face
    print("mirrored faces: largest distance %.1e m, same as the index used in training: %s" % (
        np.abs(geo.coords[mir] - geo.coords * [1, 1, -1]).max(), np.array_equal(mir, geo.mirror.index)))
    for beta, mirror, gamma in ((0.0, True, 0.5), (2.0, True, 0.5), (2.0, False, 0.5), (5.0, True, 1.0), (2.0, True, 0.0)):
        cfg = NF.Config(width=24, depth=2, n_freq=8, sigma=0.5, beta=beta, gamma=gamma, points_per_case=1500, batch=1024, epochs=60, lr=0.0,
                        lr_final=0.0, weight_decay=0.0, mirror=mirror, seed=4, threads=1)
        net, h, _ = NF.train_net(geo, X, Y, cfg)
        w = state(net)
        m = (Y @ A).mean()
        sd = np.sqrt(((Y - m) ** 2 @ A).mean())
        G = np.abs(geo.steepness(Y))
        g, a = G.ravel(), np.tile(A, len(Y)) / len(Y)
        o = np.argsort(g)
        g0 = g[o][np.cumsum(a[o]) >= 0.95][0]                                # 95 % area quantile over all runs
        W = 1 + beta * np.minimum(1, G / g0)
        raw = W.copy()
        W = W / (W @ A)[:, None]

        def expected(W, area=A, swap=True):
            tot = []
            for x, y, v in zip(X, Y, W):
                q = v * ((forward(w, geo.features, x) - y) / sd) ** 2 @ area
                if mirror:                                                   # half of the draws: condition -alpha, field and weight of the other side
                    i = mir if swap else np.arange(len(mir))
                    q = 0.5 * q + 0.5 * (v[i] * ((forward(w, geo.features, x * [1, -1]) - y[i]) / sd) ** 2 @ area)
                tot.append(q)
            return np.mean(tot)

        L = np.array([r["loss"] for r in h])
        se = L.std(ddof=1) / len(L) ** 0.5
        z = lambda e: f"{e:.6f} ({(L.mean() - e) / se:+.1f} se)"
        print(f"beta {beta} mirror {mirror} gamma {gamma}: logged mean {L.mean():.6f} +- {se:.6f}; formula of the notes {z(expected(W))}; alternatives: "
              f"no weight {z(expected(np.ones_like(W)))}, weight not normalised {z(expected(raw))}, plain mean over faces "
              f"{z(expected(W, np.full(len(A), 1 / len(A))))}, mirrored target not swapped {z(expected(W, swap=False)) if mirror else '-'}; "
              f"largest W/smallest W {raw.max() / raw.min():.2f}")


def mirror():
    """A 'network' that knows an exact field with different upper and lower sides. Correct mirrored samples give loss zero."""
    ds = D.Dataset(DATA)
    geo = NF.Geometry(ds)
    X = np.c_[np.linspace(0.70, 0.92, 9), np.linspace(0.3, 6.0, 9)]

    def truth(F, M, a, lib=torch):
        """Mirror symmetry built in: (zeta, nz, alpha) -> -(zeta, nz, alpha) leaves the value unchanged."""
        side = lib.tanh(6 * F[:, 2]) + 0.4 * F[:, 5]
        return 0.3 * lib.cos(2 * F[:, 0] + F[:, 1]) * M + 0.2 * a * (0.5 + 0.3 * F[:, 0] + 0.4 * F[:, 1]) * side + 0.01 * a**2 * F[:, 0]

    F = geo.features.astype(float)
    Y = np.stack([truth(F, m, a, np) for m, a in X])
    up = geo.coords[:, 2] > 0
    print("synthetic field at alpha 6: mean upper %.3f, lower %.3f" % (Y[-1][up].mean(), Y[-1][~up].mean()))
    neg = np.stack([truth(F, m, -a, np) for m, a in X])
    print("mirror.apply(field at +alpha) against the exact field at -alpha: largest error %.1e" % np.abs(geo.mirror.apply(Y) - neg).max())
    real, share = NF.Net, []

    def spy(wrong):
        class Spy(real):
            def head(self, emb, c):
                share.append(float((c[:, 1] < 0).float().mean()))
                a = c[:, 1].abs() if wrong else c[:, 1]
                return (truth(emb[:, -6:].double(), c[:, 0].double(), a.double()) - self.out[0].double()) / self.out[1].double() + 0 * self.last.bias[0]
        return Spy

    for label, wrong, on in (("mirrored data on", False, True), ("mirrored data off", False, False), ("control, sign of alpha ignored", True, True)):
        share.clear()
        NF.Net = spy(wrong)
        try:
            cfg = NF.Config(width=8, depth=1, n_freq=4, beta=2.0, points_per_case=4096, batch=4096, epochs=3, mirror=on, threads=1)
            _, h, _ = NF.train_net(geo, X, Y, cfg)
        finally:
            NF.Net = real
        print(f"{label}: loss per epoch {[float('%.2g' % r['loss']) for r in h]}, share of samples at negative alpha {np.mean(share):.3f}")


def clock():
    """Time per epoch of width 256, and of width 128 with other numbers of runs (is it proportional to the number of runs?)."""
    ds = D.Dataset(DATA)
    geo, tr = NF.Geometry(ds), ds.train_index
    for n, width in ((40, 128), (20, 128), (10, 128), (36, 256)):
        cfg = NF.Config.from_dict({**NET, "width": width})
        _, h, _ = NF.train_net(geo, ds.X[tr[:n]], ds.Y[tr[:n]], cfg, stop_epoch=4)
        s = [r["seconds"] for r in h]
        print(f"TIME width {width}, {n} runs: median {np.median(s):.3f} s per epoch, {1e6 * np.median(s) / n / 4096:.2f} microseconds per point")


print("torch", torch.__version__, "numpy", np.__version__, "threads", torch.get_num_threads(), "host cores", os.cpu_count(), "load", os.getloadavg(), flush=True)
for name in sys.argv[5:] or ["repro", "resume", "leak", "mirror", "loss", "clock", "kill"]:
    t = time.perf_counter()
    print(f"\n== {name}: {globals()[name].__doc__.splitlines()[0]}", flush=True)
    try:
        globals()[name]()
    except Exception:
        traceback.print_exc(file=sys.stdout)
    print(f"   [{name} {time.perf_counter() - t:.1f} s, total {time.perf_counter() - T0:.1f} s]", flush=True)

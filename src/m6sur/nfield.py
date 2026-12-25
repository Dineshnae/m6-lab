"""Conditional neural field for the surface pressure of one fixed wing.

    Cp = f(surface point, unit normal, Mach, alpha)

A small MLP reads random Fourier features of the normalised point, the point, the normal and the scaled condition.
`NeuralFieldEnsemble` (K folds x seeds) has the model interface of SPEC 8.4. Every random draw depends only on
(seed, epoch), so a run that is interrupted and resumed gives the same weights as one that is not.

Loss (per training run):  mean over the surface of  w(x) * (Cp_net - Cp)^2 / sd(Cp)^2
    w = 1 + beta * min(1, |dCp/ds| * chord / G0), divided by its area mean.  G0 = `grad_quantile` area quantile of
    |dCp/ds| * chord over the training runs, s = arc length in the x-z plane.
A shock occupies a few per cent of the area, so a plain area mean hardly sees it. The weight depends only on the target
and lies between 1 and 1 + beta (before normalisation): the minimiser for noise-free data is still Cp itself, a single
steep cell cannot dominate, and the weight only moves the capacity of a small network towards steep regions.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
import os
import time
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

import numpy as np
import torch
from scipy import sparse
from torch import nn

from . import data as D

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Config:
    width: int = 128
    depth: int = 4                  # hidden layers
    n_freq: int = 64
    sigma: float = 1.0              # standard deviation of the Fourier frequencies, cycles per unit of xi
    beta: float = 2.0               # extra loss weight at steep pressure gradients; 0 switches it off
    grad_quantile: float = 0.95
    gamma: float = 0.5              # points are drawn with probability ~ area**gamma, and reweighted
    points_per_case: int = 4096     # per training run and epoch, drawn afresh every epoch
    batch: int = 8192
    epochs: int = 300
    lr: float = 3e-3
    lr_final: float = 1e-5
    warmup: float = 0.05            # fraction of all steps
    weight_decay: float = 1e-4
    mirror: bool = True             # half of the points come from the mirrored run (-alpha, upper and lower swapped)
    seed: int = 0
    threads: int = 2

    @classmethod
    def from_dict(cls, d):
        unknown = set(d) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"unknown config keys: {sorted(unknown)}")
        return cls(**d)


# ---------------------------------------------------------------- geometry
class Geometry:
    """Network inputs of the surface points, and what the loss needs. Built from a Dataset or a mesh dict."""

    def __init__(self, mesh, planform=None):
        if isinstance(mesh, D.Dataset):
            P, F, loc = mesh.mesh["points"], mesh.mesh["faces"], mesh.location
            self.coords, self.normals, self.weights = mesh.coords, mesh.normals, mesh.weights
        else:
            P, F, loc = mesh["points"], mesh["faces"], str(mesh["location"])
            if loc == "face":
                self.coords, self.normals, self.weights = D.face_geometry(P, F)
            else:
                v, self.weights = D.node_geometry(P, F)
                self.coords, self.normals = P, v / np.maximum(np.linalg.norm(v, axis=1), 1e-300)[:, None]
        self._mesh = (P, F, loc)
        self.planform = planform or fit_planform(self.coords)
        self.features = point_features(self.coords, self.normals, self.planform)
        self._mirror = self._grad = None

    @property
    def mirror(self):
        if self._mirror is None:
            self._mirror = D.MirrorMap(self.coords, self.normals)
        return self._mirror

    def steepness(self, Y):
        """|dCp/ds| * chord at every point, s = arc length in the x-z plane."""
        P, F, loc = self._mesh
        if self._grad is None:
            tri, parent = D.triangulate(F)
            a, b, c = (P[tri[:, k]] for k in range(3))
            n = np.cross(b - a, c - a)
            nn2 = np.maximum((n**2).sum(1), 1e-300)
            t = np.stack([n[:, 2], 0 * n[:, 0], -n[:, 0]], 1)
            t /= np.maximum(np.linalg.norm(t, axis=1), 1e-300)[:, None]
            pl = self.planform
            y = (a + b + c)[:, 1] / 3
            chord = pl["te0"] + pl["te1"] * y - pl["le0"] - pl["le1"] * y
            # gradient of the linear basis function of each corner, along t
            g = np.stack([np.einsum("ij,ij->i", np.cross(n, e), t) / nn2 for e in (c - b, a - c, b - a)], 1)
            m = len(tri)
            G = sparse.csr_matrix(((g * chord[:, None]).ravel(), (np.repeat(np.arange(m), 3), tri.ravel())), (m, len(P)))
            area = 0.5 * np.sqrt(nn2)
            if loc == "face":
                A = sparse.csr_matrix((area, (parent, np.arange(m))), (len(F), m))
            else:
                A = sparse.csr_matrix((np.repeat(area, 3), (tri.ravel(), np.repeat(np.arange(m), 3))), (len(P), m))
            s = np.asarray(A.sum(1)).ravel()
            f2n = D.face_to_node(F, self.weights, len(P)) if loc == "face" else None
            self._grad = G, sparse.diags(1 / np.where(s > 0, s, 1)) @ A, f2n
        G, A, f2n = self._grad
        V = np.atleast_2d(np.asarray(Y, float)).T
        if f2n is not None:
            V = f2n @ V
        return (A @ np.abs(G @ V)).T


def fit_planform(coords, n_bins=40, y_frac=0.9):
    """Straight leading and trailing edges fitted to the surface points inboard of the tip region (metres)."""
    x, y = coords[:, 0], coords[:, 1]
    top = float(y.max())
    b = np.floor(y / (y_frac * top) * n_bins).astype(int)
    le, te = [], []
    for k in range(n_bins):
        i = np.flatnonzero(b == k)
        if len(i) > 1:
            le.append(i[np.argmin(x[i])])
            te.append(i[np.argmax(x[i])])
    if len(le) < 3:
        raise ValueError("too few spanwise stations to fit the planform")
    l1, l0 = np.polyfit(y[le], x[le], 1)
    t1, t0 = np.polyfit(y[te], x[te], 1)
    c = t0 + t1 * y - l0 - l1 * y
    return {"le0": float(l0), "le1": float(l1), "te0": float(t0), "te1": float(t1), "y_max": top,
            "z_max": float(np.abs(coords[:, 2] / c).max())}


def point_features(coords, normals, pl):
    """(N,6) float32: 2 x/c - 1, 2 y/y_max - 1, (z/c)/max|z/c|, nx, ny, nz."""
    x, y, z = np.asarray(coords, float).T
    le = pl["le0"] + pl["le1"] * y
    c = pl["te0"] + pl["te1"] * y - le
    return np.c_[2 * (x - le) / c - 1, 2 * y / pl["y_max"] - 1, z / c / pl["z_max"], normals].astype(np.float32)


# ---------------------------------------------------------------- network
class Net(nn.Module):
    def __init__(self, cfg, cond_mid=(0.0, 0.0), cond_half=(1.0, 1.0), out_mean=0.0, out_sd=1.0):
        super().__init__()
        g = torch.Generator().manual_seed(1_000_003 * (cfg.seed + 1))
        self.register_buffer("B", 2 * math.pi * cfg.sigma * torch.randn(3, cfg.n_freq, generator=g))
        self.register_buffer("cond_mid", torch.tensor(cond_mid, dtype=torch.float32))
        self.register_buffer("cond_half", torch.tensor(cond_half, dtype=torch.float32))
        self.register_buffer("out", torch.tensor([out_mean, out_sd], dtype=torch.float32))
        sizes = [2 * cfg.n_freq + 6 + 2] + [cfg.width] * cfg.depth
        self.hidden = nn.ModuleList(nn.Linear(a, b) for a, b in zip(sizes, sizes[1:]))
        self.last = nn.Linear(cfg.width, 1)
        for m in [*self.hidden, self.last]:
            nn.init.xavier_uniform_(m.weight, generator=g)
            nn.init.zeros_(m.bias)

    def embed(self, points):
        """Fixed features of the points (N,6) -> (N, 2 n_freq + 6). Does not depend on the condition."""
        a = points[:, :3] @ self.B
        return torch.cat([torch.sin(a), torch.cos(a), points], 1)

    def head(self, emb, cond):
        """Normalised output. cond (N,2) or (1,2): Mach, alpha in degrees."""
        c = ((cond - self.cond_mid) / self.cond_half).expand(len(emb), 2)
        h = torch.cat([emb, c], 1)
        for m in self.hidden:
            h = nn.functional.silu(m(h))
        return self.last(h)[:, 0]

    def forward(self, points, cond):
        return self.out[0] + self.out[1] * self.head(self.embed(points), cond)

    @property
    def n_params(self):
        return sum(p.numel() for p in self.parameters())


@torch.no_grad()
def predict_net(net, features, X, chunk=16384):
    """Cp (m, n_points) float32 for the conditions X (m,2)."""
    P = torch.as_tensor(features)
    C = torch.as_tensor(np.atleast_2d(X), dtype=torch.float32)
    out = torch.empty(len(C), len(P))
    for s in range(0, len(P), chunk):
        e = net.embed(P[s:s + chunk])
        for k in range(len(C)):
            out[k, s:s + chunk] = net.out[0] + net.out[1] * net.head(e, C[k:k + 1])
    return out.numpy()


# ---------------------------------------------------------------- training
def fingerprint(cfg, X, Y, features):
    """Identifies a training problem: settings, conditions, fields, points. Not the thread count: it only changes rounding."""
    h = hashlib.sha256(json.dumps({**asdict(cfg), "threads": 1}, sort_keys=True).encode())
    for a in (np.asarray(X, float), np.asarray(Y, np.float32), features):
        h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()[:16]


def _lr(step, total, cfg):
    warm = max(1, int(cfg.warmup * total))
    if step < warm:
        return cfg.lr * (step + 1) / warm
    u = (step - warm) / max(1, total - warm)
    return cfg.lr_final + 0.5 * (cfg.lr - cfg.lr_final) * (1 + math.cos(math.pi * u))


def train_net(geo, X, Y, cfg, checkpoint=None, max_seconds=None, save_every_s=60, on_epoch=None, stop_epoch=None):
    """Train one network on the runs X (n,2), Y (n, n_points).

    Returns (net, history, finished). With `checkpoint` (a file) the state is stored about every `save_every_s`
    seconds and on exit, and an existing one is continued. `max_seconds` or `stop_epoch` ends the call early with
    finished = False. The learning-rate schedule always follows cfg.epochs, so a stopped run is not a trained model.
    `on_epoch(epoch, net)` may return a dict of numbers for the log row; its time is not counted as training time.
    """
    t_start = time.perf_counter()
    torch.set_num_threads(cfg.threads)
    X = np.atleast_2d(np.asarray(X, float))
    Y = np.ascontiguousarray(Y, dtype=np.float32)
    n_case, n_pt = Y.shape
    if n_pt != len(geo.features):
        raise ValueError(f"{n_pt} values per run but {len(geo.features)} surface points")
    use_mirror = cfg.mirror
    if use_mirror and geo.mirror.kind != "permutation":
        log.warning("mirrored training data switched off: this mesh has no exact mirror pairs")
        use_mirror = False

    A = geo.weights / geo.weights.sum()
    mean = float((Y @ A).mean())
    sd = float(np.sqrt(((Y - mean) ** 2 @ A).mean()))
    a_max = max(float(np.abs(X[:, 1]).max()), 1e-6)
    lo, hi = X.min(0), X.max(0)
    mid = [(lo[0] + hi[0]) / 2, 0.0 if use_mirror else (lo[1] + hi[1]) / 2]
    half = [max((hi[0] - lo[0]) / 2, 1e-6), a_max if use_mirror else max((hi[1] - lo[1]) / 2, 1e-6)]
    net = Net(cfg, mid, half, mean, sd)

    W = np.ones_like(Y)
    if cfg.beta > 0:
        G = geo.steepness(Y)
        order = np.argsort(G, axis=None)
        cum = np.cumsum(np.broadcast_to(A, G.shape).ravel()[order]) / n_case
        g0 = G.ravel()[order[np.searchsorted(cum, cfg.grad_quantile)]]
        W = 1 + cfg.beta * np.minimum(1, G / max(g0, 1e-12))
        W = (W / (W @ A)[:, None]).astype(np.float32)
        del G, order, cum
    p = np.maximum(A, 1e-300) ** cfg.gamma
    p /= p.sum()
    cdf = np.cumsum(p)
    cdf /= cdf[-1]
    imp = A / p                                      # mean over the draws of imp * q = area mean of q

    T = (Y - mean) / sd
    emb = net.embed(torch.as_tensor(geo.features))
    cond = X.astype(np.float32)
    mirror_index = geo.mirror.index if use_mirror else None

    opt = torch.optim.AdamW(net.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    n_draw = n_case * cfg.points_per_case
    steps = max(1, math.ceil(n_draw / cfg.batch))
    total = steps * cfg.epochs
    key = fingerprint(cfg, X, Y, geo.features)
    epoch, history = 0, []
    if checkpoint and Path(checkpoint).exists():
        st = torch.load(checkpoint, weights_only=True)
        if st["key"] != key:
            raise RuntimeError(f"{checkpoint} belongs to another config or dataset")
        net.load_state_dict(st["net"])
        opt.load_state_dict(st["opt"])
        epoch, history = st["epoch"], st["history"]
        log.info("resumed at epoch %d", epoch)

    def save():
        if checkpoint:
            tmp = f"{checkpoint}.tmp"
            torch.save({"key": key, "net": net.state_dict(), "opt": opt.state_dict(), "epoch": epoch,
                        "history": history}, tmp)
            os.replace(tmp, checkpoint)

    last_save, slowest = time.perf_counter(), 0.0
    while epoch < cfg.epochs:
        t0 = time.perf_counter()
        if max_seconds and t0 - t_start + 1.5 * slowest > max_seconds:
            break
        if stop_epoch is not None and epoch >= stop_epoch:
            break
        rng = np.random.default_rng([cfg.seed, epoch])
        case = np.repeat(np.arange(n_case), cfg.points_per_case)
        # stratified draw in the cumulative sampling probability, separately for each run
        u = (np.tile(np.arange(cfg.points_per_case), n_case) + rng.random(n_draw)) / cfg.points_per_case
        pt = np.minimum(np.searchsorted(cdf, u), n_pt - 1)
        sh = rng.permutation(n_draw)
        case, pt = case[sh], pt[sh]
        c = cond[case]
        src = pt
        if use_mirror:
            flip = rng.random(n_draw) < 0.5
            src = np.where(flip, mirror_index[pt], pt)
            c[flip, 1] *= -1
        t = torch.from_numpy(T[case, src])
        w = torch.from_numpy((W[case, src] * imp[pt]).astype(np.float32))
        c, pt = torch.from_numpy(c), torch.from_numpy(pt)
        tot = 0.0
        for k in range(steps):
            b = slice(k * cfg.batch, (k + 1) * cfg.batch)
            for g in opt.param_groups:
                g["lr"] = _lr(epoch * steps + k, total, cfg)
            opt.zero_grad(set_to_none=True)
            loss = (w[b] * (net.head(emb[pt[b]], c[b]) - t[b]) ** 2).mean()
            loss.backward()
            opt.step()
            tot += loss.item() * len(pt[b])
        if not math.isfinite(tot):
            raise FloatingPointError(f"loss is not finite in epoch {epoch}")
        epoch += 1
        dt = time.perf_counter() - t0
        slowest = max(slowest, dt)
        row = {"epoch": epoch, "loss": tot / n_draw, "seconds": dt}
        if on_epoch:
            row.update({k: float(v) for k, v in (on_epoch(epoch, net) or {}).items()})     # numpy scalars break the checkpoint
        history.append(row)
        if time.perf_counter() - last_save > save_every_s:
            save()
            last_save = time.perf_counter()
    save()
    return net, history, epoch >= cfg.epochs


def write_history(path, history):
    keys = list(dict.fromkeys(k for r in history for k in r))
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, keys, lineterminator="\n")
        w.writeheader()
        w.writerows(history)


# ---------------------------------------------------------------- ensemble (SPEC 8.4 interface)
class NeuralFieldEnsemble:
    """K folds x seeds networks. Mean and standard deviation over the members; the latter is NOT calibrated.

    Network (k, s) is trained without the runs of fold k, so out-of-fold predictions cost no extra training.
    n_folds = 1 trains every member on all runs given to fit(): use that inside an outer cross-validation loop, and for
    the model to ship. The spread of predict_oof() is that of the seeds alone. predict() of a K-fold ensemble also contains
    the differences between folds, so a factor calibrated on predict_oof() does not belong to it: apply that factor to
    members trained on all runs with the same number of seeds, or build the band with conformal.cvplus_band().
    Measured once (40 runs, 10 folds, 3 seeds, 12 epochs) the two spreads differed by 8 % and the coverage by less than 0.02.
    """
    name = "nfield"

    def __init__(self, cfg=None, n_folds=10, seeds=(0, 1, 2), **overrides):
        self.cfg = replace(cfg or Config(), **overrides)
        self.n_folds, self.seeds = n_folds, tuple(seeds)
        self.members = []                       # dicts: net, cfg, fold
        self.features = self.planform = None

    def fit(self, X, Y, mesh=None, folds=None, **kw):
        """`mesh`: Dataset, mesh dict or Geometry. `folds`: fold number of each run (default: data.make_folds)."""
        if mesh is None:
            raise ValueError("the neural field needs the surface mesh")
        geo = mesh if isinstance(mesh, Geometry) else Geometry(mesh)
        X, Y = np.atleast_2d(X), np.asarray(Y)
        if self.n_folds <= 1:
            folds, names = np.full(len(X), -1), [None]
        else:
            folds = D.make_folds(X, self.n_folds) if folds is None else np.asarray(folds)
            names = sorted(set(folds.tolist()))
        self.members = []
        for k in names:
            use = np.ones(len(X), bool) if k is None else folds != k
            for s in self.seeds:
                cfg = replace(self.cfg, seed=s)
                net, _, done = train_net(geo, X[use], Y[use], cfg, **kw)
                if not done:
                    raise RuntimeError("training stopped early; use train_nf.py for resumable runs")
                self.members.append({"net": net, "cfg": cfg, "fold": k})
        self.features, self.planform = geo.features, geo.planform
        return self

    def _predict(self, members, X, features):
        if not members:
            raise ValueError("no such members")
        X = np.atleast_2d(X)
        F = self.features if features is None else features
        n, m, s = 0, np.zeros((len(X), len(F))), np.zeros((len(X), len(F)))
        for e in members:                       # running mean and sum of squares: one field per member in memory
            n += 1
            y = predict_net(e["net"], F, X)
            d = y - m
            m += d / n
            s += d * (y - m)
        return m, np.sqrt(s / (n - 1)) if n > 1 else np.zeros_like(m)

    def predict(self, Xnew, features=None):
        """(mean, sd), each (m, n_points). Pass `features` from point_features() for another set of points."""
        return self._predict(self.members, Xnew, features)

    def predict_fold(self, k, Xnew, features=None):
        """Mean and spread of the members that never saw fold k (the seeds only)."""
        return self._predict([e for e in self.members if e["fold"] == k], Xnew, features)

    def predict_oof(self, X, folds):
        """Out-of-fold mean and spread for the training runs."""
        X, folds = np.atleast_2d(X), np.asarray(folds)
        m = np.empty((len(X), len(self.features)))
        s = np.empty_like(m)
        for k in sorted(set(folds.tolist())):
            i = np.flatnonzero(folds == k)
            m[i], s[i] = self.predict_fold(k, X[i])
        return m, s

    def save(self, path):
        """Folder with weights.npz (plain arrays) and config.json."""
        p = Path(path)
        p.mkdir(parents=True, exist_ok=True)
        arr = {"features": self.features}
        for i, e in enumerate(self.members):
            arr.update({f"m{i}/{k}": v.numpy() for k, v in e["net"].state_dict().items()})
        tmp = p / f"weights.{os.getpid()}.npz"          # two jobs may write the same ensemble
        np.savez(tmp, **arr)
        os.replace(tmp, p / "weights.npz")
        (p / "config.json").write_text(json.dumps({
            "kind": "neural_field_ensemble", "format": 1, "planform": self.planform, "n_folds": self.n_folds,
            "seeds": self.seeds, "members": [{"fold": e["fold"], "config": asdict(e["cfg"])} for e in self.members]},
            indent=1) + "\n", newline="\n")

    def load(self, path):
        """Fill this object from a folder and return it: NeuralFieldEnsemble().load(path)."""
        p = Path(path)
        c = json.loads((p / "config.json").read_text())
        cfgs = [Config.from_dict(e["config"]) for e in c["members"]]
        self.cfg, self.n_folds, self.seeds, self.members = cfgs[0], c["n_folds"], tuple(c["seeds"]), []
        self.planform = c["planform"]
        with np.load(p / "weights.npz") as z:
            self.features = z["features"]
            for i, (cfg, e) in enumerate(zip(cfgs, c["members"])):
                net = Net(cfg)
                net.load_state_dict({k: torch.from_numpy(z[f"m{i}/{k}"]) for k in net.state_dict()})
                self.members.append({"net": net, "cfg": cfg, "fold": e["fold"]})
        return self

    @classmethod
    def from_members(cls, paths):
        """Join single-network folders written by train_nf.py. They must share points and planform."""
        parts = [cls().load(p) for p in paths]
        a = parts[0]
        for b in parts[1:]:
            if b.planform != a.planform or not np.array_equal(b.features, a.features):
                raise ValueError("members were trained on different surfaces")
        members = [e for b in parts for e in b.members]
        seeds = sorted({e["cfg"].seed for e in members})
        self = cls(a.cfg, len({e["fold"] for e in members}), seeds)
        self.members, self.features, self.planform = members, a.features, a.planform
        return self


# ---------------------------------------------------------------- ONNX
def export_onnx(ensemble, path, members=None, opset=18):
    """One graph for the chosen members. Written node by node, so neither onnxscript nor tracing is needed.

    Inputs:  points (N,6) float32 from point_features(), cond (1,2) float32 = Mach, alpha in degrees.
    Outputs: cp_mean (N,), cp_sd (N,): mean and standard deviation (n - 1) over the members, uncalibrated.
    Operators: Slice, MatMul, Sin, Cos, Sub, Div, Shape, Gather, Concat, Expand, Gemm, Sigmoid, Mul, Add, Reshape,
    ReduceMean, ReduceSum, Sqrt.
    """
    import onnx
    from onnx import TensorProto as TP
    from onnx import helper as H
    from onnx import numpy_helper as N

    nets = [ensemble.members[i]["net"] for i in (members if members is not None else range(len(ensemble.members)))]
    nodes, init = [], []

    def const(name, v, dtype=np.float32):
        init.append(N.from_array(np.asarray(v, dtype), name))
        return name

    def op(kind, inp, out, **at):
        nodes.append(H.make_node(kind, inp, [out], **at))
        return out

    i64 = np.int64
    zero, three, one = const("zero", [0], i64), const("three", [3], i64), const("one", [1], i64)
    flat = const("flat", [-1, 1], i64)
    xi = op("Slice", ["points", zero, three, one], "xi")
    n = op("Gather", [op("Shape", ["points"], "shape"), zero], "n")
    cshape = op("Concat", [n, const("two", [2], i64)], "cshape", axis=0)
    outs = []
    for i, net in enumerate(nets):
        q = f"m{i}_"
        s = {k: v.numpy() for k, v in net.state_dict().items()}
        a = op("MatMul", [xi, const(q + "B", s["B"])], q + "a")
        c = op("Div", [op("Sub", ["cond", const(q + "mid", s["cond_mid"])], q + "c0"), const(q + "half", s["cond_half"])], q + "c1")
        c = op("Expand", [c, cshape], q + "c")
        h = op("Concat", [op("Sin", [a], q + "sin"), op("Cos", [a], q + "cos"), "points", c], q + "h", axis=1)
        for j in range(len(net.hidden)):
            g = op("Gemm", [h, const(f"{q}W{j}", s[f"hidden.{j}.weight"]), const(f"{q}b{j}", s[f"hidden.{j}.bias"])],
                   f"{q}g{j}", transB=1)
            h = op("Mul", [g, op("Sigmoid", [g], f"{q}s{j}")], f"{q}h{j}")
        y = op("Gemm", [h, const(q + "W", s["last.weight"]), const(q + "b", s["last.bias"])], q + "y", transB=1)
        y = op("Add", [op("Mul", [y, const(q + "osd", s["out"][1:])], q + "ys"), const(q + "om", s["out"][:1])], q + "cp0")
        outs.append(op("Reshape", [y, flat], q + "cp"))
    allm = op("Concat", outs, "members", axis=1)
    mean = op("ReduceMean", [allm, one], "mean2", keepdims=1)
    d = op("Sub", [allm, mean], "dev")
    ss = op("ReduceSum", [op("Mul", [d, d], "dev2"), one], "ss", keepdims=0)
    op("Sqrt", [op("Div", [ss, const("dof", [max(1, len(nets) - 1)])], "var")], "cp_sd")
    op("Reshape", [mean, const("vec", [-1], i64)], "cp_mean")
    g = H.make_graph(nodes, "m6_neural_field",
                     [H.make_tensor_value_info("points", TP.FLOAT, ["N", 6]), H.make_tensor_value_info("cond", TP.FLOAT, [1, 2])],
                     [H.make_tensor_value_info("cp_mean", TP.FLOAT, ["N"]), H.make_tensor_value_info("cp_sd", TP.FLOAT, ["N"])], init)
    m = H.make_model(g, opset_imports=[H.make_opsetid("", opset)], producer_name="m6sur")
    m.ir_version = 9                            # read by every onnxruntime since 1.17
    onnx.checker.check_model(m, full_check=True)
    onnx.save(m, str(path))
    return path


def check_onnx(ensemble, path, X, features=None, members=None):
    """Largest |ONNX - PyTorch| over all points and conditions, for the mean and the spread."""
    import onnxruntime as ort

    F = ensemble.features if features is None else features
    use = ensemble.members if members is None else [ensemble.members[i] for i in members]
    so = ort.SessionOptions()
    so.intra_op_num_threads = so.inter_op_num_threads = 1
    ses = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
    m, s = ensemble._predict(use, X, F)
    dm = ds = 0.0
    for k, x in enumerate(np.atleast_2d(X)):
        a, b = ses.run(["cp_mean", "cp_sd"], {"points": F, "cond": np.asarray(x, np.float32)[None]})
        dm, ds = max(dm, float(np.abs(a - m[k]).max())), max(ds, float(np.abs(b - s[k]).max()))
    return {"max_abs_mean": dm, "max_abs_sd": ds, "n_conditions": len(np.atleast_2d(X)), "n_points": len(F)}

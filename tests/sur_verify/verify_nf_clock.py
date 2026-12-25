"""Independent timing of one epoch, on the machine and data of the builder, and what the thread count changes. Queue job, two cores, about 2 minutes.

    python verify_nf_clock.py CODE G2_DATA EXT_DATA STORED [stage ...]
"""
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np

CODE, G2, EXT, STORED = (Path(p).expanduser().resolve() for p in sys.argv[1:5])
sys.path.insert(0, str(CODE / "src"))
import torch  # noqa: E402

from m6sur import data as D  # noqa: E402
from m6sur import nfield as NF  # noqa: E402

NET = json.loads((CODE / "project_g2.json").read_text())["net"]
LONG = dict(NET, batch=2048, epochs=480)                                     # external set, settings of the training plan


def epochs(ds, geo, runs, n, **net):
    """Median seconds of epochs 2 to n."""
    _, h, _ = NF.train_net(geo, ds.X[runs], ds.Y[runs], NF.Config.from_dict({**NET, **net}), stop_epoch=n)
    return float(np.median([r["seconds"] for r in h][1:]))


def one(_):
    ds = D.Dataset(G2)
    tr = ds.train_index
    return epochs(ds, NF.Geometry(ds), tr[ds.fold[tr] != 0], 10)


def g2():
    """Rehearsal set, 36 runs, project settings, one thread: one process, then two side by side."""
    a = one(0)
    with mp.get_context("spawn").Pool(2) as p:
        b = p.map(one, range(2))
    print(f"TIME one process {a:.3f} s per epoch; two side by side {b[0]:.3f} {b[1]:.3f}; one member of 64 epochs {64 * max(b):.1f} s; "
          f"30 members + 3 final (40 runs) + learning curve (10, 20, 30 runs x 3): {64 * max(b) * (30 + 3 * 40 / 36 + 3 * 60 / 36) / 3600:.2f} core hours")


def ext():
    """External set, 149,700 points: batch, threads and width of the time table in the notes."""
    ds = D.Dataset(EXT)
    geo, tr = NF.Geometry(ds), ds.train_index
    a, b = tr[ds.fold[tr] != 0], tr[ds.fold[tr] > 1]
    for name, runs, n, net in (("batch 8192, 1 thread", a, 5, dict(LONG, batch=8192, threads=1)), ("batch 8192, 2 threads", a, 5, dict(LONG, batch=8192, threads=2)),
                               ("batch 2048, 1 thread", b, 5, dict(LONG, threads=1)), ("width 256, batch 2048, 1 thread", b, 4, dict(LONG, width=256, threads=1))):
        s = epochs(ds, geo, runs, n, **net)
        u = 1e6 * s / len(runs) / 4096
        print(f"TIME {name}, {len(runs)} runs: {s:.3f} s per epoch, {u:.2f} microseconds per point", flush=True)
        if net["batch"] == 2048:
            m = [u * 1e-6 * 4096 * 480 * q for q in (52.2, 58)]
            print(f"     480 epochs: {m[0]:.0f} s per fold member (52.2 runs), {m[1]:.0f} s per final member (58 runs); 30 + 3 members {(30 * m[0] + 3 * m[1]) / 3600:.1f} core hours")


def threads():
    """The stored member again, all epochs, with two threads instead of one: how far does rounding carry?"""
    ds = D.Dataset(G2)
    geo, tr = NF.Geometry(ds), ds.train_index
    fit, held = tr[ds.fold[tr] != 0], tr[ds.fold[tr] == 0]
    A = geo.weights / geo.weights.sum()
    t = time.perf_counter()
    net, h, _ = NF.train_net(geo, ds.X[fit], ds.Y[fit], NF.Config.from_dict({**NET, "threads": 2}))
    P, Y = NF.predict_net(net, geo.features, ds.X[held]), np.asarray(ds.Y[held], float)
    with np.load(STORED / "heldout.npz") as z:
        Q = z["cp"].astype(float)
    r = lambda d: float(np.sqrt((np.square(d) @ A).mean()))
    print(f"two threads, 64 epochs {time.perf_counter() - t:.1f} s ({np.median([q['seconds'] for q in h]):.3f} s per epoch); prediction of the 4 held-out runs differs from the one-thread member by {r(P - Q):.5f} rms, "
          f"{np.abs(P - Q).max():.4f} at most; error of either {r(P - Y):.5f} and {r(Q - Y):.5f}")


if __name__ == "__main__":
    print("torch", torch.__version__, "load", os.getloadavg(), flush=True)
    for name in sys.argv[5:] or ["g2", "ext", "threads"]:
        t = time.perf_counter()
        print(f"\n== {name}: {globals()[name].__doc__.splitlines()[0]}", flush=True)
        try:
            globals()[name]()
        except Exception:
            traceback.print_exc(file=sys.stdout)
        print(f"   [{name} {time.perf_counter() - t:.1f} s]", flush=True)

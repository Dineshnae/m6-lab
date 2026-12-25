"""Independent recomputation of the scores of a finished chain, the selection rule, and the metrics on made-up profiles.

    python verify_m6_scores.py scores CONFIG      own area weights, own station cut, own shock finder (written from the text of the rule), own bands
    python verify_m6_scores.py rule               m6sur pipeline.select against a second writing of the rule: ties, missing models, NaN
    python verify_m6_scores.py profiles CONFIG    profiles with a known shock, none, two, subcritical, weak; on the station points of the real mesh
"""
import csv
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

CODE = Path(__file__).resolve().parent / "code"
B, STATIONS = 1.1963, (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99)


# ---------------------------------------------------------------- own geometry
def areas(P, F):
    q = np.where(F < 0, F[:, [2]], F)
    a, b, c, d = (P[q[:, i]] for i in range(4))
    return np.linalg.norm(0.5 * np.cross(c - a, d - b) if False else 0.5 * np.cross(b - a, c - a) + 0.5 * np.cross(c - a, d - a), axis=1)


def cut(P, F, A, y):
    """Upper-surface cut at span y: edges of the faces crossed by the plane, node values from area-weighted face values."""
    n = len(P)
    N = np.zeros((n, 0))
    del N
    edges = set()
    for f in F:
        c = [v for v in f if v >= 0]
        for i in range(len(c)):
            a, b = c[i], c[(i + 1) % len(c)]
            edges.add((min(a, b), max(a, b)))
    e = np.array(sorted(edges))
    s = P[:, 1] - y
    e = e[(s[e[:, 0]] < 0) != (s[e[:, 1]] < 0)]
    w = s[e[:, 1]] / (s[e[:, 1]] - s[e[:, 0]])                  # weight of the first node
    X = w[:, None] * P[e[:, 0]] + (1 - w)[:, None] * P[e[:, 1]]
    x = (X[:, 0] - X[:, 0].min()) / np.ptp(X[:, 0])
    up = X[:, 2] >= 0
    return e[up], w[up], x[up]


def node_values(F, A, n, cp):
    s, t = np.zeros(n), np.zeros(n)
    for k in range(4):
        g = F[:, k] >= 0
        np.add.at(s, F[g, k], A[g] * cp[g])
        np.add.at(t, F[g, k], A[g])
    return s / np.maximum(t, 1e-300)


def cp_star(M, g=1.4):
    return 2 / (g * M * M) * (((2 + (g - 1) * M * M) / (g + 1)) ** (g / (g - 1)) - 1)


# ---------------------------------------------------------------- own shock finder, from the header of m6sur/metrics.py
def shocks(x, c, M):
    x, i = np.unique(x, return_index=True)
    c = c[i]
    mid, dx = (x[1:] + x[:-1]) / 2, np.diff(x)
    h = max(0.02, 1.5 * np.median(dx[(mid > 0.05) & (mid < 0.95)]))
    t = 0.03 + 0.001 * np.arange(941)
    g = (np.interp(t + h / 2, x, c) - np.interp(t - h / 2, x, c)) / h
    # candidates: steepest first, a further one only if the slope falls below half of it on the way to every kept one
    kept = []
    for k in sorted(range(len(t)), key=lambda k: (-g[k], k)):
        if g[k] < 3:
            break
        if all(min(g[min(k, j):max(k, j) + 1]) < 0.5 * g[k] for j in kept):
            kept.append(k)
    out = []
    for k in kept:
        if k in (0, len(t) - 1):
            continue
        L = [j for j in kept if j < k]
        R = [j for j in kept if j > k]
        lo_lim = max((j + int(np.argmin(g[j:k])) for j in L), default=0)
        hi_lim = min((k + int(np.argmin(g[k:j])) for j in R), default=len(t) - 1)
        lo = k
        while lo > lo_lim and g[lo - 1] >= g[k] / 4:
            lo -= 1
        hi = k
        while hi < hi_lim and g[hi + 1] >= g[k] / 4:
            hi += 1
        a, b = np.interp(t[lo], x, c), np.interp(t[hi], x, c)
        if a < cp_star(M) and b - a >= 0.1:
            p = np.flatnonzero(g >= 0.99 * g[k])
            l = r = k
            while l - 1 in p:
                l -= 1
            while r + 1 in p:
                r += 1
            out.append((t[l] + t[r]) / 2)
    return out


def pair(ref, pred):
    """(sum of distances with 0.10 for a missed one, missed, false): best one-to-one pairing by trying all of them."""
    a = [r for r in ref if 0.05 <= r <= 0.95]
    best = None
    m, n = len(a), len(pred)
    for k in range(min(m, n), -1, -1):
        for I in itertools.combinations(range(m), k):
            for J in itertools.permutations(range(n), k):
                d = [abs(a[i] - pred[j]) for i, j in zip(I, J)]
                if all(q <= 0.10 for q in d) and (best is None or sum(d) < best[0]):
                    best = (sum(d), k, set(J))
        if best:                                       # most pairs first, then least total distance
            break
    s, k, used = best or (0.0, 0, set())
    return s + 0.10 * (m - k), m, m - k, sum(j not in used and 0.05 <= p <= 0.95 for j, p in enumerate(pred))


# ---------------------------------------------------------------- scores of a chain
def folds_of(ds):
    return np.array([int(r["fold"]) for r in ds])


def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def scores(config):
    c = json.loads(Path(config).read_text())
    w = Path(c["work"]).expanduser()
    out = Path(c["out"]).expanduser()
    r = json.loads((out / "results.json").read_text())
    v = w / "view"
    rs, Y, m = rows(v / "cases.csv"), np.load(v / "cp.npy").astype(float), np.load(v / "surface_mesh.npz")
    P, F = m["points"], m["faces"]
    A = areas(P, F)
    W = A / A.sum()
    X = np.array([[float(q["mach"]), float(q["alpha_deg"])] for q in rs])
    cuts = [cut(P, F, A, e * B) for e in STATIONS]
    sec = lambda f: [(q[1] * f[q[0][:, 0]] + (1 - q[1]) * f[q[0][:, 1]], q[2]) for q in cuts]
    fold = folds_of(rs)
    print("runs", len(rs), "folds", sorted(set(fold.tolist())), "all split train:", {q["split"] for q in rs} == {"train"})
    REF = [[shocks(x, f, X[i, 0]) for f, x in sec(node_values(F, A, len(P), Y[i]))] for i in range(len(Y))]
    mine = {}
    for name, d in r["cv"]["models"].items():
        folder = (w / "units/view" / name) if name != "nfield" else next((w / "units_nf").glob("cv_*/view/nfield"))
        M, S, seen = np.full(Y.shape, np.nan), np.full(Y.shape, np.nan), []
        for f in sorted(folder.glob("oof_f*_seed0.npz")):
            z = np.load(f)
            k = int(f.name.split("_")[1][1:])
            assert (fold[z["case"]] == k).all() and (fold == k).sum() == len(z["case"]), f
            M[z["case"]], S[z["case"]] = z["mean"], z["sd"]
        E = M - Y
        run = np.sqrt((E**2) @ W)
        tot = [0.0, 0, 0, 0]
        for i in range(len(Y)):
            for ref, (f, x) in zip(REF[i], sec(node_values(F, A, len(P), M[i]))):
                tot = [a + b for a, b in zip(tot, pair(ref, shocks(x, f, X[i, 0])))]
        q = d["field"]["all"]
        got = {"rmse": math.sqrt((run**2).mean()), "worst_rmse": run.max(), "shock_score_pct": 100 * tot[0] / tot[1], "n_ref": tot[1], "n_missed": tot[2], "n_false": tot[3]}
        mine[name] = got
        # bands: smallest factor with (sum of missed area + 1)/(n + 1) <= alpha; whole field: k-th smallest maximum
        Z = np.abs(E) / np.sqrt(S**2 + 0.005**2)
        cal = r["calibration"][name]
        n = len(Z)
        bad = []
        for lv in ("0.6827", "0.9", "0.95"):
            lam, a = cal["pointwise"][lv], 1 - float(lv)
            miss = lambda l: ((Z > l) @ W).sum()
            ok = (miss(lam * (1 + 1e-9)) + 1) / (n + 1) <= a + 1e-9 and (miss(lam * (1 - 1e-6)) + 1) / (n + 1) > a - 1e-9 if lam is not None else (1 / (n + 1) > a)
            k = math.ceil((n + 1) * float(lv) - 1e-9)
            top = np.sort(Z.max(1))
            whole = top[k - 1] if k <= n else None
            ok2 = (whole is None and cal["whole_field"][lv] is None) or (whole is not None and abs(whole / cal["whole_field"][lv] - 1) < 1e-6)
            bad += [] if ok and ok2 else [lv]
        print(f"{name:8s}", " ".join(f"{k} {got[k]:.6g}/{q[k]:.6g}" for k in got), "| largest relative difference", f"{max(abs(got[k] - q[k]) / max(abs(q[k]), 1e-9) for k in got):.1e}",
              "| band factors", "agree" if not bad else f"DIFFER {bad}", "| CV worst case", rs[int(run.argmax())]["case_id"] == q["worst_case"])
    a, b = mine["podgp"], mine.get("nfield")
    sel = "nfield" if b and b["rmse"] < a["rmse"] and b["shock_score_pct"] < a["shock_score_pct"] else "podgp"
    print("selection from my numbers:", sel, "| results.json:", r["selection"]["selected"], "final", r["selection"]["final"])
    # test sets: stored fields of the tunnel role
    t = w / "tunnel_fields.npz"
    if t.exists():
        z = np.load(t)
        dset = Path(c["dataset"]).expanduser()
        Yt, ct = np.load(dset / "cp.npy")[z["index"]].astype(float), rows(dset / "cases.csv")
        q = r["test"]["tunnel"]["models"][r["selection"]["selected"]]
        E = z["mean"] - Yt
        run = np.sqrt(E**2 @ W)
        cal = r["calibration"][r["selection"]["selected"]]
        Z = np.abs(E) / np.sqrt(z["sd"].astype(float) ** 2 + 0.005**2)
        cov = 1 - ((Z > cal["pointwise"]["0.9"]) @ W)
        hits = int((Z.max(1) <= cal["whole_field"]["0.9"]).sum()) if cal["whole_field"]["0.9"] else None
        g = q["coverage"]["all"]
        print("tunnel role, selected model: rmse", math.sqrt((run**2).mean()), q["field"]["all"]["rmse"], "| 90 % coverage", cov.mean(), g["pointwise"]["0.9"]["coverage"],
              "| whole-field hits", hits, g["whole_field"]["0.9"]["hits"], "| splits", {ct[i]["split"] for i in z["index"]})
    # loads: mean absolute errors from the stored table against loads.csv
    L = {q["case_id"]: q for q in rows(v / "loads.csv")}
    T = [q for q in rows(out / "tables/cv_loads.csv") if q["kind"] == "direct"]
    for name, d in r["cv"]["models"].items():
        for k in ("CL", "CD", "CMy"):
            e = [abs(float(q["pred"]) - float(L[q["case_id"]][k])) for q in T if q["model"] == name and q["load"] == k]
            if len(e) != len(rs) or abs(np.mean(e) / d["loads"]["all"][k]["mae"] - 1) > 1e-3:
                print("LOADS DIFFER", name, k, len(e), np.mean(e), d["loads"]["all"][k]["mae"])
    print("load errors checked for", len(r["cv"]["models"]), "models")


# ---------------------------------------------------------------- the rule
def rule():
    sys.path[:0] = [str(CODE / "src"), str(CODE / "surrogate/m6")]
    import pipeline
    vals = [None, float("nan"), 0.03, 0.03 + 1e-17, 0.03 * (1 + 2e-16), 0.0299, 0.031, 0.0]
    n = bad = 0
    for a, b, x, y in itertools.product(vals, repeat=4):
        v = {"podgp": {"rmse": a, "shock_score_pct": b}, "nfield": {"rmse": x, "shock_score_pct": y}, "tps": {"rmse": 0.0, "shock_score_pct": 0.0}}
        num = lambda q: q is not None and q == q
        want = "nfield" if all(map(num, (a, b, x, y))) and x < a and y < b else "podgp"
        try:
            s = pipeline.select(v)
        except Exception as e:
            print("select fails with", type(e).__name__, a, b, x, y)
            bad += 1
            continue
        n += 1
        bad += s["selected"] != want or s["final"] is not True
    s = pipeline.select({"podgp": {"rmse": 1.0, "shock_score_pct": 1.0}, "linear": {"rmse": 0.1, "shock_score_pct": 0.1}})
    print(f"select(): {n} combinations of ties, NaN and None, {bad} different from my writing of the rule; no neural field: selected {s['selected']}, final {s['final']}, controls ahead {s['controls_ahead_of_selected']}")
    print("reason with podgp = nan:", pipeline.select({"podgp": {"rmse": float("nan"), "shock_score_pct": 1.0}, "nfield": {"rmse": 0.01, "shock_score_pct": 0.5}})["reason"])


# ---------------------------------------------------------------- made-up profiles
def profiles(config):
    sys.path[:0] = [str(CODE / "src"), str(CODE / "surrogate/m6")]
    import scoring
    from m6sur import metrics as MT
    from m6sur.data import Dataset
    c = json.loads(Path(config).read_text())
    ds = Dataset(Path(c["work"]) / "view")
    st = MT.Stations(ds)
    step = lambda x, s, a, w=0.012: a * 0.5 * (1 + np.tanh((x - s) / w))
    mach, worst, found = 0.84, 0.0, 0
    for x in st.x_c:
        for s in np.arange(0.12, 0.90, 0.013):
            d = MT.detect_shocks(x, -0.9 + step(x, s, 0.7) + 0.05 * x, mach)
            found += len(d) == 1
            worst = max(worst, abs(d[0]["x_c"] - s)) if d else 1.0
    n = len(st.x_c) * len(np.arange(0.12, 0.90, 0.013))
    print(f"one shock: found once in {found} of {n} profiles, largest position error {100 * worst:.2f} % chord (cells {100 * min(np.median(np.diff(np.unique(x))) for x in st.x_c):.1f} to {100 * max(np.diff(np.unique(x))[5:-5].max() for x in st.x_c):.1f} %)")
    two = [MT.detect_shocks(x, -1.1 + step(x, 0.25, 0.4) + step(x, 0.60, 0.5), mach) for x in st.x_c]
    print("two shocks at 0.25 and 0.60:", [[round(q["x_c"], 3) for q in sorted(d, key=lambda q: q["x_c"])] for d in two])
    print("no shock, smooth recovery:", [len(MT.detect_shocks(x, -0.7 * (1 - x) ** 0.5 + 0.2 * x, mach)) for x in st.x_c],
          "| steep but subcritical (starts above Cp*):", [len(MT.detect_shocks(x, MT.cp_critical(mach) + 0.05 + step(x, 0.5, 0.3), mach)) for x in st.x_c],
          "| weak, rise 0.08:", [len(MT.detect_shocks(x, -0.9 + step(x, 0.5, 0.08, 0.008), mach)) for x in st.x_c],
          "| expansion (falling Cp):", [len(MT.detect_shocks(x, -0.2 - step(x, 0.5, 0.7), mach)) for x in st.x_c])
    x = st.x_c[2]
    f = lambda *s: MT.detect_shocks(x, -1.1 + sum((step(x, q, 0.45) for q in s), 0 * x), mach)
    for label, ref, pred, want in (("shift by 0.04", (0.5,), (0.54,), "4"), ("missed", (0.5,), (), "10"), ("0.15 away: missed and false", (0.4,), (0.55,), "10, 1 false"),
                                   ("false one beside a hit", (0.5,), (0.5, 0.75), "0, 1 false"), ("two, one missed", (0.25, 0.6), (0.62,), "(2 + 10)/2 = 6"), ("none, none", (), (), "no value")):
        q = MT.shock_summary([MT.compare_shocks(f(*ref), f(*pred))])
        print(f"  {label}: score {q['shock_score_pct']:.2f} % (expected {want}), missed {q['n_missed']}, false {q['n_false']}, matched only {q['paired_mae_pct']:.2f}")
    # whole chain of the scores: a field whose shock is moved by a known distance, and a constant offset
    wing = scoring.Wing(ds)
    from m6lab import ref as R
    t, up = R.x_over_c(ds.coords[:, 0], ds.coords[:, 1]), ds.coords[:, 2] > 0
    field = lambda s: np.where(up, -0.9 + step(t, s, 0.7, 0.02), 0.1)
    Xq = np.array([[mach, 3.0], [mach, 3.0]])
    Y, M = np.stack([field(0.5), field(0.5)]), np.stack([field(0.53), field(0.5) + 0.01])
    r, s = wing.score(["shifted", "offset"], Xq, Y, M, np.full(Y.shape, 0.01), np.zeros(2, bool), Y.mean(0), model="m")
    for k in ("shifted", "offset"):
        a = scoring.summary(r[r.case_id == k], s[s.case_id == k])["all"]
        print(f"  field '{k}': Cp RMSE {a['rmse']:.5f}, shock score {a['shock_score_pct']:.2f} %, missed {a['n_missed']}, false {a['n_false']}, near shocks {a['rmse_near_shocks']:.4f}, away {a['rmse_away_from_shocks']:.4f}, regions {({k2: round(v2, 4) for k2, v2 in a['regions'].items()} if k == 'offset' else '')}")


if __name__ == "__main__":
    {"scores": scores, "rule": rule, "profiles": profiles}[sys.argv[1]](*sys.argv[2:])

"""Results of the surrogate for the web page: <app folder>/surrogate_report.json.

pipeline.py calls make(p) after the figures. app/dev/surrogate_to_report.mjs takes the file into app/data/report.json. Only public runs and the
totals of results.json are used: nothing of a single hidden run. The explanation of the worst case is written by a person who has looked at it:
page_texts.json, key = case id. For another case the page says that it is missing.

How many runs of the cross-validation lie inside their whole-field band is not given: the count follows from the ranks of the errors alone, whatever
the model (m6sur.conformal.leave_one_out_coverage). Bands are judged on the test sets only.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import make_cards
import regimes
from m6lab import post
from m6lab.io import Surface
from m6sur import conformal
from m6sur.export import RenderMesh, write_json

HERE = Path(__file__).resolve().parent
NAMES = {"nearest": "Nearest run", "idw": "Inverse-distance weighting", "linear": "Linear interpolation", "tps": "Thin-plate spline",
         "podgp": "POD + Gaussian process", "nfield": "Conditional neural field, ensemble"}
CURVE = ("nearest", "linear", "tps", "podgp", "nfield")
SOURCE = "surrogate/m6/results.json"
TEST_SETS = {"hidden": "Runs kept aside", "tunnel": "Wind-tunnel conditions"}
CFD_SETS = {"train": "training", "tunnel": "tunnel"}               # split in the dataset: word in cfd.json


def r4(v, n=4):
    return None if v is None or not np.isfinite(v) else round(float(v), n)


def bands(cov, where, m):
    """(level, hits, runs) of the band that must hold the whole wing at once, on a test set."""
    d = cov[(cov["set"] == where) & (cov.model == m) & (cov.runs == "all") & (cov.band == "whole field")].dropna(subset=["hits", "n"])
    return [(round(100 * float(q.level)), int(q.hits), int(q.n)) for q in d.itertuples()]


def coverage(test, m):
    """What the bands of model m hold on every opened test set. level, area, steep and shock in percent: stated level; share of the wing area inside the
    band; the same on the steepest 5 % of the area; the same within 0.05 chord of a shock, over the shock_runs that have one. whole_hits: runs, of n,
    whose whole wing lies inside the whole-field band of that level. The page and the card round to whole percent: three decimals keep both alike."""
    pct, out = lambda v: r4(None if v is None else 100 * v, 3), []
    for k, title in TEST_SETS.items():
        if k in test:
            d = test[k]["models"][m]["coverage"]["all"]
            out.append({"set": k, "title": title, "n": test[k]["n_runs"], "rows": [
                {"level": round(100 * float(lv)), "area": pct(e["coverage"]), "steep": pct(e.get("steep_coverage")), "shock": pct(e.get("shock_coverage")),
                 "shock_runs": e.get("shock_runs"), "whole_hits": d["whole_field"][lv]["hits"]} for lv, e in d["pointwise"].items() if e["mean_width"] is not None]})
    return out


def fold_sd(p, m):
    """Scatter of the RMS error between the folds of the cross-validation."""
    mean, w = p.oof[m][0], p.ds.weights / p.ds.weights.sum()
    mse = ((mean - np.asarray(p.Y)) ** 2) @ w
    fold = np.array([int(p.ds.rows[i]["fold"]) for i in p.ds.train_index]) if len(p.ds.rows) != len(p.X) else np.array([int(q["fold"]) for q in p.ds.rows])
    return float(np.std([np.sqrt(mse[fold == k].mean()) for k in np.unique(fold)], ddof=1))


def worst_case(p, texts):
    """The training run with the largest out-of-fold error, cut where the error of a section is largest."""
    m = p.selected
    mean, sd = p.oof[m]
    w = p.ds.weights / p.ds.weights.sum()
    rm = np.sqrt(((mean - np.asarray(p.Y)) ** 2) @ w)
    i = int(np.argmax(rm))
    half = p.cal[m]["sd_factor"] * conformal.scale(sd[i], p.cal[m]["floor"])
    cut = {}
    for eta in (0.20, 0.44, 0.65, 0.80, 0.90, 0.96, 0.99):
        c, q, h = (p.ds.section(F, eta) for F in (np.asarray(p.Y[i]), mean[i], half))
        cut[eta] = (float(np.sqrt(np.mean((c["value"] - q["value"]) ** 2))), c, q, h)
    eta = max(cut, key=lambda k: cut[k][0])
    _, c, q, h = cut[eta]
    name = p.ds.case_ids[i]
    out = {"case_id": name, "mach": r4(p.X[i, 0]), "alpha_deg": r4(p.X[i, 1], 2), "eta": eta, "rmse": r4(rm[i]), "explanation": texts.get("worst_case", {}).get(name)}
    for side, up in (("upper", True), ("lower", False)):
        g = np.flatnonzero(c["upper"] == up)
        g = g[np.argsort(c["x_c"][g])]
        out |= {f"{side}_x_c": [r4(v) for v in c["x_c"][g]], f"{side}_cfd": [r4(v) for v in c["value"][g]],
                f"{side}_surrogate": [r4(v) for v in q["value"][g]], f"{side}_sd": [r4(v) for v in h["value"][g]]}
    return out


def weak_spot(p, m):
    """Where the model is weakest in cross-validation. Runs whose flow separates behind the leading edge, from from_deg on: RMS error of Cp near the nose
    (`place`) in them and in the others. high_mach: error over the whole wing of the runs from that Mach number on and of the others. hidden: the
    runs kept aside against cross-validation, both inside the training range, in front of 10 % chord and over the whole wing. Totals only."""
    rows = regimes.table(p)
    s, h, a = regimes.summary(rows), regimes.high_mach(rows), make_cards.against_cv(p.result, m)
    if not s:
        return None
    k = p.result.get("hidden_counts") or {}
    return {"runs": s["n"], "separated": s["n_separated"], "from_deg": round(s["alpha_from"], 2), "place": s["place"], "nose_sep": r4(s["rmse_separated"], 5), "nose_rest": r4(s["rmse_rest"], 5),
            "high_mach": h and {"from": h["from"], "n": h["n"], "rmse": r4(h["rmse"], 5), "rest_n": h["n_rest"], "rest_rmse": r4(h["rmse_rest"], 5)},
            "hidden": a and {"nose": r4(a["hidden"]["nose"], 5), "nose_cv": r4(a["cv"]["nose"], 5), "inside": r4(a["hidden"]["rmse"], 5), "inside_cv": r4(a["cv"]["rmse"], 5)},
            "planned": k.get("planned"), "left_out": k.get("left_out")}


def mark_sets(p):
    """Every stored CFD run in cfd.json says whether it was used for training or belongs to the wind-tunnel conditions."""
    split, f = {q["case_id"]: q["split"] for q in make_cards.read(p.dataset / "cases.csv")}, p.app / "cfd.json"
    d = json.loads(f.read_text())
    for c in d["cases"]:
        c["set"] = CFD_SETS[split[c["case_id"]]]
    write_json(f, d)


def page_mesh(ds):
    """The page holds Cp at the corners of the cells, averaged over the faces around them. How far its section curves are from the solver's own cut
    of the same runs (m6lab.post, face values): RMS over x/c 0.02 to 0.98, one value per run, station and side."""
    mesh, x, rms = RenderMesh(ds), np.linspace(0.02, 0.98, 193), []
    stations = mesh.stations()
    for i in ds.train_index:
        cp = np.asarray(ds.Y[i], float)
        v, cut = mesh.fields(cp), post.sections_table(post.cut_stations(Surface(ds.mesh["points"], ds.mesh["faces"], {"cp": cp})))
        for s in stations:
            for side in ("upper", "lower"):
                own = cut[np.isclose(cut.eta, s["eta"]) & (cut.surface == side)].sort_values("x_c")
                a, k = s[side], np.argsort(s[side]["x_c"])
                page = a["w"] * v[a["v0"]] + (1 - a["w"]) * v[a["v1"]]
                rms.append(np.sqrt(np.mean((np.interp(x, a["x_c"][k], page[k]) - np.interp(x, own.x_c, own.cp)) ** 2)))
    rms = np.array(rms)
    return {"runs": len(ds.train_index), "curves": len(rms), "rms": r4(np.sqrt(np.mean(rms**2))), "median": r4(np.median(rms)), "largest": r4(rms.max())}


def make(p):
    r, sel = p.result, p.selected
    cv, test = r["cv"]["models"], r.get("test") or {}
    cov = pd.read_csv(p.out / "tables/coverage.csv") if test else None      # this table is written once a test set is open
    order = [m for m in NAMES if m in cv]
    role = {m: "shipped" if m == sel else "candidate" if m in ("podgp", "nfield") else "control" for m in order}
    models, tests = [], []
    for m in order:
        f = cv[m]["field"]["all"]
        models.append({"model": NAMES[m], "role": role[m], "field_rmse": r4(f["rmse"]), "field_rmse_sd": r4(fold_sd(p, m)), "r2": r4(f["r2"]),
                       "shock_error": r4(f["shock_score_pct"] / 100), "note": None})
        t = {"model": NAMES[m], "role": role[m]}
        for k in ("hidden", "tunnel"):
            if k in test and m in test[k]["models"]:
                g = test[k]["models"][m]["field"]["all"]
                b = next(((h, n) for lv, h, n in bands(cov, k, m) if lv == 90), None) if role[m] != "control" else None
                t |= {f"{k}_runs": test[k]["n_runs"], f"{k}_rmse": r4(g["rmse"]), f"{k}_shock_error": r4(None if g["shock_score_pct"] is None else g["shock_score_pct"] / 100),
                      f"{k}_covered": b and b[0], f"{k}_total": b and b[1]}
        if len(t) > 2:
            tests.append(t)
    n = cv[sel]["field"]["all"]["n_runs"]
    # Only the test sets have a curve of the neural field: the cross-validation is not repeated for it with fewer runs.
    on, where = next(((k, w) for k, w in (("tunnel", "tunnel conditions"), ("hidden", "runs kept aside")) if "nfield" in r["curve"].get(k, {})), ("cv", "cross-validation"))
    split = where if on == "cv" else f"{test[on]['n_runs']} {where}"
    curve = [{"model": NAMES[m], "split": split, "n_train": d["n_fit"] if d["n_fit"] != "all" else d.get("n_fit_largest") or n, "field_rmse": r4(d["rmse"])}
             for m in CURVE if m in r["curve"][on] for d in r["curve"][on][m]]
    controls = [m for m in order if role[m] == "control"]
    if "hidden" in test:
        e = {m: test["hidden"]["models"][m]["field"]["all"]["rmse"] for m in (sel, *controls)}
        parts = make_cards.hidden_parts(r, sel)
        head = {"value": r4(e[sel]), "context": f"{test['hidden']['n_runs']} runs kept aside until the model was final{', ' + str(parts['blind']['n']) + ' of them blind' if parts else ''}. "
                                                f"Best simple control: {min(e[m] for m in controls):.4f}", "source": SOURCE}
    else:
        head = {"value": r4(cv[sel]["field"]["all"]["rmse"]), "context": f"Cross-validation over {n} runs. Best simple control: {min(cv[m]['field']['all']['rmse'] for m in controls):.4f}", "source": SOURCE}
    texts, loads = json.loads((HERE / "page_texts.json").read_text(encoding="utf-8")), cv[sel]["loads"]["all"]
    out = {"note": None if p.real else "DRY RUN, not a result", "created_utc": r["created_utc"], "surrogate_models": models, "surrogate_tests": tests,
           "surrogate_split": f"{len(p.ds.folds)}-fold cross-validation over {n} runs", "learning_curve": curve,
           "surrogate_coverage": coverage(test, sel),
           "surrogate_load_error": {"CL": r4(loads["CL"]["mae"], 5), "CD_counts": r4(1e4 * loads["CD"]["mae"], 2), "CMy": r4(loads["CMy"]["mae"], 5)},
           "worst_case": worst_case(p, texts), "page_mesh": page_mesh(p.ds), "surrogate_weak_spot": weak_spot(p, sel),
           "headline": {"surrogate_rmse": head}}
    mark_sets(p)
    (p.app / "surrogate_report.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return out

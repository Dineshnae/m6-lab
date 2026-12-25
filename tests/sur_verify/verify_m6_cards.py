"""Every number of MODEL_CARD.md and of the datasheet against results.json and the dataset files, with an own mapping (independent check).

    python verify_m6_cards.py OUT DATASET      OUT holds MODEL_CARD.md, results.json and tables/regimes.csv; DATASET holds README.md, cases.csv, loads.csv,
                                               build.json, excluded.csv, regimes.csv, cf.npy and surface_mesh.npz

A cell passes if its numbers equal the expected ones to half a unit of the last printed digit. Tables without a mapping and numbers of the
text that were not matched are listed, so nothing is skipped in silence. The marks in regimes.csv are computed again here from the stored wall shear.
"""
import ast
import csv
import io
import json
import re
import sys
import zipfile
from array import array
from pathlib import Path

NUM = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?:e[-+]?\d+)?(?![\w])", re.I)
NAMES = {"Nearest run": "nearest", "Linear interpolation": "linear", "Inverse distance": "idw", "Thin-plate spline": "tps", "POD + Gaussian process": "podgp", "Neural-field ensemble": "nfield"}
SETS = {"Cross-validation": "cv", "Tunnel-condition runs": "tunnel", "Hidden points": "hidden"}
HULL = {"all": "all", "inside the hull": "interior", "outside the hull": "edge", "inside the hull, blind": "interior", "outside the hull, announced": "edge"}
FIT = lambda q: q["n_fit"] if isinstance(q["n_fit"], (int, float)) else q.get("n_fit_largest", q.get("n_fit_runs"))
count = {"cells": 0, "numbers": 0}
bad = []


def numbers(s):          # numbers outside code marks, each with half a unit of its last digit
    s = re.sub(r"`[^`]*`", " ", s)
    out = []
    for m in NUM.finditer(s):
        t = m[0].replace(",", "")
        mant = re.split("e", t, flags=re.I)[0]
        d = len(mant.split(".")[1]) if "." in mant else 0
        e = int(re.split("e", t, flags=re.I)[1]) if re.search("e", t, re.I) else 0
        out.append((float(t), 0.5 * 10.0 ** (e - d) * 1.0001 + 1e-12))
    return out


def cell(where, text, *want):
    got = numbers(text)
    want = [] if want == (None,) else want        # a value that does not exist is printed as "not available"
    count["cells"] += 1
    count["numbers"] += len(got)
    if len(got) != len(want) or any(w is None or abs(g - w) > tol for (g, tol), w in zip(got, want)):
        bad.append((where, text[:80], [None if w is None else float(f"{w:.6g}") for w in want]))


def text(where, got, want):
    count["cells"] += 1
    if want not in got:
        bad.append((where, got[:80], want))


def tables(md):
    out, cur, head = [], None, ""
    for ln in md.split("\n"):
        if ln.startswith("#"):
            head = ln.strip("# ")
        if ln.startswith("|"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            if cur is None:
                cur = (head, c, [])
                out.append(cur)
            elif not set("".join(c)) <= set("-: "):
                cur[2].append(c)
        else:
            cur = None
    return out


def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def rms(rows, k):
    return (sum(float(q[k]) ** 2 for q in rows) / len(rows)) ** 0.5


def split(rows, test):
    return [q for q in rows if test(q)], [q for q in rows if not test(q)]


def npy(raw):
    """(values, shape) of an array file, without numpy."""
    f = io.BytesIO(raw)
    n = f.read(8)[6]
    head = ast.literal_eval(f.read(int.from_bytes(f.read(2 if n == 1 else 4), "little")).decode("latin1"))
    assert not head["fortran_order"] and head["descr"] in ("<f4", "<f8"), head
    v = array(head["descr"][1:].replace("f4", "f").replace("f8", "d"))
    v.frombytes(f.read())
    return v, head["shape"]


def marks(d):
    """Share of reversed flow on the outer upper side between 2 and 25 % chord, and the x/c where the friction near the nose starts to rise, for every run, from
    cf.npy and the mesh. Planform of the wing with the sharp trailing edge: root chord 0.810491 m, semispan 1.1963 m, leading and trailing edge meet at x 1.5787 m, y 2.7345 m."""
    with zipfile.ZipFile(d / "surface_mesh.npz") as z:
        c, a = npy(z.read("centres.npy"))[0], npy(z.read("areas.npy"))[0]
    cf, (n, m, _) = npy((d / "cf.npy").read_bytes())
    at = []
    for i in range(m):
        x, y, h = c[3 * i:3 * i + 3]
        t = (x - y * 1.5787 / 2.7345) / (0.810491484086 * (1 - y / 2.7345))
        if h > 0 and 0.5 <= y / 1.196300000084 < 0.95 and t < 0.25:
            at.append((round(t, 3), i))
    patch, columns, out = [i for t, i in at if t >= 0.02], sorted({t for t, _ in at if t < 0.1}), []
    for k in range(n):
        q = lambda i: cf[3 * (k * m + i):3 * (k * m + i) + 3]
        mean = lambda f, on: sum(f(i) * a[i] for i in on) / sum(a[i] for i in on)
        s = [mean(lambda i: sum(v * v for v in q(i)) ** 0.5, [i for t, i in at if t == x]) for x in columns]
        low = next((j for j in range(1, len(s) - 1) if s[j] < s[j - 1] and s[j] < s[j + 1]), None)
        out.append((mean(lambda i: q(i)[0] < 0, patch), low and columns[low]))
    return out


def field(r, s, m, h="all"):
    t = r["cv"] if s == "cv" else r["test"][s]
    return t["models"][m]["field"][h]


def load(r, s, m, q, h="all"):
    t = r["cv"] if s == "cv" else r["test"][s]
    return t["models"][m]["loads"][h][q]


def grid_table(name, rs, r):
    seen = 0
    for c in rs:
        study = r["grid_error"]["nasa" if "NASA" in c[0] else "tun"]
        g = study["runs"][c[1]]
        cell(name, c[0].split("test 2308,")[-1].replace("NASA case,", ""), g["mach"], g["alpha_deg"], g["re_million"])
        cell(name, c[2], g["n_cells"])
        text(name, c[3], g["status"])
        cell(name, c[4], g["CL"])
        cell(name, c[5], 1e4 * g["CD"])
        cell(name, c[6], g["CMy"])
        if c[7]:
            d = study["difference"][f"g2 - {c[1]}"]
            ref = study["runs"][c[1]]
            g2 = study["runs"]["g2"]
            cell(name, c[7], 100 * (g2["CL"] / ref["CL"] - 1), 1e4 * (g2["CD"] - ref["CD"]), 100 * (g2["CMy"] / ref["CMy"] - 1))
            cell(name + " (stored difference)", c[7], d["CL_pct"], d["CD_counts"], d["CMy_pct"])
        seen += 1
    return seen


def card(md, r, runs):
    sel = r["selection"]["selected"]
    left = []
    sep, rest = split(runs, lambda q: q["separated"] == "1")
    fast, slow = split(runs, lambda q: float(q["mach"]) >= 0.91)
    held = lambda rows: 100 * sum(float(q["band90_nose"]) for q in rows) / len(rows)
    for head, h, rs in tables(md):
        H = " | ".join(h)
        if h[0] == "Model" and "Worst run" in h:
            for c in rs:
                m = NAMES[c[0].replace("**(selected)**", "").strip()]
                text(head, c[0], "(selected)" if m == sel else "")
                f = field(r, "cv", m)
                for t, w in ((c[1], [f["rmse"]]), (c[2], [f["worst_rmse"]]), (c[3], [f["shock_score_pct"]]), (c[4], [f["paired_mae_pct"]]), (c[5], [f["n_missed"], f["n_false"], f["n_ref"]]),
                             (c[6], [load(r, "cv", m, "CL")["mae"]]), (c[7], [1e4 * load(r, "cv", m, "CD")["mae"]]), (c[8], [load(r, "cv", m, "CMy")["mae"]])):
                    cell(head, t, *w)
        elif h[0] == "Selected model minus":
            for c in rs:
                met = "rmse" if "RMSE" in c[1] else "shock"
                k = 1
                p = None
                for q in r["cv"]["paired"]:
                    if met in q["metric"] and "paired" not in q["metric"] and {q["model_a"], q["model_b"]} == {sel, NAMES[c[0]]}:
                        p, k = q, 1 if q["model_a"] == sel else -1
                        break
                lo, hi = sorted((k * p["lo95"], k * p["hi95"]))
                u = 1 if met == "rmse" else (100 if abs(p["a_minus_b"]) < 0.2 and abs(numbers(c[2])[0][0]) > 0.2 else 1)
                cell(head, c[2], u * k * p["a_minus_b"])
                cell(head, c[3], u * lo, u * hi)
                a, b = field(r, "cv", sel), field(r, "cv", NAMES[c[0]])
                cell(head + " (from the table)", c[2], (a["rmse"] - b["rmse"]) if met == "rmse" else a["shock_score_pct"] - b["shock_score_pct"])
        elif "Opened (UTC)" in H:
            for c, o in zip(rs, r["lock"]["openings"], strict=True):
                for t, w in ((c[0], [k for k, v in SETS.items() if v == o["set"]][0]), (c[1], o["utc"]), (c[2], str(o["n_runs"])), (c[3], o["reason"]), (c[4], o["model_sha256"][:12]), (c[5], o["code_sha256"][:12])):
                    text(head, t, w)
        elif h[:2] == ["Set", "Model"] and "Worst run" in h:
            for c in rs:
                s, m = SETS[c[0]], NAMES[c[1]]
                f = field(r, s, m)
                cell(head, c[2], f["n_runs"])
                cell(head, c[3], f["rmse"])
                cell(head, c[4], *([f["worst_rmse"]] if s != "hidden" else []))
                cell(head, c[5], f["shock_score_pct"])
                cell(head, c[6], f["n_missed"], f["n_false"], f["n_ref"])
                for t, q, u in zip(c[7:], ("CL", "CD", "CMy"), (1, 1e4, 1)):
                    cell(head, t, u * load(r, s, m, q)["mae"])
        elif len(h) > 1 and h[1].startswith("Runs relative"):
            for c in rs:
                f = field(r, SETS[c[0]], sel, HULL[c[1]])
                cell(head, c[2], f["n_runs"])
                cell(head, c[3], f["rmse"])
                cell(head, c[4], *([f["worst_rmse"]] if c[0] != "Hidden points" else []))
                if c[0] != "Hidden points":
                    text(head, c[4], f["worst_case"])
                cell(head, c[5], f["shock_score_pct"])
                for t, q, u in zip(c[6:], ("CL", "CD", "CMy"), (1, 1e4, 1), strict=True):
                    cell(head, t, u * load(r, SETS[c[0]], sel, q, HULL[c[1]])["mae"])
        elif h[0].startswith("In front of"):
            cell(head, h[0], 10)
            cell(head, h[1] + " " + h[2], len(sep), len(rest))
            for c, w in zip(rs, (("rmse_nose", rms), ("rmse_nose_wing", rms), ("band90_nose", None)), strict=True):
                for t, g in zip(c[1:], (sep, rest), strict=True):
                    cell(head, t, rms(g, w[0]) if w[1] else held(g))
        elif h[0] == "Region":
            for c in rs:
                for t, s in zip(c[1:], [SETS[x] for x in h[1:]]):
                    f = field(r, s, sel)
                    if c[0] == "whole wing":
                        w = [f["rmse"]] + ([f["worst_rmse"]] if s != "hidden" else [])
                    elif "within" in c[0]:
                        w = [f["rmse_near_shocks"]]
                    elif "away" in c[0]:
                        w = [f["rmse_away_from_shocks"]]
                    else:
                        w = [f["regions"][c[0]]] + ([f["regions_worst"][c[0]]["rmse"]] if s != "hidden" else [])
                        if s != "hidden":
                            text(head, t, f["regions_worst"][c[0]]["case"])
                    cell(head, t, *w)
        elif h[0].startswith("Station"):
            sets = [SETS[x.split(":")[0]] for x in h[2::3]]
            for i, c in enumerate(rs):
                s0 = r["cv"]["models"][sel]["stations"][i]
                cell(head, c[0], i + 1, s0["eta"])
                cell(head, c[1], s0["cell_pct_chord"])
                for j, s in enumerate(sets):
                    q = (r["cv"] if s == "cv" else r["test"][s])["models"][sel]["stations"][i]
                    cell(head, c[2 + 3 * j], q["section_rmse"], q["worst_rmse"])
                    cell(head, c[3 + 3 * j], *([q["shock_score_pct"]] if q["n_ref"] else []))
                    cell(head, c[4 + 3 * j], q["n_missed"], q["n_false"], q["n_ref"])
        elif h[:2] == ["Set", "Load"]:
            for c in rs:
                s, q = SETS[c[0]], c[1].split(",")[0]
                u = 1e4 if q == "CD" else 1
                x = load(r, s, sel, q)
                cell(head, c[2], u * x["mae"])
                cell(head, c[3], *([u * x["max_abs"]] if s != "hidden" else []))
                if s != "hidden":
                    text(head, c[3], x["worst_case"])
                cell(head, c[4], *([x["hits_90"], x["n_runs"]] if s != "cv" else []))
        elif "Nominal level" in h:
            for c in rs:
                s = SETS[c[0]]
                q = r["test"][s]["models"][sel]["coverage"][HULL[c[1]]]
                k = {"68": "0.6827", "90": "0.9", "95": "0.95"}[c[3].split()[0]]
                p, w = q["pointwise"][k], q["whole_field"][k]
                cell(head, c[2], q["n_runs"])
                cell(head, c[4], 100 * p["coverage"])
                cell(head, c[5], *([100 * p["worst_run"]] if s != "hidden" else []))
                cell(head, c[6], 100 * p["steep_coverage"])
                # near shocks: with the number of runs that have one there; of the hidden points only the total over all runs is published
                near = p["shock_coverage"] if s != "hidden" or c[1] == "all" else None
                cell(head, c[7], *([100 * near, p["shock_runs"]] if near is not None else []))
                cell(head, c[8], w["hits"], w["n"])
                cell(head, c[9], p["mean_width"])
        elif "Taps" in h:
            e = r["test"]["tunnel"]["experiment"]
            for c, q in zip(rs, [e["all"], *e["tests"]], strict=True):
                if c[0] != "all":
                    cell(head, c[0], q["test"])
                    cell(head, c[1], q["mach"])
                    cell(head, c[2], q["alpha_deg"])
                cell(head, c[3], q["n_taps"])
                for t, k in zip(c[4:], ("surrogate - CFD", "CFD - tunnel", "surrogate - tunnel")):
                    cell(head, t, q[k])
        elif "Training runs: value" in h:
            for c in rs:
                e = r["curve"][SETS[c[0]]][NAMES[c[1]]]
                k = "rmse" if "RMSE" in c[2] else "shock_score_pct"
                w = [x for q in e for x in (FIT(q), q[k])]
                cell(head, c[3].replace(":", " ").replace(";", " "), *w)
        elif h[:2] == ["Condition", "Grid"]:
            grid_table(head, rs, r)
        elif h[0] == "Step":
            for c, q in zip(rs, r["timing"], strict=True):
                text(head, c[0], q["step"])
                cell(head, c[1], q["calls"])
                cell(head, c[2], q["wall_s"])
                cell(head, c[3], q["cpu_s"])
        else:
            left.append((head, H[:80]))
    f = field(r, "cv", sel)
    L = lambda s, q: load(r, s, sel, q)["mae"]

    def line(rx, *want):
        m = re.search(rx, md, re.S)
        if not m:
            bad.append(("text", rx[:60], "sentence not found"))
        else:
            cell("text", " ".join(g for g in m.groups()), *want)
    line(r"has not seen\*?\*?\s*\*?\*?\s*\((\d+) training runs.*?Cp RMSE ([\d.]+), shock\s+position ([\d.]+) % chord, CL ([\d.]+), CD ([\d.]+) counts, CMy ([\d.]+)", f["n_runs"], f["rmse"], f["shock_score_pct"], L("cv", "CL"), 1e4 * L("cv", "CD"), L("cv", "CMy"))
    line(r"Worst of these runs.*?Cp RMSE ([\d.]+)", f["worst_rmse"])
    r.setdefault("test", {})
    if "tunnel" in r["test"]:
        t = field(r, "tunnel", sel)
        line(r"Tunnel conditions\*?\*? \((\d+) of (\d+) runs.*?Cp RMSE ([\d.]+), shock position\s+([\d.]+) % chord, CL ([\d.]+), CD ([\d.]+) counts.*?Cp RMSE ([\d.]+)", t["n_runs"], r["dataset"]["planned"]["tunnel"], t["rmse"], t["shock_score_pct"],
             L("tunnel", "CL"), 1e4 * L("tunnel", "CD"), t["worst_rmse"])
    if "hidden" in r["test"]:
        t = field(r, "hidden", sel)
        line(r"Hidden points\*?\*? \((\d+) of (\d+) runs.*?Cp RMSE ([\d.]+), shock position\s+([\d.]+) % chord, CL ([\d.]+), CD ([\d.]+) counts", t["n_runs"], r["hidden_counts"]["planned"], t["rmse"], t["shock_score_pct"], L("hidden", "CL"), 1e4 * L("hidden", "CD"))
        a, b, n = field(r, "hidden", sel, "interior"), field(r, "hidden", sel, "edge"), r["hidden_counts"]
        of = lambda g: [x for q, u in (("CL", 1), ("CD", 1e4)) for x in [u * load(r, "hidden", sel, q, g)["mae"]]]
        line(r"The (\d+) blind conditions alone: Cp RMSE ([\d.]+), CL ([\d.]+), CD ([\d.]+) counts\. The (\d+) announced ones: Cp RMSE\s+([\d.]+), CL ([\d.]+), CD ([\d.]+) counts",
             a["n_runs"], a["rmse"], *of("interior"), b["n_runs"], b["rmse"], *of("edge"))
        line(r"The (\d+) missing runs did not settle", n["planned"] - n["accepted"])
        line(r"(\d+) of the (\d+) hidden runs are missing", n["planned"] - n["accepted"], n["planned"])
        text("blind runs missing", str(n["planned"] - n["outside_design"] - a["n_runs"]), str(n["left_out"]))
        p = r["test"]["hidden"]["models"][sel]["coverage"]["all"]["pointwise"]["0.9"]
        line(r"At the hidden points it holds ([\d.]+) % of\s+the wing area, but ([\d.]+) % within ([\d.]+) chord of a shock", 100 * p["coverage"], 100 * p["shock_coverage"], r["metrics"]["near_shock_chord"])
        i, s = field(r, "cv", sel, "interior"), "x/c below 0.10"
        line(r"At the hidden points\*\* inside the hull the error is ([\d.]+), against ([\d.]+) in.*?front of (\d+) % chord it is\s+([\d.]+) against ([\d.]+), between ([\d.]+) and ([\d.]+) of the semispan ([\d.]+) against ([\d.]+), and near shocks ([\d.]+) against ([\d.]+)\.",
             a["rmse"], i["rmse"], 10, a["regions"][s], i["regions"][s], 0.5, 0.95, a["regions"]["eta 0.50 to 0.95"], i["regions"]["eta 0.50 to 0.95"], a["rmse_near_shocks"], i["rmse_near_shocks"])
    place = r"on the upper side in front of (\d+) % chord, between ([\d.]+) and ([\d.]+) of the semispan"
    line(r"Near the nose, " + place + r", it holds (\d+) % in the (\d+) training runs\s+that separate behind the leading edge and (\d+) % in the other (\d+)", 10, 0.5, 0.95, held(sep), len(sep), held(rest), len(rest))
    line(r"From Mach ([\d.]+) on, over the whole wing: Cp RMSE ([\d.]+) in the (\d+) runs there, ([\d.]+) in the other (\d+)\.", 0.91, rms(fast, "rmse"), len(fast), rms(slow, "rmse"), len(slow))
    line(r"from ([\d.]+) deg on: ([\d.]+) in the (\d+) runs that do, ([\d.]+) in the others.*?in front of (\d+) % chord: ([\d.]+) and ([\d.]+)\.", min(float(q["alpha_deg"]) for q in sep), rms(sep, "rmse_nose"), len(sep), rms(rest, "rmse_nose"), 10,
         rms(sep, "rmse_nose_wing"), rms(rest, "rmse_nose_wing"))
    line(r"\*\*From Mach ([\d.]+) on, over the whole wing\.\*\* The (\d+) training runs there have a Cp RMSE of ([\d.]+), the other (\d+) one of ([\d.]+)\.", 0.91, len(fast), rms(fast, "rmse"), len(slow), rms(slow, "rmse"))
    line(r"They are the (\d+) runs with the largest errors, at angles from ([\d.]+) to ([\d.]+) deg, and hold (\d+) % of the squared error", len(fast), min(float(q["alpha_deg"]) for q in fast), max(float(q["alpha_deg"]) for q in fast),
         100 * sum(float(q["rmse"]) ** 2 for q in fast) / sum(float(q["rmse"]) ** 2 for q in runs))
    text("the runs with the largest errors", str(sorted(runs, key=lambda q: -float(q["rmse"]))[:len(fast)] == sorted(fast, key=lambda q: -float(q["rmse"]))), "True")
    line(r"(\d+) of them lie outside the hull", sum(q["in_hull"] == "0" for q in fast))
    line(r"In (\d+) of the (\d+) training runs the flow over the outer wing.*?at least (\d+) % of the upper surface between (\d+) and (\d+) % chord and between ([\d.]+) and ([\d.]+) of the semispan\. These runs lie at Mach\s+([\d.]+) to ([\d.]+) and at ([\d.]+) deg",
         len(sep), len(runs), 5, 2, 25, 0.5, 0.95, min(float(q["mach"]) for q in sep), max(float(q["mach"]) for q in sep), min(float(q["alpha_deg"]) for q in sep))
    v = field(r, "cv", sel)                                           # the runs of the table are those of results.json
    cell("tables/regimes.csv", f"{rms(runs, 'rmse'):.6f} {rms(runs, 'rmse_nose_wing'):.6f} {len(runs)}", v["rmse"], v["regions"]["x/c below 0.10"], v["n_runs"])
    d = r["grid_error"]["nasa"]["difference"]
    line(r"grid g2 gives CD ([\d.]+) counts above and CL ([\d.]+) % below", d["g2 - g3"]["CD_counts"], -d["g2 - g3"]["CL_pct"])
    line(r"For CD this is ([\d.]+) times the mean error of the surrogate, for CL ([\d.]+) times", d["g2 - g3"]["CD"] / L("cv", "CD"), abs(d["g2 - g3"]["CL"]) / L("cv", "CL"))
    line(r"finest grid g4: CD ([\d.]+) counts above, CL ([\d.]+) % below", d["g2 - g4"]["CD_counts"], -d["g2 - g4"]["CL_pct"])
    if "share_of_designed_area" in r["envelope"]:
        line(r"It covers ([\d.]+) % of the area", 100 * r["envelope"]["share_of_designed_area"])
    m = re.search(r"corners \(Mach, alpha in degrees\) (.*?)\.\n", md, re.S)
    cell("text", re.sub(r"[()]", " ", m[1]).replace(", ", "  "), *[x for p in r["envelope"]["polygon"] for x in p])
    line(r"(\d+) networks with ([\d,]+) parameters each, (\d+) epochs, width\s+(\d+), depth (\d+)", len(r["neural_field"]["members_final"]) if isinstance(r["neural_field"]["members_final"], list) else r["neural_field"]["members_final"],
         r["neural_field"]["n_params"], r["neural_field"]["net"]["epochs"], r["neural_field"]["net"]["width"], r["neural_field"]["net"]["depth"])
    return left


def sheet(md, r, d):
    wall = marks(d)
    c, l, b = rows(d / "cases.csv"), {q["case_id"]: q for q in rows(d / "loads.csv")}, json.loads((d / "build.json").read_text())
    ex = rows(d / "excluded.csv") if (d / "excluded.csv").exists() else []
    left = []
    a = r["dataset"]["acceptance"]
    for head, h, rs in tables(md):
        if h[:2] == ["Case", "Use"] and "eason" not in " ".join(h):
            text("runs in the table", str(len(rs)), str(len(c)))
            for t, q in zip(rs, c, strict=True):
                text(head, t[0], q["case_id"])
                cell(head, t[1], float(q["design_order"] or 0) if q["split"] == "train" else float(q["test"]))
                num = lambda x: [float(x)] if x not in ("", None) else []
                for i, k in ((2, "mach"), (3, "alpha_deg"), (5, "iterations"), (6, "solver_starts")):
                    cell(head, t[i], *num(q.get(k)))
                text(head, t[4], q["status"])
                text(head, t[7], q["start_type"])
                for i, k, u in ((8, "U_it_CL", 1), (9, "U_it_CD", None), (10, "U_it_CMy", 1)):
                    w = num(q.get(k))
                    if u is None and w:                       # printed in counts or as a coefficient
                        w = [w[0] * (1e4 if numbers(t[i]) and abs(numbers(t[i])[0][0] - 1e4 * w[0]) <= numbers(t[i])[0][1] else 1)]
                    cell(head, t[i], *w)
                for i, k, u in ((11, "CL", 1), (12, "CD", 1e4), (13, "CMy", 1)):
                    cell(head, t[i], u * float(l[q["case_id"]][k]))
        elif h[0] == "Coefficient":
            for t in rs:
                k = t[0]
                s = a["U_it_share"].get(k)
                cell(head, t[1], a["U_it_absolute"][k] * (1e4 if k == "CD" else 1), *([100 * s] if s else []))
        elif h[:2] == ["Condition", "Grid"]:
            grid_table(head, rs, r)
        elif h[0] == "Column of cases.csv":
            have = set(c[0])
            told = {t[0].strip("`") for t in rs}
            text("columns", str(sorted(have ^ told)), "[]")
        elif h[0] == "File":
            for t in rs:
                text("file exists", str((d / t[0].strip("`")).exists()), "True")
        elif h[0] == "Run that separates":
            by = {q["case_id"]: q for q in c}
            text("separated runs", str([t[0] for t in rs]), str([q["case_id"] for q, w in zip(c, wall, strict=True) if w[0] >= 0.05]))
            for t in rs:
                q = by[t[0]]
                cell(head, t[1], float(q["design_order"] or 0) if q["split"] == "train" else float(q["test"]))
                cell(head, " ".join(t[2:]), float(q["mach"]), float(q["alpha_deg"]), 100 * wall[c.index(q)][0])
        elif "eason" in " ".join(h):
            text("runs left out or pending", str(len(rs)), str(len(ex)))
            for t in rs:
                q = [e for e in ex if e["case_id"] == t[0].strip("`")]
                if not q:
                    bad.append((head, t[0], "not in excluded.csv"))
                    continue
                for x in t[1:]:
                    for g, tol in numbers(x):
                        count["numbers"] += 1
                        if not any(abs(g - float(v) * u) <= tol for v in q[0].values() for u in (1, 1e4) if re.fullmatch(r"-?[\d.]+(e-?\d+)?", v or "")) and not any(str(x) in (v or "") for v in q[0].values()):
                            bad.append((head, t[0] + ": " + x[:50], "number not in the row of excluded.csv"))
        else:
            left.append((head, " | ".join(h)[:80]))

    def line(rx, *want):
        m = re.search(rx, md, re.S)
        if not m:
            bad.append(("text", rx[:60], "sentence not found"))
        else:
            cell("text", " ".join(m.groups()), *want)
    acc = r["dataset"]["accepted"]
    pl = r["dataset"]["planned"]
    line(r"- (\d+) of (\d+) design points and (\d+) of (\d+) wind-tunnel", sum(q["split"] == "train" for q in c), pl["train"], sum(q["split"] == "tunnel" for q in c), pl["tunnel"])
    text("counts", str((acc["train"], acc["tunnel"])), str((sum(q["split"] == "train" for q in c), sum(q["split"] == "tunnel" for q in c))))
    k = r["dataset"]["checks"]
    line(r"largest shift of a face centre ([\d.e+-]+) m, limit ([\d.e+-]+) m", k["largest_shift_of_a_face_centre_m"], r["dataset"]["tolerances"]["face_centre_m"])
    line(r"loads of the solver: CL ([\d.e+-]+), limit ([\d.e+-]+); CD\s+([\d.e+-]+), limit ([\d.e+-]+); CMy ([\d.e+-]+), limit\s+([\d.e-]+\d)", *[x for q in ("CL", "CD", "CMy") for x in (k["largest_load_difference"][q], r["dataset"]["tolerances"]["loads"][q])])
    line(r"isentropic stagnation value: ([-\d.]+), limit ([\d.]+\d)", k["largest_cp_minus_stagnation"], r["dataset"]["tolerances"]["cp_above_stagnation"])
    g, m = r["facts"]["grid"], r["facts"]["monitor"]
    line(r"over the last (\d+) iterations CL moves by at most ([\d.]+) %, CD by at most\s+([\d.]+) counts, CMy by at most ([\d.]+) %", m["window"], m["cl_tol_pct"], m["cd_tol_counts"], m["cm_tol_pct"])
    line(r"Below ([\d.]+) deg.*?absolute values:\s+([\d.]+) in CL and ([\d.]+) in CMy", a["low_alpha_deg"], a["low_alpha_range"]["CL"], a["low_alpha_range"]["CMy"])
    line(r"generator, ([\d,]+) cells: (\d+) faces around the section, (\d+) along the span with the tip,\s+(\d+) layers, first node ([\d.]+) micrometres above the wall, median growth ([\d.]+), far field at\s+(\d+) root", g["cells"], g["around"], g["along"], g["layers"],
         g["first_node_um"], g["growth_median"], g["far_field_root_chords"])
    line(r"angles up to (\d+) degrees, ([\d.]+) % of the", g["non_orthogonality_max_deg"], g["severe_share_pct"])
    line(r"Reynolds number ([\d.e+]+) on ([\d.]+) m, temperature (\d+) K, ratio of specific heats\s+([\d.]+\d)", r["facts"]["condition"]["re"], r["facts"]["condition"]["re_length_m"], r["facts"]["condition"]["T_inf"], r["facts"]["gas"]["gamma"])
    line(r"refer to the area ([\d.]+) square metres.*?length ([\d.]+) m about", r["facts"]["reference"]["S_ref"], r["facts"]["reference"]["c_ref"])
    text("build.json counts", str(b["accepted"]), str(acc))
    sep, rest = split(list(zip(c, wall)), lambda q: q[1][0] >= 0.05)
    tests = sorted(q["test"] for q, _ in sep if q["test"])
    line(r"In (\d+) runs the flow separates behind the leading edge", len(sep))
    line(r"In (\d+) runs the flow over the outer wing separates behind the leading edge: (\d+) design points and the tunnel tests ([\d and]+)\. A run counts if\s+the wall shear points upstream on at least (\d+) % of the upper surface between (\d+) and (\d+) % chord and between ([\d.]+) and ([\d.]+) of the semispan",
         len(sep), len(sep) - len(tests), *map(float, tests), 5, 2, 25, 0.5, 0.95)
    at = {q["case_id"]: w[0] >= 0.05 for q, w in zip(c, wall, strict=True)}
    given = [at[q["start_from"]] for q, _ in sep]
    text("start of the separated tests", str([at[q["start_from"]] for q, _ in sep if q["test"]]), str([True] * len(tests)))
    line(r"from one start \(`start_from`\):\s+(\d+) of them, the tunnel tests ([\d and]+) included, from a run that is separated itself, the other (\d+) from one that is not\.", sum(given), *map(float, tests), len(given) - sum(given))
    low = sorted({w[1] for _, w in rest})
    line(r"laminar over about the first ([\d. to]+) % of\s+the chord: there the skin friction has a minimum and rises behind it, in all (\d+) runs", *(100 * v for v in ({low[0], low[-1]} if len(low) > 1 else low)), len(rest))
    for q, w, m in zip(c, wall, rows(d / "regimes.csv"), strict=True):
        text("regimes.csv", " ".join((m["case_id"], m["mach"], m["alpha_deg"], m["separated"])), " ".join((q["case_id"], q["mach"], q["alpha_deg"], str(int(w[0] >= 0.05)))))
        cell("regimes.csv " + q["case_id"], m["reversed_share"] + " " + m["friction_minimum_x_c"], w[0], *([w[1]] if w[0] < 0.05 else []))
    return left


def loose(md, r, d):
    """Numbers of the running text (no tables, no code marks): those with no equal value anywhere in results.json, for a look by eye."""
    vals = []

    def walk(o):
        if isinstance(o, dict):
            [walk(v) for v in o.values()]
            vals.append(len(o))
        elif isinstance(o, list):
            [walk(v) for v in o]
            vals.append(len(o))
        elif isinstance(o, (int, float)) and not isinstance(o, bool):
            vals.append(o)
    walk(r)
    b = json.loads((d / "build.json").read_text())
    walk(b)
    t = " ".join(x for x in md.split("\n") if not x.startswith("|"))
    miss = [g for g, tol in numbers(t) if not any(abs(abs(g) - abs(v) * u) <= tol for v in vals for u in (1, 100, 1e4, 1e6, 1e-6))]
    print("    numbers in the text without any equal value in results.json or build.json:", miss)


if __name__ == "__main__":
    out, d = (Path(x).expanduser() for x in sys.argv[1:3])
    r = json.loads((out / "results.json").read_text())
    for name, f, a in (("model card", card, ((out / "MODEL_CARD.md").read_text(), r, rows(out / "tables/regimes.csv"))), ("datasheet", sheet, ((d / "README.md").read_text(), r, d))):
        count.update(cells=0, numbers=0)
        bad.clear()
        left = f(*a)
        print(f"{name}: {count['cells']} cells with {count['numbers']} numbers compared, {len(bad)} do not agree; tables without a mapping: {left}")
        for x in bad[:25]:
            print("   ", x)
        loose(a[0], r, d)

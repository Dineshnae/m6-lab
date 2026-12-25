"""Three more checks on machine 1 (independent check of surrogate/m6), all in ~/m6/runs/verify_sur_m6.

    python verify_m6_extra.py positive      the leak test itself: a marked row that IS labelled train must change the fitted models
    python verify_m6_extra.py codechange    networks and stored test scores after a change of the network code and of the shock metric
    python verify_m6_extra.py croissant DIR croissant.json against the files: hashes, sizes, columns, row counts
"""
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

import verify_m6_chain as C


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def positive():
    src, out = C.V / "ds_marked", C.V / "ds_positive"
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(src, out)
    c, cols = C.rows(src / "cases.csv")
    c[0]["split"] = "train"
    c[0]["design_order"] = "41"
    C.write(out / "cases.csv", cols, c)
    shutil.rmtree(C.V / "chain/positive", ignore_errors=True)
    cfg = C.config("positive", "ds_positive", models=["nearest", "linear", "podgp"])
    p = subprocess.run(C.command(cfg, "--procs", "1"), env=C.ENV, capture_output=True, text=True)
    print("exit", p.returncode, "| last lines:", (p.stdout + p.stderr).strip().splitlines()[-3:])
    a, b = C.V / "chain/control/work", C.V / "chain/positive/work"
    names = [str(f.relative_to(a)) for f in sorted([*(a / "models").rglob("*.npz"), *(a / "units").rglob("*.npz")]) if not re.search("nfield|/idw|/tps", str(f))]
    same = [n for n in names if (b / n).exists() and sha(a / n) == sha(b / n)]
    print("files of the control:", len(names), "| present in the positive run:", sum((b / n).exists() for n in names), "| of these still identical:", len(same), same[:4])


def codechange(what="both"):          # what: network, metric or both
    code = C.V / "code_b"
    shutil.rmtree(code, ignore_errors=True)
    shutil.copytree(C.CODE, code)
    f = code / "src/m6sur/nfield.py"
    t = f.read_text()
    n = len(re.findall(r"\.normal\(", t))
    act = re.findall(r"(torch\.nn\.\w+LU|torch\.\w+lu|F\.\w+lu|nn\.\w+LU|np\.tanh|torch\.sin|gelu|silu|relu)", t)
    print("network code: activation names found:", sorted(set(act)), "| random starts:", n)
    new = t
    for a, b in (("silu", "relu"), ("SiLU", "ReLU"), ("gelu", "relu"), ("GELU", "ReLU")):
        new = new.replace(a, b)
    if what != "metric":
        f.write_text(new)
    g = code / "src/m6sur/metrics.py"
    u = g.read_text()
    m = re.search(r"^SLOPE_MIN, RISE_MIN, MATCH_TOL = 3\.0, 0\.1, 0\.10$", u, re.M)
    print("metric constant:", m and m[0])
    if m and what != "network":
        g.write_text(u.replace(m[0], m[0].replace("0.10", "0.05"), 1))
    print("changed:", new != t, "|", bool(m))
    for step, src in (("open", "chain/open"),):
        home = C.V / "chain/codechange"
        shutil.rmtree(home, ignore_errors=True)
        shutil.copytree(C.V / src, home, copy_function=shutil.copy2)
        cfg = C.config("codechange", "ds_open")
        w = home / "work"
        before = {str(p.relative_to(w)): (sha(p), p.stat().st_mtime_ns) for p in w.rglob("*") if p.is_file()}
        t0 = time.time()
        env = {**C.ENV, "PYTHONPATH": str(code / "src")}
        p = subprocess.run([sys.executable, str(code / "surrogate/m6/pipeline.py"), str(cfg), "--procs", "1"], env=env, capture_output=True, text=True)
        print(f"exit {p.returncode} after {time.time() - t0:.1f} s")
        print("\n".join("   " + s for s in (p.stdout + p.stderr).strip().splitlines()[-25:]))
        after = {str(p.relative_to(w)): (sha(p), p.stat().st_mtime_ns) for p in w.rglob("*") if p.is_file()}
        nets = [k for k in before if k.startswith("nf/") and k.endswith("weights.npz")]
        print("networks:", len(nets), "| trained again:", sum(after[k][1] != before[k][1] for k in nets), "| other files changed:",
              [k for k in after if before.get(k, ("",))[0] != after[k][0]][:12])
        a, b = (json.loads((C.V / x / "out/results.json").read_text()) for x in (src, "chain/codechange"))
        s = a["selection"]["selected"]
        for name, r in (("before", a), ("after", b)):
            print(name, "missed shock counts", r["metrics"].get("missed_shock_pct"), "% | shock score podgp: cv", round(r["cv"]["models"]["podgp"]["field"]["all"]["shock_score_pct"], 3),
                  "tunnel role", round(r["test"]["tunnel"]["models"]["podgp"]["field"]["all"]["shock_score_pct"], 3),
                  "hidden role", round(r["test"]["hidden"]["models"]["podgp"]["field"]["all"]["shock_score_pct"], 3), "| code", r["code_sha256"][:8],
                  "| openings", [(o["set"], o["code_sha256"][:8]) for o in r["lock"]["openings"]], "| lock models", [m["code_sha256"][:8] for m in r["lock"]["models"]])
        card = (home / "out/MODEL_CARD.md").read_text()
        print("words in the card on changed code:", re.findall(r"[^.\n]*(?:code (?:has )?changed|other code|different code)[^.\n]*", card)[:3])


def edge():
    """The published group 'outside the hull' of the stand-in hidden set: does its shock score belong to one run only?"""
    h, r = C.V / "standin_hidden", json.loads((C.V / "chain/open/out/results.json").read_text())
    sec, _ = C.rows(h / "scores/sections.csv")
    run, _ = C.rows(h / "scores/runs.csv")
    for m in ("podgp", "nfield"):
        per = {}
        for q in sec:
            if q["model"] == m and q["region"] == "edge":
                p = per.setdefault(q["case_id"], [0, 0.0, 0, 0])
                p[0] += int(q["n_ref"])
                p[1] += float(q["score_sum"])
                p[2] += int(q["n_missed"])
                p[3] += int(q["n_false"])
        e = r["test"]["hidden"]["models"][m]["field"]["edge"]
        print(m, "published for the 2 outside runs: score", round(e["shock_score_pct"], 4), "missed", e["n_missed"], "false", e["n_false"], "of", e["n_ref"],
              "| single runs (reference shocks, score, missed, false):", [(p[0], round(100 * p[1] / p[0], 4) if p[0] else None, p[2], p[3]) for p in per.values()])
    print("published keys of the hidden part:", sorted(r["test"]["hidden"]["models"]["podgp"]), sorted(r["curve"]["hidden"]["podgp"][0]))


def midnet():
    """Stop a network in the middle (time limit, as in a queue job) and go on, several times: same weights as without a stop?"""
    home = C.V / "midnet"
    shutil.rmtree(home, ignore_errors=True)
    hashes = {}
    for name, limit in (("whole", None), ("stopped", 6.0)):
        d = home / name
        d.mkdir(parents=True)
        (d / "config.json").write_text(json.dumps({"dataset": str(C.V / "chain/open/work/view"), "out": str(d), "folds": [0], "seeds": [0], "net": {**C.NET, "epochs": 1500}}))
        calls = 0
        while calls < 25:
            p = subprocess.run([sys.executable, "-m", "m6sur.train_nf", str(d / "config.json"), *([] if limit is None else ["--max-seconds", str(limit)])], env=C.ENV, capture_output=True, text=True)
            calls += 1
            last = [x for x in (p.stdout + p.stderr).splitlines() if "epochs" in x or "resumed" in x][-1:]
            print("  ", name, "call", calls, "exit", p.returncode, last)
            if p.returncode != 3:
                break
        w = [f for f in d.rglob("*.npz")]
        hashes[name] = {str(f.relative_to(d)): sha(f) for f in w}
        arrays = [np.load(f) for f in w]
        hashes[name + "_a"] = [{k: a[k] for k in a.files} for a in arrays]
    print("same files:", set(hashes["whole"]) == set(hashes["stopped"]), "| byte-identical:", hashes["whole"] == hashes["stopped"], list(hashes["whole"]))
    print("largest difference of a weight:", max(float(np.max(np.abs(a[k] - b[k]))) for a, b in zip(hashes["whole_a"], hashes["stopped_a"]) for k in a if a[k].dtype.kind == "f"))


def croissant(folder):
    d = Path(folder).expanduser()
    j = json.loads((d / "croissant.json").read_text())
    bad = []
    files = {}
    for x in j["distribution"]:
        name = x.get("contentUrl", x.get("name"))
        p = d / name
        files[x["@id"]] = p
        ok = p.exists() and x.get("sha256") == sha(p)
        size = re.match(r"\d+", str(x.get("contentSize", "")))
        ok_size = bool(size) and int(size[0]) == p.stat().st_size
        if not ok or not ok_size:
            bad.append((name, "hash" if not ok else "size", x.get("contentSize"), p.stat().st_size if p.exists() else None))
    left = sorted(p.name for p in d.iterdir() if p.is_file() and p not in files.values())
    print(d.parent.name, "| files described:", len(files), "| hash or size wrong:", bad, "| files not described:", left)
    for rs in j["recordSet"]:
        cols = {}
        for f in rs["field"]:
            s = f["source"]
            fo = s.get("fileObject", {}).get("@id")
            cols.setdefault(fo, []).append((s.get("extract", {}).get("column"), f.get("dataType"), f["name"]))
        for fo, cc in cols.items():
            if fo in files and files[fo].suffix == ".csv":
                r, h = C.rows(files[fo])
                named = [c for c, *_ in cc]
                wrong = []
                for c, t, _ in cc:
                    for v in (q[c] for q in r if c in q and q[c] != ""):
                        try:
                            {"sc:Integer": int, "sc:Float": float, "cr:Int64": int, "cr:Float64": float}.get(t, str)(v)
                        except ValueError:
                            wrong.append((c, t, v))
                            break
                print("  ", rs["name"], files[fo].name, "rows", len(r), "| columns not described:", sorted(set(h) - set(named)), "| described but absent:", sorted(set(named) - set(h)), "| type wrong:", wrong)
            else:
                print("  ", rs["name"], fo, [c for c, *_ in cc][:6])
    for k in ("name", "license", "creator", "conformsTo", "version", "datePublished", "citeAs", "url"):
        print("   ", k, "=", str(j.get(k))[:110])
    print("    rai keys:", [k for k in j if k.startswith("rai")])


if __name__ == "__main__":
    {"positive": positive, "codechange": codechange, "croissant": croissant, "edge": edge, "midnet": midnet}[sys.argv[1]](*sys.argv[2:])

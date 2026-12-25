#!/usr/bin/env python3
"""Remakes report/validation/ and report/VALIDATION_REPORT.md from everything that exists now.

    python analysis/validation/run.py                          normal run in the repository
    python analysis/validation/run.py --root X --out Y --report Z --set cases=... --development "label"
                                                               trial on other data; --development labels every output
                                                               and needs --out and --report

Missing inputs never stop the run: the targets that need them get the status "not evaluated" with the reason.
The run stops only if the plan file changed, or if the report would hold a typed number, an unresolved placeholder or a
claim the project does not make. Needs numpy, pandas, matplotlib and m6lab (python -m pip install -e . in the repository).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if (HERE.parents[1] / "src" / "m6lab").exists():
    sys.path.insert(1, str(HERE.parents[1] / "src"))

from m6lab import io  # noqa: E402

from m6val import fields, figures, inputs, report, results, tables  # noqa: E402


def options(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--root", default=str(HERE.parents[1]), help="repository root (default: the one this file is in)")
    a.add_argument("--config", default=str(HERE / "config.json"))
    a.add_argument("--comments", default=str(HERE / "comments.json"), help="the comments of the author")
    a.add_argument("--template", default=str(HERE / "report_template.md"))
    a.add_argument("--out", help="output folder (default: <root>/report/validation)")
    a.add_argument("--report", help="report file (default: <root>/report/VALIDATION_REPORT.md)")
    a.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="replace an entry of the config, e.g. --set cases=~/x/cases,~/y/cases")
    a.add_argument("--development", metavar="LABEL", help="trial on development data: every output carries this label, "
                   "and records that are not in the case table are used if they have converged")
    a.add_argument("--no-figures", action="store_true")
    return a.parse_args(argv)


def load_config(path, changes):
    cfg = io.read_json(path)
    for c in changes:
        k, _, v = c.partition("=")
        old = cfg.get(k)
        cfg[k] = [x for x in v.split(",") if x] if isinstance(old, list) else v
    return cfg


def no_hidden(inp, text):
    """Stops the run if an id of a hidden case would get into an output. The message does not name it."""
    if any(h in text for h in inp.hidden):
        raise SystemExit("stopped: the output would name a hidden case. Look at the inputs for a text that quotes one.")


def main(argv=None):
    a = options(argv)
    t0 = time.time()
    root = Path(a.root).expanduser().resolve()
    if a.development and not (a.out and a.report):
        raise SystemExit("a trial on development data needs --out and --report, so that it cannot replace the real report")
    out = Path(a.out).expanduser() if a.out else root / "report" / "validation"
    rep = Path(a.report).expanduser() if a.report else root / "report" / "VALIDATION_REPORT.md"
    cfg = load_config(a.config, a.set)
    inp = inputs.Inputs(root, cfg, development=a.development)
    print(f"{len(inp.cases)} records read, {sum(c.counted for c in inp.cases)} counted; tunnel: {inp.exp_label} {inp.exp_file}", flush=True)
    J, mem = results.compute(inp)
    no_hidden(inp, json.dumps(J, default=str))                 # before any file is written
    out.mkdir(parents=True, exist_ok=True)
    home = str(Path.home())                                    # the name of the home folder does not belong in an output
    tidy = lambda v: [tidy(x) for x in v] if isinstance(v, list) else v.replace(home, "~") if isinstance(v, str) else v
    J["config"] = {k: tidy(v) for k, v in cfg.items() if not k.startswith("_")}
    J["figures"] = [] if a.no_figures else figures.draw_all(J, mem, out / "figures", rel=Path(os.path.relpath(out / "figures", rep.parent)).as_posix(), dev=a.development)
    if a.no_figures:
        J["figures"] = [dict(name=n, title=t, skipped="figures switched off") for n, t, _ in figures.FIGURES]
    # The JSON file is the single source: the tables, the report and the app read it back from disk.
    tmp = out / "validation.json.tmp"
    io.write_json(tmp, J)
    J = json.loads(tmp.read_text(encoding="utf-8"))
    if lost := fields.undocumented(J):
        raise SystemExit(f"stopped: numbers without a unit and a definition in m6val/fields.py: {', '.join(lost[:12])}")
    tables.write_all(J, out / "tables")
    for name, df in (("anchor_taps", mem["anchor_taps"]), ("tests_taps", mem["tests_taps"])):
        p = out / "tables" / f"{name}.csv"
        if df is not None:
            df.to_csv(p, index=False, float_format="%.6g", lineterminator="\n")
        elif p.exists():
            p.unlink()
    comments = io.read_json(a.comments) if Path(a.comments).exists() else {}
    template = Path(a.template).read_text(encoding="utf-8")
    text = report.generate(J, template, comments)
    no_hidden(inp, tmp.read_text(encoding="utf-8") + text)
    tmp.replace(out / "validation.json")
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(text, encoding="utf-8", newline="\n")
    for t in J["targets"]:
        text_ = "" if t["value"] is None else tables.result_text(t) + "  "
        print(f"{t['id']}  {t['status']:<18} {text_}{t['reason'] or ''}")
    left = report.open_comments(comments, template)
    for f in J["figures"]:
        if f.get("skipped"):
            print(f"figure {f['name']}: not drawn, {f['skipped']}")
    for x in inp.problems:
        print(f"note: {x}")
    print(f"questions without an answer: {', '.join(left) or 'none'}")
    print(f"wrote {rep}, {out / 'validation.json'}, tables and figures in {time.time() - t0:.0f} s")
    return J


if __name__ == "__main__":
    main()

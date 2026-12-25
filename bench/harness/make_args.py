#!/usr/bin/env python3
"""Writes the args object for run_trials.workflow.js.

  make_args.py --task <task> --models haiku,sonnet,opus,fable --first 1 --count 3 [--effort max] [--out args.json]

The model name in the trial id comes from NAMES. Every trial names its model and its reasoning effort, so nothing is inherited
from the session; all models of a table get the same effort. --workflow writes a copy of run_trials.workflow.js that holds the trials,
to be started by its path: the prompts then do not pass through the session of the agent that starts the trials.
"""
import argparse
import json
import re
import sys
from pathlib import Path

NAMES = {"haiku": "haiku-5.5", "sonnet": "sonnet-5.6", "opus": "opus-5.6", "fable": "fable-5.2"}
HERE = Path(__file__).resolve().parent


def limit_text(s):
    h, m = divmod(round(s / 60), 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x)


def build(task_dir, models, first, count, effort):
    h = json.loads((task_dir / "harness.json").read_text(encoding="utf-8"))
    text = re.sub(r"<!--.*?-->\s*", "", (task_dir / "instruction.md").read_text(encoding="utf-8"), flags=re.S)
    template = (HERE / "AGENT_PROMPT.md").read_text(encoding="utf-8")
    task = "selftest" if task_dir.name == "selftest_task" else task_dir.name
    trials = []
    for k in range(first, first + count):
        for m in models:
            tid = f"{task}__{NAMES[m]}__{k:02d}"
            p = template.replace("{{TRIAL_ID}}", tid).replace("{{TIME_LIMIT}}", limit_text(h["time_limit_s"]))
            trials.append({"id": tid, "model": m, "effort": effort, "prompt": p.replace("{{INSTRUCTION}}", text.strip())})
    return {"trials": trials}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", required=True, help="task name, or 'selftest'")
    ap.add_argument("--models", default="haiku,sonnet,opus,fable")
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--effort", default="max", choices=("low", "medium", "high", "xhigh", "max"))
    ap.add_argument("--out")
    ap.add_argument("--workflow")
    a = ap.parse_args()
    d = HERE / "selftest_task" if a.task == "selftest" else HERE.parent / "tasks" / a.task
    args = build(d, a.models.split(","), a.first, a.count, a.effort)
    text = json.dumps(args, ensure_ascii=False, indent=1)
    if a.workflow:
        js = (HERE / "run_trials.workflow.js").read_text(encoding="utf-8")
        head, body = js.split("\n}\n", 1)                        # the meta block must come first
        assert head.startswith("export const meta") and body.count("args.trials") == 2
        js = head + "\n}\n\nconst TRIALS = " + json.dumps(args["trials"], indent=1) + "\n" + body.replace("args.trials", "TRIALS")
        Path(a.workflow).write_text(js, encoding="utf-8", newline="\n")
        return print(a.workflow, len(args["trials"]), "trials:", " ".join(x["id"] for x in args["trials"]))
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    sys.exit(main())

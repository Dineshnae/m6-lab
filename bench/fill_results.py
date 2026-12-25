#!/usr/bin/env python3
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Writes the results table of bench/README.md from bench/results/results.json, which bench/harness/aggregate.py makes. Under this table and under the one
of bench/results/results.md it writes what the numbers say about the models, and what a tested agent sees besides its task.

  python3 bench/fill_results.py [--results <results.json>] [--readme <README.md>]

In the README it replaces the text between the two results markers and nothing else. results.md, in the folder of results.json, is written anew by every
aggregate.py; so run this script after it. A task without a trial stays "pending". One run is shown as one run, never as a rate. Trials that do not count are
shown with their number. Counts that stand in the README and in a task card must be the same in both, else the script stops. Python standard library only.
"""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS = ("transonic-wing-cfd", "cfd-result-audit")
BEGIN, END = "<!-- results:begin -->", "<!-- results:end -->"
ADDED = "<!-- below this line: bench/fill_results.py -->"
SEES = ("**What an agent sees besides its task.** It runs as a subagent of Claude Code. So it also gets the index of the memory that Claude Code keeps for this project, a few "
        "lines on what the project is, which machines it uses and how its author likes to work, the list of the session's tools, of which it may use one, and general texts of the "
        "session. The wing trial of Claude Haiku 5.5 also got two short chat messages of the author, which had nothing to do with the task. None of this holds a reference value or a hidden condition.\n\n"
        "**Two of the tested models also built the tasks.** Claude Opus 5.6 and Claude Fable 5.2 wrote briefs, graders and reference solutions under the direction of the author. A trial "
        "starts in a new context, so it knows of that work only what the paragraph above names. One of the two solved the wing task, the other did not.")


def two(v):
    """Two decimals. Below 1 it never reads 1.00: 0.9991 is written as 0.999."""
    return f"{int(1000 * v) / 1000:.3f}" if 0.995 <= v < 1 else f"{v:.2f}"


def model(m):
    family, _, version = m.partition("-")
    return f"Claude {family.capitalize()} {version}" if family in ("haiku", "sonnet", "opus", "fable") else m


def line(r):
    n, k = r["valid"], r["solved"]
    solved, reward, wall = "no valid trial", "-", "-"
    if n:
        lo, hi = r["interval95"]
        solved = f"{k} of {n}, " + ("one run" if n == 1 else f"interval {100 * lo:.0f} to {100 * hi:.0f} %")
        reward = two(r["reward_mean"]) + ("" if n == 1 else f" ({two(r['reward_min'])} to {two(r['reward_max'])})")
        wall = f"{r['wall_s_mean'] / 60:.0f} min"
    out = ", ".join(f"{r[s]} {s}" for s in ("void", "error", "unaudited", "discarded") if r.get(s)) or "none"
    dates = " to ".join(sorted({d for d in (r["first_date"], r["last_date"]) if d})) or "-"
    return f"| {r['task']} | {model(r['model'])} | {solved} | {reward} | {wall} | {out} | {dates} |"


# Seen in the transcripts, beyond the score. Stands only while exactly these models have solved the task and the others have not.
SEEN = {"transonic-wing-cfd": ({"opus-5.6", "sonnet-5.6"}, "What decided it was the friction at the wall. The two that solved it compared the friction that the solver writes with the velocity in the first cell, saw that it was "
                               "far too low and changed the gradient formula. The other two handed in the wrong friction and missed nothing else. The two that solved it also wrote a second flow solver of their own in C++ "
                               "during the trial. It helped them to choose their final values; the grader does not reward it.")}
SAME = (r"textbook formula passes for (\d+) of our (\d+) right answers",)      # counts that stand in the README and in a card


def guard(readme):
    """Stops when a count of the README differs from the one in the task cards, or when the number of tasks in its first lines is not that of its table."""
    cards = " ".join((HERE / f"tasks/{t}/README.md").read_text(encoding="utf-8") for t in TASKS)
    for pattern in SAME:
        here, there = (set(re.findall(pattern, re.sub(r"\s+", " ", t))) for t in (readme, cards))
        if len(here) != 1 or here != there:
            raise SystemExit(f"README and cards do not say the same for '{pattern}': {sorted(here)} and {sorted(there)}")
    if f"\n{('No', 'One', 'Two', 'Three', 'Four')[len(TASKS)]} graded tasks " not in readme:
        raise SystemExit(f"the first lines of the README must speak of {len(TASKS)} graded tasks")


def words(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def meaning(rows, card):
    """What the counts say about the models, task by task. Only counted trials."""
    out = []
    for t in dict.fromkeys(r["task"] for r in rows if r["valid"]):
        r = [q for q in rows if q["task"] == t and q["valid"]]
        always, never = ([model(q["model"]) for q in r if q["solved"] == n * q["valid"]] for n in (1, 0))
        some = [model(q["model"]) for q in r if 0 < q["solved"] < q["valid"]]
        once, (low, high) = all(q["valid"] == 1 for q in r), r[0]["interval95"]
        rate = f" Each model had one run, and one run excludes almost nothing: the exact 95 % interval of the true rate is {100 * low:.3g} to {100 * high:.3g} %." if once else ""
        if len(r) == 1:
            text = "one model was run, so there is nothing to compare."
        elif len(always) == len(r):
            text = f"{'both' if len(r) == 2 else f'all {len(r)}'} models solved it{'' if once else ' in every run'}. So it does not tell them apart, and it says nothing about harder work. " \
                   f"It can still show when a model, a prompt or a harness gets worse.{rate}"
        elif len(never) == len(r):
            text = f"{'neither' if len(r) == 2 else 'none'} of the {len(r)} models solved it. So `solved` does not tell them apart. The mean reward shows how far each of them came.{rate}"
        elif once:
            text = f"{words(always)} solved it, {words(never)} did not. With one run each the difference can be chance."
        else:
            text = "; ".join(f"{words(n)} solved it {how}" for n, how in ((always, "in every run"), (some, "in some runs"), (never, "in no run")) if n) + "."
        if t in SEEN and {q["model"] for q in r if q["solved"]} == SEEN[t][0] and len(r) == 4:
            text += " " + SEEN[t][1]
        out.append(f"- {t}: {text}")
    end = [f"What a pass shows in each task, and what it does not: [What a pass shows]({card}#what-a-pass-shows)."]
    return ["**What these results say.**", "", *out, "", *end] if out else end


def first_grading(res, folder, card):
    """The wing task was graded twice: its bands were set again after the first four trials. Both results are shown. Empty while the first is the only one."""
    old = {f.name.split(".reward")[0]: json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.reward.json"))}
    now = {t["model"]: t["reward"] for t in res["trials"] if t["task"] == "transonic-wing-cfd" and t["status"] in ("valid", "unaudited")} if res else {}
    if not old or all(now.get(m) == r for m, r in old.items()):
        return []
    won = [model(m) for m, r in old.items() if r["solved"]]
    out = [f"**The wing task was graded twice. With the first bands {words(won) if won else 'no model'} solved it.** The bands were set again after these four trials: two of the four models had made a choice that the "
           "brief covers and that we had not tested ourselves. We ran that choice, and the same rule gave the bands of today. No number of a model went into them. But our new runs repeat the set-ups of these two models, so "
           f"both had to pass afterwards. That corrects a fault of the task; it is not an independent test of the two, only a new trial would be. Reason and rule: [the card]({card}#verification).", "",
           "| Model | First bands: reward | solved | Bands of today: reward | grader says solved |", "|---|---:|---:|---:|---:|"]
    return out + [f"| {model(m)} | {two(r['reward'])} | {r['solved']:.0f} | {two(now[m]['reward'])} | {now[m]['solved']:.0f} |" for m, r in old.items() if m in now]


def block(res, first=()):
    rows = res["table"] if res else []
    if not rows:
        return "*Pending.* No model has been scored yet. `bench/fill_results.py` writes this table from the harness results."
    out = ["| Task | Model | Solved (95 % interval) | Mean reward (range) | Mean time | Not counted | Dates |", "|---|---|---|---|---|---|---|"]
    out += [line(r) for t in (*TASKS, *sorted({r["task"] for r in rows} - set(TASKS))) for r in rows if r["task"] == t]
    out += [f"| {t} | *pending* | | | | | |" for t in TASKS if t not in {r["task"] for r in rows}]
    out += ["", f"Harness: {res['harness']}. This is not Harbor's own `claude-code` agent. Not counted: void (the agent used another tool than the one allowed), "
            "error (a fault of the machine), unaudited (the transcript is not checked yet, or its commands have not been read yet to confirm that a claimed simulation took place), discarded (by us, with the reason). All trials: [results/results.md](results/results.md)."]
    out += [f"Warning for {r['task']} with {model(r['model'])}: {w}." for r in rows for w in r["warnings"]]
    ai = [r for r in rows if r.get("read_by_ai")]
    if ai:
        who = sorted({n for r in ai for n in r["readers"]})
        out += ["", f"Solved runs of {words(sorted({r['task'] for r in ai}))} count only after somebody has read their commands and confirmed that the solver runs took place. "
                f"{words(who)} has read those of {words([model(r['model']) for r in ai])}. It also built the task{', and one of these trials is its own' if set(who) & {model(r['model']) for r in ai} else ''}. A person has not read them yet. The automatic check of the computing time confirms both."]
    return "\n".join([*out, "", *meaning(rows, ""), *(["", *first] if first else []), "", SEES])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=HERE / "results/results.json")
    ap.add_argument("--readme", type=Path, default=HERE / "README.md")
    a = ap.parse_args()
    res = json.loads(a.results.read_text(encoding="utf-8")) if a.results.is_file() else None
    text = a.readme.read_text(encoding="utf-8")
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise SystemExit(f"{a.readme} must hold the two results markers once each")
    guard(text)
    first = [first_grading(res, a.results.parent / "first_bands", f"{p}tasks/transonic-wing-cfd/README.md") for p in ("", "../")]
    new = re.sub(f"{BEGIN}.*{END}", lambda _: f"{BEGIN}\n{block(res, first[0])}\n{END}", text, flags=re.S)
    with open(a.readme, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    md = a.results.with_name("results.md")
    if res and res["table"] and md.is_file():
        old = md.read_text(encoding="utf-8").split(ADDED)[0].rstrip("\n")
        with open(md, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join([old, "", ADDED, "", *meaning(res["table"], "../README.md"), *(["", *first[1]] if first[1] else []), "", SEES]) + "\n")
    print(block(res, first[0]))


if __name__ == "__main__":
    main()

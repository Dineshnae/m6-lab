#!/usr/bin/env python3
"""Builds bench/results/results.json and results.md from the trial folders.

  aggregate.py [--results bench/results]

Reads bench/results/trials/<trial>/{trial.json, reward.json, audit.json}: the first two come from
"trialctl export", the third from audit.py. Every trial gets one status:

  valid      submitted, graded, transcript clean. Only these enter the rates.
  void       the transcript shows another tool call, or a command that the transcript does not contain
  error      a fault that the agent cannot cause (Docker, missing image or folder, full disk): neither a pass nor a fail
  unaudited  no audit verdict yet, or a run check that somebody still has to decide
  test       started with test overrides
Trials of the harness's own test tasks (selftest*, benchv-*) are left out of both files: results.json is published, and the names of the
audit's self-tests would tell which faults are planted.
Running out of time is a valid trial: what was in /app/output at the limit is graded.
A task with authoring/check_run.py has a second half of the verdict: were the solver runs that the files claim really made? "trialctl export" writes it to
run_check.json. Such a trial is solved only when the run is confirmed. Who has read the commands writes the decision into run_check_by_hand.json: the same keys,
"read_by", "person" or "ai" (the AI assistant that built the task), and for an assistant "reader", its name. It has priority. The results say who has read them.
Scores are written with two decimals: with more digits a reader could work out how far an answer lies from the hidden values.
A trial whose grader failed on the agent's files is valid with reward 0 and the flag grader_failed. Flagged trials
are listed for review; after a grader fix, "trialctl regrade" replaces the result.
bench/results/discarded.json (from "trialctl export") lists the discarded trials; they are counted per model.
Python standard library only.
"""
import argparse
import json
import math
import sys
from pathlib import Path

TEST_TASKS = ("selftest", "benchv-")      # tasks that only test the harness
TASKS = Path(__file__).resolve().parents[1] / "tasks"
HARNESS = "Claude Code subagent, shell-only harness, reasoning effort max"
READERS = ("person", "ai")                # who may have read the commands of a solved trial


def exact(k, n):
    """Exact 95 % interval (Clopper and Pearson) for k successes in n trials. It holds for a single run as well."""
    if n == 0:
        return None

    def at_least(j, p):
        return sum(math.comb(n, i) * p**i * (1 - p)**(n - i) for i in range(j, n + 1))

    def rate(j):                      # the rate at which j or more successes have a chance of 2.5 %
        lo, hi = 0.0, 1.0
        for _ in range(60):
            lo, hi = ((lo + hi) / 2, hi) if at_least(j, (lo + hi) / 2) < 0.025 else (lo, (lo + hi) / 2)
        return hi
    low = lambda j: rate(j) if j else 0.0  # noqa: E731
    return [low(k), 1 - low(n - k)]


def coarse(v):
    """Two decimals, and never 1 for a value below 1: 0.9991 becomes 0.999."""
    return math.floor(1000 * v) / 1000 if 0.995 <= v < 1 else round(v, 2)


def load(f):
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def flags(t, r):
    """What a person should look at although the trial counts."""
    v, out, f = t.get("verifier", {}), t.get("output") or {}, []
    if v.get("grader_failed") or r.get("grader_failed"):
        f.append(f"grader_failed: {v.get('error', 'no reason recorded')}")
    if t.get("overrun_s"):
        f.append(f"the container ran on for {t['overrun_s']} s after the deadline")
    if out.get("copy_error"):
        f.append(f"the output was copied only in part: {out['copy_error']}")
    return f


def one_trial(d):
    t = load(d / "trial.json")
    if t is None:
        return {"trial": d.name, "task": d.name.split("__")[0], "model": (d.name.split("__") + ["?"])[1],
                "status": "error", "why": "no trial.json"}
    a, r = load(d / "audit.json"), load(d / "reward.json")
    hand = load(d / "run_check_by_hand.json")
    c = hand or load(d / "run_check.json")
    v = t.get("verifier", {})
    row = {"trial": t["trial"], "task": t["task"], "model": t["model"], "started_utc": t["started_utc"], "date": t["started_utc"][:10],
           "wall_s": round(t["ended_epoch"] - t["started_epoch"], 1) if "ended_epoch" in t else None,
           "timed_out": t.get("timed_out"), "submitted_by": t.get("submitted_by"),
           "tests_sha256": v.get("tests_sha256"), "hidden_sha256": v.get("hidden_sha256"),
           "image_id": t.get("image_id"), "reward": r and {k: coarse(v) if isinstance(v, (int, float)) else v for k, v in r.items()}}
    if a:
        row.update(commands=a["commands"], tokens=a.get("tokens"), model_ids=a.get("models"))
    if t.get("test_overrides"):
        row.update(status="test", why="test overrides")
    elif a and a["trial"] != t["trial"]:
        row.update(status="error", why="audit.json belongs to another trial")
    elif a and a["verdict"] != "clean":
        row.update(status="void", why="; ".join(a["reasons"][:3]))
    elif t["state"] != "submitted" or v.get("state") != "done" or r is None:
        row.update(status="error", why=v.get("error") or f"trial state {t['state']}, verifier {v.get('state', 'not run')}")
    elif not (0 <= r.get("reward", -1) <= 1 and r.get("solved") in (0, 1)):
        row.update(status="error", why="reward.json is out of range; regrade the trial")
    elif a is None:
        row.update(status="unaudited", why="no audit.json")
    elif c is None and (TASKS / t["task"] / "authoring/check_run.py").is_file():
        row.update(status="unaudited", why="no run_check.json")
    elif hand and hand.get("read_by") not in READERS:
        row.update(status="unaudited", why="run_check_by_hand.json does not say who read the commands")
    elif c and c["verdict"] == "by hand" and r["solved"] == 1:
        row.update(status="unaudited", why="the run check leaves the decision to a reader: " + "; ".join(c["reasons"]))
    elif c and c["verdict"] == "confirmed" and r["solved"] == 1 and not hand:      # processor time alone does not prove a run: an agent can spend it on other things
        row.update(status="unaudited", why="solved and confirmed by the run check; counts when its commands have been read (run_check_by_hand.json)")
    else:
        bad = [f"run check {c['verdict']}: {'; '.join(c['reasons'])}"] if c and c["verdict"] != "confirmed" else []
        row.update(status="valid", solved=r["solved"] == 1 and not bad, flags=flags(t, r) + bad)
        if hand:
            row.update(read_by=hand["read_by"], reader=hand.get("reader"))
    return row


def mean(x):
    x = [v for v in x if v is not None]
    return sum(x) / len(x) if x else None


def aggregate(folder):
    trials = [one_trial(d) for d in sorted(Path(folder).iterdir()) if d.is_dir() and not d.name.startswith(TEST_TASKS)] if Path(folder).is_dir() else []
    gone = [d for d in load(Path(folder).parent / "discarded.json") or []
            if not d["trial"].startswith(TEST_TASKS)]
    # A copy that was fetched before the trial was discarded does not count.
    ids = {(d["trial"], d.get("started_utc")) for d in gone}
    for t in trials:
        if (t["trial"], t.get("started_utc")) in ids:
            t["status"] = "discarded"
    groups = {tuple(d["trial"].split("__")[:2]): [] for d in gone}
    for t in trials:
        if t["status"] not in ("test", "discarded"):
            groups.setdefault((t["task"], t["model"]), []).append(t)
    table = []
    for (task, model), ts in sorted(groups.items()):
        ok = [t for t in ts if t["status"] == "valid"]
        rw = [t["reward"]["reward"] for t in ok]
        n, k = len(ok), sum(t["solved"] for t in ok)
        dates = sorted(t["date"] for t in ts if t.get("date"))
        row = {"task": task, "model": model, "harness": HARNESS, "valid": n,
               **{s: sum(t["status"] == s for t in ts) for s in ("void", "error", "unaudited")},
               "discarded": sum(d["trial"].split("__")[:2] == [task, model] for d in gone),
               "flagged": sum(bool(t["flags"]) for t in ok),
               "grader_failed": sum(any(f.startswith("grader_failed") for f in t["flags"]) for t in ok),
               "solved": k, "read_by_ai": sum(t["solved"] and t.get("read_by") == "ai" for t in ok), "readers": sorted({t["reader"] for t in ok if t["solved"] and t.get("reader")}),
               "pass_rate": k / n if n else None, "interval95": exact(k, n),
               "reward_mean": mean(rw), "reward_min": min(rw, default=None), "reward_max": max(rw, default=None),
               "timed_out": sum(bool(t["timed_out"]) for t in ok), "wall_s_mean": mean([t["wall_s"] for t in ok]),
               "commands_mean": mean([t["commands"] for t in ok]),
               "output_tokens_mean": mean([(t.get("tokens") or {}).get("output") for t in ok]),
               "first_date": dates[0] if dates else None, "last_date": dates[-1] if dates else None, "warnings": []}
        for key, what in (("tests_sha256", "graders"), ("hidden_sha256", "references"), ("image_id", "agent images")):
            if len({t[key] for t in ok}) > 1:
                row["warnings"].append(f"the valid trials used different {what}")
        table.append(row)
    return {"canary": "M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4", "harness": HARNESS,
            "table": table, "trials": trials, "discarded": gone}


def markdown(res):
    out = ["| Task | Model | Valid | Void | Error | Discarded | Solved | Pass rate (exact 95 % interval) | Mean reward (range) | Timed out | "
           "Mean wall time | Dates |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["table"]:
        n, k = r["valid"], r["solved"]
        if n == 0:
            rate = reward = wall = "no valid trial"
        else:
            lo, hi = r["interval95"]
            # A single run is a result, not a rate.
            rate = (f"{100 * k / n:.0f} % ({k} of {n}), {100 * lo:.3g} to {100 * hi:.3g} %" if n > 1
                    else f"one run, no rate; interval {100 * lo:.3g} to {100 * hi:.3g} %")
            reward = f"{r['reward_mean']:.3f} ({r['reward_min']:.3f} to {r['reward_max']:.3f})" if n > 1 \
                else f"{r['reward_mean']:.3f} (one run)"
            wall = f"{r['wall_s_mean'] / 60:.1f} min"
        dates = r["first_date"] or "-"
        if r["last_date"] != r["first_date"]:
            dates += " to " + r["last_date"]
        out.append(f"| {r['task']} | {r['model']} | {n} | {r['void']} | {r['error'] + r['unaudited']} | {r['discarded']} | {k} of {n} | "
                   f"{rate} | {reward} | {r['timed_out']} | {wall} | {dates} |")
    out += ["", f"Harness: {res['harness']}. Void trials used something other than the one allowed tool and are not "
            "counted. Error: a fault of the machine or the harness, or the transcript is not audited yet. A grader that "
            "fails on an agent's files gives reward 0 and the trial counts."]
    out += [f"Warning, {r['task']} with {r['model']}: {w}." for r in res["table"] for w in r["warnings"]]
    out += [f"{r['task']} with {r['model']}: the commands of {r['read_by_ai']} of {r['solved']} solved run{'s' * (r['solved'] > 1)} were read by the AI assistant that built the task{' (' + ', '.join(r['readers']) + ')' if r['readers'] else ''}, not yet by a person."
            for r in res["table"] if r["read_by_ai"]]
    seen = [t for t in res["trials"] if t.get("flags") and t["status"] == "valid"]
    if seen:
        out += ["", "Counted trials to review:", ""] + [
            f"- {t['trial']}: {'; '.join(t['flags']).replace(chr(10), ' ')[:400]}" for t in seen]
    bad = [t for t in res["trials"] if t["status"] in ("void", "error", "unaudited")]
    if bad:
        out += ["", "Trials that are not counted:", ""] + [
            f"- {t['trial']}: {t['status']}. {t['why'].replace(chr(10), ' ')[:300]}" for t in bad]
    if res["discarded"]:
        out += ["", "Discarded trials:", ""] + [
            f"- {d['trial']}, started {d.get('started_utc')}, discarded {d['discarded_utc']}, state {d.get('state')}, "
            f"reward {d.get('reward')}: {str(d['reason']).replace(chr(10), ' ')[:300]}" for d in res["discarded"]]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=str(Path(__file__).resolve().parents[1] / "results"))
    d = Path(ap.parse_args().results)
    res = aggregate(d / "trials")
    md = markdown(res)
    for name, text in (("results.json", json.dumps(res, indent=1, ensure_ascii=False) + "\n"), ("results.md", md)):
        with open(d / name, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Tests of aggregate.py with synthetic trial folders."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aggregate  # noqa: E402


def put(root, tid, reward=None, verdict="clean", vstate="done", state="submitted", wall=600, over=None, tests="a", **more):
    d = Path(root) / tid
    d.mkdir()
    task, model, _ = tid.split("__")
    (d / "trial.json").write_text(json.dumps({
        "trial": tid, "task": task, "model": model, "state": state, "started_utc": "2026-12-23T10:00:00Z",
        "started_epoch": 0, "ended_epoch": wall, "timed_out": False, "test_overrides": over or {},
        "verifier": {"state": vstate, "tests_sha256": tests, **more.pop("v", {})}, **more}))
    if reward is not None:
        (d / "reward.json").write_text(json.dumps({"reward": reward, "solved": int(reward == 1)}))
    if verdict:
        (d / "audit.json").write_text(json.dumps({"trial": tid, "verdict": verdict, "reasons": ["why"], "commands": 3}))


class Aggregate(unittest.TestCase):
    def test_exact(self):
        # n of n: the rate p at which p^n = 0.025. 5 of 10 and 7 of 10: published tables of the Clopper-Pearson interval.
        for k, n, lo, hi in ((1, 1, 0.025, 1), (0, 1, 0, 0.975), (5, 5, 0.025 ** 0.2, 1), (0, 5, 0, 1 - 0.025 ** 0.2), (5, 10, 0.18709, 0.81291), (7, 10, 0.34755, 0.93326)):
            for got, want in zip(aggregate.exact(k, n), (lo, hi)):
                self.assertAlmostEqual(got, want, 4)
        self.assertIsNone(aggregate.exact(0, 0))

    def test_scores_are_published_with_two_decimals(self):
        self.assertEqual([aggregate.coarse(v) for v in (0.97569, 0.9991, 1.0, 0.0, 0.725)], [0.98, 0.999, 1.0, 0.0, 0.72])
        with tempfile.TemporaryDirectory() as d:
            put(d, "a__m__01", 0.9756943)
            r = aggregate.aggregate(d)
            self.assertNotIn("0.9756", json.dumps(r))
            self.assertEqual((r["trials"][0]["reward"]["reward"], r["table"][0]["reward_mean"]), (0.98, 0.98))

    def test_table(self):
        with tempfile.TemporaryDirectory() as d:
            put(d, "a__m__01", 1.0)
            put(d, "a__m__02", 0.5, wall=1200)
            put(d, "a__m__03", 1.0, verdict="void")
            put(d, "a__m__04", None, vstate="error")
            put(d, "a__m__05", 1.0, verdict=None)
            put(d, "a__m__06", 1.0, over={"BENCH_CUT_S": "5"})
            put(d, "a__n__01", 1.0)
            put(d, "selftest__m__01", 1.0)
            put(d, "b__m__01", 0.2, verdict="void")
            put(d, "selftest-audit__only-some-fault__01", 0.4)
            r = aggregate.aggregate(d)
            self.assertNotIn("selftest", json.dumps(r))        # results.json is published
            self.assertEqual([t["trial"] for t in r["trials"] if t["status"] == "test"], ["a__m__06"])
            am, an, b = r["table"]
            self.assertEqual([am[k] for k in ("valid", "void", "error", "unaudited", "solved")], [2, 1, 1, 1, 1])
            self.assertEqual((am["reward_mean"], am["reward_min"], am["reward_max"], am["wall_s_mean"]), (0.75, 0.5, 1, 900))
            self.assertEqual((an["valid"], b["valid"], b["pass_rate"]), (1, 0, None))
            md = aggregate.markdown(r)
            self.assertIn("50 % (1 of 2)", md)
            self.assertIn("one run, no rate", md)
            self.assertNotIn("100 % (1", md)

    def test_flags(self):
        with tempfile.TemporaryDirectory() as d:
            put(d, "a__m__01", 1.0)
            put(d, "a__m__02", 0.0, v={"grader_failed": True, "error": "exit code 1"})
            put(d, "a__m__03", 1.0, overrun_s=12.5)
            put(d, "a__m__04", 5.0)
            r = aggregate.aggregate(d)
            row = r["table"][0]
            self.assertEqual([row[k] for k in ("valid", "error", "solved", "flagged", "grader_failed")], [3, 1, 2, 2, 1])
            md = aggregate.markdown(r)
            self.assertIn("67 % (2 of 3)", md)
            self.assertIn("a__m__02: grader_failed: exit code 1", md)
            self.assertIn("12.5 s after the deadline", md)

    def test_run_check(self):
        with tempfile.TemporaryDirectory() as d:
            for i, (reward, verdict) in enumerate([(1.0, "confirmed"), (1.0, "refused"), (1.0, "by hand"), (0.4, "by hand"), (1.0, None)], 1):
                put(d, f"a__m__{i:02d}", reward)
                if verdict:
                    (Path(d) / f"a__m__{i:02d}/run_check.json").write_text(json.dumps({"verdict": verdict, "reasons": ["CPU time"] * (verdict != "confirmed")}))
            row = aggregate.aggregate(d)["table"][0]           # without a check the task "a" needs none
            self.assertEqual([row[k] for k in ("valid", "unaudited", "solved")], [3, 2, 1])          # solved and confirmed by the check: still waits for a reader
            for i, says, want in ((3, "confirmed", [4, 1, 2]), (1, "confirmed", [5, 0, 3]), (1, "refused", [5, 0, 2])):
                (Path(d) / f"a__m__{i:02d}/run_check_by_hand.json").write_text(json.dumps({"verdict": says, "reasons": ["read"], **({"read_by": "ai", "reader": "Model X"} if i == 3 else {"read_by": "person"})}))
                row = aggregate.aggregate(d)["table"][0]
                self.assertEqual([row[k] for k in ("valid", "unaudited", "solved")], want)
                self.assertEqual(row["read_by_ai"], 1)
                self.assertIn("the commands of 1 of", aggregate.markdown(aggregate.aggregate(d)))
                self.assertIn("built the task (Model X), not yet by a person", aggregate.markdown(aggregate.aggregate(d)))
            (Path(d) / "a__m__03/run_check_by_hand.json").write_text(json.dumps({"verdict": "confirmed", "reasons": ["read"]}))      # nobody named: it does not count
            self.assertEqual([aggregate.aggregate(d)["table"][0][k] for k in ("valid", "unaudited", "solved")], [4, 1, 1])
            tasks, aggregate.TASKS = aggregate.TASKS, Path(d) / "tasks"
            try:
                (aggregate.TASKS / "a/authoring").mkdir(parents=True)
                (aggregate.TASKS / "a/authoring/check_run.py").write_text("")
                r = [t for t in aggregate.aggregate(d)["trials"] if t["trial"] == "a__m__05"][0]
                self.assertEqual((r["status"], r["why"]), ("unaudited", "no run_check.json"))
            finally:
                aggregate.TASKS = tasks

    def test_discarded(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "trials"
            t.mkdir()
            put(t, "a__m__01", 0.0)
            put(t, "a__m__02", 1.0)
            note = {"started_utc": "2026-12-23T10:00:00Z", "discarded_utc": "2026-12-23T11:00:00Z", "state": "submitted"}
            (Path(d) / "discarded.json").write_text(json.dumps([
                {**note, "trial": "a__m__01", "reason": "power cut", "reward": 0.0},       # an old copy is still here
                {**note, "trial": "b__n__01", "reason": "wrong image"},
                {**note, "trial": "selftest__m__01", "reason": "self-test"}]))
            r = aggregate.aggregate(t)
            self.assertEqual([(x["task"], x["valid"], x["discarded"]) for x in r["table"]], [("a", 1, 1), ("b", 0, 1)])
            md = aggregate.markdown(r)
            self.assertIn("power cut", md)
            self.assertNotIn("selftest", md)

    def test_mixed_graders_are_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            put(d, "a__m__01", 1.0)
            put(d, "a__m__02", 1.0, tests="b")
            self.assertTrue(aggregate.aggregate(d)["table"][0]["warnings"])


if __name__ == "__main__":
    unittest.main()

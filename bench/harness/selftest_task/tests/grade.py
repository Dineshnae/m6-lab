# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Scores sum.json: half for the sum, half for the mean."""
import json
import math

want = json.load(open("/hidden/expected.json"))
try:
    got = json.load(open("/app/output/sum.json"))
except Exception:       # the file is the agent's: whatever is wrong with it is a wrong answer
    got = {}


def right(k):
    v = got.get(k) if isinstance(got, dict) else None
    try:
        return isinstance(v, (int, float)) and math.isclose(v, want[k], abs_tol=1e-9)
    except OverflowError:       # an integer too large for a float
        return False


parts = {k: 1.0 if right(k) else 0.0 for k in ("sum", "mean")}
reward = 0.5 * parts["sum"] + 0.5 * parts["mean"]
json.dump({"reward": reward, "solved": int(reward == 1.0), **parts}, open("/logs/verifier/reward.json", "w"))

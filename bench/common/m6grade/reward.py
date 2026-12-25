# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""The reward writer. Whatever happens, reward.json exists and holds finite numbers only."""
from __future__ import annotations

import json
import math
import os
import traceback

from .readers import SubmissionError


def _finite(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    return v if math.isfinite(v) else 0.0


def _dump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True, default=str)
        fh.write("\n")
    os.replace(tmp, path)


def write_reward(scores, details=None, keys=(), log_dir="/logs/verifier"):
    """reward.json: every name in `keys` plus reward, solved and grader_error, as finite numbers (default 0)."""
    out = {k: 0.0 for k in (*keys, "reward", "solved", "grader_error")}
    out.update({k: round(_finite(v), 10) for k, v in scores.items()})
    os.makedirs(log_dir, exist_ok=True)
    _dump(os.path.join(log_dir, "reward.json"), out)
    if details is not None:
        _dump(os.path.join(log_dir, "details.json"), details)
    return out


def run_grader(grade, keys=(), log_dir="/logs/verifier"):
    """Runs grade() -> (scores, details). Zeros are written first and stay if anything fails.

    A bad submission gives zeros. A fault of the grader itself also gives zeros, with grader_error = 1, so that
    it is never mistaken for a wrong answer.
    """
    write_reward({}, {"status": "grader did not finish"}, keys, log_dir)
    try:
        scores, details = grade()
        return write_reward(scores, details, keys, log_dir)
    except SubmissionError as e:
        return write_reward({}, {"status": "submission rejected", "message": str(e)}, keys, log_dir)
    except Exception as e:
        return write_reward({"grader_error": 1}, {"status": "grader error", "message": repr(e),
                                                  "trace": traceback.format_exc()}, keys, log_dir)

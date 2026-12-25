# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Grader of the audit task. Reads /app/output/audit.json and the hidden reference; runs nothing the agent wrote.

Paths (environment variables override them for tests): M6_SUBMISSION /app/output, M6_LOGS /logs/verifier,
M6_HIDDEN /hidden, or /tests/hidden when /hidden does not exist.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from m6grade import SubmissionError, read_json, run_grader  # noqa: E402

LABELS = {"reference_area", "reference_chord", "force_direction", "dynamic_pressure", "moment_reference",
          "viscous_force_missing", "friction_sign", "not_converged", "grid_convergence"}
W = {"usable": 0.4, "faults": 0.2, "numbers": 0.4}


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def numbers(entry, keys, what):
    """The numbers of one field. None for "no value": null, or an object that holds nothing but nulls."""
    if entry is None or isinstance(entry, dict) and all(v is None for v in entry.values()):
        return None
    if not isinstance(entry, dict) or not all(is_number(entry.get(k)) for k in keys):
        raise SubmissionError(f"{what} must be an object with the numbers {', '.join(keys)}")
    return {k: float(entry[k]) for k in keys}


def parse(e):
    """Checks the form of one entry."""
    if not isinstance(e, dict):
        raise SubmissionError("the entry is not an object")
    for k in ("usable", "faults", "corrected"):
        if k not in e:
            raise SubmissionError(f"key {k} is missing")
    if not isinstance(e["usable"], bool):
        raise SubmissionError("usable must be true or false")
    f = e["faults"]
    if not isinstance(f, list) or not all(isinstance(v, str) for v in f) or len(set(f)) != len(f) or not set(f) <= LABELS:
        raise SubmissionError("faults must be a list of different names from the brief")
    return (e["usable"], set(f), numbers(e["corrected"], ("CL", "CD", "CMy"), "corrected"),
            numbers(e.get("corrected_u95"), ("CL", "CD"), "corrected_u95"))


def score(entry, ref, tol):
    usable, faults, c, u = parse(entry)
    s = {"usable": float(usable == ref["usable"]), "faults": float(faults == set(ref["faults"]))}
    want = ref["corrected"]
    if want is None or c is None:
        ok = want is None and c is None
    else:
        # want[k] = [low, high]: one value, except for a limit cycle (snapshot and mean)
        ok = all(lo - max(tol["rel"] * abs(lo), tol["abs"]) <= c[k] <= hi + max(tol["rel"] * abs(hi), tol["abs"])
                 for k, (lo, hi) in want.items())
    if "corrected_u95" in ref:
        ok = ok and u is not None and all(v / tol["u95"] <= u[k] <= v * tol["u95"] for k, v in ref["corrected_u95"].items())
    s["numbers"] = float(ok)
    return s


def grade():
    hidden = Path(os.environ.get("M6_HIDDEN") or ("/hidden" if Path("/hidden").is_dir() else HERE / "hidden"))
    ref = json.loads((hidden / "reference.json").read_text(encoding="utf-8"))
    tol = {"rel": ref["rel_tol"], "abs": ref["abs_tol"], "u95": ref["u95_factor"]}
    sub = read_json(Path(os.environ.get("M6_SUBMISSION", "/app/output")) / "audit.json")
    rows = {}
    for name, r in sorted(ref["packages"].items()):
        try:
            if name not in sub:
                raise SubmissionError("no entry")
            rows[name] = score(sub[name], r, tol)
        except SubmissionError as e:
            rows[name] = {**dict.fromkeys(W, 0.0), "message": str(e)}
        rows[name]["kind"] = r["kind"]
    n = len(rows)
    parts = {k: sum(r[k] for r in rows.values()) / n for k in W}
    solved = all(r[k] == 1 for r in rows.values() for k in W)
    reward = 1.0 if solved else sum(W[k] * parts[k] for k in W)
    return ({"reward": reward, "solved": solved, **parts},
            {"status": "graded", "synthetic_reference": bool(ref.get("synthetic")), "packages": rows})


if __name__ == "__main__":
    out = run_grader(grade, tuple(W), os.environ.get("M6_LOGS", "/logs/verifier"))
    print(" ".join(f"{k}={v:.4f}" for k, v in out.items()))

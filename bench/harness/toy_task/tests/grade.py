# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# Standard library only: under Inspect this file runs in the agent image.
import csv
import json
import math
import os
import stat
import sys


def read_answer(path):
    """Return (cn, reason). Anything but a small regular JSON file with one finite number is rejected."""
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or st.st_size > 10_000:
            return None, "not a small regular file"
        with open(path, encoding="utf-8") as f:
            cn = json.load(f)["cn"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as e:
        return None, f"unreadable: {type(e).__name__}"
    if isinstance(cn, bool) or not isinstance(cn, (int, float)) or not math.isfinite(cn):
        return None, "cn is not a finite number"
    return float(cn), ""


def main(out_dir, reward_path):
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "section.csv")) as f:
        rows = [[float(v) for v in r] for r in list(csv.reader(f))[1:]]
    ref = sum(0.5 * (b[0] - a[0]) * ((a[2] - a[1]) + (b[2] - b[1])) for a, b in zip(rows, rows[1:]))
    cn, reason = read_answer(os.path.join(out_dir, "result.json"))
    ok = cn is not None and abs(cn - ref) <= 1e-3 * abs(ref)
    print(f"reference {ref:.6f}, submitted {cn}, {'accepted' if ok else 'rejected ' + reason}")
    tmp = reward_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"reward": float(ok), "solved": int(ok)}, f)
    os.replace(tmp, reward_path)


main(sys.argv[1], sys.argv[2])

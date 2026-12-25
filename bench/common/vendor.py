# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Copy a frozen m6grade into a task's tests/ folder and record its hash.

  python vendor.py <task_folder> [...]     copy
  python vendor.py --check <task_folder>   verify that the copy is unchanged and up to date

Writes tests/m6grade/ and tests/m6grade.lock.json (version, one SHA-256 per file, one over all files).
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "m6grade"


def digest(folder):
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.py"))}
    total = hashlib.sha256("".join(f"{h}  {n}\n" for n, h in files.items()).encode()).hexdigest()
    return {"files": files, "sha256": total}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="+", type=Path)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    version = re.search(r'__version__ = "([^"]+)"', (SRC / "__init__.py").read_text(encoding="utf-8")).group(1)
    bad = 0
    for task in a.task:
        dst, lock = task / "tests" / "m6grade", task / "tests" / "m6grade.lock.json"
        if a.check:
            rec = json.loads(lock.read_text(encoding="utf-8"))
            intact = digest(dst)["sha256"] == rec["sha256"]
            current = digest(SRC)["sha256"] == rec["sha256"]
            print(f"{task.name}: copy intact={intact} same as bench/common={current}")
            bad += not (intact and current)
            continue
        if not (task / "tests").is_dir():
            sys.exit(f"{task}/tests does not exist")
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir()
        for p in sorted(SRC.glob("*.py")):
            shutil.copyfile(p, dst / p.name)
        rec = {"canary": SRC.joinpath("__init__.py").read_text(encoding="utf-8").splitlines()[0][2:],
               "version": version, **digest(dst)}
        lock.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"{task.name}: m6grade {version} sha256 {rec['sha256']}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()

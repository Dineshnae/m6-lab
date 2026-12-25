#!/usr/bin/env python3
"""Shear the points of an hcf_wing .su2 grid in place: x' = x + K y, y and z unchanged.

  python shear_su2.py grid.su2 0.1229

Only the x column of the NPOIN block is rewritten, in the generator's own format (16 significant
digits). Every other byte of the file, so all connectivity, y, z and markers, is copied unchanged.
K is dimensionless, so it is the same in root chords and in metres.
"""
import os
import re
import sys


def fortran_e(v):
    """The generator's ES26.15 field: E+00 with at least two exponent digits, width 26."""
    return f"{v:26.15E}"


def main(path, k):
    with open(path, newline="") as fh:
        text = fh.read()
    m = re.search(r"NPOIN=\s*(\d+)[^\n]*\n", text)
    n, start = int(m.group(1)), m.end()
    end = text.rindex("\n", start, text.index("%", start)) + 1   # the comment line after the points starts with a space
    rows = text[start:end].splitlines(keepends=True)
    if len(rows) != n:
        raise SystemExit(f"expected {n} point rows, found {len(rows)}")
    out, dmax, same = [], 0.0, 0
    for row in rows:
        x, y, _, _ = row.split()
        if fortran_e(float(x)) != row[:26]:
            raise SystemExit(f"unexpected point format: {row!r}")
        d = k * float(y)
        new = fortran_e(float(x) + d) if d != 0.0 else row[:26]
        same += new == row[:26]
        dmax = max(dmax, abs(d))
        out.append(new + row[26:])
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as fh:
        fh.write(text[:start])
        fh.writelines(out)
        fh.write(text[end:])
    os.replace(tmp, path)
    print(f"sheared {n} points: x' = x + {k!r} y; largest shift {dmax:.6f} root chords; {same} points unchanged")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))

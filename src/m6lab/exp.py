"""AGARD AR-138 pressure data: loaders, the project CSV format and tap positions.

How a tap maps to our wing
--------------------------
The report's X/L and Z/L are fractions of the *blunt-edge* model's local chord. The CFD wing has a
sharp edge and a chord 0.57 % longer (model chord 0.55 % shorter); both wings share the leading-edge
line. A tap is a physical hole, so we compare at the same physical streamwise position:

    x = x_le(y) + X/L * c_blunt(y),   z = Z/L * c_blunt(y),   y = eta * 1.1963 m
    x_c_sharp = X/L * c_blunt / c_sharp = 0.99433 * X/L

`x_c` in every table stays the report's X/L; `x_c_sharp` is the fraction of the CFD chord.

Suspect taps
------------
Section 5 taps 5 and 45 read the same as their neighbours 4 and 44 in every test (experiment.md 7.8).
They are flagged `suspect_tap`, never dropped. The fact-check (experiment.verify.md) found the same
pattern for tap 11 (pair 11/10). The validation plan was fixed with two taps, so tap 11 is only in
SUSPECT_TAPS_EXTENDED and does not get the flag.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import ref

COLUMNS = ["test", "mach", "alpha_deg", "re_million", "section", "eta", "tap", "x_c", "z_c",
           "surface", "cp", "source", "status", "flag"]
SUSPECT_TAPS = frozenset({(5, 5), (5, 45)})
SUSPECT_TAPS_EXTENDED = SUSPECT_TAPS | {(5, 11)}
N_TAPS = 271
_ZONE = re.compile(r"Run=\s*(\d+).*?Mach=\s*([\d.]+).*?Alpha=\s*([-\d.]+).*?Re=\s*([\d.]+)x10\*\*6"
                   r".*?Section\s+(\d+)", re.I)


def load_tmr_dat(path) -> pd.DataFrame:
    """Read NASA TMR case_2308.dat / case_2565.dat into the project format.

    The zone titles print the run number without its leading 2 ("Run= 308"); it is restored.
    """
    rows, head = [], None
    for line in Path(path).read_text().splitlines():
        m = _ZONE.search(line)
        if m:
            run = int(m[1])
            head = (run + 2000 if run < 1000 else run, float(m[2]), float(m[3]), float(m[4]), int(m[5]))
            continue
        parts = line.split()
        if head is None or len(parts) != 5:
            continue
        sec, tap, x, z, cp = (float(v) for v in parts)
        if int(sec) != head[4]:
            raise ValueError(f"{path}: row of section {sec:g} inside zone of section {head[4]}")
        tap = int(tap)
        rows.append((*head[:4], int(sec), ref.STATIONS[int(sec)], tap, x, z,
                     "upper" if z > 0 or tap == 1 else "lower", cp, "nasa_tmr_digital", "agreed",
                     "suspect_tap" if (int(sec), tap) in SUSPECT_TAPS else ""))
    df = pd.DataFrame(rows, columns=COLUMNS)
    _check(df, path)
    return add_positions(df)


def load_csv(path, tests=None) -> pd.DataFrame:
    """Read data/exp/agard_ar138_m6.csv (SPEC 8.2)."""
    df = pd.read_csv(path, keep_default_na=False,
                     dtype={"surface": str, "source": str, "status": str, "flag": str})
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    for c in ("mach", "alpha_deg", "re_million", "eta", "x_c", "z_c", "cp"):
        df[c] = pd.to_numeric(df[c])
    for c in ("test", "section", "tap"):
        df[c] = df[c].astype(int)
    if tests is not None:
        df = df[df.test.isin(np.atleast_1d(tests))].reset_index(drop=True)
    _check(df, path)
    # Flags follow the rule above even if the file was written without them.
    sus = [(s, t) in SUSPECT_TAPS for s, t in zip(df.section, df.tap)]
    df.loc[sus, "flag"] = "suspect_tap"
    return add_positions(df)


def write_csv(df: pd.DataFrame, path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df[COLUMNS].to_csv(path, index=False, lineterminator="\n")


def convert_tmr(dat_files, out_csv) -> pd.DataFrame:
    """Write the digital tests in the SPEC 8.2 format."""
    df = pd.concat([load_tmr_dat(p) for p in dat_files], ignore_index=True)
    write_csv(df, out_csv)
    return df


def _check(df, path):
    if df.empty:
        raise ValueError(f"{path}: no data rows")
    if df.duplicated(["test", "section", "tap"]).any():
        raise ValueError(f"{path}: duplicate (test, section, tap)")
    bad = set(df.surface) - {"upper", "lower"}
    if bad:
        raise ValueError(f"{path}: unknown surface {bad}")
    wrong = [(s, e) for s, e in set(zip(df.section, df.eta)) if abs(ref.STATIONS[s] - e) > 1e-6]
    if wrong:
        raise ValueError(f"{path}: station eta differs from SPEC section 5: {wrong}")
    n = df.groupby("test").size()
    if (n > N_TAPS).any():
        raise ValueError(f"{path}: more than {N_TAPS} taps in a test")


def add_positions(df: pd.DataFrame) -> pd.DataFrame:
    """Add physical tap positions x_m, y_m, z_m and x_c_sharp."""
    df = df.copy()
    y = df.eta.to_numpy() * ref.B_EXP
    c = ref.chord(y, "blunt")
    df["x_m"] = ref.x_le(y) + df.x_c.to_numpy() * c
    df["y_m"] = y
    df["z_m"] = df.z_c.to_numpy() * c
    df["x_c_sharp"] = ref.x_over_c(df.x_m.to_numpy(), y, "sharp")
    return df


def tap_table(df: pd.DataFrame) -> pd.DataFrame:
    """The tap positions of one test, in file order (they are the same in all tests)."""
    d = df[df.test == df.test.iloc[0]]
    return d.drop(columns=["cp", "test", "mach", "alpha_deg", "re_million"]).reset_index(drop=True)

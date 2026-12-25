"""NASA TMR reference curves and forces for the OM6 case (code-to-code comparison only)."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import ref

_ZONE = re.compile(r't="(?P<code>\S+)\s.*?,\s*(?P<level>L\d)\s.*?eta=(?P<eta>[\d.]+)"', re.I)


def load_cp_curves(path, level="L1") -> pd.DataFrame:
    """Read *_OM6_A3p06_CP.dat. Columns: code, level, eta, section, x_c (sharp chord), z_c, surface, cp.

    Coordinates in the files are in root chords. Rows keep the file order.
    """
    rows, head = [], None
    for line in Path(path).read_text().splitlines():
        if "ZONE" in line.upper():
            m = _ZONE.search(line)
            if not m:
                raise ValueError(f"{path}: zone title not understood: {line}")
            head = (m["code"], m["level"].upper(), float(m["eta"]))
            continue
        p = line.split()
        if head is None or len(p) != 5 or (level and head[1] != level):
            continue
        rows.append((*head, *map(float, p)))
    df = pd.DataFrame(rows, columns=["code", "level", "eta", "x", "y", "z", "cp", "x_c"])
    if df.empty:
        raise ValueError(f"{path}: no rows for level {level}")
    inv = {v: k for k, v in ref.STATIONS.items()}
    df["section"] = df.eta.map(inv).astype(int)
    df["z_c"] = df.z * ref.C_ROOT / ref.chord(ref.station_y(df.eta.to_numpy()))
    df["surface"] = np.where(df.z >= 0, "upper", "lower")
    return df[["code", "level", "section", "eta", "x_c", "z_c", "surface", "cp"]]

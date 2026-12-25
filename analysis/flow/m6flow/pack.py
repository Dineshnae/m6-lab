"""The two files of a case: <case_id>.bin holds the arrays, <case_id>.json says where they are and carries the numbers.

The format is the FLOW DATA CONTRACT, written down in app/REPORT_SCHEMA.md ("app/data/flow/"). Little endian, every array
on a multiple of four bytes. contract.py tests a finished folder against it.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .contract import ARRAYS

DTYPES = {"float32": "<f4", "uint32": "<u4", "uint16": "<u2"}


class Bin:
    def __init__(self):
        self.parts, self.size = [], 0

    def add(self, a, dtype):
        a = np.ascontiguousarray(a, DTYPES[dtype]).ravel()
        b = a.tobytes()
        record = {"offset": self.size, "count": int(a.size), "dtype": dtype}
        fill = -len(b) % 4
        self.parts += [b, bytes(fill)]
        self.size += len(b) + fill
        return record

    def bytes(self):
        return b"".join(self.parts)


def binary(a, step):
    """Round to a multiple of a power of two near `step`: the last bytes become zero, so the file compresses well."""
    q = 2.0 ** np.round(np.log2(step))
    return np.round(np.asarray(a, float) / q) * q


def mesh_layer(out, title, points, triangles, scalar, name):
    small = len(points) <= 65536
    return {"kind": "mesh", "title": title, "position": out.add(binary(points, 1e-5), "float32"),
            "index": out.add(triangles, "uint16" if small else "uint32"),
            "scalar": out.add(binary(scalar, 1e-4), "float32"), "scalar_name": name}


def line_layer(out, title, lines, name, step):
    """`lines` is a list of (points, scalar, time), each running downstream."""
    n = [len(l[0]) for l in lines]
    return {"kind": "lines", "title": title,
            "position": out.add(binary(np.concatenate([l[0] for l in lines]), 1e-5), "float32"),
            "offsets": out.add(np.r_[0, np.cumsum(n)], "uint32"),
            "time": out.add(binary(np.concatenate([l[2] for l in lines]), 1e-4), "float32"),
            "scalar": out.add(binary(np.concatenate([l[1] for l in lines]), step), "float32"), "scalar_name": name}


def write(folder, meta, out):
    """`meta` is the whole JSON document. Both files are written under a temporary name first."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    a, b = folder / f"{meta['case_id']}.json", folder / meta["bin"]
    for path, data in ((b, out.bytes()), (a, (json.dumps(meta, indent=1) + "\n").encode())):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return a, b


def read(folder, case_id):
    """The document and its arrays: {layer: {array name: numpy array}}, positions as (n, 3), index as (n, 3)."""
    folder = Path(folder)
    doc = json.loads((folder / f"{case_id}.json").read_text())
    raw = (folder / doc["bin"]).read_bytes()
    data = {}
    for name, layer in doc["layers"].items():
        d = {}
        for key in ARRAYS[layer["kind"]]:
            r = layer[key]
            a = np.frombuffer(raw, DTYPES[r["dtype"]], r["count"], r["offset"])
            d[key] = a.reshape(-1, 3) if key in ("position", "index") else a
        data[name] = d
    return doc, data

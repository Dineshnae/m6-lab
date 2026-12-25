"""The FLOW DATA CONTRACT (app/REPORT_SCHEMA.md, "app/data/flow/") as a check of a finished folder.

Needs the standard library only, so that it also runs on the laptop, where there is no numpy (analysis/flow/check.py).
"""
from __future__ import annotations

import json
import math
import sys
from array import array
from pathlib import Path

MAX_BYTES, MAX_CASES = 1_500_000, 8
ARRAYS = {"mesh": ("position", "index", "scalar"), "lines": ("position", "offsets", "time", "scalar")}
ALLOWED = {"position": ("float32",), "scalar": ("float32",), "time": ("float32",), "offsets": ("uint32",),
           "index": ("uint16", "uint32")}
LAYERS = {"sonic": ("mesh", "Sonic surface", "cp"), "friction": ("lines", "Surface flow lines", "cf"),
          "vortex": ("lines", "Tip vortex", "total pressure ratio")}
CODES = {"float32": "f", "uint32": "I", "uint16": "H"}


def strict_json(path):
    """JSON as browsers read it: NaN and Infinity are errors."""
    def refuse(word):
        raise ValueError(f"{Path(path).name}: {word} is not JSON")
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=refuse)


def check(folder):
    """Every violation of the contract in a folder with an index.json, as a list of sentences. Empty means correct."""
    folder, bad = Path(folder), []
    index = strict_json(folder / "index.json")
    if index.get("schema") != 1 or not isinstance(index.get("cases"), list):
        return ["index.json: schema 1 with a list of cases is expected"]
    if len(index["cases"]) > MAX_CASES:
        bad.append(f"index.json: {len(index['cases'])} cases, at most {MAX_CASES} are allowed")
    ids = [entry.get("case_id") for entry in index["cases"]]
    if len(set(ids)) != len(ids):
        bad.append("index.json: a case is listed twice")
    for entry in index["cases"]:
        try:
            bad += [f"{entry['case_id']}: {m}" for m in check_case(folder, entry)]
        except (OSError, ValueError, KeyError, TypeError) as e:
            bad.append(f"{entry.get('case_id')}: {type(e).__name__} {e}")
    return bad


def check_case(folder, entry):
    folder, bad, cid = Path(folder), [], entry["case_id"]
    if entry["file"] != f"{cid}.json" or not entry.get("label"):
        bad.append("the index entry needs the file name <case_id>.json and a label")
    doc = strict_json(folder / f"{cid}.json")
    for key in ("case_id", "mach", "alpha_deg", "grid"):
        if doc[key] != entry[key]:
            bad.append(f"{key} differs between index.json ({entry[key]}) and the case file ({doc[key]})")
    for key, want in (("schema", 1), ("solver", "HiSA"), ("turbulence_model", "SA"), ("bin", f"{cid}.bin")):
        if doc.get(key) != want:
            bad.append(f"{key} is {doc.get(key)!r}, expected {want!r}")
    raw = (folder / f"{cid}.bin").read_bytes()
    size = len(raw) + (folder / f"{cid}.json").stat().st_size
    if size > MAX_BYTES:
        bad.append(f"{size} bytes, at most {MAX_BYTES} are allowed")
    spans = []
    for name, layer in doc["layers"].items():
        if name not in LAYERS or (layer["kind"], layer["title"], layer["scalar_name"]) != LAYERS[name]:
            bad.append(f"{name}: kind, title or name of the scalar is not the one of the contract")
            continue
        bad += [f"{name}{m}" for m in _check_layer(layer, raw, spans)]
    spans.sort()
    if any(b > c for (_, b), (c, _) in zip(spans, spans[1:])):
        bad.append("arrays overlap")
    return bad


def _check_layer(layer, raw, spans):
    bad, d = [], {}
    for key in ARRAYS[layer["kind"]]:
        r = layer[key]
        if r["dtype"] not in ALLOWED[key]:
            return bad + [f".{key}: type {r['dtype']} is not allowed"]
        a = array(CODES[r["dtype"]])
        end = r["offset"] + r["count"] * a.itemsize
        if r["offset"] % 4:
            bad.append(f".{key}: offset {r['offset']} is not a multiple of 4")
        if end > len(raw):
            return bad + [f".{key}: runs over the end of the file"]
        spans.append((r["offset"], end))
        a.frombytes(raw[r["offset"]:end])
        if sys.byteorder == "big":
            a.byteswap()
        if r["dtype"] == "float32" and not all(map(math.isfinite, a)):
            bad.append(f".{key}: contains values that are not finite")
        d[key] = a
    n = len(d["position"]) // 3
    if len(d["position"]) != 3 * n or len(d["scalar"]) != n:
        bad.append(f": {len(d['scalar'])} scalars for {len(d['position'])} coordinates")
    if layer["kind"] == "mesh":
        if len(d["index"]) % 3 or set(d["index"]) != set(range(n)):
            bad.append(": the triangles do not use exactly the points of the layer")
        return bad
    o, t = d["offsets"], d["time"]
    if not o or o[0] != 0 or o[-1] != n or any(b - a < 2 for a, b in zip(o, o[1:])) or len(t) != n:
        return bad + [": offsets or times do not fit the points"]
    for a, b in zip(o, o[1:]):
        if t[a] != 0 or any(v < u for u, v in zip(t[a:b], t[a + 1:b])):
            return bad + [": the time does not start at 0 or runs backwards"]
    return bad

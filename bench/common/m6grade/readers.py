# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Strict readers for files written by an agent. Every problem raises SubmissionError with a clear message."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import stat
import zipfile

import numpy as np


class SubmissionError(Exception):
    """The submitted file cannot be used. The message is safe to show to the agent's owner."""


def _bytes(path, max_bytes):
    name = os.path.basename(str(path))
    try:
        # O_NONBLOCK: a named pipe must not hang the grader. O_NOFOLLOW: a link could point at a hidden file.
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        raise SubmissionError(f"{name}: file is missing") from None
    except OSError as e:
        raise SubmissionError(f"{name}: cannot be opened ({e.strerror}); links are refused") from None
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise SubmissionError(f"{name}: not a regular file")
    with os.fdopen(fd, "rb") as fh:
        if st.st_size > max_bytes:
            raise SubmissionError(f"{name}: {st.st_size} bytes, limit is {max_bytes}")
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise SubmissionError(f"{name}: larger than the limit of {max_bytes} bytes")
    if not data:
        raise SubmissionError(f"{name}: file is empty")
    return name, data


def _text(path, max_bytes):
    name, data = _bytes(path, max_bytes)
    try:
        return name, data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SubmissionError(f"{name}: not UTF-8 text") from None


def read_json(path, max_bytes=1_000_000):
    """JSON object. Duplicate keys, NaN, Infinity and non-object top levels are refused."""
    name, text = _text(path, max_bytes)

    def pairs(items):
        d = {}
        for k, v in items:
            if k in d:
                raise SubmissionError(f"{name}: duplicate key {k[:60]!r}")
            d[k] = v
        return d

    def const(s):
        raise SubmissionError(f"{name}: {s} is not allowed")

    def number(s):
        v = float(s)
        if not math.isfinite(v):
            raise SubmissionError(f"{name}: number {s[:40]} is out of range")
        return v

    def integer(s):
        if len(s) > 30:
            raise SubmissionError(f"{name}: an integer has more than 30 characters")
        return int(s)

    try:
        obj = json.loads(text, object_pairs_hook=pairs, parse_constant=const, parse_float=number, parse_int=integer)
    except SubmissionError:
        raise
    except RecursionError:
        raise SubmissionError(f"{name}: nested too deeply") from None
    except ValueError as e:
        raise SubmissionError(f"{name}: not valid JSON ({str(e)[:120]})") from None
    if not isinstance(obj, dict):
        raise SubmissionError(f"{name}: the top level must be an object")
    return obj


def read_csv(path, columns, numeric=None, max_bytes=50_000_000, max_rows=500_000, min_rows=1, comment="#"):
    """Table with exactly `columns` in that order. Returns {column: array}.

    `numeric` lists the number columns (default: all). Others come back as stripped strings.
    Lines that start with `comment` before the header are skipped. Every number must be finite.
    """
    name, text = _text(path, max_bytes)
    columns = list(columns)
    numeric = set(columns if numeric is None else numeric)
    if "\x00" in text:
        raise SubmissionError(f"{name}: contains NUL characters")
    rd = csv.reader(io.StringIO(text), strict=True)
    head, rows = None, []
    try:
        for r in rd:
            if not r or (len(r) == 1 and not r[0].strip()):
                continue
            if head is None:
                if comment and r[0].lstrip().startswith(comment):
                    continue
                head = [c.strip() for c in r]
                if head != columns:
                    raise SubmissionError(f"{name}: header must be {','.join(columns)}, got {','.join(head)[:200]}")
                continue
            if len(r) != len(columns):
                raise SubmissionError(f"{name}: line {rd.line_num} has {len(r)} fields, expected {len(columns)}")
            rows.append(r)
            if len(rows) > max_rows:
                raise SubmissionError(f"{name}: more than {max_rows} rows")
    except csv.Error as e:
        raise SubmissionError(f"{name}: not valid CSV ({e})") from None
    if head is None:
        raise SubmissionError(f"{name}: no header line")
    if len(rows) < min_rows:
        raise SubmissionError(f"{name}: {len(rows)} rows, at least {min_rows} needed")
    out = {}
    for j, c in enumerate(columns):
        v = [r[j].strip() for r in rows]
        if c not in numeric:
            out[c] = np.array(v, dtype=str)
            continue
        try:
            a = np.array([float(x) for x in v], float)
        except ValueError:
            raise SubmissionError(f"{name}: column {c} has a value that is not a number") from None
        if not np.isfinite(a).all():
            raise SubmissionError(f"{name}: column {c} has a NaN or infinite value")
        out[c] = a
    return out


def _array(name, fh, shape, max_items):
    """Reads one .npy stream. The header is checked before any array memory is allocated."""
    try:
        ver = np.lib.format.read_magic(fh)
        read = {(1, 0): np.lib.format.read_array_header_1_0, (2, 0): np.lib.format.read_array_header_2_0}.get(ver)
        if read is None:
            raise SubmissionError(f"{name}: .npy format version {ver} is not accepted")
        shp, fortran, dtype = read(fh)
    except SubmissionError:
        raise
    except Exception:
        raise SubmissionError(f"{name}: not a valid .npy array") from None
    if dtype.kind not in "fiu" or dtype.itemsize > 8:
        raise SubmissionError(f"{name}: data type {dtype} is not accepted; use float32, float64 or integers")
    # a header may claim anything: negative sizes, or sizes beside a zero that numpy cannot hold
    if len(shp) > 32 or any(isinstance(d, bool) or not 0 <= d <= max_items for d in shp):
        raise SubmissionError(f"{name}: shape {str(shp)[:80]} is not accepted")
    n = math.prod(shp)
    if n > max_items:
        raise SubmissionError(f"{name}: {n} values, limit is {max_items}")
    if shape is not None and (len(shp) != len(shape) or any(w is not None and w != g for w, g in zip(shape, shp))):
        raise SubmissionError(f"{name}: shape {shp}, expected {tuple('any' if s is None else s for s in shape)}")
    raw = fh.read(n * dtype.itemsize)
    if len(raw) != n * dtype.itemsize:
        raise SubmissionError(f"{name}: file is truncated")
    a = np.frombuffer(raw, dtype).reshape(shp, order="F" if fortran else "C").astype(float)
    if not np.isfinite(a).all():
        raise SubmissionError(f"{name}: has NaN or infinite values")
    return a


def read_npy(path, shape=None, max_bytes=100_000_000, max_items=20_000_000):
    """One array as float64. `shape` may use None for a free dimension. Pickled objects are never loaded."""
    name, data = _bytes(path, max_bytes)
    return _array(name, io.BytesIO(data), shape, max_items)


def read_npz(path, arrays, max_bytes=100_000_000, max_items=20_000_000):
    """Exactly the arrays in `arrays` ({name: shape}). Pickled objects are never loaded."""
    name, data = _bytes(path, max_bytes)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.infolist()
            got = sorted(i.filename for i in info)
            want = sorted(k + ".npy" for k in arrays)
            if got != want:
                raise SubmissionError(f"{name}: arrays {[g[:40] for g in got[:20]]}, expected {want}")
            if sum(i.file_size for i in info) > 8 * max_items + 4096 * len(info):     # stops zip bombs
                raise SubmissionError(f"{name}: too large after unpacking")
            out = {}
            for k, s in arrays.items():
                with z.open(k + ".npy") as fh:
                    out[k] = _array(f"{name}:{k}", fh, s, max_items)
            return out
    except SubmissionError:
        raise
    except Exception:
        raise SubmissionError(f"{name}: not a valid .npz file") from None

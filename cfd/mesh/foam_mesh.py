"""Small OpenFOAM polyMesh and SU2 mesh I/O plus geometry, numpy only."""
import pathlib
import re

import numpy as np

HEADER = """FoamFile
{{
    version     2.0;
    format      {fmt};
    arch        "LSB;label=32;scalar=64";
    class       {cls};
{note}    location    "constant/polyMesh";
    object      {obj};
}}

"""


# ---------------------------------------------------------------- SU2 reading
def read_su2(path):
    """Return points (n,3), prisms (m,6), hexes (k,8), markers {tag: [tri (a,3), quad (b,4)]}.

    Only element types 12 (hex) and 13 (prism) are accepted, prisms first, as hcf_wing writes them.
    """
    text = pathlib.Path(path).read_text()

    def block(start, end_token):
        """Numbers between the end of the line containing `start` and the next '%' or keyword."""
        i = text.index("\n", start) + 1
        j = len(text) if end_token is None else text.index(end_token, i)
        return i, j

    m = re.search(r"NELEM=\s*(\d+)", text)
    nelem = int(m.group(1))
    i, j = block(m.end(), "%")
    flat = np.fromstring(text[i:j], dtype=np.int64, sep=" ")
    nprs = (10 * nelem - flat.size) // 2
    nhex = nelem - nprs
    if 8 * nprs + 10 * nhex != flat.size:
        raise ValueError("unexpected element list")
    prs = flat[: 8 * nprs].reshape(-1, 8)
    hexa = flat[8 * nprs:].reshape(-1, 10)
    if not (prs[:, 0] == 13).all() or not (hexa[:, 0] == 12).all():
        raise ValueError("element types other than prism then hex")
    m = re.search(r"NPOIN=\s*(\d+)", text)
    npoin = int(m.group(1))
    i, j = block(m.end(), "%")
    pts = np.fromstring(text[i:j], dtype=np.float64, sep=" ").reshape(npoin, 4)
    if not (pts[:, 3] == np.arange(npoin)).all():
        raise ValueError("points are not numbered in order")
    markers = {}
    tags = list(re.finditer(r"MARKER_TAG=\s*(\S+)\s*MARKER_ELEMS=\s*(\d+)", text))
    for q, m in enumerate(tags):
        end = tags[q + 1].start() if q + 1 < len(tags) else len(text)
        flat = np.fromstring(text[m.end():end], dtype=np.int64, sep=" ")
        n = int(m.group(2))
        ntri = 5 * n - flat.size
        tri = flat[: 4 * ntri].reshape(-1, 4)
        quad = flat[4 * ntri:].reshape(-1, 5)
        if len(tri) + len(quad) != n or not (tri[:, 0] == 5).all() or not (quad[:, 0] == 9).all():
            raise ValueError(f"unexpected boundary list for {m.group(1)}")
        markers[m.group(1)] = [tri[:, 1:], quad[:, 1:]]
    return pts[:, :3].copy(), prs[:, 1:7], hexa[:, 1:9], markers


# ---------------------------------------------------------------- geometry
def face_geometry(points, faces):
    """Centres and area vectors with OpenFOAM's rule (triangle fan about the vertex average).

    faces: (n,4) int, triangles have -1 in the last column.
    """
    tri = faces[:, 3] < 0
    f = faces.copy()
    f[tri, 3] = f[tri, 2]                       # degenerate edge: zero-area fan triangle
    p = points[f]
    nv = np.where(tri, 3, 4)[:, None]
    avg = (p[:, 0] + p[:, 1] + p[:, 2] + np.where(tri[:, None], 0.0, p[:, 3])) / nv
    s_vec = np.zeros_like(avg)
    parts = []
    for a in range(4):
        u, v = p[:, a], p[:, (a + 1) % 4]
        n = np.cross(v - u, avg - u)            # twice the area vector
        s_vec += n
        parts.append((n, u + v + avg))
    nhat = s_vec / np.maximum(np.linalg.norm(s_vec, axis=1), 1e-300)[:, None]
    sum_a = np.zeros(len(f))
    sum_ac = np.zeros_like(avg)
    for n, c in parts:
        a = np.einsum("ij,ij->i", n, nhat)
        sum_a += a
        sum_ac += a[:, None] * c
    centre = sum_ac / np.maximum(sum_a, 1e-300)[:, None] / 3.0
    t = tri[:, None]
    centre = np.where(t, avg, centre)
    return centre, 0.5 * s_vec


# ---------------------------------------------------------------- polyMesh writing
def _write(path, cls, obj, note, chunks):
    with open(path, "wb") as fh:
        fh.write(HEADER.format(fmt="binary", cls=cls, obj=obj, note=note).encode())
        for arr in chunks:
            n = arr.shape[0]
            fh.write(f"{n}\n(".encode())
            fh.write(arr.tobytes())
            fh.write(b")\n")


def write_polymesh(folder, points, faces, owner, neighbour, patches, n_cells):
    """patches: list of (name, type, n_faces, start_face)."""
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    note = (f'    note        "nPoints:{len(points)}  nCells:{n_cells}  nFaces:{len(faces)}  '
            f'nInternalFaces:{len(neighbour)}";\n')
    _write(folder / "points", "vectorField", "points", "", [points.astype("<f8")])
    sizes = np.where(faces[:, 3] < 0, 3, 4)
    offsets = np.concatenate([[0], np.cumsum(sizes)]).astype("<i4")
    flat = faces.ravel()
    _write(folder / "faces", "faceCompactList", "faces", "", [offsets, flat[flat >= 0].astype("<i4")])
    _write(folder / "owner", "labelList", "owner", note, [owner.astype("<i4")])
    _write(folder / "neighbour", "labelList", "neighbour", note, [neighbour.astype("<i4")])
    with open(folder / "boundary", "w", newline="\n") as fh:
        fh.write(HEADER.format(fmt="ascii", cls="polyBoundaryMesh", obj="boundary", note=""))
        fh.write(f"{len(patches)}\n(\n")
        for name, typ, n, start in patches:
            fh.write(f"    {name}\n    {{\n        type            {typ};\n        nFaces          {n};\n"
                     f"        startFace       {start};\n    }}\n")
        fh.write(")\n")


# ---------------------------------------------------------------- polyMesh reading (binary, 32-bit labels)
def _lists(path, dtypes):
    raw = pathlib.Path(path).read_bytes()
    head = raw[:2000]
    if b"binary" not in head or b"label=32" not in head or b"scalar=64" not in head:
        raise ValueError(f"{path}: expected a binary file with 32-bit labels and 64-bit scalars")
    pos = raw.index(b"}") + 1
    out = []
    for dt, width in dtypes:
        m = re.compile(rb"(\d+)\s*\(").search(raw, pos)
        n = int(m.group(1))
        out.append(np.frombuffer(raw, dtype=dt, count=n * width, offset=m.end()))
        pos = m.end() + n * width * np.dtype(dt).itemsize
        if raw[pos:pos + 1] != b")":
            raise ValueError(f"{path}: list end not found")
    return out


def read_polymesh(folder):
    folder = pathlib.Path(folder)
    points = _lists(folder / "points", [("<f8", 3)])[0].reshape(-1, 3)
    offs, flat = _lists(folder / "faces", [("<i4", 1), ("<i4", 1)])
    owner = _lists(folder / "owner", [("<i4", 1)])[0]
    neighbour = _lists(folder / "neighbour", [("<i4", 1)])[0]
    size = np.diff(offs)
    if size.min() < 3 or size.max() > 4:
        raise ValueError("only triangles and quadrilaterals are supported")
    faces = np.full((len(size), 4), -1, dtype=np.int64)
    for c in range(4):
        has = size > c
        faces[has, c] = flat[offs[:-1][has] + c]
    text = (folder / "boundary").read_text()
    patches = {}
    for m in re.finditer(r"(\w+)\s*\{([^}]*)\}", text[text.index("}") + 1:]):
        body = m.group(2)
        patches[m.group(1)] = dict(type=re.search(r"\btype\s+(\w+);", body).group(1),
                                   n=int(re.search(r"nFaces\s+(\d+);", body).group(1)),
                                   start=int(re.search(r"startFace\s+(\d+);", body).group(1)))
    return points, faces, owner, neighbour, patches

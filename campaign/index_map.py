#!/usr/bin/env python3
"""Start a case on one wing grid from a finished case on another grid of the same family, by grid index.

  index_map.py <case>                      fill 0/ of a case made with `make_case.py --start mapped --from <source>`
  index_map.py --check <grid a> <grid b>   test the operator on the cell positions of two polyMesh folders

Every wing grid of this project is one O-type block: ni cells around the section, nj along the span up to the tip point,
nk layers from the wing to the far field, in the same proportions on every level. A target cell takes its value from the
same relative position (i/ni, j/nj, k/nk) of the source grid, by linear interpolation. A boundary-layer cell therefore
gets its value from the same relative layer. OpenFOAM's mapFields works by position in space instead: next to a curved
wall the two surface meshes do not coincide, and a thin cell can lie in the wrong layer of the other grid. It also took
20 minutes for g1 to g2, and that run diverged.

The cells of the polyMesh are renumbered, so (i, j, k) is recovered by walking from each face to the opposite one.
Needs numpy, and foam_mesh.py and make_case.py of this project. run_case.sh skips its own mapFields step when the file
.mapped exists, which this script creates.
"""
import json
import os
import re
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "cfd", "mesh"))
FROZEN = os.path.expanduser("~/m6/frozen/hisa_v1")
sys.path.insert(0, FROZEN if os.path.isdir(FROZEN) else os.path.join(HERE, "..", "cfd", "hisa"))
import foam_mesh as fm  # noqa: E402
import make_case as mc  # noqa: E402

NCOMP = {b"scalar": 1, b"vector": 3}


# ---------------------------------------------------------------- grid structure
def grid_index(mesh):
    """cell[i, j, k], wing_face[i, j] (counted within the patch), points, faces, owner, neighbour."""
    pts, faces, owner, neigh, patches = fm.read_polymesh(mesh)
    nc, nf, ni_faces = int(owner.max()) + 1, len(faces), len(neigh)
    w, far = patches["wing"], patches["farfield"]
    n = w["n"]
    if nc % n:
        raise SystemExit(f"{mesh}: {nc} cells are not whole columns on {n} wing faces")
    nk = nc // n
    cell = np.concatenate([owner, neigh]).astype(np.int64)
    fid = np.concatenate([np.arange(nf), np.arange(ni_faces)])
    o = np.argsort(cell, kind="stable")
    cell, fid = cell[o], fid[o]
    first = np.r_[0, np.cumsum(np.bincount(cell, minlength=nc))[:-1]]
    cf = np.full((nc, 6), -1, np.int64)
    cf[cell, np.arange(len(cell)) - first[cell]] = fid

    # layers: from the wing outwards, always through the face that shares no point with the last one
    f = np.arange(w["start"], w["start"] + n)
    c = owner[f].astype(np.int64)
    col = np.empty((n, nk), np.int64)
    row = np.arange(n)
    for k in range(nk):
        col[:, k] = c
        cand = cf[c]
        q = np.where((cand[..., None] >= 0) & (faces[cand] >= 0), faces[cand], -2)
        share = (q[:, :, :, None] == faces[f][:, None, None, :]).any(axis=(2, 3)) | (cand < 0)
        if not (share.sum(axis=1) == 5).all():
            raise SystemExit(f"{mesh}: layer {k} has cells without a unique opposite face")
        f = cand[row, share.argmin(axis=1)]
        if k < nk - 1:
            if f.max() >= ni_faces:
                raise SystemExit(f"{mesh}: a column ends at layer {k}, expected {nk}")
            c = np.where(owner[f] == c, neigh[f], owner[f]).astype(np.int64)
    if f.min() < far["start"] or f.max() >= far["start"] + far["n"] or len(np.unique(col)) != nc:
        raise SystemExit(f"{mesh}: the columns do not fill the grid")

    # wing surface: strips from the symmetry plane to the tip point
    wf = faces[w["start"]:w["start"] + n]
    quad = wf[:, 3] >= 0
    big = np.int64(len(pts))
    nxt = np.where(np.arange(4)[None] < np.where(quad, 3, 2)[:, None], np.arange(1, 5)[None], 0)
    a, b = wf, np.take_along_axis(wf, nxt, axis=1)
    key = np.minimum(a, b) * big + np.maximum(a, b)
    key[~quad, 3] = -1
    flat = key.ravel()
    o = np.argsort(flat, kind="stable")
    s = flat[o]
    same = np.flatnonzero((s[:-1] == s[1:]) & (s[:-1] >= 0))
    other = np.full(len(flat), -1, np.int64)
    other[o[same]], other[o[same + 1]] = o[same + 1], o[same]      # position face * 4 + edge of the neighbour's edge
    onroot = np.abs(np.where(wf >= 0, pts[wf, 1], 1.0)) < 1e-12
    eroot = onroot & np.take_along_axis(onroot, nxt, axis=1) & (key >= 0)
    root = np.flatnonzero(eroot.any(axis=1))
    edge = eroot[root].argmax(axis=1)
    mid = 0.5 * (pts[a[root, edge]] + pts[b[root, edge]])
    low, up = np.flatnonzero(mid[:, 2] < 0), np.flatnonzero(mid[:, 2] > 0)
    if len(low) != len(up) or len(low) + len(up) != len(root) or n % len(root):
        raise SystemExit(f"{mesh}: unexpected root section, {len(low)} lower and {len(up)} upper faces")
    order = np.r_[low[np.argsort(-mid[low, 0])], up[np.argsort(mid[up, 0])]]       # trailing edge, lower, nose, upper
    ni, nj = len(root), n // len(root)
    wing = np.empty((ni, nj), np.int64)
    f, e = root[order], edge[order]
    for j in range(nj):
        wing[:, j] = f
        if j < nj - 1:
            if not quad[f].all():
                raise SystemExit(f"{mesh}: a strip ends at {j}, expected {nj}")
            to = other[f * 4 + (e + 2) % 4]
            if to.min() < 0:
                raise SystemExit(f"{mesh}: open edge on the wing at strip row {j}")
            f, e = to // 4, to % 4
    if len(np.unique(wing)) != n:
        raise SystemExit(f"{mesh}: the strips do not cover the wing")
    return dict(cell=col[wing], wing=wing, pts=pts, faces=faces, owner=owner, neigh=neigh, shape=(ni, nj, nk))


def centres(g):
    """Cell centres as the mean of the face centres: enough to test the mapping."""
    f = g["faces"]
    m = f >= 0
    fc = (g["pts"][np.where(m, f, 0)] * m[..., None]).sum(axis=1) / m.sum(axis=1)[:, None]
    nc = g["cell"].size
    out = np.zeros((nc, 3))
    cnt = np.bincount(g["owner"], minlength=nc) + np.bincount(g["neigh"], minlength=nc)
    for d in range(3):
        out[:, d] = np.bincount(g["owner"], fc[:, d], nc) + np.bincount(g["neigh"], fc[:len(g["neigh"]), d], nc)
    return out / cnt[:, None]


# ---------------------------------------------------------------- interpolation in index space
def along(a, axis, nt, wrap=False):
    ns = a.shape[axis]
    x = (np.arange(nt) + 0.5) * ns / nt - 0.5
    lo = np.floor(x).astype(int)
    w = x - lo
    hi = lo + 1
    if wrap:
        lo, hi = lo % ns, hi % ns
    else:
        lo, hi = np.clip(lo, 0, ns - 1), np.clip(hi, 0, ns - 1)
    shape = [1] * a.ndim
    shape[axis] = nt
    w = w.reshape(shape)
    return a.take(lo, axis=axis) * (1 - w) + a.take(hi, axis=axis) * w


def layers(a, nt, wall):
    """Along k, with the wall value at the wall itself so that a thinner first cell sees the right profile."""
    ns = a.shape[2]
    a = np.concatenate([wall[:, :, None], a, a[:, :, -1:]], axis=2)
    pos = np.r_[-0.5, np.arange(ns), ns - 0.5]
    x = (np.arange(nt) + 0.5) * ns / nt - 0.5
    hi = np.clip(np.searchsorted(pos, x, side="right"), 1, ns + 1)
    lo = hi - 1
    w = ((x - pos[lo]) / (pos[hi] - pos[lo]))[None, None, :, None]
    return a.take(lo, axis=2) * (1 - w) + a.take(hi, axis=2) * w


def to_target(values, wall, gs, gt):
    """values (cells, comp) of the source and wall (ni, nj, comp) to cells of the target."""
    ni, nj, nk = gt["shape"]
    a = layers(values[gs["cell"]], nk, wall)
    a = along(along(a, 1, nj), 0, ni, wrap=True)
    out = np.empty((gt["cell"].size, values.shape[1]))
    out[gt["cell"].ravel()] = a.reshape(-1, values.shape[1])
    return out


def patch_to_target(values, gs, gt):
    ni, nj, _ = gt["shape"]
    a = along(along(values[gs["wing"]], 1, nj), 0, ni, wrap=True)
    out = np.empty((gt["wing"].size, values.shape[1]))
    out[gt["wing"].ravel()] = a.reshape(-1, values.shape[1])
    return out


# ---------------------------------------------------------------- OpenFOAM fields
LIST = re.compile(rb"nonuniform List<(\w+)>\s*(\d+)\s*([({])")


def read_list(s, pos, binary):
    """(array, end position) of the list whose head matches at pos."""
    m = LIST.match(s, pos)
    nc, n = NCOMP[m.group(1)], int(m.group(2))
    if m.group(3) == b"{":
        e = s.index(b"}", m.end())
        v = np.array(s[m.end():e].replace(b"(", b" ").replace(b")", b" ").split(), float)
        return np.tile(v, (n, 1)), e + 1
    if binary:
        a = np.frombuffer(s, "<f8", n * nc, m.end()).reshape(n, nc)
        e = m.end() + 8 * n * nc
        if s[e:e + 1] != b")":
            raise SystemExit("binary list does not end where expected")
        return a, e + 1
    e = s.index(b"\n)", m.end())
    return np.array(s[m.end():e].replace(b"(", b" ").replace(b")", b" ").split(), float).reshape(n, nc), e + 2


def as_list(a):
    return (b"nonuniform List<%s> \n%d\n(" % (b"scalar" if a.shape[1] == 1 else b"vector", len(a))
            + np.ascontiguousarray(a, "<f8").tobytes() + b")")


def map_field(src, tmpl, dst, gs, gt):
    """Internal field and wing values from src, symmetry and far field from tmpl (through make_case.splice_internal)."""
    s = open(src, "rb").read()
    i, j = s.index(b"internalField"), s.rindex(b"boundaryField")
    binary = re.search(rb"format\s+(\w+)\s*;", s[:i]).group(1) == b"binary"
    m = LIST.search(s, i)
    if not m or m.start() > i + 60:
        raise SystemExit(f"{src}: internal field is uniform")
    vals, _ = read_list(s, m.start(), binary)
    if len(vals) != gs["cell"].size:
        raise SystemExit(f"{src}: {len(vals)} values for {gs['cell'].size} cells")
    # wing block: every per-face list is carried over in (i, j)
    p = s.index(b"    wing\n", j)
    block, wall = b"", None
    while True:
        m, end = LIST.search(s, p), s.index(b"\n    }", p)
        if not m or m.start() > end:
            block += s[p:end] + b"\n    }\n"
            break
        a, q = read_list(s, m.start(), binary)
        if s[p:m.start()].split(b"\n")[-1].split()[:1] == [b"value"]:
            wall = a
        block += s[p:m.start()] + as_list(patch_to_target(a, gs, gt))
        p = q
    if wall is None:                                        # fixed values on the wing are all zero in this set-up
        u = re.search(rb"\bvalue\s+uniform\s+([^;]+);", block).group(1)
        if np.abs(np.array(u.replace(b"(", b" ").replace(b")", b" ").split(), float)).max() > 0:
            raise SystemExit(f"{src}: wing value {u} is not zero")
        wall = np.zeros((gs["wing"].size, vals.shape[1]))
    new = to_target(vals, wall[gs["wing"]], gs, gt)
    lo, hi = np.minimum(vals.min(0), wall.min(0)), np.maximum(vals.max(0), wall.max(0))
    if not np.isfinite(new).all() or (new < lo - 1e-9 * (hi - lo)).any() or (new > hi + 1e-9 * (hi - lo)).any():
        raise SystemExit(f"{src}: mapped values leave the range of the source")
    head = re.sub(rb"format\s+\w+\s*;", b"format      binary;", s[:i], count=1)
    if b"arch" not in head:
        head = head.replace(b"format      binary;", b'format      binary;\n    arch        "LSB;label=32;scalar=64";', 1)
    tmp = dst + ".src"
    with open(tmp, "wb") as f:
        f.write(head + b"internalField   " + as_list(new) + b"\n;\n\nboundaryField\n{\n" + block
                + b"    symmetry\n    {\n        type            symmetry;\n    }\n    farfield\n    {\n    }\n}\n")
    mc.splice_internal(tmp, tmpl, dst)
    os.remove(tmp)
    return new


# ---------------------------------------------------------------- commands
def check(ma, mb):
    ga, gb = grid_index(ma), grid_index(mb)
    ca, cb = centres(ga), centres(gb)
    print(f"{ma} {ga['shape']} -> {mb} {gb['shape']}")
    f0 = ga["faces"][:, :]
    wing_start = fm.read_polymesh(ma)[4]["wing"]["start"]
    q = f0[wing_start:wing_start + ga["wing"].size]
    m = q >= 0
    wall = ((ga["pts"][np.where(m, q, 0)] * m[..., None]).sum(1) / m.sum(1)[:, None])[ga["wing"]]
    new = to_target(ca, wall, ga, gb)
    err = np.linalg.norm(new - cb, axis=1)[gb["cell"]]
    # position error against the local spacing of the source grid (largest of the three index directions)
    A = ca[ga["cell"]]
    d = [np.linalg.norm(A - np.roll(A, 1, axis=0), axis=-1), np.linalg.norm(np.diff(A, axis=1, append=A[:, -1:]), axis=-1),
         np.linalg.norm(np.diff(A, axis=2, append=A[:, :, -1:]), axis=-1)]
    d[1][:, -1], d[2][:, :, -1] = d[1][:, -2], d[2][:, :, -2]
    h = np.maximum(np.maximum(d[0], d[1]), d[2])[..., None]
    scale = along(along(layers(h, gb["shape"][2], h[:, :, 0]), 1, gb["shape"][1]), 0, gb["shape"][0], wrap=True)[..., 0]
    r = np.percentile(err / scale, [50, 95, 99.9, 100])
    print("position error / local spacing of the source: median %.3f, 95 %% %.3f, 99.9 %% %.3f, max %.3f" % tuple(r))
    # distance from the wall within the boundary layer: decides whether a cell gets the profile value of its own height
    B = cb[gb["cell"]]
    q = fm.read_polymesh(mb)[4]["wing"]
    f = gb["faces"][q["start"]:q["start"] + q["n"]]
    m = f >= 0
    wb = ((gb["pts"][np.where(m, f, 0)] * m[..., None]).sum(1) / m.sum(1)[:, None])[gb["wing"]]
    ha = np.linalg.norm(A - wall[:, :, None], axis=-1)[..., None]
    hm = along(along(layers(ha, gb["shape"][2], 0 * ha[:, :, 0]), 1, gb["shape"][1]), 0, gb["shape"][0], wrap=True)[..., 0]
    ht = np.linalg.norm(B - wb[:, :, None], axis=-1)
    bl = ht < 0.0137 * mc.C_ROOT
    e = np.percentile(np.abs(hm / ht - 1)[bl], [50, 95, 99.9])
    print("wall distance inside the flat-plate boundary-layer height, relative error: median %.3f, 95 %% %.3f, 99.9 %% %.3f"
          % tuple(e))
    return r[2] < 0.6 and e[0] < 0.1


def main():
    if sys.argv[1] == "--check":
        ok = check(sys.argv[2], sys.argv[3])
        print("check", "passed" if ok else "FAILED")
        sys.exit(not ok)
    case = os.path.abspath(os.path.expanduser(sys.argv[1]))
    cond = json.load(open(f"{case}/conditions.json"))
    st = cond["start"]
    if st["type"] != "mapped" or os.path.exists(f"{case}/.mapped") or not os.path.isdir(f"{case}/0.bc"):
        raise SystemExit("not a fresh case with a mapped start")
    src = st["from_path"]
    t0 = time.time()
    gs, gt = grid_index(f"{src}/constant/polyMesh"), grid_index(f"{case}/constant/polyMesh")
    t = mc.last_time(src)
    for n in mc.MAP_FIELDS:
        new = map_field(f"{src}/{t}/{n}", f"{case}/0.bc/{n}", f"{case}/0/{n}", gs, gt)
        print(f"{n:8s} min {new.min():.6g} max {new.max():.6g}")
    st["mapping"] = "by grid index, campaign/index_map.py"
    with open(f"{case}/conditions.json.tmp", "w", newline="\n") as f:
        json.dump(cond, f, indent=1)
    os.replace(f"{case}/conditions.json.tmp", f"{case}/conditions.json")
    open(f"{case}/.mapped", "w").close()
    print(f"mapped {src} (iteration {t}, {gs['shape']}) to {gt['shape']} in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()

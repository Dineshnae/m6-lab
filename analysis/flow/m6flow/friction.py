"""Surface flow lines: curves on the wing that follow the direction of the wall shear stress.

Coordinates on the surface are the index positions (xi, eta) of the structured wing patch: xi from 0 (trailing edge,
lower side) over the nose to ni (trailing edge, upper side), eta from 0 (root) to nj (pole of the rounded tip).
Inside a face the position is bilinear in (xi, eta). The shear vector is known at the face centres, is interpolated
bilinearly between them, and is projected into the plane of the two face tangents, which gives d(xi, eta)/ds.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .case import C_REF, C_ROOT, SEMISPAN, chord, x_le

LIFT = 0.8e-3            # m, distance of the drawn lines from the wing along the surface normal
FOLD = 30.0              # degrees between two faces from which on a line ends at their edge, see trace
TURN = 25.0              # degrees by which the direction may turn within one step
SPEED = 10.0             # speed used for `time`, in friction velocities: about the speed at y+ = 15


class WallField:
    def __init__(self, case):
        self.node, tau = case.node, case.tau
        self.ni, self.nj = tau.shape[:2]
        self.jt = case.j_tip
        ni, nj, jt = self.ni, self.nj, self.jt
        # ghost rows, so that the shear can be interpolated up to every edge of the patch
        t = np.empty((ni + 2, nj + 2, 3))
        t[1:-1, 1:-1] = tau
        t[1:-1, 0] = tau[:, 0] * [1.0, -1.0, 1.0]                       # symmetry plane
        t[1:-1, -1] = 2.0 * tau[:, -1].mean(0) - tau[:, -1]             # the value at the pole is the mean of the ring
        t[0], t[-1] = t[1], t[-2]                                       # sharp trailing edge: both sides end there
        t[0, jt + 1:], t[-1, jt + 1:] = t[-2, jt + 1:].copy(), t[1, jt + 1:].copy()    # the tip is closed: xi goes on
        self.t = t
        self.rho_u = np.pad(case.rho_w, 1, mode="edge")
        self.nrm = self._node_normals()

    def _node_normals(self):
        n = self.node
        d1, d2 = n[1:, 1:] - n[:-1, :-1], n[:-1, 1:] - n[1:, :-1]
        a = np.cross(d1, d2)                                            # area vectors, out of the wing
        ni, nj, jt = self.ni, self.nj, self.jt
        s = np.zeros((ni + 1, nj + 1, 3))
        for di in (0, 1):
            for dj in (0, 1):
                s[di:ni + di, dj:nj + dj] += a
        seam = s[0, jt:] + s[ni, jt:]
        s[0, jt:], s[ni, jt:] = seam, seam
        s[:, nj] = a[:, -1].sum(0)
        s[:, 0, 1] = 0.0                                                # symmetry plane
        return s / np.linalg.norm(s, axis=-1, keepdims=True)

    # ---- evaluation at index positions q (n, 2)
    def wrap(self, q):
        """xi closes on itself on the rounded tip only."""
        over = (q[:, 1] > self.jt) & ((q[:, 0] < 0) | (q[:, 0] > self.ni))
        if over.any():
            q = q.copy()
            q[over, 0] %= self.ni
        return q

    def _cell(self, q, face=None):
        """Face and position in it. A given `face` (n, 2) is kept, also a little outside its edges."""
        if face is not None:
            return face[:, 0], face[:, 1], q[:, :1] - face[:, :1], q[:, 1:] - face[:, 1:]
        i = np.clip(np.floor(q[:, 0]).astype(int), 0, self.ni - 1)
        j = np.clip(np.floor(q[:, 1]).astype(int), 0, self.nj - 1)
        u = np.clip(q[:, 0] - i, 0, 1)[:, None]
        v = np.clip(q[:, 1] - j, 0, 1)[:, None]
        return i, j, u, v

    def _bilinear(self, a, q):
        i, j, u, v = self._cell(q)
        return (1 - v) * ((1 - u) * a[i, j] + u * a[i + 1, j]) + v * ((1 - u) * a[i, j + 1] + u * a[i + 1, j + 1])

    def point(self, q):
        return self._bilinear(self.node, q)

    def normal(self, q):
        n = self._bilinear(self.nrm, q)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)

    def _centred(self, a, q):
        """Bilinear between face centres (padded array)."""
        x, y = np.clip(q[:, 0], 0, self.ni) + 0.5, np.clip(q[:, 1], 0, self.nj) + 0.5
        i, j = np.minimum(x.astype(int), self.ni), np.minimum(y.astype(int), self.nj)
        u, v = x - i, y - j
        if a.ndim == 3:
            u, v = u[:, None], v[:, None]
        return (1 - v) * ((1 - u) * a[i, j] + u * a[i + 1, j]) + v * ((1 - u) * a[i, j + 1] + u * a[i + 1, j + 1])

    def shear(self, q):
        return self._centred(self.t, q)

    def cf(self, q):
        return np.linalg.norm(self.shear(q), axis=-1)

    def tangents(self, q, face=None):
        """d(position)/d(xi) and d(position)/d(eta) as (n, 2, 3)."""
        i, j, u, v = self._cell(q, face)
        n = self.node
        a00, a10, a01, a11 = n[i, j], n[i + 1, j], n[i, j + 1], n[i + 1, j + 1]
        return np.stack([(1 - v) * (a10 - a00) + v * (a11 - a01), (1 - u) * (a01 - a00) + u * (a11 - a10)], 1)

    def plane(self, q, face):
        """Unit normal of the face itself (`normal` is the smooth one)."""
        e = self.tangents(q, face)
        a = np.cross(e[:, 0], e[:, 1])
        return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-300)

    def across(self, q, face, index, way):
        """The neighbour of `face` in direction `way` of xi (index 0) or eta (1), and the position as seen from there."""
        q, face = q.copy(), face.copy()
        face[np.arange(len(q)), index] += way
        over = (face[:, 0] < 0) | (face[:, 0] >= self.ni)
        q[over, 0] -= np.sign(face[over, 0]) * self.ni
        face[over, 0] %= self.ni
        return q, np.clip(face, 0, [self.ni - 1, self.nj - 1])

    def rate(self, q, face=None):
        """d(xi, eta)/ds for a step of unit length along the shear projected into the face, and that direction."""
        e1, e2 = np.moveaxis(self.tangents(q, face), 1, 0)
        t = self.shear(q)
        g11, g12, g22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
        b1, b2 = (t * e1).sum(1), (t * e2).sum(1)
        det = np.maximum(g11 * g22 - g12**2, 1e-14 * g11 * g22 + 1e-300)
        r = np.stack([g22 * b1 - g12 * b2, g11 * b2 - g12 * b1], 1) / det[:, None]
        d = r[:, :1] * e1 + r[:, 1:] * e2
        size = np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-300)
        return r / size, d / size


def _runge_kutta(f, x, s, k1, face, d1=None):
    """End of a step of signed length s (n, 1); all stages use the tangents of `face`. With the direction d1 at its start
    also the cosine of the largest angle by which the direction differs from it during the step."""
    k2, d2 = f.rate(x + 0.5 * s * k1, face)
    k3, d3 = f.rate(x + 0.5 * s * k2, face)
    k4, d4 = f.rate(x + s * k3, face)
    new = x + s / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)
    return new if d1 is None else (new, np.min([(d1 * d).sum(1) for d in (d2, d3, d4)], axis=0))


def _stiffness(f, x, k1, face, d=0.005):
    """Largest eigenvalue of the derivative of the rate. Next to a line that attracts its neighbours the direction changes
    quickly across it: unless the step times this value stays below 2.8, the line swings from side to side."""
    way = np.where(x - face > 0.5, -d, d)
    a, b = (((f.rate(x + way * e, face)[0] - k1) / (way * e).sum(1, keepdims=True)) for e in np.eye(2))
    half, det = 0.5 * (a[:, 0] + b[:, 1]), a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    root = half**2 - det
    return np.maximum(np.where(root > 0, np.abs(half) + np.sqrt(np.maximum(root, 0)), np.sqrt(np.maximum(det, 0))), 1e-300)


def trace(f: WallField, seeds, sign=1, step=0.25, max_length=2.0, max_steps=4000):
    """Lines from `seeds` (n, 2) along (sign = 1) or against (-1) the shear. Returns a list of (m, 2) index positions.

    Fourth-order Runge-Kutta in the arc length. The step is chosen so that neither index changes by more than `step`,
    so it follows the local size of the grid; it is shorter where the direction turns by more than TURN degrees within it
    or changes quickly from one line to the next (attachment and separation lines, see _stiffness). The tangents jump
    from one face to the next, and a step across such an
    edge would lose its order; therefore a step that would leave its face is shortened so that it ends on the edge.
    If both faces beside an edge send the line to it, the line runs along the edge, or ends there if the wing is folded
    by more than FOLD degrees: at the sharp end of the tip the flow leaves the surface.
    A line also ends on the trailing edge, on the symmetry plane, where the shear turns by more than 90 degrees within
    one step, where it stops making way (both happen at points without shear), or after `max_length` metres.
    """
    q = np.array(seeds, float)
    n, size, top = len(q), np.array([f.ni, f.nj]), f.nj - 1e-6          # the lines stay just off the pole
    q[:, 1] = np.minimum(q[:, 1], top)
    rows, steps = [q.copy()], np.zeros(n, int)
    alive, length = np.arange(n), np.zeros(n)
    x, face = q.copy(), np.clip(np.floor(q).astype(int), 0, size - 1)
    rim, way = np.full(n, -1), np.ones(n, int)      # the index in which a line sits on an edge (or -1), and the way it came
    place, done = f.point(q), np.zeros(n)           # position and length when the progress was last looked at
    for count in range(1, max_steps + 1):
        m = np.arange(len(x))
        k1, d1 = f.rate(x, face)
        slide, stop = np.zeros(len(x), bool), np.zeros(len(x), bool)
        share = lambda k, b: way[b] * sign * k[np.arange(len(b)), rim[b]] / np.abs(k).max(1)        # into the face ahead
        b = np.flatnonzero(rim >= 0)
        b = b[share(k1[b], b) < -1e-9]                                  # the face ahead sends the line back
        if len(b):
            y, behind = f.across(x[b], face[b], rim[b], -way[b])
            k, d = f.rate(y, behind)
            takes = share(k, b) < 1e-9
            sharp = (f.plane(x[b], face[b]) * f.plane(y, behind)).sum(1) < np.cos(np.radians(FOLD))
            c = b[takes]
            x[c], face[c], k1[c], d1[c], way[c] = y[takes], behind[takes], k[takes], d[takes], -way[c]
            stop[b[~takes & sharp]] = True
            slide[b[~takes & ~sharp]] = True

        h = step / np.maximum(np.abs(k1).max(1), 1e-300)
        near = np.flatnonzero((face[:, 1] == f.nj - 1) & (sign * k1[:, 1] > 0))        # not more than half the way to the pole
        h[near] = np.minimum(h[near], 0.5 * (f.nj - x[near, 1]) / np.abs(k1[near, 1]))
        h = np.minimum(h, 1.5 / _stiffness(f, x, k1, face))
        new, bend = _runge_kutta(f, x, sign * h[:, None], k1, face, d1)
        for _ in range(8):
            b = np.flatnonzero(bend < np.cos(np.radians(TURN)))
            if not len(b):
                break
            h[b] *= 0.5
            new[b], bend[b] = _runge_kutta(f, x[b], sign * h[b, None], k1[b], face[b], d1[b])
        if slide.any():                                                 # one index stays, the line follows the shared edge
            b = np.flatnonzero(slide)
            e = f.tangents(x[b], face[b])[np.arange(len(b)), 1 - rim[b]]
            go = np.where((f.shear(x[b]) * e).sum(1) * sign >= 0, 1.0, -1.0)
            new[b] = x[b]
            new[b, 1 - rim[b]] += go * step
            h[b] = step * np.linalg.norm(e, axis=1)
            d1[b] = sign * go[:, None] * e / np.linalg.norm(e, axis=1, keepdims=True)
        # the first edge that the step would pass
        d = new - x
        end = np.where(d > 0, face + 1.0, face)
        end[:, 1] = np.minimum(end[:, 1], top)
        part = np.where((new - end) * np.sign(d) > 0, (end - x) / np.where(d == 0, 1.0, d), np.inf)
        a = part.argmin(1)
        part = np.maximum(part[m, a], 0.0)
        cut = np.flatnonzero(part < np.inf)
        if len(cut):
            x0, f0, line = x[cut], face[cut], np.arange(len(cut))
            low, high = f0.astype(float), np.minimum(f0 + 1.0, [np.inf, top])
            c, level, part = a[cut], end[cut, a[cut]], part[cut]
            y = x0 + part[:, None] * d[cut]                             # exact for the lines that slide
            for _ in range(8):                                          # the length for which the step ends on the edge
                go = np.flatnonzero(~slide[cut] & (part > 1e-12))
                if not len(go):
                    break
                y[go] = _runge_kutta(f, x0[go], sign * (h[cut] * part)[go, None], k1[cut][go], f0[go])
                # the path is curved: if it is outside in the other index, that edge is reached first
                o = 1 - c
                z = y[line, o]
                other = ~slide[cut] & ((z > high[line, o] + 1e-10) | (z < low[line, o] - 1e-10))
                level = np.where(other, np.where(z > high[line, o], high[line, o], low[line, o]), level)
                c = np.where(other, o, c)
                far = y[line, c] - x0[line, c]
                part[go] *= np.clip((level - x0[line, c]) / np.where(far == 0, 1.0, far), 0.0, 2.0)[go]
            y[line, c] = level
            a[cut] = c
            d[cut] = np.where(slide[cut, None], d[cut], y - x0 + 1e-300 * d[cut])
            d[cut, c] = np.where(level == high[line, c], 1.0, -1.0)     # the way it leaves the face
            new[cut], h[cut] = y, h[cut] * part
        new = np.clip(new, face, np.minimum(face + 1.0, [np.inf, top]))
        # the next face
        going, on, to = face.copy(), np.where(slide, rim, -1), way.copy()
        turn = np.where(d[m, a] > 0, 1, -1)
        going[cut, a[cut]] += turn[cut]
        c = cut[~slide[cut]]
        on[c], to[c] = a[c], turn[c]
        over = (going[:, 0] < 0) | (going[:, 0] >= f.ni)
        edge = (over & (going[:, 1] < f.jt)) | (going[:, 1] < 0)        # the trailing edge or the symmetry plane
        w = np.flatnonzero(over & ~edge)                                # on the rounded tip xi closes on itself
        new[w, 0] -= np.sign(going[w, 0]) * f.ni
        going[w, 0] %= f.ni
        w = np.flatnonzero(new[:, 1] >= top)                            # over the pole to its other side
        new[w, 0] = (new[w, 0] + f.ni / 2) % f.ni
        going[w, 0], going[w, 1], on[w] = np.floor(new[w, 0]).astype(int), f.nj - 1, -1
        going = np.clip(going, 0, size - 1)

        ok = ~stop & ((d1 * f.rate(new, going)[1]).sum(1) >= 0.0)
        length[alive] += h
        full = np.full((n, 2), np.nan)
        full[alive[ok]] = new[ok]
        rows.append(full)
        steps[alive[ok]] += 1
        go = ok & ~edge & (length[alive] < max_length)
        if count % 40 == 0:
            p, i = f.point(new), alive
            go &= np.linalg.norm(p - place[i], axis=1) > 0.2 * (length[i] - done[i])
            place[i], done[i] = p, length[i]
        alive, x, face, rim, way = alive[go], new[go], going[go], on[go], to[go]
        if not len(alive):
            break
    p = np.stack(rows)                                                  # (steps, lines, 2)
    p = [p[:steps[m] + 1, m] for m in range(n)]
    return [a[np.r_[True, np.abs(np.diff(a, axis=0)).max(1) > 1e-9]] for a in p]            # no steps of zero length


def both_ways(f, seeds, **kw):
    """Whole lines through the seeds, running downstream, and the position of the seed in each."""
    down, up = trace(f, seeds, 1, **kw), trace(f, seeds, -1, **kw)
    return [np.concatenate([b[:0:-1], a]) for a, b in zip(down, up)], [len(b) - 1 for b in up]


# ---------------------------------------------------------------- even spacing
def resample(q, p, spacing):
    """Points at even distances along a line: index positions and arc lengths. Index xi may jump by ni on the tip."""
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    m = max(2, int(np.ceil(s[-1] / spacing)) + 1)
    return s, np.linspace(0.0, s[-1], m)


class Placer:
    """Places lines so that they keep a distance `sep` where they start and end when they come closer than `close`.

    New lines start in the middle of the largest gap. Distances are straight distances between points whose surface
    normals differ by less than 90 degrees, so the upper and the lower side do not see each other at the thin
    trailing edge.
    """

    def __init__(self, f: WallField, sep, close=0.55, shortest=2.5):
        self.f, self.sep, self.close, self.shortest = f, sep, close * sep, shortest * sep
        self.lines = []
        self.P, self.N = np.empty((0, 3)), np.empty((0, 3))
        self.tree = None
        q = self._cover(0.5 * sep)
        self.q, self.cp, self.cn = q, f.point(q), f.normal(q)
        self.ctree = cKDTree(self.cp)
        self.gap = np.full(len(q), 10.0 * sep)

    def _cover(self, spacing):
        """Index positions that cover the wing evenly, one per spacing squared."""
        n, out = self.f.node, []
        lx = np.linalg.norm(n[1:] - n[:-1], axis=-1)
        ly = np.linalg.norm(n[:, 1:] - n[:, :-1], axis=-1)
        lx, ly = 0.5 * (lx[:, 1:] + lx[:, :-1]), 0.5 * (ly[1:] + ly[:-1])
        # rows across the span of a face are always complete; along the section, faces shorter than the spacing are thinned
        arc = np.cumsum(lx, 0)
        for j in range(self.f.nj):
            m = max(1, round(float(np.median(ly[:, j])) / spacing))
            s = np.r_[0.0, arc[:, j]]
            t = np.arange(0.5 * spacing, s[-1], spacing)
            xi = np.interp(t, s, np.arange(self.f.ni + 1))
            for v in (np.arange(m) + 0.5) / m:
                out.append(np.stack([xi, np.full(len(xi), j + v)], 1))
        q = np.concatenate(out)
        if self.f.jt < self.f.nj:                                       # the rings close up towards the pole
            keep, p = [], self.f.point(q)
            tip = np.flatnonzero(q[:, 1] > self.f.jt)
            seen = cKDTree(p[tip])
            free = np.ones(len(tip), bool)
            for a in range(len(tip)):
                if free[a]:
                    keep.append(tip[a])
                    free[seen.query_ball_point(p[tip[a]], 0.7 * spacing)] = False
            q = np.concatenate([q[q[:, 1] <= self.f.jt], q[keep]])
        return q

    def distance(self, p, n):
        """Distance to the nearest point of an accepted line on the same side of the wing (nan if none within 3 sep)."""
        out = np.full(len(p), np.nan)
        if self.tree is None:
            return out
        d, i = self.tree.query(p, k=12, distance_upper_bound=3 * self.sep)
        ok = np.isfinite(d)
        same = np.einsum("nd,nkd->nk", n, self.N[np.where(ok, i, 0)]) > 0
        d = np.where(ok & same, d, np.inf).min(1)
        return np.where(np.isfinite(d), d, np.nan)

    def offer(self, q, at):
        """Take the part of line q round position `at` that keeps its distance. Returns True if a line was added."""
        f = self.f
        p = f.point(q)
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        if s[-1] < self.shortest:
            return False
        t = np.unique(np.r_[np.linspace(0, s[-1], int(np.ceil(s[-1] / (0.3 * self.sep))) + 1), s[at]])
        ps = np.stack([np.interp(t, s, p[:, d]) for d in range(3)], 1)
        ns = np.stack([np.interp(t, s, c) for c in f.normal(q).T], 1)
        ns /= np.linalg.norm(ns, axis=1, keepdims=True)
        near = ~(np.nan_to_num(self.distance(ps, ns), nan=np.inf) >= self.close)
        c = int(np.searchsorted(t, s[at]))
        if near[c]:
            return False
        a, b = c, c
        while a > 0 and not near[a - 1]:
            a -= 1
        while b < len(t) - 1 and not near[b + 1]:
            b += 1
        a, b = self._no_return(ps, ns, t, a, b, c)
        if t[b] - t[a] < self.shortest:
            return False
        inside = (s > t[a]) & (s < t[b])
        w = np.interp([t[a], t[b]], s, np.arange(len(s)))
        ends = [self._between(q, x) for x in w]
        self.lines.append(np.concatenate([ends[0][None], q[inside], ends[1][None]]))
        self.P, self.N = np.concatenate([self.P, ps[a:b + 1]]), np.concatenate([self.N, ns[a:b + 1]])
        self.tree = cKDTree(self.P)
        for m, hits in zip(range(a, b + 1), self.ctree.query_ball_point(ps[a:b + 1], 3.0 * self.sep)):
            hits = np.asarray(hits, int)
            hits = hits[self.cn[hits] @ ns[m] > 0]
            self.gap[hits] = np.minimum(self.gap[hits], np.linalg.norm(self.cp[hits] - ps[m], axis=1))
        return True

    def _between(self, q, x):
        a = min(int(x), len(q) - 2)
        d = q[a + 1] - q[a]
        d[0] -= self.f.ni * np.round(d[0] / self.f.ni)
        return self.f.wrap((q[a] + (x - a) * d)[None])[0]

    def _no_return(self, p, n, t, a, b, c):
        """Shorten a line that comes back to itself (a spiral), looking outwards from the seed."""
        tree = cKDTree(p)
        for m, hits in enumerate(tree.query_ball_point(p, self.close)):
            hits = np.asarray(hits)
            hits = hits[(np.abs(t[hits] - t[m]) > 3 * self.close) & (n[hits] @ n[m] > 0)]
            if m > c and ((hits < m) & (hits >= a)).any():
                b = min(b, m - 1)
            if m < c and ((hits > m) & (hits <= b)).any():
                a = max(a, m + 1)
        return a, b

    def fill(self, first, batch=60, limit=900):
        """Start with the seeds `first`, then fill the largest gaps until none is wider than `sep` on each side."""
        lines, at = both_ways(self.f, first)
        for q, k in zip(lines, at):
            self.offer(q, k)
        for _ in range(200):
            order = np.argsort(-self.gap, kind="stable")
            order = order[self.gap[order] >= self.sep]
            if not len(order) or len(self.lines) >= limit:
                break
            chosen, blocked = [], np.zeros(len(self.gap), bool)
            for i in order[:20000]:
                if not blocked[i]:
                    chosen.append(i)
                    blocked[self.ctree.query_ball_point(self.cp[i], 2.5 * self.sep)] = True
                    if len(chosen) == batch:
                        break
            lines, at = both_ways(self.f, self.q[chosen])
            for i, q, k in zip(chosen, lines, at):
                if self.gap[i] >= self.sep and not self.offer(q, k):
                    self.gap[i] = 0.0                                   # no line of useful length fits here
        return self.lines


def first_seeds(f: WallField, sep, x_c=0.5):
    """One seed per `sep` of span at half chord, upper and lower side."""
    y = np.arange(0.5 * sep, SEMISPAN - 0.25 * sep, sep)
    ys = f.node[f.ni // 2, :f.jt + 1, 1]
    eta = np.interp(y, ys, np.arange(f.jt + 1))
    out = []
    for side in (0, 1):                                                 # the section shape is the same at every y
        half = f.ni // 2
        i = np.arange(0, half + 1) if side == 0 else np.arange(half, f.ni + 1)
        x = (f.node[i, 0, 0] - x_le(0.0)) / chord(0.0)
        o = np.argsort(x)
        out.append(np.stack([np.full(len(y), np.interp(x_c, x[o], i[o])), eta], 1))
    a = np.concatenate(out)
    n = np.tile(np.arange(len(y)), 2)
    # every fourth, then every second, then the rest: the first lines of the file are an even, coarser set
    return a[np.argsort(np.where(n % 4 == 0, 0, np.where(n % 2 == 0, 1, 2)), kind="stable")]


def place(f: WallField, sep=0.007, most=600):
    """Evenly spaced lines. If there are more than `most`, the spacing is widened and the lines are placed again."""
    for _ in range(5):
        lines = Placer(f, sep).fill(first_seeds(f, sep), limit=2 * most)
        if len(lines) <= most:
            break
        sep *= 1.03 * len(lines) / most
    return lines, sep


# ---------------------------------------------------------------- output
def finish(f: WallField, q, lift=LIFT):
    """Positions off the wall, friction coefficient, travel time and arc length of one line (all its points)."""
    p, n, cf = f.point(q), f.normal(q), f.cf(q)
    ds = np.linalg.norm(np.diff(p, axis=0), axis=1)
    # u_tau / U_inf = sqrt(tau / rho_w) / U_inf = sqrt(cf / 2 * rho_inf / rho_w)
    speed = SPEED * np.sqrt(np.maximum(cf, 1e-6) / 2.0 / f._centred(f.rho_u, q))
    time = np.r_[0.0, np.cumsum(ds / C_REF * 2.0 / (speed[1:] + speed[:-1]))]
    return p + lift * n, cf, time, np.r_[0.0, np.cumsum(ds)]


def thin(p, extra, tol, tol_extra, longest=np.inf):
    """Indices to keep so that straight pieces stay within `tol` of the line and `extra` values within `tol_extra`."""
    keep = np.zeros(len(p), bool)
    keep[[0, -1]] = True
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    stack = [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        w = ((s[a + 1:b] - s[a]) / max(s[b] - s[a], 1e-300))[:, None]
        e = np.linalg.norm(p[a + 1:b] - (p[a] + w * (p[b] - p[a])), axis=1) / tol
        for c, t in zip(extra, tol_extra):
            e = np.maximum(e, np.abs(c[a + 1:b] - (c[a] + w[:, 0] * (c[b] - c[a]))) / t)
        m = int(np.argmax(e))
        if e[m] > 1.0 or s[b] - s[a] > longest:
            m = m if e[m] > 1.0 else int(np.argmin(np.abs(s[a + 1:b] - 0.5 * (s[a] + s[b]))))
            m += a + 1
            keep[m] = True
            stack += [(a, m), (m, b)]
    return np.flatnonzero(keep)

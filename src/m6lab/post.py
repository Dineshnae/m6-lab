"""Forces, section cuts, tap interpolation, shock position and section normal force."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import ref
from .io import Surface, face_pairs


# ---------------------------------------------------------------- forces
def forces(s: Surface, alpha_deg, s_ref=ref.S_REF, c_ref=ref.C_REF, centre=ref.MOMENT_CENTRE) -> dict:
    """CL, CD (pressure and viscous parts) and CMy from cp and cf on the wing faces.

    Force coefficient vector per face: (-cp n + cf) A / S, n out of the wing. The open root plane
    only affects the side force, because cp is relative to p_inf and the root normal is along y.
    Nose-up moment about +y is positive. Without cf the viscous parts are NaN and CD = CDp.
    """
    cp = np.asarray(s.face_values("cp"), float)
    A = s.areas[:, None]
    fp = -cp[:, None] * s.normals * A / s_ref
    has_cf = "cf" in s.cell_data or "cf" in s.point_data
    fv = np.asarray(s.face_values("cf"), float) * A / s_ref if has_cf else None
    r = s.centres - np.asarray(centre, float)
    a = np.radians(alpha_deg)
    lift = np.array([-np.sin(a), 0.0, np.cos(a)])
    drag = np.array([np.cos(a), 0.0, np.sin(a)])

    def my(f):
        return float((r[:, 2] * f[:, 0] - r[:, 0] * f[:, 2]).sum() / c_ref)

    Fp = fp.sum(0)
    out = dict(CLp=float(Fp @ lift), CDp=float(Fp @ drag), CMyp=my(fp))
    if has_cf:
        Fv = fv.sum(0)
        out.update(CLv=float(Fv @ lift), CDv=float(Fv @ drag), CMyv=my(fv))
    else:
        out.update(CLv=np.nan, CDv=np.nan, CMyv=np.nan)
    for k in ("CL", "CD", "CMy"):
        v = out[k + "v"]
        out[k] = out[k + "p"] + (0.0 if np.isnan(v) else v)
    out.update(S_ref=float(s_ref), c_ref=float(c_ref), moment_centre=list(map(float, centre)),
               wetted_area=float(s.areas.sum()))
    return out


def y_plus_stats(s: Surface) -> dict:
    """min, area-weighted mean and max; `mean_faces` is the plain mean that OpenFOAM prints."""
    y = np.asarray(s.face_values("y_plus"), float)
    return dict(min=float(y.min()), mean=float(np.average(y, weights=s.areas)), max=float(y.max()),
                mean_faces=float(y.mean()))


# ---------------------------------------------------------------- section cuts
@dataclass
class Section:
    """An ordered cut: starts at the trailing edge, runs along the lower side, ends on the upper side.

    `xz` are the corner points of the cut line, `s_xz` their arc length. `s`, `x`, `z`, `value` are
    the positions that carry data (segment midpoints for face data, corners for node data).
    """
    y: float
    xz: np.ndarray
    s_xz: np.ndarray
    i_le: int
    s: np.ndarray
    x: np.ndarray
    z: np.ndarray
    value: np.ndarray
    surface: np.ndarray          # 'upper', 'lower' or 'base' (blunt trailing edge)
    x_le: float
    chord: float

    @property
    def x_c(self):
        return (self.x - self.x_le) / self.chord

    @property
    def eta(self):
        return self.y / ref.B_SEMI

    def branch(self, surface):
        """x_c and value of one surface, sorted by x_c."""
        k = self.surface == surface
        o = np.argsort(self.x_c[k], kind="stable")
        return self.x_c[k][o], self.value[k][o]

    def table(self):
        return pd.DataFrame(dict(eta=self.eta, x_c=self.x_c, surface=self.surface, cp=self.value))

    def _arc_of_x(self, x, surface):
        k = slice(self.i_le, None) if surface == "upper" else slice(0, self.i_le + 1)
        xb, sb = self.xz[k, 0], self.s_xz[k]
        if surface == "lower":
            xb, sb = xb[::-1], sb[::-1]
        xb = np.maximum.accumulate(xb)
        j = np.r_[True, np.diff(xb) > 0]
        return np.interp(x, xb[j], sb[j])

    def _arc_of_point(self, x, z, surface):
        a, b = self.xz[:-1], self.xz[1:]
        d = b - a
        L2 = np.maximum((d**2).sum(1), 1e-300)
        out = np.empty(len(x))
        seg = np.arange(len(a))
        for i, (px, pz, sf) in enumerate(zip(x, z, surface)):
            t = np.clip(((px - a[:, 0]) * d[:, 0] + (pz - a[:, 1]) * d[:, 1]) / L2, 0, 1)
            q = (a[:, 0] + t * d[:, 0] - px) ** 2 + (a[:, 1] + t * d[:, 1] - pz) ** 2
            if sf == "upper":
                q = np.where(seg >= self.i_le, q, np.inf)
            elif sf == "lower":
                q = np.where(seg < self.i_le, q, np.inf)
            j = int(np.argmin(q))
            out[i] = self.s_xz[j] + t[j] * np.sqrt(L2[j])
        return out

    def at(self, x, surface, z=None, method="x"):
        """Value at physical x on a surface.

        method 'x': same streamwise position on the named surface (project default).
        method 'position': nearest point of the section to (x, z).
        In both cases the value is linear in arc length around the section, so a point ahead of the
        first upper data point is interpolated across the nose, not held constant.
        """
        x = np.atleast_1d(np.asarray(x, float))
        surface = np.broadcast_to(np.asarray(surface, object), x.shape)
        if method == "x":
            arc = np.empty(len(x))
            for sf in ("upper", "lower"):
                k = surface == sf
                arc[k] = self._arc_of_x(x[k], sf)
        elif method == "position":
            arc = self._arc_of_point(x, np.atleast_1d(np.asarray(z, float)), surface)
        else:
            raise ValueError("method must be 'x' or 'position'")
        k = self.surface != "base"
        return np.interp(arc, self.s[k], self.value[k])


def _chains(e0, e1):
    """Order segments (pairs of node keys) into chains. Returns list of (segments, nodes, closed)."""
    from collections import defaultdict

    adj = defaultdict(list)
    for i, (a, b) in enumerate(zip(e0, e1)):
        adj[a].append(i)
        adj[b].append(i)
    if any(len(v) > 2 for v in adj.values()):
        raise ValueError("cut line branches: the surface is not manifold here")
    used = np.zeros(len(e0), bool)
    out = []
    starts = [k for k, v in adj.items() if len(v) == 1] + list(adj)
    for n0 in starts:
        if all(used[i] for i in adj[n0]):
            continue
        n, segs, nodes = n0, [], [n0]
        while True:
            nxt = [i for i in adj[n] if not used[i]]
            if not nxt:
                break
            i = nxt[0]
            used[i] = True
            n = e1[i] if e0[i] == n else e0[i]
            segs.append(i)
            nodes.append(n)
            if n == n0:
                break
        out.append((segs, nodes, nodes[0] == nodes[-1]))
    return out


def surface_gradient(s: Surface, v, max_angle_deg=80.0):
    """Least-squares tangential gradient of face data from edge neighbours.

    Neighbours across an edge sharper than max_angle_deg (the trailing edge) are ignored.
    Also returns the neighbourhood minimum and maximum, used as a limiter.
    """
    a, b, _ = face_pairs(s.faces, len(s.points))
    ok = np.einsum("ij,ij->i", s.normals[a], s.normals[b]) > np.cos(np.radians(max_angle_deg))
    a, b = a[ok], b[ok]
    i, j = np.r_[a, b], np.r_[b, a]
    n = s.normals
    h = np.where(np.abs(n[:, [1]]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]])
    t1 = np.cross(h, n)
    t1 /= np.linalg.norm(t1, axis=1)[:, None]
    t2 = np.cross(n, t1)
    d = s.centres[j] - s.centres[i]
    w = 1.0 / np.maximum((d**2).sum(1), 1e-300)
    d1, d2 = (d * t1[i]).sum(1), (d * t2[i]).sum(1)
    dv = v[j] - v[i]
    N = s.n_faces
    m11, m12, m22 = (np.bincount(i, w * q, N) for q in (d1 * d1, d1 * d2, d2 * d2))
    r1, r2 = (np.bincount(i, w * q * dv, N) for q in (d1, d2))
    det = m11 * m22 - m12**2
    good = det > 1e-8 * np.maximum(m11 * m22, 1e-300)
    det = np.where(good, det, 1.0)
    g1 = np.where(good, (m22 * r1 - m12 * r2) / det, 0.0)
    g2 = np.where(good, (m11 * r2 - m12 * r1) / det, 0.0)
    lo, hi = v.copy(), v.copy()
    np.minimum.at(lo, i, v[j])
    np.maximum.at(hi, i, v[j])
    return g1[:, None] * t1 + g2[:, None] * t2, lo, hi


def cut(s: Surface, y, name="cp", chord="planform") -> Section:
    """Cut the wing at span position y (m).

    Face data: each cut face gives one point at the middle of its cut segment. The face value is
    moved there with a limited surface gradient (never outside the range of the neighbours), because
    the face centre is usually not at y. Node data: linear interpolation along the cut edges.
    x_c = (x - x0)/c. chord='planform': leading edge and chord of the sharp-edge planform (project grids).
    'aligned': the cut's own leading edge, planform chord; for foreign grids whose leading edge is not
    exactly on our line (the NPARC grid is up to 0.006 c ahead). 'cut': extent of the cut itself.
    """
    pts, f = s.points, s.faces
    d = pts[:, 1] - y
    eps = 1e-9 * ref.B_SEMI
    d = np.where(np.abs(d) < eps, eps, d)          # a grid line exactly on the plane is nudged
    corner = np.where(f < 0, f[:, [2]], f)
    pos = d[corner] > 0
    hit = np.flatnonzero(pos.any(1) & ~pos.all(1))
    if not len(hit):
        raise ValueError(f"plane y={y} does not cut the surface")
    e0, e1 = [], []
    for i in hit:
        c = f[i][f[i] >= 0]
        e = [(min(p, q), max(p, q)) for p, q in zip(c, np.roll(c, -1)) if (d[p] > 0) != (d[q] > 0)]
        if len(e) != 2:
            raise ValueError("a warped face is cut more than once")
        e0.append(e[0])
        e1.append(e[1])
    ch = _chains(e0, e1)

    def corner_xyz(nodes):
        p = np.array([n[0] for n in nodes])
        q = np.array([n[1] for n in nodes])
        t = d[p] / (d[p] - d[q])
        return pts[p] + t[:, None] * (pts[q] - pts[p]), p, q, t

    length = [np.linalg.norm(np.diff(corner_xyz(c[1])[0], axis=0), axis=1).sum() for c in ch]
    k = int(np.argmax(length))
    if sum(length) - length[k] > 0.01 * length[k]:
        raise ValueError(f"cut at y={y} is in {len(ch)} pieces; the surface has gaps")
    segs, nodes, closed = ch[k]
    segs = np.array([hit[i] for i in segs])
    P, p, q, t = corner_xyz(nodes)

    if closed:                                    # rotate so that the trailing edge comes first
        r = int(np.argmax(P[:-1, 0]))
        order = np.r_[np.arange(r, len(segs)), np.arange(0, r)]
        segs = segs[order]
        no = np.r_[order, r]
        P, p, q, t = P[no], p[no], q[no], t[no]
    le = int(np.argmin(P[:, 0]))
    if le == 0 or le == len(P) - 1:
        raise ValueError("cut has no leading edge between its ends")
    if P[: le + 1, 2].mean() > P[le:, 2].mean():   # lower side first
        P, p, q, t, segs = P[::-1], p[::-1], q[::-1], t[::-1], segs[::-1]
        le = len(P) - 1 - le
    xz = P[:, [0, 2]]
    s_xz = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xz, axis=0), axis=1))]
    if chord == "planform":
        x0, c = float(ref.x_le(y)), float(ref.chord(y))
    elif chord == "aligned":
        x0, c = float(P[:, 0].min()), float(ref.chord(y))
    elif chord == "cut":
        x0, c = float(P[:, 0].min()), float(np.ptp(P[:, 0]))
    else:
        raise ValueError("chord must be 'planform', 'aligned' or 'cut'")

    dx, dz = np.diff(xz[:, 0]), np.diff(xz[:, 1])
    base = (np.abs(dz) > np.abs(dx)) & ((xz[:-1, 0] + xz[1:, 0]) / 2 > xz[:, 0].min() + 0.98 * np.ptp(xz[:, 0]))
    if name in s.cell_data:
        v = np.asarray(s.cell_data[name], float)
        g, lo, hi = surface_gradient(s, v)
        mid = 0.5 * (P[1:] + P[:-1])
        val = v[segs] + np.einsum("ij,ij->i", g[segs], mid - s.centres[segs])
        val = np.clip(val, lo[segs], hi[segs])
        sd, xd, zd = 0.5 * (s_xz[1:] + s_xz[:-1]), mid[:, 0], mid[:, 2]
        side = np.where(np.arange(len(segs)) >= le, "upper", "lower").astype(object)
        side[base] = "base"
    else:
        v = np.asarray(s.point_data[name], float)
        val = v[p] + t * (v[q] - v[p])
        sd, xd, zd = s_xz, P[:, 0], P[:, 2]
        side = np.where(np.arange(len(P)) > le, "upper", "lower").astype(object)
        inner = np.r_[False, base[1:] & base[:-1], False]
        side[inner] = "base"
    return Section(float(y), xz, s_xz, le, sd, xd, zd, val, side, x0, c)


def cut_stations(s: Surface, name="cp", chord="planform") -> dict:
    return {k: cut(s, eta * ref.B_SEMI, name, chord) for k, eta in ref.STATIONS.items()}


def sections_table(sections: dict) -> pd.DataFrame:
    """sections.csv: eta, x_c, surface, cp. Blunt-base points are left out."""
    df = pd.concat([sec.table().assign(eta=ref.STATIONS[k]) for k, sec in sections.items()])
    return df[df.surface != "base"].reset_index(drop=True)


def at_taps(sections: dict, taps: pd.DataFrame, method="x") -> np.ndarray:
    """Solution at the tap holes. `taps` comes from exp.* (needs section, surface, x_m, z_m).

    Taps keep their distance from the leading edge: they move with sec.x_le, which is our planform line
    unless the cut was made with chord='aligned' or 'cut'.
    """
    out = np.full(len(taps), np.nan)
    for k, sec in sections.items():
        i = np.flatnonzero(taps.section.to_numpy() == k)
        if len(i):
            t = taps.iloc[i]
            surf = t.surface.to_numpy(object)
            if method == "position":       # the nose tap may sit on either side of our nose
                surf = np.where(t.tap.to_numpy() == 1, "any", surf)
            out[i] = sec.at(t.x_m.to_numpy() + sec.x_le - float(ref.x_le(sec.y)), surf, t.z_m.to_numpy(), method)
    return out


# ---------------------------------------------------------------- shocks
SHOCK_WINDOW = 0.02          # chordwise width of the difference used on dense data
SHOCK_RANGE = (0.05, 0.95)   # x/c range searched: leaves out the nose recompression and trailing edge


def shock_position(x_c, cp, mach, dense=True, window=SHOCK_WINDOW, x_range=SHOCK_RANGE) -> dict:
    """Shock = steepest compression, the largest dCp/d(x/c) on one surface within x_range.

    dense=True (a CFD cut): difference over a fixed window; position is the window centre and
    half_width = max(window, local point spacing)/2.
    dense=False (taps, or CFD sampled at the taps): difference between neighbouring points; position
    is the middle of the interval and half_width is half the tap spacing.
    is_shock is True when Cp is below critical upstream of the jump and the jump is at least 0.1.
    With a double shock only the steepest is returned; `second_x_c` and `second_ratio` describe the
    next steepest at least 0.1 c away, so that a switch between branches can be seen.
    """
    x_c, cp = np.asarray(x_c, float), np.asarray(cp, float)
    o = np.argsort(x_c, kind="stable")
    x_c, cp = x_c[o], cp[o]
    j = np.r_[True, np.diff(x_c) > 1e-9]
    x_c, cp = x_c[j], cp[j]
    if dense:
        lo, hi = max(x_range[0], x_c[0] + window / 2), min(x_range[1], x_c[-1] - window / 2)
        xs = np.arange(lo, hi, 5e-4)
        a, b = np.interp(xs - window / 2, x_c, cp), np.interp(xs + window / 2, x_c, cp)
        w = np.full(len(xs), window)
    else:
        a, b, w = cp[:-1], cp[1:], np.diff(x_c)
        xs = 0.5 * (x_c[1:] + x_c[:-1])
        k = (xs >= x_range[0]) & (xs <= x_range[1])
        xs, a, b, w = xs[k], a[k], b[k], w[k]
    if len(xs) == 0:
        raise ValueError("no points in the shock search range")
    g = (b - a) / w
    i = int(np.argmax(g))
    half = w[i] / 2
    if dense:
        n = np.searchsorted(x_c, xs[i])
        n = min(max(n, 1), len(x_c) - 1)
        half = max(half, (x_c[n] - x_c[n - 1]) / 2)
    far = np.abs(xs - xs[i]) >= 0.1
    if far.any():
        m = np.flatnonzero(far)[np.argmax(g[far])]
        x2, r2 = float(xs[m]), float(g[m] / g[i]) if g[i] > 0 else np.nan
    else:
        x2, r2 = np.nan, np.nan
    return dict(x_c=float(xs[i]), half_width=float(half), dcp_dx=float(g[i]), cp_up=float(a[i]),
                cp_down=float(b[i]), is_shock=bool(a[i] < ref.cp_critical(mach) and b[i] - a[i] >= 0.1),
                second_x_c=x2, second_ratio=r2)


def shock_table(sections: dict, mach) -> pd.DataFrame:
    rows = []
    for k, sec in sections.items():
        for sf in ("upper", "lower"):
            rows.append(dict(section=k, eta=ref.STATIONS[k], surface=sf,
                             **shock_position(*sec.branch(sf), mach)))
    return pd.DataFrame(rows)


def shock_table_taps(taps: pd.DataFrame, cp, mach) -> pd.DataFrame:
    """Shock positions from values at the taps, in fractions of the sharp chord."""
    d = taps.assign(_cp=np.asarray(cp, float))
    rows = []
    for (k, sf), g in d.groupby(["section", "surface"]):
        rows.append(dict(section=k, eta=ref.STATIONS[k], surface=sf,
                         **shock_position(g.x_c_sharp, g._cp, mach, dense=False)))
    return pd.DataFrame(rows).sort_values(["section", "surface"], ascending=[True, False],
                                          ignore_index=True)


def shock_region(taps: pd.DataFrame, cp_exp, mach, half=0.05) -> np.ndarray:
    """True for taps within `half` chord of the steepest pressure rise in the DATA.

    Applied per section to a surface only where that rise is a shock (is_shock), so shock-free lower
    surfaces keep all their taps in the outside-shock metrics.
    """
    t = shock_table_taps(taps, cp_exp, mach)
    out = np.zeros(len(taps), bool)
    for r in t[t.is_shock].itertuples():
        out |= ((taps.section == r.section) & (taps.surface == r.surface)
                & ((taps.x_c_sharp - r.x_c).abs() <= half + 1e-9)).to_numpy()
    return out


# ---------------------------------------------------------------- section normal force
def section_cn(taps: pd.DataFrame, cp) -> pd.DataFrame:
    """Section normal-force coefficient by the tap quadrature: integral of (Cp_lower - Cp_upper).

    Use it for tunnel data and for the simulation sampled at the taps, never against a dense CFD
    integral. Trapezoid in x_c_sharp. Both curves start at x/c 0 with the nose tap value and end at
    x/c 1 with the mean of the last upper and lower taps. It is not a measured lift.
    """
    d = taps.assign(_cp=np.asarray(cp, float))
    rows = []
    for k, g in d.groupby("section"):
        nose = float(g._cp[g.tap == 1].iloc[0])
        br = {sf: g[(g.surface == sf) & (g.tap != 1)].sort_values("x_c_sharp") for sf in ("upper", "lower")}
        te = 0.5 * sum(float(b._cp.iloc[-1]) for b in br.values())
        I = {sf: np.trapezoid(np.r_[nose, b._cp, te], np.r_[0.0, b.x_c_sharp, 1.0]) for sf, b in br.items()}
        rows.append(dict(section=k, eta=ref.STATIONS[k], cn=float(I["lower"] - I["upper"])))
    return pd.DataFrame(rows)


def section_cn_dense(sec: Section) -> float:
    """Normal-force coefficient of a dense cut (for CFD-to-CFD comparison)."""
    k = sec.surface != "base"
    x, v = sec.x_c[k], sec.value[k]
    # closed path trailing edge -> lower -> nose -> upper -> trailing edge
    x, v = np.r_[1.0, x, 1.0], np.r_[0.5 * (v[0] + v[-1]), v, 0.5 * (v[0] + v[-1])]
    return float(-np.trapezoid(v, x))

"""The flow close to the leading edge: where the boundary layer becomes turbulent, the skin friction there, and whether the flow separates behind it.

The eddy viscosity comes from the stored solutions (evidence/boundary_layer.py, one JSON file), the skin friction from the wing surfaces of the case
records, NASA's skin friction from the two files that hold it."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from m6lab import io, post, ref

from .verify import use

STATION, STATIONS = 3, (2, 3, 4, 5)                        # the station of the figure (0.65 of the semispan); those of the table
BANDS = ((0.0, 0.01), (0.01, 0.02), (0.05, 0.10))          # x/c, upper side: the friction is averaged over them
FRONT = 0.05                                               # x/c: the friction drag ahead of it is given separately
TURBULENT, STRICT = "1", "10"                              # thresholds of the ratio of eddy to laminar viscosity, keys of the evidence file
# Reversed flow behind the nose: the definition of surrogate/m6/regimes.py, which was made for the training runs. campaign/PLAN.md fixed it for the
# scenario runs on 24 December 2026, 19:18 IST. tests/test_nose.py compares the numbers.
LIMIT, SPAN, PATCH = 0.05, (0.50, 0.95), (0.02, 0.25)
SHORTEST = 0.01                                            # chord: a shorter stretch of reversed flow at a station is not called a separation


# ---------------------------------------------------------------- the stored wing surface
def wing(inp, case):
    """The wing surface of a record on its grid, with the size of the skin friction and its x component, or None."""
    cache = inp.__dict__.setdefault("_wings", {})
    if case.id not in cache:
        cache[case.id] = _wing(inp, case)
    return cache[case.id]


def _wing(inp, case):
    g, p = inp.grids.get(case.grid), case.path / "surface.npz"
    f = None if g is None else g["_dir"] / "surface.npz"
    if f is None or not f.exists() or not p.exists():
        return None
    try:
        s = io.read_case_surface(p, io.read_grid_surface(f))
    except (ValueError, KeyError) as e:
        inp.problem(f"{case.id}: the wing surface cannot be used ({e})")
        return None
    cf = s.cell_data["cf"]
    if not np.isfinite(cf).all():
        return None
    inp.reg(f, "grid surface")
    inp.reg(p, "case record")
    s.cell_data.update(cf_size=np.linalg.norm(cf, axis=1), cf_x=cf[:, 0])
    return s


def friction(inp, case, station, name="cf_size", surface="upper"):
    """x/c and skin friction at a station, or None."""
    s = wing(inp, case)
    return None if s is None else post.cut(s, ref.STATIONS[station] * ref.B_SEMI, name).branch(surface)


def band_mean(x, v, band):
    """Mean of a curve over a range of x/c."""
    q = np.linspace(*band, 201)
    return float(np.interp(q, x, v).mean())


def bands(curve):
    return None if curve is None else [band_mean(*curve, b) for b in BANDS]


def friction_drag(inp, case):
    """Friction part of the drag in counts, ahead of FRONT and in total, summed over the faces of the stored surface."""
    s = wing(inp, case)
    if s is None:
        return None
    a = math.radians(case.alpha)
    d = 1e4 * (s.cell_data["cf"] @ np.array([math.cos(a), 0.0, math.sin(a)])) * s.areas / ref.S_REF
    return dict(front=float(d[ref.x_over_c(s.centres[:, 0], s.centres[:, 1]) < FRONT].sum()), total=float(d.sum()))


_ZONE = re.compile(r't="([^",]+),.*?\b(L\d),.*?eta=([\d.]+)"', re.I)


def nasa_friction(path, level):
    """{station: {surface: (x/c, size of Cf)}} on one grid level, from a file of NASA with the columns X Y Z CP CFX CFY CFZ X/C."""
    rows, head, number = {}, None, {v: k for k, v in ref.STATIONS.items()}
    for line in Path(path).read_text().splitlines():
        if "ZONE" in line.upper():
            m = _ZONE.search(line)
            if not m:
                raise ValueError(f"{path}: zone title not understood: {line}")
            head = (m[2].upper(), number[round(float(m[3]), 2)])
            continue
        p = line.split()
        if head is None or head[0] != level or len(p) != 8:
            continue
        v = [float(q) for q in p]
        rows.setdefault(head[1], {}).setdefault("upper" if v[2] >= 0 else "lower", []).append((v[7], (v[4] ** 2 + v[5] ** 2 + v[6] ** 2) ** 0.5))
    if not rows:
        raise ValueError(f"{path}: no rows for level {level}")
    return {k: {sf: tuple(np.array(sorted(q)).T) for sf, q in d.items()} for k, d in rows.items()}


# ---------------------------------------------------------------- where the layer becomes turbulent
def test_of(inp, mach, alpha):
    """Number of the tunnel test at this condition, or None."""
    t = inp.tests()
    k = (abs(t.mach - mach) < 6e-5) & (abs(t.alpha_deg - alpha) < 6e-3)
    return int(t[k].test.iloc[0]) if k.any() else None


def _condition(inp, c):
    """The case of NASA, or the tunnel test whose condition the run has."""
    if c.ids["tag"] == "nasa":
        return "NASA case"
    t = test_of(inp, c.mach, c.alpha)
    return f"test {t}" if t else f"Mach {c.mach:.4f}, {c.alpha:.2f} degrees"


def layer(inp):
    """Rows for the table and curves for the figure. Only runs that count, scenario runs not among them."""
    e = inp.evidence.get("boundary_layer") or {}
    known = {c.id: c for c in inp.cases if c.counted}
    rows, private = [], []
    for r in e.get("runs", []):
        c = known.get(r["case_id"])
        if c is None:
            continue
        use(c, "place where the boundary layer becomes turbulent")
        cut = friction(inp, c, STATION)
        rows.append(dict(case_id=c.id, solver=c.solver, grid=c.grid, condition=_condition(inp, c), nasa_case=c.ids["tag"] == "nasa",
                         upper={k: r["stations"][str(k)]["upper"]["onset"][TURBULENT] for k in STATIONS}, lower={STATION: r["stations"][str(STATION)]["lower"]["onset"][TURBULENT]},
                         first=r["stations"][str(STATION)]["upper"]["first"], span={sf: r["strips"][sf][TURBULENT] for sf in ("upper", "lower")}, strict={sf: r["strips"][sf][STRICT].get("median") for sf in ("upper", "lower")},
                         friction=bands(cut), friction_drag=friction_drag(inp, c)))
        private.append(dict(case_id=c.id, solver=c.solver, grid=c.grid, nasa_case=rows[-1]["nasa_case"], x=r["stations"][str(STATION)]["upper"]["x_c"],
                            ratio=r["stations"][str(STATION)]["upper"]["ratio"], cut=cut))
    order = lambda r: (not r["nasa_case"], r["solver"], r["condition"], r["grid"])
    rows.sort(key=order)
    nasa, curves = [], []
    for code in ("CFL3D", "FUN3D"):
        f = inp.p(inp.cfg.get("nasa_dir", "data/raw/ref_tmr_om6")) / f"{code}_OM6_A3p06_CPCF.dat"
        if not f.exists():
            continue
        inp.reg(f, "NASA skin friction")
        for lv in ("L3", "L1"):
            try:
                q = nasa_friction(f, lv)[STATION]["upper"]
            except (ValueError, KeyError) as x:
                inp.problem(str(x))
                continue
            nasa.append(dict(code=code, level=lv, friction=bands(q)))
            curves.append(dict(code=code, level=lv, cut=q))
    d = dict(depth_chord=e.get("depth_chord"), end_chord=e.get("end_chord"), span=e.get("span"), stations=list(STATIONS), eta=ref.STATIONS[STATION],
             bands=[list(b) for b in BANDS], front=FRONT, rows=rows, nasa=nasa, text=None, friction_text=None, _runs=private, _nasa=curves)
    d["free_stream"] = next((r["free_stream"] for r in e.get("runs", []) if r["case_id"] in known), None)
    if rows:
        d["text"] = _text(rows, e["span"])
        d["friction_text"] = _friction_text(rows, nasa)
    return d


def _text(rows, span):
    """What the table says about the two solvers, from the medians over the span."""
    out, pc = [], lambda v: f"{100 * v:.1f} %"
    own = [r for r in rows if r["solver"] == "hisa"]
    ladder = [r for r in own if r["nasa_case"]]
    if own:
        late = [r for r in own if any(r["span"][sf].get("min") is not None and r["span"][sf]["min"] > 2 * r["first"] for sf in ("upper", "lower"))]
        if len(late) == len(own):
            t = "In every HiSA run of the table the layer stays laminar behind the leading edge, on both sides."
            if len(ladder) > 1:
                a, b = ladder[0], ladder[-1]
                t += f" At the NASA case it becomes turbulent at {pc(a['span']['upper']['median'])} of the chord on {a['grid'].upper()} and at {pc(b['span']['upper']['median'])} on " \
                     f"{b['grid'].upper()} (upper side, median over the span from {span[0]:.2f} to {span[1]:.2f} of the semispan; lower side {pc(a['span']['lower']['median'])} and {pc(b['span']['lower']['median'])})."
            out.append(t)
        elif late:
            out.append(f"In {len(late)} of the {len(own)} HiSA runs of the table the layer stays laminar behind the leading edge.")
        else:
            out.append("In the HiSA runs of the table the layer is turbulent from the first cell behind the leading edge.")
    su2 = [r for r in rows if r["solver"] == "su2"]
    if su2:
        at_once = [r for r in su2 if all(r["span"][sf].get("max") is not None and not r["span"][sf]["never"] and r["span"][sf]["max"] <= 1.5 * r["first"] for sf in ("upper", "lower"))]
        grids = ", ".join(r["grid"].upper() for r in su2)
        out.append(f"SU2, on the same grids and with the same free-stream value, is turbulent from the first cell behind the leading edge on both sides ({grids})." if len(at_once) == len(su2)
                   else f"SU2 is turbulent from the first cell behind the leading edge in {len(at_once)} of {len(su2)} runs.")
    if own and su2 and all(r["strict"]["upper"] is not None for r in own + su2):
        far = lambda q: f"{100 * min(q):.1f} to {pc(max(q))}" if pc(min(q)) != pc(max(q)) else pc(q[0])
        out.append(f"The place depends on the threshold. With ten times the laminar viscosity as the threshold it is {far([r['strict']['upper'] for r in ladder or own])} of the chord for HiSA "
                   f"{'at the NASA case' if ladder else ''} and {far([r['strict']['upper'] for r in su2])} for SU2.".replace("  ", " "))
    return " ".join(out)


def _friction_text(rows, nasa):
    """Skin friction near the nose on the finest grid of each solver at the NASA case, and what the first part of the chord does to the friction drag."""
    at = {(r["solver"], r["grid"]): r for r in rows if r["nasa_case"] and r["friction"]}
    own, su2 = [r for (s, _), r in sorted(at.items()) if s == "hisa"], [r for (s, _), r in sorted(at.items()) if s == "su2"]
    fine = [q["friction"][0] for q in nasa if q["level"] == "L1"]
    out = []
    if own and su2 and fine:
        two = lambda v: f"{1000 * min(v):.1f}" if f"{1000 * min(v):.1f}" == f"{1000 * max(v):.1f}" else f"{1000 * min(v):.1f} to {1000 * max(v):.1f}"
        out.append(f"The skin friction does not depend on such a threshold, and it shows the same difference. At {ref.STATIONS[STATION]:.2f} of the semispan, over the first {100 * BANDS[0][1]:.0f} % of the chord on the upper side, 1000 Cf is "
                   f"{1000 * own[-1]['friction'][0]:.1f} for HiSA on {own[-1]['grid'].upper()}, {1000 * su2[-1]['friction'][0]:.1f} for SU2 on {su2[-1]['grid'].upper()} and {two(fine)} for NASA's codes on their finest grids.")
    g = max((g for s, g in at if s == "su2" and ("hisa", g) in at), default=None)
    a, b = (at[(s, g)]["friction_drag"] if g else None for s in ("hisa", "su2"))
    if a and b and a["total"] < b["total"]:
        out.append(f"On {g.upper()} the friction drag of HiSA is {b['total'] - a['total']:.1f} counts below that of SU2; {b['front'] - a['front']:.1f} of them arise on the first {100 * FRONT:.0f} % of the chord.")
    return " ".join(out) or None


# ---------------------------------------------------------------- does the flow separate behind the nose?
def state(inp, case):
    """Share of the upper side behind the nose on which the wall shear points upstream, and where the first such stretch begins and ends at the stations."""
    s = wing(inp, case)
    if s is None:
        return None
    x, y = s.centres[:, 0], s.centres[:, 1]
    t, eta, up = ref.x_over_c(x, y), y / ref.B_SEMI, s.normals[:, 2] > 0
    patch = up & (eta >= SPAN[0]) & (eta < SPAN[1]) & (t >= PATCH[0]) & (t < PATCH[1])
    back = s.cell_data["cf_x"] < 0
    share = lambda k: float(s.areas[k & back].sum() / s.areas[k].sum())
    d = dict(share=share(patch), whole=share(up), stations={})
    d["separated"] = d["share"] >= LIMIT
    for k in STATIONS[1:]:
        d["stations"][k] = first_reversed(*friction(inp, case, k, "cf_x"))
    return d


def first_reversed(x, v):
    """[begin, end] in x/c of the first stretch of at least SHORTEST with v < 0, with straight lines between the points, or None."""
    x, v = np.asarray(x, float), np.asarray(v, float)
    i = 0
    while i < len(x):
        if v[i] >= 0:
            i += 1
            continue
        j = i
        while j + 1 < len(x) and v[j + 1] < 0:
            j += 1
        a = x[i] if i == 0 else x[i - 1] + v[i - 1] / (v[i - 1] - v[i]) * (x[i] - x[i - 1])
        b = x[j] if j == len(x) - 1 else x[j] + v[j] / (v[j] - v[j + 1]) * (x[j + 1] - x[j])
        if b - a >= SHORTEST:
            return [float(a), float(b)]
        i = j + 1
    return None

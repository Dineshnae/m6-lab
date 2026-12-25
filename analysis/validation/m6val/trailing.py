"""Pressure near the trailing edge of the outer wing over the angle of attack, in the tunnel and in the simulation.

Behind the shock the pressure normally rises to a value above that of the free stream at the trailing edge. When separated flow reaches the trailing edge, this
recovery is lost and the pressure there falls quickly with the angle (trailing-edge divergence, Pearcey and others 1968). So the taps show at which angle the
recovery breaks down in the tunnel, and the same places of the simulation show at which angle it does so there. The pressure is a sign of separated flow, not the
separation itself: for the tunnel nothing else is known, for the simulation the wall shear over the same part of the wing stands beside it.
Added after the runs were known: no target belongs to it.
"""
from __future__ import annotations

import math

SECTIONS, FROM, LIMIT = (4, 5, 6), 0.85, 0.0
OTHER = (-0.10, -0.05, 0.05)          # other limits for the pressure ...
FALLS = (0.05, 0.10, 0.15)            # ... and falls below the pressure at the smallest angle, to show how much the choice of the sign matters
BACK = 0.05                           # share of the area from which the flow over this part of the wing counts as reversed; the share of nose.LIMIT
ALONE, TIP = (3, 4, 5, 6), 7          # stations looked at one by one; the last one lies in the tip vortex
KEYS = ("tunnel", "simulated")


def onset(rows, key, limit=LIMIT):
    """Angle of attack at which the pressure falls below the limit for the first time, with a straight line between two tests. None if it does not."""
    for a, b in zip(rows, rows[1:]):
        if a[key] >= limit > b[key]:
            return a["alpha_deg"] + (a[key] - limit) / (a[key] - b[key]) * (b["alpha_deg"] - a["alpha_deg"])
    return None


def _early(rows, limit):
    a, b = (onset(rows, k, limit) for k in KEYS)
    return a - b if a is not None and b is not None else None


def _early_by_other_signs(rows):
    """The same with every other sign at which both pressures fall."""
    first = {k: rows[0][k] for k in KEYS}
    out = [_early(rows, x) for x in OTHER]
    for d in FALLS:
        a, b = (onset(rows, k, first[k] - d) for k in KEYS)
        out.append(a - b if a is not None and b is not None else None)
    return [e for e in out if e is not None]


def at_least(d):
    """A lower bound in tenths of a degree, rounded down."""
    return f"{math.floor(10 * d + 1e-6) / 10:.1f}"


def trailing(tests, taps):
    """dict(rows: one per test, groups: one per nominal Mach number, text), or None without runs."""
    if taps is None or taps.empty:
        return None
    each = taps[(taps.surface == "upper") & (taps.x_c >= FROM - 1e-9)].groupby(["test", "section"])[["cp_tunnel", "cp_g2"]].mean()
    mean = each[each.index.get_level_values("section").isin(SECTIONS)].groupby("test").mean()
    rows = [dict(test=t["test"], nominal_mach=t["nominal_mach"], mach=t["mach"], alpha_deg=t["alpha_deg"], tunnel=float(mean.cp_tunnel[t["test"]]),
                 simulated=float(mean.cp_g2[t["test"]]), reversed=(t.get("reversed_flow") or {}).get("rear"), rms=t["rms"], case_id=t["case_id"]) for t in tests if t["test"] in mean.index]
    groups = []
    for m in sorted({r["nominal_mach"] for r in rows}):
        g = sorted((r for r in rows if r["nominal_mach"] == m), key=lambda r: r["alpha_deg"])
        other, back = _early_by_other_signs(g), [r for r in g if r["reversed"] is not None and r["reversed"] >= BACK]
        stop = onset(g, "simulated")
        before = [abs(r["simulated"] - r["tunnel"]) for r in g if stop is None or r["alpha_deg"] < stop]
        groups.append(dict(nominal_mach=m, n_tests=len(g), alpha_top=g[-1]["alpha_deg"], onset_tunnel=onset(g, "tunnel"), onset_simulated=onset(g, "simulated"),
                           early=_early(g, LIMIT), early_other=[min(other), max(other)] if other else None, n_other=len(other),
                           reversed_from=back[0]["alpha_deg"] if back else None, reversed_first=back[0]["reversed"] if back else None,
                           apart_before=max(before) if before else None))
    stations = []
    for g in groups:
        for k in (*ALONE, TIP):
            one = [dict(alpha_deg=r["alpha_deg"], tunnel=float(each.cp_tunnel[r["test"], k]), simulated=float(each.cp_g2[r["test"], k])) for r in rows
                   if r["nominal_mach"] == g["nominal_mach"] and (r["test"], k) in each.index]
            one.sort(key=lambda r: r["alpha_deg"])
            stations.append(dict(nominal_mach=g["nominal_mach"], section=k, onset_tunnel=onset(one, "tunnel"), onset_simulated=onset(one, "simulated"), early=_early(one, LIMIT)))
    return dict(rows=rows, groups=groups, stations=stations, stations_text=stations_text(stations), from_x_c=FROM, sections=list(SECTIONS), limit=LIMIT, other_limits=list(OTHER), other_falls=list(FALLS), reversed_limit=BACK, text=text(rows, groups), shear_text=shear_text(rows, groups))


def _and(words):
    return ", ".join(words[:-1]) + " and " + words[-1] if len(words) > 1 else words[0]


def stations_text(stations):
    """Whether each station alone gives the same order, and what the one at the tip shows. Empty if a station of ALONE falls later in the simulation."""
    one = [s for s in stations if s["section"] in ALONE]
    e = [s["early"] for s in one if s["early"] is not None]
    if not e or min(e) <= 0 or any(s["onset_tunnel"] is not None and s["onset_simulated"] is None for s in one):
        return ""
    out = f"Each of the stations {ALONE[0]} to {ALONE[-1]} alone gives the same order: where both pressures fall, the simulated one does so {min(e):.1f} to {max(e):.1f} degrees earlier."
    tip = [s for s in stations if s["section"] == TIP and s["early"] is not None and s["early"] < 0]
    if tip:
        d = [-s["early"] for s in tip]
        out += (f" At station {TIP}, right at the tip, the measured pressure falls first near Mach {_and([format(s['nominal_mach'], '.2f') for s in tip])}, by {min(d):.1f} to {max(d):.1f} degrees. "
                "The tip vortex passes there, so this station does not count.")
    return out


def _span(v):
    a, b = (f"{x:.1f}" for x in v)
    return a if a == b else f"{a} to {b}"


def _signs():
    return f"With other signs, a limit between {min(OTHER):g} and {max(OTHER):g} or a fall of {min(FALLS):g} to {max(FALLS):g} below the pressure at the smallest angle"


def shear_text(rows, groups):
    """What the wall shear of the simulation says about the same part of the wing. Empty without the wall shear or if no pressure falls."""
    known = [g for g in groups if g["onset_simulated"] is not None]
    if not known or any(r["reversed"] is None for r in rows):
        return ""
    with_it, before, other = [], [], []
    for g in groups:
        q = f"{100 * (g['reversed_first'] or 0):.0f} %"
        if g["onset_simulated"] is None:
            if g["reversed_from"] is not None:
                other.append(f"Near Mach {g['nominal_mach']:.2f} it does so on {q} at {g['reversed_from']:.1f} degrees, although the pressure has not fallen below the limit there.")
            continue
        mine = sorted((r for r in rows if r["nominal_mach"] == g["nominal_mach"]), key=lambda r: r["alpha_deg"])
        first = next(r for r in mine if r["alpha_deg"] >= g["onset_simulated"])            # the first test after the fall of the pressure
        if g["reversed_from"] == first["alpha_deg"]:
            with_it.append(f"{g['nominal_mach']:.2f} ({q} at {first['alpha_deg']:.1f} degrees)")
        elif g["reversed_from"] is not None and g["reversed_from"] < first["alpha_deg"]:
            before.append(f"Near Mach {g['nominal_mach']:.2f} it points upstream on {q} of this part already at {g['reversed_from']:.1f} degrees. There the fall of the pressure comes after the separation and does not mark its beginning.")
        else:
            other.append(f"Near Mach {g['nominal_mach']:.2f} the pressure falls without reversed flow over this part.")
    out = [f"For the tunnel only the pressure is known. In the simulation the wall shear shows the separated flow itself, over the same part of the wing (from {FROM:g} chord on, between stations {SECTIONS[0]} and {SECTIONS[-1]})."]
    if with_it:
        out.append(f"Near Mach {_and(with_it)} it points upstream from the first test after the fall of the pressure on, and on less than {100 * BACK:.0f} % of this part at every test before it. So the pressure marks the angle at which separated flow covers the rear of the outer wing there.")
    return " ".join(out + before + other)


def text(rows, groups):
    """What the angles say, sentence by sentence; each one is written only if the data show it."""
    out, both = [], [g for g in groups if g["early"] is not None]
    if both:
        same = all(g["early"] > 0 for g in both)
        out.append(f"Near Mach {_and([format(g['nominal_mach'], '.2f') for g in both])} the pressure near the trailing edge falls below that of the free stream "
                   + (f"{_and([format(g['early'], '.1f') for g in both])} degrees earlier in the simulation than in the tunnel." if same else
                      f"at {_and([format(g['onset_simulated'], '.1f') for g in both])} degrees in the simulation and at {_and([format(g['onset_tunnel'], '.1f') for g in both])} degrees in the tunnel."))
        if same and all(g["early_other"] and g["early_other"][0] > 0 for g in both):
            out.append("The tests are about one degree apart, so the tenths come from the straight lines. " + _signs() + ", it is "
                       + _and([f"{g['early_other'][0]:.1f} to {g['early_other'][1]:.1f}" for g in both]) + " degrees" + (" (in this order)" if both[1:] else "") + ".")
    for g in groups:
        if g["onset_simulated"] is not None and g["onset_tunnel"] is None:
            mine = sorted((r for r in rows if r["nominal_mach"] == g["nominal_mach"]), key=lambda r: r["alpha_deg"])
            last, was = mine[-1], max(mine, key=lambda r: r["tunnel"])
            out.append(f"Near Mach {g['nominal_mach']:.2f} it happens at {g['onset_simulated']:.1f} degrees in the simulation and not in the tunnel up to {g['alpha_top']:.1f} degrees.")
            if was["tunnel"] - last["tunnel"] >= FALLS[0]:
                out.append(f"The measured pressure falls there too, but later: its mean is {was['tunnel']:.2f} at {was['alpha_deg']:.1f} and {last['tunnel']:.2f} at {last['alpha_deg']:.1f} degrees."
                           + (f" With the other signs that both pressures reach, the simulated one falls {_span(g['early_other'])} degrees earlier." if g["early_other"] and g["early_other"][0] > 0 else ""))
    none = [g for g in groups if g["onset_simulated"] is None and g["onset_tunnel"] is None]
    if none:
        out.append(f"Near Mach {_and([format(g['nominal_mach'], '.2f') for g in none])} it happens in neither up to {min(g['alpha_top'] for g in none):.1f} degrees.")
    calm = {}
    for g in groups:
        if g["onset_simulated"] is not None and g["apart_before"] is not None:
            calm.setdefault(f"{max(g['apart_before'], 0.01):.2f}", []).append(f"{g['nominal_mach']:.2f}")
    if calm:
        out.append("Before the simulated pressure falls, simulation and readings differ by at most " + _and([f"{d} near Mach {_and(m)}" for d, m in sorted(calm.items())]) + " (Cp).")
    only = [r["rms"] for r in rows if r["simulated"] < LIMIT <= r["tunnel"]]
    two = [r["rms"] for r in rows if r["simulated"] < LIMIT and r["tunnel"] < LIMIT]
    if only and two:
        out.append(f"At the {len(only)} tests at which only the simulated pressure has fallen the RMS error of Cp is {min(only):.2f} to {max(only):.2f}, at the {len(two)} at which both have fallen {min(two):.2f} to {max(two):.2f}.")
    late = any(g["early"] is not None and g["early"] <= 0 for g in groups) or any(g["onset_tunnel"] is not None and g["onset_simulated"] is None for g in groups)
    if both and not late:
        out.append("So the pressure recovery at the trailing edge of the outer wing breaks down too early in the simulation.")
        again, on = [], []
        for g in both:                                     # is the error smaller again once the flow has separated in the tunnel too?
            mine = [r for r in rows if r["nominal_mach"] == g["nominal_mach"]]
            a = [r for r in mine if r["simulated"] < LIMIT <= r["tunnel"]]
            b = [r for r in mine if r["simulated"] < LIMIT and r["tunnel"] < LIMIT]
            if a and b:
                first = min(b, key=lambda r: r["alpha_deg"])
                (again if first["rms"] < 0.9 * a[-1]["rms"] else on).append((g["nominal_mach"], a[-1]["rms"], first["rms"]))
        if again:
            out.append("Once the pressure has fallen in the tunnel too, the error is smaller again " + _and([f"near Mach {m:.2f} (from {x:.3f} to {y:.3f})" for m, x, y in again])
                       + (", but not " + _and([f"near Mach {m:.2f} (from {x:.3f} to {y:.3f})" for m, x, y in on]) if on else "") + ".")
    return " ".join(out)

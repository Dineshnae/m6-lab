#!/usr/bin/env python3
"""Draws report/figures/trust_map.svg: over Mach number and angle of attack, the error of the simulation against the wind tunnel and the error of the
surrogate against the simulation, in the same five classes, and where the simulated flow separates.

  python3 analysis/trust_map.py [OUT.svg]

Reads the tables of the report, of the surrogate and of the data set; no number is typed here. Python standard library only.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 1600, 890
BG, INK, SOFT, RULE = "#101416", "#eef2f2", "#a3aeb0", "#333c3f"
CLASSES = [(0.01, "#7a3a12"), (0.03, "#a8521c"), (0.06, "#d4742f"), (0.10, "#f0a164"), (9.0, "#fbd3b0")]     # upper limit of the class and its colour, one hue
MACH, ALPHA = (0.68, 0.945), (-0.55, 6.75)
PANELS = [(110, 770), (900, 1560)]
TOP, BOTTOM, R = 228, 708, 13


def table(p):
    with open(ROOT / p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def points():
    """Two lists of (name, Mach, alpha, error or None, whether the simulated flow separates on the outer wing: behind the nose or behind the shock, see regimes.csv)."""
    marks = {r["case_id"]: r["kind"] != "" for r in table("data/dataset/regimes.csv")}
    tests = [(r["test"], float(r["Mach"]), float(r["alpha, deg"]), float(r["RMS"]) if r["RMS"] else None, marks.get(r["case"])) for r in table("report/validation/tables/tests.csv")]
    runs = [(r["case_id"], float(r["mach"]), float(r["alpha_deg"]), float(r["rmse"]), marks.get(r["case_id"])) for r in table("surrogate/m6/tables/regimes.csv")]
    return tests, runs


def spread(P, gap=2 * R + 5):
    """Horizontal places of the marks in pixels: two marks at almost the same condition are moved apart by the same amount."""
    at = [[X(p[1], 0), Y(p[2])] for p in P]
    for i in range(len(at)):
        for j in range(i):
            if abs(at[i][1] - at[j][1]) < gap and abs(d := at[i][0] - at[j][0]) < gap:
                need = (gap**2 - (at[i][1] - at[j][1]) ** 2) ** 0.5 - abs(d)
                s = 1 if d >= 0 else -1
                at[i][0] += s * need / 2
                at[j][0] -= s * need / 2
    return at


def X(m, k):
    a, b = PANELS[k]
    return a + (m - MACH[0]) / (MACH[1] - MACH[0]) * (b - a)


def Y(a):
    return BOTTOM - (a - ALPHA[0]) / (ALPHA[1] - ALPHA[0]) * (BOTTOM - TOP)


def colour(e):
    return next(c for lim, c in CLASSES if e < lim)


def text(x, y, s, size=22, fill=INK, weight=400, anchor="start"):
    s = s.replace("&", "&amp;").replace("<", "&lt;")
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{s}</text>'


def place(x, y, s, marks, k, size=20):
    """Where a label fits beside its mark without touching another one: (x, y, anchor). Right, left, above or below."""
    w, g = 0.6 * size * len(s), R + 11
    boxes = [(x + g, y - 9, x + g + w, y + 9, x + g, y + 7, "start"), (x - g - w, y - 9, x - g, y + 9, x - g, y + 7, "end"),
             (x - w / 2, y - g - 18, x + w / 2, y - g, x, y - g - 2, "middle"), (x - w / 2, y + g, x + w / 2, y + g + 18, x, y + g + 16, "middle")]
    free = lambda b: b[0] > PANELS[k][0] and b[2] < W - 8 and not any(b[0] - R - 5 < mx < b[2] + R + 5 and b[1] - R - 5 < my < b[3] + R + 5 for mx, my in marks if (mx, my) != (x, y))
    return next((b[4:] for b in boxes if free(b)), boxes[2][4:])


def panel(k, P, title, sub, worst):
    a, b = PANELS[k]
    out = [text(a - 50, 134, title, 28, INK, 700), text(a - 50, 168, sub, 21, SOFT)]
    for v in (0, 1, 2, 3, 4, 5, 6):
        out.append(f'<line x1="{a}" x2="{b}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{RULE}"/>')
        out.append(text(a - 14, Y(v) + 7, f"{v}°", 20, SOFT, anchor="end"))
    for v in (0.70, 0.75, 0.80, 0.85, 0.90):
        out.append(f'<line x1="{X(v, k):.1f}" x2="{X(v, k):.1f}" y1="{TOP}" y2="{BOTTOM}" stroke="{RULE}"/>')
        out.append(text(X(v, k), BOTTOM + 28, f"{v:.2f}", 20, SOFT, anchor="middle"))
    out.append(text((a + b) / 2, BOTTOM + 58, "Mach number", 20, SOFT, anchor="middle"))
    out.append(text(a - 50, TOP - 14, "Angle of attack", 20, SOFT))
    shift = X(0, k) - X(0, 0)
    marks = [(x + shift, y) for x, y in spread(P)]
    for p, (x, y) in zip(P, marks):
        if p[3] is None:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R - 4}" fill="none" stroke="{SOFT}" stroke-width="2" stroke-dasharray="4 4"/>')
            continue
        if p[4]:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R + 4.5}" fill="{BG}" stroke="{INK}" stroke-width="2.5"/>')
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R}" fill="{colour(p[3])}"><title>{p[0]}: Mach {p[1]:g}, {p[2]:g}°, RMS {p[3]:.3f}</title></circle>')
        if p in worst:
            s = f"{p[3]:.2f}" if p[3] >= 0.1 else f"{p[3]:.3f}"
            u, v, anchor = place(x, y, s, marks, k)
            out.append(text(u, v, s, 20, INK, 600, anchor))
    return out


def draw():
    tests, runs = points()
    done = [p for p in tests if p[3] is not None]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Archivo, \'Helvetica Neue\', Helvetica, Arial, sans-serif">',
           f'<rect width="{W}" height="{H}" fill="{BG}"/>', text(60, 70, "Where the errors sit", 40, INK, 700)]
    out += panel(0, tests, "Simulation against the wind tunnel", f"{len(done)} of the {len(tests)} tests of AR-138, on the grid of the data set", [p for p in done if p[3] > 0.1])
    out += panel(1, runs, "Surrogate against the simulation", f"{len(runs)} training runs, each predicted by a model that had not seen it", sorted(runs, key=lambda p: -p[3])[:4])
    x, y = 60, H - 72
    out.append(text(x, y, "RMS error of Cp", 21, SOFT))
    x += 178
    for i, (lim, c) in enumerate(CLASSES):
        name = f"below {lim:.2f}" if i == 0 else f"above {CLASSES[i - 1][0]:.2f}" if i == len(CLASSES) - 1 else f"to {lim:.2f}"
        out += [f'<circle cx="{x + R}" cy="{y - 7}" r="{R}" fill="{c}"/>', text(x + 2 * R + 10, y, name, 21, INK)]
        x += 2 * R + 34 + 11 * len(name)
    x, y = 60, H - 30
    out += [f'<circle cx="{x + R}" cy="{y - 7}" r="{R}" fill="none" stroke="{INK}" stroke-width="2.5"/>', text(x + 2 * R + 12, y, "ring: in the simulation the flow separates on the outer wing", 21, INK)]
    if len(done) < len(tests):
        x += 2 * R + 620
        out += [f'<circle cx="{x + R}" cy="{y - 7}" r="{R - 4}" fill="none" stroke="{SOFT}" stroke-width="2" stroke-dasharray="4 4"/>', text(x + 2 * R + 6, y, "not finished", 21, INK)]
    return "\n".join(out + ["</svg>"]) + "\n"


if __name__ == "__main__":
    Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "report/figures/trust_map.svg").write_text(draw(), encoding="utf-8", newline="\n")

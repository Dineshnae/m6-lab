#!/usr/bin/env python3
"""Write the generator inputs (inputs/input_<grid>.nml) of the M6 Lab grid family.

Standard library only. Idea: hcf_wing builds each grid line from two pieces, a
geometric sequence dr1*gr^(i-1) near the wall and an exponential stretching to the
far field. If gr equals the ratio of the exponential part, and the total stretching
G = g^nre is the same on all levels, every level samples the same mapping r(k/nre):

    r(k) = R (g^k - 1) / (g^nre - 1),   g = G^(1/nre)

which is what "geometrically similar" means for the wall-normal direction. The surface
counts nr_gs : nc : nre are kept at 2 : 3 : 12, so the surface is similar as well.

The generator does not accept gr directly. It is steered with
  target_y_plus                   -> dr1
  bl_height_factor (rmax)         -> number of cells nm-1 of its near-wall sequence, and so gr
  stretching_factor_radial_outer  -> ratio of the outer sequence
"""
import argparse
import math
import pathlib

RE = 14.6e6                 # on the root chord (NASA case)
R_OUTER = 100.0             # root chords
B = 1.476017976219800       # semispan in root chords
# nr8 is not an M6 result grid: it is the input of the sheared wing grid s35_t1 only.
LEVELS = {"nr8": (8, 12, 48), "g0": (10, 15, 60),
          "g1": (12, 18, 72), "g2": (16, 24, 96), "g3": (22, 33, 132), "g4": (30, 45, 180)}
CF = 0.026 / RE ** (1.0 / 7.0)
DR_PER_YPLUS = math.sqrt(2.0 / CF) / RE   # generator formula, root chords per unit y+
DELTA = 0.37 / RE ** 0.2                  # generator flat-plate thickness at x = 1


def total_stretching(dr1, nre):
    """g such that R = dr1 (g^nre - 1)/(g - 1)."""
    lo, hi = 1.0001, 3.0
    for _ in range(200):
        g = 0.5 * (lo + hi)
        lo, hi = (g, hi) if dr1 * (g ** nre - 1) / (g - 1) < R_OUTER else (lo, g)
    return g


def generator_layers(dr1, dr_n, rmax):
    """The generator's own integer logic: (gr, cells in its near-wall sequence, wall-normal cells before blending)."""
    g0 = (rmax - dr1) / (rmax - dr_n)
    nm = math.ceil(math.log(g0 * dr_n / dr1) / math.log(g0))
    gr = (dr_n / dr1) ** (1.0 / (nm - 1.0))
    nodes = nm + 1
    if nodes % 2 == 0:
        nodes += 1
    return gr, nodes - 1, max(3, nodes // 3) - 1


def design(nr, nc, nre, ln_g_total):
    g = math.exp(ln_g_total / nre)
    dr1 = R_OUTER * (g - 1) / (math.exp(ln_g_total) - 1)
    dr_n = max(2 * dr1, 0.1 * B / nc)
    best = None
    for i in range(1, 20000):                      # scan rmax for the gr closest to g
        f = 0.2 + 0.001 * i
        if f * DELTA <= 1.02 * dr_n:
            continue
        gr, nbl, k = generator_layers(dr1, dr_n, f * DELTA)
        err = abs(gr - g)
        if best is None or err < best[0] - 1e-12:
            best = (err, [f], gr, nbl, k)
        elif abs(err - best[0]) <= 1e-12:
            best[1].append(f)
    _, fs, gr, nbl, k = best
    f = round(0.5 * (fs[0] + fs[-1]), 3)           # middle of the interval: robust to round-off
    assert abs(generator_layers(dr1, dr_n, f * DELTA)[0] - gr) < 1e-12
    sf = (nre - k) * math.log(g)
    return dict(y_plus=dr1 / DR_PER_YPLUS, dr1=dr1, g=g, gr=gr, bl=f, nbl=nbl, k=k, sf=sf)


TEMPLATE = """&input_parameters
          target_reynolds_number = 14.6e6
                   target_y_plus = {y_plus:.6f}
                      igrid_type = 5
                    airfoil_type = 0
               airfoil_data_file = "om6_wing_section_sharp.dat"
                              tr = 0.5625159852668158
                            beta = 29.9990
                         R_outer = 100
           nnodes_cylinder_input = {nc}
                               b = 1.476017976219800
                           nr_gs = {nr}
                             nre = {nre}
                       wing_side = 2
                       root_le_x = 0.0
    stretching_tanh_towards_lete = {lete}
          stretching_towards_tip = 3.2
          lifting_factor_node_te = {lift}
               stretching_2nd_te = 8.0
                bl_height_factor = {bl:.3f}
  stretching_factor_radial_outer = {sf:.6f}
             generate_ugrid_file = F
          generate_p3d_ufmt_file = F
           generate_su2grid_file = T
                 generate_k_file = F
           generate_line_file_nc = F
           generate_line_file_cc = F
             generate_tec_file_b = F
             generate_tec_file_v = F
          check_negative_elm_vol = T
             check_non_planarity = T
/

! Written by cfd/mesh/design_inputs.py. Do not edit by hand.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yplus-g2", type=float, default=1.5, help="first-node y+ (flat-plate estimate) on g2")
    ap.add_argument("--lete", type=float, default=1.0, help="stretching_tanh_towards_lete")
    ap.add_argument("--lift", type=float, default=2.0, help="lifting_factor_node_te")
    ap.add_argument("--out", default=str(pathlib.Path(__file__).parent / "inputs"))
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    nre2 = LEVELS["g2"][2]
    ln_g = nre2 * math.log(total_stretching(a.yplus_g2 * DR_PER_YPLUS, nre2))
    print(f"dr1 per unit y+ = {DR_PER_YPLUS:.6e} root chords, delta(TE) = {DELTA:.5e}, ln G = {ln_g:.5f}")
    print("grid  cells     y+     dr1         g(target) gr(wall)  bl_factor  k_normal/nre  sf_outer")
    for name, (nr, nc, nre) in LEVELS.items():
        d = design(nr, nc, nre, ln_g)
        text = TEMPLATE.format(nr=nr, nc=nc, nre=nre, lete=a.lete, lift=a.lift, **d)
        with open(out / f"input_{name}.nml", "w", newline="\n") as fh:
            fh.write(text)
        print(f"{name}  {6*nr*(nc+nr)*nre:8d}  {d['y_plus']:.4f} {d['dr1']:.4e}  {d['g']:.5f}   {d['gr']:.5f}   "
              f"{d['bl']:.3f}     {d['k']/nre:.4f}       {d['sf']:.4f}")


if __name__ == "__main__":
    main()

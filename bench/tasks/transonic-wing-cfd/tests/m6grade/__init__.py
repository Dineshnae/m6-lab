# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""m6grade: grading library of the M6 Lab benchmark. Python 3.12, numpy and scipy only.

Sign conventions (stated here once; every module and every task brief follows them)
  axes          x downstream, y along the span from the root, z up. Metres.
  area vector   A points OUT of the wing, INTO the fluid. |A| is the face area.
                (OpenFOAM's patch vector Sf points the other way: A = -Sf.)
  wall shear    tau is the force per unit area that the FLUID exerts ON THE WING. In attached flow it
                points downstream. (OpenFOAM's wallShearStress has the opposite sign: tau = -wallShearStress.)
  face force    dF = -(p - p_inf) A + tau |A|
  loads         F = sum dF;  L = -Fx sin(alpha) + Fz cos(alpha);  D = Fx cos(alpha) + Fz sin(alpha)
  moment        My = sum[(z - z0) dFx - (x - x0) dFz], about the +y axis through the moment centre, nose-up positive
  coefficients  CL = L/(q S), CD = D/(q S), CMy = My/(q S c), q = rho_inf U_inf^2 / 2, Cp = (p - p_inf)/q
Grid lists are ordered finest grid first.
"""
from .cuts import ring_section, station_cut
from .forces import loads
from .gridconv import celik_gci, eca_hoekstra, gci3, grid_h, monotone_order, order3
from .history import history_stats
from .match import match_faces
from .readers import SubmissionError, read_csv, read_json, read_npy, read_npz
from .reward import run_grader, write_reward
from .scoring import band_score, interval_score
from .shock import cp_critical, shock_position

__version__ = "1.0.1"

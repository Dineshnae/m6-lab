"""Reference values, free-stream calculator and wing planform (SPEC section 5).

Axes: x downstream, y along the span (root at 0), z up, origin at the root leading edge, metres.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

# --- gas ---------------------------------------------------------------
GAMMA = 1.4
R_GAS = 287.05            # J/(kg K)
SUTH_AS = 1.4584e-6       # kg/(m s K^0.5)
SUTH_TS = 110.33          # K
PR_T = 0.9
T_INF = 300.0             # K, both condition sets

# --- geometry, NASA TMR sharp trailing edge ------------------------------
C_ROOT = 0.810491484086   # m
B_SEMI = 1.196300000084   # m, semispan without the rounded tip
B_TIP = 1.218535          # m, with the rounded tip
# --- original blunt-edge wind-tunnel model (AR-138) ----------------------
C_ROOT_BLUNT = 0.8059     # m
B_EXP = 1.1963            # m
MAC_EXP = 0.64607         # m
S_EXP = 0.7532            # m^2, quoted by AR-138; NOT used for our coefficients
# Leading and trailing edges of both planforms meet at this apex (TMR note, section 2.2).
APEX = (1.5787, 2.7345)   # m (x, y)

# --- reference values for coefficients (TMR set) -------------------------
S_REF = 1.15315084119231 * C_ROOT**2     # 0.757501 m^2, half wing
C_REF = 0.801672958512342 * C_ROOT       # 0.649749 m
MOMENT_CENTRE = (0.0, 0.0, 0.0)

# --- stations --------------------------------------------------------------
STATIONS = {1: 0.20, 2: 0.44, 3: 0.65, 4: 0.80, 5: 0.90, 6: 0.96, 7: 0.99}

# --- tunnel accuracies (AR-138) and how we read them ---------------------
DCP_EXP = 0.02                          # +/-, stated at M 0.84 only, no confidence level
U_D = {"u95": DCP_EXP / 2.0,            # our assumption
       "uniform": DCP_EXP / math.sqrt(3.0),
       "one_sigma": DCP_EXP}
U_MACH = 0.001 / math.sqrt(3.0)         # standard uncertainty, uniform distribution assumed
U_ALPHA_DEG = 0.03 / math.sqrt(3.0)


def sutherland(T: float) -> float:
    """Dynamic viscosity in Pa s."""
    return SUTH_AS * T**1.5 / (T + SUTH_TS)


@dataclass(frozen=True)
class FreeStream:
    mach: float
    alpha_deg: float
    re: float
    re_length_m: float
    T_inf: float
    p_inf: float
    rho_inf: float
    U_inf: float
    mu_inf: float

    @property
    def q_inf(self) -> float:
        return 0.5 * self.rho_inf * self.U_inf**2

    @property
    def alpha(self) -> float:
        return math.radians(self.alpha_deg)

    @property
    def direction(self) -> np.ndarray:
        return np.array([math.cos(self.alpha), 0.0, math.sin(self.alpha)])

    @property
    def velocity(self) -> np.ndarray:
        return self.U_inf * self.direction

    @property
    def cp_star(self) -> float:
        return cp_critical(self.mach)

    def as_condition(self) -> dict:
        """The `condition` block of case.json (SPEC 8.1)."""
        return asdict(self)


def freestream(mach, alpha_deg, re, re_length_m=MAC_EXP, T_inf=T_INF) -> FreeStream:
    """Free stream from Mach, incidence, Reynolds number on re_length_m and static temperature."""
    U = mach * math.sqrt(GAMMA * R_GAS * T_inf)
    mu = sutherland(T_inf)
    rho = re * mu / (U * re_length_m)
    return FreeStream(float(mach), float(alpha_deg), float(re), float(re_length_m), float(T_inf),
                      rho * R_GAS * T_inf, rho, U, mu)


def nasa_case() -> FreeStream:
    """NASA numerical case: M 0.84, alpha 3.06 deg, Re 14.6e6 on the sharp root chord."""
    return freestream(0.84, 3.06, 14.6e6, C_ROOT)


def tunnel_case(mach, alpha_deg, re_million=11.72) -> FreeStream:
    """Tunnel condition; Reynolds number on the model's mean aerodynamic chord."""
    return freestream(mach, alpha_deg, re_million * 1e6, MAC_EXP)


def cp_critical(mach: float) -> float:
    """Isentropic Cp at local Mach 1 (streamwise, no sweep correction)."""
    g = GAMMA
    pr = ((2.0 + (g - 1.0) * mach**2) / (g + 1.0)) ** (g / (g - 1.0))
    return 2.0 / (g * mach**2) * (pr - 1.0)


def _root(wing: str) -> float:
    try:
        return {"sharp": C_ROOT, "blunt": C_ROOT_BLUNT}[wing]
    except KeyError:
        raise ValueError("wing must be 'sharp' or 'blunt'") from None


def x_le(y):
    """Leading-edge x at span position y. The same line for both wings."""
    return np.asarray(y, float) * APEX[0] / APEX[1]


def chord(y, wing="sharp"):
    """Local streamwise chord at y (tip cap excluded)."""
    return _root(wing) * (1.0 - np.asarray(y, float) / APEX[1])


def x_over_c(x, y, wing="sharp"):
    return (np.asarray(x, float) - x_le(y)) / chord(y, wing)


def x_from_xc(x_c, y, wing="sharp"):
    return x_le(y) + np.asarray(x_c, float) * chord(y, wing)


def station_y(eta):
    return np.asarray(eta, float) * B_SEMI

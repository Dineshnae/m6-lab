import math

import numpy as np
import pytest

from m6lab import plots, vv

# Celik et al. 2008, Table 1. Columns 2 and 3 share the grids; h ~ N^(-1/2) (2D cases).
CELIK = [((18000, 8000, 4500), (6.063, 5.972, 5.863), 1.53, 2.2, 6.1685),
         ((18000, 4500, 980), (10.7880, 10.7250, 10.6050), 0.75, 1.1, 10.8801),
         ((18000, 4500, 980), (6.0042, 5.9624, 6.0909), 1.51, 0.5, 6.0269)]


@pytest.mark.parametrize("N,f,p,gci,ext", CELIK)
def test_celik_table1(N, f, p, gci, ext):
    r = vv.celik_gci(f, [n**-0.5 for n in N])
    assert r["p"] == pytest.approx(p, abs=0.01)
    assert 100 * r["gci"] == pytest.approx(gci, abs=0.05)
    assert r["f_ext"] == pytest.approx(ext, abs=2e-3)


def test_oscillation_is_seen():
    N, f = CELIK[2][:2]
    h = [n**-0.5 for n in N]
    assert vv.order3(f, h)["R"] < 0                          # although p = 1.51 looks healthy
    r = vv.gci3(f, h)
    assert r["p"] is None and not r["is_95"] and r["U"] == pytest.approx(3 * (max(f) - min(f)))


def test_gci3_bounded_order():
    h = [1, 1.3, 1.69]
    r = vv.gci3([1 + 0.1 * x**2 for x in h], h)
    assert r["p"] == pytest.approx(2) and r["Fs"] == 1.25 and r["U"] == pytest.approx(0.125)
    r = vv.gci3([1 + 0.1 * x**4 for x in h], h)
    assert r["p"] == pytest.approx(4) and r["p_used"] == 2 and r["Fs"] == 3


# ITTC 7.5-03-01-01 (2024): JBC Table 1 with h from the table, KCS Table 4 with h from N.
JBC_H = [1.0, 1.175, 1.396, 1.660, 1.956]
KCS_N = [12444794, 7368997, 3432556, 1902446, 1084560, 642810]


@pytest.mark.parametrize("f,p,ours,ittc", [
    ([3.2148, 3.2116, 3.2075, 3.2021, 3.1945], 1.717, 0.36, 0.37),
    ([4.0957, 4.0991, 4.1015, 4.1060, 4.1099], 0.7216, 0.67, 0.70)])
def test_eca_hoekstra_ittc_jbc(f, p, ours, ittc):
    r = vv.eca_hoekstra(f, JBC_H)
    assert r["est"] == "RE" and r["Fs"] == 1.25 and r["reliable_order"]
    u = 100 * r["U"][0] / f[0]
    assert u == pytest.approx(ours, abs=0.015)               # vv-method.md section 11
    assert u == pytest.approx(ittc, abs=0.04)
    assert r["p"] == pytest.approx(p, abs=0.08)


@pytest.mark.parametrize("f,ours", [([2.8074, 2.8091, 2.8476, 2.8402, 2.8504, 2.8571], 9.6),
                                    ([3.0632, 3.0708, 3.1253, 3.1482, 3.1710, 3.1901], 16.3)])
def test_eca_hoekstra_ittc_kcs(f, ours):
    r = vv.eca_hoekstra(f, vv.grid_size(KCS_N) )
    assert r["Fs"] == 3 and r["est"] == "1+2" and not r["reliable_order"]
    assert 100 * r["U"][0] / f[0] == pytest.approx(ours, abs=0.06)


def test_eca_hoekstra_synthetic():
    h = np.array([1, 1.3, 1.69, 2.197])
    r = vv.eca_hoekstra(1 + 0.1 * h**2, h)
    assert r["p"] == pytest.approx(2, abs=1e-3) and r["U"][0] == pytest.approx(0.125, abs=1e-5)
    assert r["f0"] == pytest.approx(1, abs=1e-6)
    assert np.all(np.diff(r["U"]) > 0)                       # coarser grids, larger uncertainty
    assert vv.eca_hoekstra([0.27, 0.272, 0.269, 0.275], h)["Fs"] == 3
    assert vv.eca_hoekstra(1 + 0.1 * h**3, h)["Fs"] == 3
    with pytest.raises(ValueError):
        vv.eca_hoekstra([1, 2, 3, 4], h[::-1])


def test_dpw():
    N = np.array([4e6, 2e6, 1e6, 5e5])
    r = vv.dpw_extrapolate(0.27 - 50 * N ** (-2 / 3), N)
    assert r["line"] == pytest.approx(0.27) and r["two_grid"] == pytest.approx(0.27)


def test_iterative():
    n = np.arange(1000)
    r = vv.iterative_uncertainty(0.27 + 0.1 * 0.98**n)
    assert r["status"] == "converged" and r["U_it"] < 1e-6
    r = vv.iterative_uncertainty(0.27 + 0.1 * 0.999**n)      # slow drift: true remaining error known
    assert r["status"] == "not_converged"
    assert r["ferziger"] == pytest.approx(0.1 * 0.999**998, rel=1e-3) and r["U_it"] >= 0.1 * 0.999**999
    r = vv.iterative_uncertainty(0.27 + 0.004 * np.sin(n / 12))
    assert r["status"] == "limit_cycle" and r["U_it"] == pytest.approx(0.004, rel=0.02)
    assert r["ferziger"] is None
    r = vv.iterative_uncertainty(0.27 + 0.1 * 0.98**n * np.cos(n / 8))
    assert r["status"] == "converged"
    assert vv.iterative_uncertainty(np.r_[np.ones(900), [np.nan] * 100])["status"] == "failed"
    assert vv.iterative_uncertainty(np.full(100, 0.3))["U_it"] == 0


def test_metric_identities():
    rng = np.random.default_rng(3)
    D = rng.normal(size=271)
    E = rng.normal(0.01, 0.03, 271)
    m = vv.metrics(D + E, D, 0.0, 0.01)
    assert m["rms"] ** 2 == pytest.approx(m["bias"] ** 2 + E.var())
    assert m["mae"] <= m["rms"] and abs(m["bias"]) <= m["mae"]
    assert m["rms_norm"] == pytest.approx(m["rms"] / 0.01)
    assert m["f95"] == pytest.approx((abs(E) <= 0.02).mean())
    assert m["R"]["rho=0"] == pytest.approx(m["rms_norm"] * math.sqrt(271 / (271 + math.sqrt(542))))
    z = vv.metrics(D, D)
    assert z["rms"] == 0 and z["f95"] == 1 and z["R"]["rho=0.9"] == 0
    with pytest.raises(ValueError, match="dropped"):
        vv.metrics([np.nan], [0.0])


@pytest.mark.parametrize("n,R", [(34, 0.81), (45, 0.71), (271, 0.31)])
def test_correlation_trap(n, R):
    """Uniform bias of 0.05 looks fine at rho = 0.9 (from an independent check of docs/research/vv-method.md)."""
    m = vv.metrics(np.full(n, 0.05), np.zeros(n), 0, 0.01)
    assert m["R"]["rho=0.9"] == pytest.approx(R, abs=0.006) and m["f95"] == 0 and m["R"]["rho=0"] > 4


def test_inputs():
    s = vv.central_sensitivity([1.2, 2.0], [1.0, 2.0], 0.05)
    assert s == pytest.approx([2, 0])
    u = vv.input_uncertainty([s, [0.0, 3.0]], [0.1, 0.2])
    assert u == pytest.approx([0.2, 0.6])
    V = vv.covariance(2, 0.1, 0.0, [s], [0.1])
    assert np.diag(V) == pytest.approx([0.01 + 0.04, 0.01])
    assert vv.validation_uncertainty(3.0, 4.0, 0.0) == pytest.approx(5)
    lo, hi, d = vv.envelope([0, 0], [[1, -2], [0.5, 1]])
    assert lo.tolist() == [0, -2] and hi.tolist() == [1, 1] and d.tolist() == [1, 2]
    assert vv.numerical_uncertainty(1.15, 0.1) == pytest.approx(1.1)
    assert vv.area_between([0, 1, 2], [1, 1, 1], [0, 2, 0]) == pytest.approx(2)


def test_figures(tmp_path):
    import pandas as pd
    N = [2430000, 958320, 368640, 155520]
    f = [0.268, 0.266, 0.262, 0.255]
    plots.grid_convergence(N, f, ["G4", "G3", "G2", "G1"], tmp_path / "g.png", "synthetic",
                           vv.eca_hoekstra(f, vv.grid_size(N)), ("band", 0.2692, 0.2706), "CL")
    n = np.arange(1, 400)
    plots.history(pd.DataFrame(dict(iteration=n, res_rho=0.97**n, CL=0.27 - 0.97**n, CD=0.02 + 0.97**n)),
                  tmp_path / "h.png")
    assert (tmp_path / "g.png").stat().st_size > 5000 and (tmp_path / "h.png").stat().st_size > 5000


PROJECT_H = vv.grid_size([2430000, 958320, 368640, 155520])


@pytest.mark.parametrize("f", [[.2694, .2695, .2680, .2652], [.27, .274, .269, .275], [.27, .271, .268, .275],
                               [.27, .268, .264, .267], [.2695, .27, .266, .260]])
def test_non_monotone_is_never_reliable(f):
    r = vv.eca_hoekstra(f, PROJECT_H)
    assert not r["monotone"] and not r["reliable_order"]


def test_reliable_order_under_grid_noise():
    """Second order plus noise: the published branch rule alone accepts some non-monotone series."""
    rng = np.random.default_rng(11)
    method_only = 0
    for sd in (6e-4, 1e-3):
        for _ in range(100):
            f = 0.27 - 0.0008 * PROJECT_H**2 + sd * rng.normal(size=4)
            r = vv.eca_hoekstra(f, PROJECT_H)
            mono = len(set(np.sign(np.diff(f)))) == 1
            assert r["monotone"] == mono
            if r["reliable_order"]:
                assert mono and r["sigma"] <= vv.RELIABLE_SCATTER * r["Delta"]
            method_only += (not mono) and r["est"] == "RE" and r["Fs"] == 1.25
    assert method_only > 0                                   # so the extra conditions are needed


@pytest.mark.parametrize("f,status", [
    ([.275, .272, .2705], "divergent"), ([.2694, .2695, .2680], "oscillatory"),
    ([.270, .274, .273], "divergent"), ([.27, .27, .26], "undefined")])
def test_celik_labels_invalid_triplets(f, status):
    r = vv.celik_gci(f, PROJECT_H[:3])
    assert r["status"] == status and not r["valid"]


def test_celik_valid_and_limit_order():
    h = PROJECT_H[:3]
    for p in (0.3, 1, 2, 4):
        r = vv.celik_gci(1 + 0.1 * h**p, h)
        assert r["status"] == "monotone" and r["valid"] and r["p"] == pytest.approx(p, abs=1e-6)
    # Unequal ratios move the threshold away from R = 1; h^-0.05 diverges and h^0.05 converges.
    assert vv.triplet_status(1 + h**0.05, h) == "monotone"
    assert vv.triplet_status(1 + h**-0.05, h) == "divergent"
    assert [vv.celik_gci(f, [n**-0.5 for n in N])["valid"] for N, f, *_ in CELIK] == [True, True, False]

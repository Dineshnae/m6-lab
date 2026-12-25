import numpy as np
import pytest

from m6lab import ref


def test_reference_values():
    assert ref.S_REF == pytest.approx(0.757501, abs=1e-6)
    assert ref.C_REF == pytest.approx(0.649749, abs=1e-6)
    # the area is the sharp trapezoid without the tip cap
    assert 0.5 * (ref.chord(0) + ref.chord(ref.B_SEMI)) * ref.B_SEMI == pytest.approx(ref.S_REF, rel=2e-5)


def test_planform():
    assert ref.chord(ref.B_SEMI) == pytest.approx(0.455914416, abs=2e-6)      # TMR CAD tip chord
    assert ref.chord(ref.B_EXP, "blunt") == pytest.approx(0.45333, abs=1e-5)  # AR-138
    assert np.degrees(np.arctan(ref.x_le(1.0))) == pytest.approx(30, abs=0.01)
    x = ref.x_from_xc([0, 0.3, 1], 0.7)
    assert ref.x_over_c(x, 0.7) == pytest.approx([0, 0.3, 1])
    assert ref.chord(0.5, "blunt") / ref.chord(0.5) == pytest.approx(0.99433, abs=1e-5)


def test_freestream_nasa_case():
    fs = ref.nasa_case()
    assert fs.U_inf == pytest.approx(0.84 * np.sqrt(1.4 * 287.05 * 300), rel=1e-12)
    assert fs.rho_inf * fs.U_inf * ref.C_ROOT / fs.mu_inf == pytest.approx(14.6e6)
    assert fs.p_inf == pytest.approx(fs.rho_inf * 287.05 * 300)
    assert fs.q_inf == pytest.approx(0.7 * fs.p_inf * 0.84**2)
    assert fs.mu_inf == pytest.approx(1.8468e-5, rel=1e-3)      # air at 300 K, hand value
    assert np.linalg.norm(fs.velocity) == pytest.approx(fs.U_inf)
    assert fs.velocity[1] == 0 and fs.velocity[2] > 0


def test_reynolds_lengths_consistent():
    # experiment.md section 4: Re 14.6e6 on the sharp root is 11.64e6 on the model's mean chord
    assert 14.6e6 * ref.MAC_EXP / ref.C_ROOT == pytest.approx(11.64e6, rel=1e-3)


@pytest.mark.parametrize("m,c", [(0.70, -0.779), (0.8395, -0.328), (0.8372, -0.334), (0.88, -0.232), (0.92, -0.147)])
def test_critical_cp(m, c):
    assert ref.cp_critical(m) == pytest.approx(c, abs=1e-3)      # experiment.md section 9

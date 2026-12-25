"""The pressure near the trailing edge: angles at which it falls below that of the free stream, and what the text says about them."""
import numpy as np
import pandas as pd
import pytest
from m6val import figures, tables
from m6val import trailing as T


def cases(curves):
    """tests and taps from {nominal Mach number: (angles, tunnel, simulation, share of reversed flow)}; every value is the mean of three stations with different taps."""
    tests, parts = [], []
    for m, (alpha, tunnel, sim, *back) in curves.items():
        for a, p, q, r in zip(alpha, tunnel, sim, back[0] if back else [None] * len(alpha)):
            name = f"{m}-{a}"
            tests.append(dict(test=name, nominal_mach=m, mach=m + 0.001, alpha_deg=a, rms=0.05 + abs(p - q), case_id=f"case_{name}", reversed_flow=None if r is None else dict(rear=r)))
            for k, shift in ((3, 9.0), (4, -0.1), (5, 0.0), (6, 0.1), (7, 9.0)):                      # stations 3 and 7 must not count
                for x, s, more in ((0.5, "upper", 5.0), (0.86, "upper", -0.05), (0.98, "upper", 0.05), (0.98, "lower", 7.0)):    # nor the front and the lower side
                    parts.append(dict(test=name, section=k, surface=s, x_c=x, cp_tunnel=p + shift + more, cp_g2=q + shift + more))
    return tests, pd.DataFrame(parts)


A = [0.0, 1.0, 2.0, 3.0]


def test_onset_is_read_between_two_tests_from_the_right_taps():
    d = T.trailing(*cases({0.88: (A, [0.2, 0.2, 0.1, -0.1], [0.2, 0.1, -0.1, -0.3])}))
    g = d["groups"][0]
    assert g["onset_tunnel"] == pytest.approx(2.5) and g["onset_simulated"] == pytest.approx(1.5) and g["early"] == pytest.approx(1.0)
    # limits -0.1, -0.05 and 0.05: 1.0, 1.0 and 1.0; falls of 0.05, 0.1 and 0.15: 0.5 against 1.5, 1.0 against 2.0, 1.25 against 2.25
    assert g["early_other"] == pytest.approx([1.0, 1.0]) and g["n_other"] == 6 and g["apart_before"] == pytest.approx(0.1) and g["n_tests"] == 4
    assert [r["tunnel"] for r in d["rows"]] == pytest.approx([0.2, 0.2, 0.1, -0.1])
    for part in ("Near Mach 0.88 the pressure near the trailing edge falls below that of the free stream 1.0 degrees earlier", "At the 1 tests", "it is 1.0 to 1.0 degrees.",
                 "breaks down too early in the simulation"):
        assert part in d["text"], d["text"]


def test_a_pressure_that_does_not_fall_in_the_tunnel_gives_no_difference():
    d = T.trailing(*cases({0.70: (A, [0.1] * 4, [0.1] * 4), 0.84: (A, [0.1] * 4, [0.1, 0.1, 0.1, -0.1]), 0.88: (A, [0.1, 0.1, 0.1, -0.1], [0.1, 0.1, -0.1, -0.1])}))
    never, open_, both = d["groups"]
    assert never["onset_simulated"] is None and open_["onset_tunnel"] is None and open_["early"] is None and both["early"] == pytest.approx(1.0)
    assert "Near Mach 0.84 it happens at 2.5 degrees in the simulation and not in the tunnel up to 3.0 degrees." in d["text"] and "falls there too" not in d["text"]
    assert "Near Mach 0.70 it happens in neither up to 3.0 degrees." in d["text"]
    fig, note, ids = figures.trailing_edge(dict(trailing=d), None)
    assert len(fig.axes) == 3 and {t.get_text() for ax in fig.axes for t in ax.texts} >= {"> 0.5°", "1.0°"} and len(ids) == 12 and "from 0.85 of the chord" in note
    assert [r[2:] for r in tables.trailing(dict(trailing=d))[1]] == [["not up to 3.0", "not up to 3.0", "n/a"], ["not up to 3.0", "2.5", "more than 0.5"], ["2.5", "1.5", "1.0"]]
    with pytest.raises(figures.Skip):
        figures.trailing_edge(dict(trailing=T.trailing(*cases({0.70: (A, [0.1] * 4, [0.1] * 4)}))), None)


@pytest.mark.parametrize("tunnel, sim", [([0.1, 0.1, -0.1, -0.1], [0.1, 0.1, 0.1, -0.1]), ([0.1, 0.1, -0.1, -0.1], [0.1] * 4)])
def test_the_text_does_not_say_too_early_when_the_simulation_is_late(tunnel, sim):
    d = T.trailing(*cases({0.84: (A, [0.1, 0.1, 0.1, -0.1], [0.1, 0.1, -0.1, -0.1]), 0.88: (A, tunnel, sim)}))
    assert "too early" not in d["text"] and "earlier in the simulation" not in d["text"].replace("Near Mach 0.84", "") or d["groups"][1]["early"] is None


def test_the_error_that_shrinks_again_is_named_only_where_it_does():
    tests, taps = cases({0.88: (A, [0.1, 0.1, -0.1, -0.1], [0.1, -0.1, -0.2, -0.3]), 0.92: (A, [0.1, 0.1, -0.1, -0.1], [0.1, -0.1, -0.2, -0.3])})
    for t, rms in zip(tests, [0.05, 0.133, 0.132, 0.16, 0.05, 0.113, 0.09, 0.11]):
        t["rms"] = rms
    said = T.trailing(tests, taps)["text"]
    assert "smaller again near Mach 0.92 (from 0.113 to 0.090), but not near Mach 0.88 (from 0.133 to 0.132)." in said, said
    for t in tests[4:]:
        t["rms"] = 0.12
    assert "smaller again" not in T.trailing(tests, taps)["text"]


def test_each_station_alone_and_the_one_at_the_tip():
    tests, taps = cases({0.88: (A, [0.3, 0.3, 0.3, -0.3], [0.3, 0.3, -0.3, -0.4])})
    tip = taps.section == 7
    taps.loc[tip, "cp_tunnel"] -= [9.0] * 4 + [9.6] * 12                         # falls after the first test in the tunnel ...
    taps.loc[tip, "cp_g2"] -= 9.0                                                # ... and later in the simulation
    d = T.trailing(tests, taps)
    assert [(s["section"], s["early"] is not None and round(s["early"], 1)) for s in d["stations"]] == [(3, False), (4, 1.0), (5, 1.0), (6, 1.0), (7, -1.0)]
    assert d["stations_text"].startswith("Each of the stations 3 to 6 alone gives the same order: where both pressures fall, the simulated one does so 1.0 to 1.0 degrees earlier.")
    assert "At station 7, right at the tip, the measured pressure falls first near Mach 0.88, by 1.0 to 1.0 degrees." in d["stations_text"]
    d["stations"][1]["early"] = -0.2
    assert T.stations_text(d["stations"]) == ""


def test_a_measured_pressure_that_falls_but_stays_above_the_limit_is_named():
    d = T.trailing(*cases({0.84: (A, [0.12, 0.12, 0.10, 0.03], [0.12, 0.12, -0.1, -0.2]), 0.88: (A, [0.1, 0.1, 0.1, -0.1], [0.1, 0.1, -0.1, -0.1])}))
    assert "The measured pressure falls there too, but later: its mean is 0.12 at 0.0 and 0.03 at 3.0 degrees. With the other signs that both pressures reach, the simulated one falls " in d["text"]
    assert d["groups"][0]["early"] is None and d["groups"][0]["n_other"] == 2 and d["groups"][0]["early_other"][0] > 0       # a limit of 0.05 and a fall of 0.05


def test_the_bound_is_rounded_down():
    assert [T.at_least(v) for v in (1.665, 1.7, 0.5, 0.49999999999, 2.0)] == ["1.6", "1.7", "0.5", "0.5", "2.0"]
    d = T.trailing(*cases({0.84: ([0.0, 1.0, 2.0, 3.0], [0.1] * 4, [0.1, 0.1, -0.05, -0.1])}))
    assert tables.trailing(dict(trailing=d))[1][0][-1] == "more than 1.3" and 3.0 - d["groups"][0]["onset_simulated"] == pytest.approx(4 / 3)


def test_the_wall_shear_stands_beside_the_pressure():
    fall, stay = [0.1, 0.1, -0.1, -0.1], [0.1] * 4
    d = T.trailing(*cases({0.70: (A, stay, stay, [0, 0, 0, 0.1]), 0.84: (A, stay, fall, [0, 0, 0.74, 0.78]), 0.92: (A, [0.1, 0.1, 0.1, -0.1], fall, [0.46, 0.78, 0.7, 0.8])}))
    said = d["shear_text"]
    assert "Near Mach 0.84 (74 % at 2.0 degrees) it points upstream from the first test after the fall of the pressure on, and on less than 5 % of this part at every test before it." in said
    assert "Near Mach 0.92 it points upstream on 46 % of this part already at 0.0 degrees. There the fall of the pressure comes after the separation and does not mark its beginning." in said
    assert "Near Mach 0.70 it does so on 10 % at 3.0 degrees, although the pressure has not fallen below the limit there." in said
    assert [g["reversed_from"] for g in d["groups"]] == [3.0, 2.0, 0.0] and [r["reversed"] for r in d["rows"]][:4] == [0, 0, 0, 0.1]
    assert tables.trailing_tests(dict(trailing=d))[1][3][5] == pytest.approx(10.0)
    assert T.trailing(*cases({0.84: (A, stay, fall)}))["shear_text"] == ""                                                   # without the wall shear


def test_without_runs_there_is_nothing():
    assert T.trailing([], None) is None and T.onset([dict(alpha_deg=1.0, tunnel=-0.1)], "tunnel") is None

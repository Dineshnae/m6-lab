"""The command line must stop, or label its output, when cases do not belong together."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

from m6lab import cli, exp, io, ref, vv

N = [2430000, 958320, 368640, 155520]
H = vv.grid_size(N)
BASE = dict(solver="hisa", condition=ref.nasa_case().as_condition(), model=dict(turbulence="SpalartAllmaras"),
            numerics=dict(flux="AUSMPlusUp", cfl_max=20),
            convergence=dict(status="converged", U_it=dict(CL=2e-5, CD=1e-6, CMy=2e-5)))


def ladder(path, edit=lambda i, c: None, n=4):
    dirs = []
    for i in range(n):
        c = copy.deepcopy(BASE)
        c.update(case_id=f"hisa_g{4 - i}_m08400_a0306_nasa", grid_id=f"g{4 - i}", n_cells=N[i])
        s = float(H[i] ** 2)
        c["coefficients"] = dict(CL=.27 - .0008 * s, CD=.017 + .0004 * s, CDp=.012 + .0003 * s, CDv=.005 + .0001 * s,
                                 CMy=-.19 + .0006 * s)
        edit(i, c)
        (path / f"g{4 - i}").mkdir()
        (path / f"g{4 - i}/case.json").write_text(json.dumps(c))
        dirs.append(str(path / f"g{4 - i}"))
    return ["grid", *dirs, "--out", str(path / "out")]


def test_grid_clean(tmp_path, capsys):
    cli.main(ladder(tmp_path, lambda i, c: c["numerics"].update(cfl_max=20 - i)))     # CFL may differ
    r = io.read_json(tmp_path / "out/grid_convergence.json")
    assert r["all_converged"] and r["warnings"] == [] and r["setup"]["solver"] == "hisa"
    assert r["CL"]["celik"]["valid"] and r["CL"]["celik"]["status"] == "monotone"
    v = r["CL"]["iterative"]
    assert v["met"] and v["ratio"][0] == pytest.approx(2e-5 / (1.25 * .0008), rel=1e-3)
    assert r["CDp"]["iterative"]["met"] is None              # no history of the pressure part
    out = capsys.readouterr().out
    assert "finest three grids monotone" in out and "V6 met" in out


@pytest.mark.parametrize("edit,word", [
    (lambda c: c["condition"].update(mach=.92), "mach"), (lambda c: c["condition"].update(alpha_deg=3.5), "alpha_deg"),
    (lambda c: c["condition"].update(re=11.72e6), "re_per_m"), (lambda c: c.update(solver="su2"), "solver"),
    (lambda c: c["model"].update(turbulence="kOmegaSST"), "model"), (lambda c: c["numerics"].update(flux="Roe"), "numerics"),
    (lambda c: c.pop("solver"), "solver")])
def test_grid_refuses_mixed_cases(tmp_path, edit, word):
    with pytest.raises(SystemExit, match=word):
        cli.main(ladder(tmp_path, lambda i, c: edit(c) if i == 2 else None))
    assert not (tmp_path / "out/grid_convergence.json").exists()


def test_grid_reports_unconverged_and_divergent(tmp_path, capsys):
    def edit(i, c):
        c["coefficients"]["CL"] = [.275, .272, .2705][i]
        if i == 0:
            c["convergence"].update(status="not_converged", U_it=dict(CL=2e-3))
    cli.main(ladder(tmp_path, edit, n=3))
    r = io.read_json(tmp_path / "out/grid_convergence.json")
    assert r["case_status"] == ["not_converged", "converged", "converged"] and not r["all_converged"]
    assert r["CL"]["celik"]["status"] == "divergent" and not r["CL"]["celik"]["valid"]
    assert r["CL"]["iterative"]["met"] is False and len(r["warnings"]) == 2
    c = capsys.readouterr()
    assert "divergent, Celik values NOT valid" in c.out and "g4 not_converged" in c.err


@pytest.fixture
def case(wing, taps, tmp_path):
    """Returns a function that runs `m6lab case` on the analytic wing, moved by `shift` metres in x."""
    exp.write_csv(taps, tmp_path / "e.csv")
    fs = ref.tunnel_case(0.8395, 3.06)
    (tmp_path / "meta.json").write_text(json.dumps(dict(condition=fs.as_condition())))
    cid = "hisa_g1_m08395_a0306_tun"

    def run(shift=0.0, *extra):
        import pyvista as pv
        cells = np.concatenate([[(q >= 0).sum(), *q[q >= 0]] for q in wing.faces])
        m = pv.PolyData(wing.points + [shift, 0, 0], cells)
        m.cell_data["p"] = wing.cell_data["cp"] * fs.q_inf + fs.p_inf
        m.save(tmp_path / "wing.vtp")
        cli.main(["case", "--surface", str(tmp_path / "wing.vtp"), "--out", str(tmp_path / cid), "--exp",
                  str(tmp_path / "e.csv"), "--meta", str(tmp_path / "meta.json"), *extra])
        return tmp_path / cid
    return run


def test_case_checks_leading_edge(case, tmp_path, capsys):
    al = io.read_json(case() / "case.json")["tap_alignment"]
    assert al["mode"] == "planform" and al["within_limit"] and len(al["le_offset_over_chord"]) == 7
    (tmp_path / "hisa_g1_m08395_a0306_tun/case.json").unlink()
    with pytest.raises(SystemExit, match="aligned"):
        case(-0.002)
    assert not (tmp_path / "hisa_g1_m08395_a0306_tun/case.json").exists()
    al = io.read_json(case(-0.002, "--allow-le-offset") / "case.json")["tap_alignment"]
    assert not al["within_limit"] and al["max_le_offset_over_chord"] == pytest.approx(-0.002 / ref.chord(.99 * ref.B_SEMI))
    assert "warning" in capsys.readouterr().err
    assert io.read_json(case(-0.002, "--chord", "aligned") / "case.json")["tap_alignment"]["mode"] == "aligned"


def test_compare_checks_the_condition(case, taps, tmp_path, capsys):
    d = case()
    for name, m, a in (("near", .84, 3.08), ("alpha", .8372, 6.06), ("mach", .92, 3.06)):
        exp.write_csv(taps.assign(mach=m, alpha_deg=a), tmp_path / f"{name}.csv")
    args = ["compare", "--case", str(d), "--exp"]
    cli.main([*args, str(tmp_path / "near.csv")])
    r = io.read_json(d / "metrics_test2308.json")["condition_difference"]
    assert r["within_limits"] and r["mach"] == pytest.approx(-.0005) and abs(r["re_percent"]) < 1e-6
    for name in ("alpha", "mach"):
        out = tmp_path / name
        with pytest.raises(SystemExit, match="not at the condition"):
            cli.main([*args, str(tmp_path / f"{name}.csv"), "--out", str(out)])
        assert not out.exists()
        cli.main([*args, str(tmp_path / f"{name}.csv"), "--out", str(out), "--allow-condition-mismatch"])
        assert not io.read_json(out / "metrics_test2308.json")["condition_difference"]["within_limits"]
    assert "CONDITION MISMATCH" in capsys.readouterr().err
    assert pd.read_csv(d / "taps.csv").shape[0] == 271

import json

import numpy as np
import pandas as pd
import pytest

from m6lab import cli, exp, io, post, ref


def test_openfoam_reader_and_cli(wing, taps, tmp_path):
    """Round trip through a VTK file with OpenFOAM's shear sign, then the whole command line."""
    import pyvista as pv
    fs = ref.tunnel_case(0.8395, 3.06)
    cells = np.concatenate([[(q >= 0).sum(), *q[q >= 0]] for q in wing.faces])
    m = pv.PolyData(wing.points, cells)
    cf = np.tile([0.003, 0.0, 0.0], (wing.n_faces, 1))
    m.cell_data["p"] = wing.cell_data["cp"] * fs.q_inf + fs.p_inf
    m.cell_data["wallShearStress"] = -cf * fs.q_inf
    m.cell_data["yPlus"] = np.linspace(0.2, 1.4, wing.n_faces)
    m.save(tmp_path / "wing.vtp")
    s = io.read_openfoam_surface(tmp_path / "wing.vtp", fs)
    assert np.allclose(s.cell_data["cp"], wing.cell_data["cp"], atol=1e-6)
    assert np.allclose(s.cell_data["cf"], cf, atol=1e-9)

    exp.write_csv(taps, tmp_path / "e.csv")
    n = np.arange(1, 201)
    d = 0.5 ** (n / 10)
    (tmp_path / "0").mkdir()
    with open(tmp_path / "0/coefficient.dat", "w") as f:
        f.write("# Force coefficients\n# Time Cd Cl CmPitch\n")
        f.writelines(f"{i} {0.02 + 0.01 * e} {0.27 - 0.1 * e} {-0.19 + 0.05 * e}\n" for i, e in zip(n, d))
    cid = io.case_id("hisa", "g1", 0.8395, 3.06, "tun")
    assert cid == "hisa_g1_m08395_a0306_tun"
    (tmp_path / "meta.json").write_text(json.dumps(
        dict(condition=fs.as_condition(), solver="hisa", grid_id="g1", n_cells=1)))
    args = ["case", "--surface", str(tmp_path / "wing.vtp"), "--out", str(tmp_path / cid), "--exp",
            str(tmp_path / "e.csv"), "--grid", str(tmp_path / "surface.npz"), "--meta",
            str(tmp_path / "meta.json"), "--coeffs", str(tmp_path / "0/coefficient.dat")]
    cli.main(args)
    cli.main(args)                                       # second run matches the stored grid file
    c = io.read_json(tmp_path / cid / "case.json")
    f = post.forces(s, 3.06)
    assert c["coefficients"]["CL"] == pytest.approx(f["CL"])
    assert c["coefficients"]["CDv"] == pytest.approx(f["CDv"])
    assert c["convergence"]["status"] == "converged"
    assert c["y_plus"]["max"] == pytest.approx(1.4, rel=1e-6)
    r = io.read_case_surface(tmp_path / cid / "surface.npz", io.read_grid_surface(tmp_path / "surface.npz"))
    assert post.forces(r, 3.06)["CL"] == pytest.approx(f["CL"], rel=1e-5)
    assert len(pd.read_csv(tmp_path / cid / "taps.csv")) == 271
    cli.main(["compare", "--case", str(tmp_path / cid), "--exp", str(tmp_path / "e.csv"), "--test", "2308"])
    m = io.read_json(tmp_path / cid / "metrics_test2308.json")
    assert m["x_matched"]["all"]["n"] == 271 and m["x_matched"]["all"]["rms"] < 0.05
    assert (tmp_path / cid / "cp_vs_test2308.png").stat().st_size > 20000


def test_su2_csv_and_face_order(wing, tmp_path):
    rng = np.random.default_rng(0)
    k = rng.permutation(len(wing.points))
    p = wing.points[k]
    pd.DataFrame(dict(PointID=k, x=p[:, 0], y=p[:, 1], z=p[:, 2], Pressure_Coefficient=p[:, 0])
                 ).to_csv(tmp_path / "s.csv", index=False)
    s = io.read_su2_csv(tmp_path / "s.csv", wing)
    assert np.allclose(s.point_data["cp"], wing.points[:, 0])
    g = rng.permutation(wing.n_faces)
    t = io.Surface(wing.points, wing.faces[g])
    assert np.array_equal(g[io.match_faces(t, wing)], np.arange(wing.n_faces))
    other = io.Surface(wing.points, wing.faces, {}, {}, wing.centres + 1e-5, wing.normals, wing.areas)
    io.match_faces(t, other)                              # another definition of the quad centre is fine


def test_su2_needs_cp(wing, tmp_path):
    pd.DataFrame(wing.points, columns=list("xyz")).to_csv(tmp_path / "s.csv", index=False)
    with pytest.raises(ValueError, match="WRT_RESTART_COMPACT"):
        io.read_su2_csv(tmp_path / "s.csv", wing)


def test_case_ids():
    assert io.parse_case_id("hisa_g2_m08395_a0306_tun")["alpha_deg"] == 3.06
    c = io.case_id("su2", "g3", 0.7, -0.3, "scn")
    assert io.parse_case_id(c)["alpha_deg"] == -0.3
    with pytest.raises(ValueError):
        io.parse_case_id("hisa_g2_m084_a3_tun")


def test_hisa_log(tmp_path):
    (tmp_path / "log").write_text(
        "Time = 1\n\n  GMRES iteration: 0   Residual: 0.5 (0.02 0.006 0.004) 0.05 \n"
        "  GMRES iteration: 1   Residual: 1e-6 (5e-7 3e-7 1e-7) 1e-6 \n"
        "smoothSolver:  Solving for nuTilda, Initial residual = 8e-05, Final residual = 1e-07, No Iterations 1\n"
        "Time = 2\n  GMRES iteration: 0   Residual: 0.05 (0.02 0.006 0.004) 0.05 \n")
    d = io.read_hisa_log(tmp_path / "log")
    assert d.res_rho.tolist() == [0.5, 0.05] and d.res_nuTilda[0] == 8e-5


def test_exp_rules(taps, tmp_path):
    exp.write_csv(taps, tmp_path / "e.csv")
    d = exp.load_csv(tmp_path / "e.csv")
    assert set(zip(d.section[d.flag == "suspect_tap"], d.tap[d.flag == "suspect_tap"])) == {(5, 5), (5, 45)}
    assert len(d) == 271
    assert d.x_m[0] == pytest.approx(ref.x_le(d.y_m[0]) + d.x_c[0] * ref.chord(d.y_m[0], "blunt"))
    bad = taps.copy()
    bad.loc[bad.section == 6, "eta"] = 0.95
    exp.write_csv(bad, tmp_path / "b.csv")
    with pytest.raises(ValueError, match="eta"):
        exp.load_csv(tmp_path / "b.csv")


def test_su2_nodes_file_and_mirrored_span(wing, tmp_path):
    p = wing.points
    np.savez(tmp_path / "n.npz", points=p, faces=wing.faces, cp=p[:, 0], y_plus=np.ones(len(p)))
    s = io.read_su2_nodes(tmp_path / "n.npz")
    m = io.make_surface(p * [1, -1, 1], wing.faces, None, {"cp": p[:, 0]}, axes="mirror_y")
    a, b = post.forces(s, 3), post.forces(m, 3)
    assert m.points[:, 1].min() >= 0 and a["CL"] == pytest.approx(b["CL"], abs=1e-12)
    assert a["CMy"] == pytest.approx(b["CMy"], abs=1e-12) and np.isnan(a["CDv"])

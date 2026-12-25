#!/usr/bin/env python3
"""The SU2 set-up with Menter's SST model (2003) in place of Spalart-Allmaras, for the labelled runs "..._scn_sst" of campaign/PLAN.md, block S.

  python3 cfd/su2/sst_variant.py <new folder>        then make_case.py and run_case.sh in that folder, as in NOTES.md

It copies the scripts of this folder and changes only what belongs to the turbulence model. Grid, fluxes, gradients, limiter, pseudo-time step, stopping rule
and post-processing stay the same, and the scripts of the campaign are not touched. Free stream as in NASA's codes on the Turbulence Modeling Resource:
k = 9e-9 a^2 and omega = 1e-6 rho a^2 / mu, so the eddy viscosity there is 0.009 times the molecular one. In the histories and records of these runs the column
rms_nutilda holds the residual of k."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ("make_case.py", "monitor.py", "run_case.sh", "su2_to_case.py", "template.cfg")
CHANGES = {
    "template.cfg": [
        ("RANS-SA cross-check", "RANS-SST run"),
        ("KIND_TURB_MODEL= SA\n", "KIND_TURB_MODEL= SST\n"),
        ("SA_OPTIONS= @SA_OPTIONS@\n", "SST_OPTIONS= V2003m\n"),
        ("FREESTREAM_NU_FACTOR= 3.0\n", "FREESTREAM_TURBULENCEINTENSITY= @TURB_INTENSITY@\nFREESTREAM_TURB2LAMVISCRATIO= 0.009\n"),
        ("RMS_NU_TILDE", "RMS_TKE"),
    ],
    "make_case.py": [
        ("""SA_OPTIONS="( " + ", ".join(a.sa_options.split(",")) + " )",""", """TURB_INTENSITY=f"{(9e-9 / 1.5) ** 0.5 / cond['mach']:.10g}","""),
        ("""turbulence="SA", variant=f"SU2 SA_OPTIONS {a.sa_options}; free-stream nuTilda = 3 nu; Pr {a.pr_lam}, Prt 0.9",""",
         """turbulence="SST", variant=f"SU2 SST_OPTIONS V2003m; free stream k = 9e-9 a^2, mu_t / mu = 0.009; Pr {a.pr_lam}, Prt 0.9","""),
    ],
    "monitor.py": [('"rms_nutilda": "rms[nu]"', '"rms_nutilda": "rms[k]"')],
}


def main(target):
    target.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(HERE / name, target / name)
        text = (HERE / name).read_text(encoding="utf-8")
        for old, new in CHANGES.get(name, []):
            if text.count(old) != 1:
                sys.exit(f"{name}: found {text.count(old)} times instead of once: {old!r}")
            text = text.replace(old, new)
        (target / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"SST variant in {target}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).expanduser())

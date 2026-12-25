"""One table from calibration files of m6sur.conformal.

    python surrogate/ext_immordino_nf/calibration_table.py OUT.csv "label=file.json" ["label=file.json" ..]

Factors multiply sigma = sqrt(sd**2 + floor**2). Widths are area means over the training runs. loo = every training run judged by the factors of
the others; the number of whole-field hits is left out there because it follows from the ranks alone. loo_steep = the same band on the steepest 5 % of
the area, loo_shock = within 0.05 chord of a CFD shock behind 10 % chord (m6sur.conformal.SteepPlaces). shock_factor_ratio = how many times wider the
band would have to be near the shocks of the prediction.
"""
import csv
import json
import sys
from pathlib import Path

rows = []
for a in sys.argv[2:]:
    label, file = a.split("=", 1)
    c = json.loads(Path(file).expanduser().read_text())
    r = {"model": label, "n_runs": c["n_runs"], "floor": c["floor"], "mean_sd_uncalibrated": c["uncalibrated_mean_sd"], "sd_factor": c["sd_factor"],
         "shock_runs": c["leave_one_out"]["pointwise"]["0.9"]["shock_runs"]}
    for v, name in (("0.6827", "68"), ("0.9", "90"), ("0.95", "95")):
        loo = c["leave_one_out"]["pointwise"][v]
        r.update({f"point_factor_{name}": c["pointwise"][v], f"point_width_{name}": c["in_sample"]["pointwise"][v]["mean_width"],
                  f"loo_coverage_{name}": loo["coverage"], f"loo_worst_run_{name}": loo["worst_run"], f"loo_steep_{name}": loo["steep_coverage"],
                  f"loo_steep_worst_run_{name}": loo["steep_worst_run"], f"loo_shock_{name}": loo["shock_coverage"],
                  f"loo_shock_worst_run_{name}": loo["shock_worst_run"],
                  f"shock_factor_ratio_{name}": c["factor_at_places"]["shock"][v] / c["pointwise"][v], f"whole_factor_{name}": c["whole_field"][v],
                  f"whole_width_{name}": c["in_sample"]["whole_field"][v]["mean_width"], f"cvplus_bound_{name}": c["cvplus_bound_if_exchangeable"][v]})
    rows.append({k: f"{v:.4g}" if isinstance(v, float) else v for k, v in r.items()})
with open(sys.argv[1], "w", newline="") as f:
    w = csv.DictWriter(f, rows[0], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)

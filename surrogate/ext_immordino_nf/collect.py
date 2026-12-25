"""Table of finished members under a run folder: python surrogate/ext_immordino_nf/collect.py ~/m6/runs/sur_nf/tune"""
import json
import sys
from pathlib import Path

print("variant,member,width,sigma,beta,mirror,batch,points,lr,wd,epochs,n_fit,train_s,s_per_epoch,scored_fold,rmse,rmse_steep,rmse_rest,"
      "worst_rmse,r2,shock_score_pct,n_ref,n_missed,n_false,train_loss")
for p in sorted(Path(sys.argv[1]).expanduser().rglob("metrics.json")):
    m, r = json.loads(p.read_text()), json.loads((p.parent / "run.json").read_text())
    if "rmse" not in m:
        continue
    n, s = r["net"], m["shock"]
    v = [n[k] for k in ("width", "sigma", "beta", "mirror", "batch", "points_per_case", "lr", "weight_decay", "epochs")]
    v += [len(r["fit_runs"]), round(r["training_seconds"]), round(r["seconds_per_epoch_median"], 3), m["scored_fold"]]
    v += [round(m[k], 5) for k in ("rmse", "rmse_steep", "rmse_rest", "worst_rmse", "r2")]
    v += [round(s["shock_score_pct"], 2), int(s["n_ref"]), int(s["n_missed"]), int(s["n_false"]), round(m["train_loss"], 6)]
    print(p.parent.parent.name, p.parent.name, *v, sep=",")

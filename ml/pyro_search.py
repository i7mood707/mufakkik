"""Pyrolysis: search for a better model, honest test = whole papers hidden (GroupKFold(10) by paper x 3
shuffles), paired bootstrap over papers (1000) of the gain vs B0 (current model).

Chemistry features, computed ONLY from the app's inputs (C, H, N, ash, VM, FC on the dataset's basis):
  O_diff = 100 - C - H - N - ash, H/C and O/C molar, FC/VM (fuel ratio), VM/(VM+FC), log10 heating rate
  B0  current inputs and settings (max_depth 4, 400 trees)
  B1  + chemistry features
  B2  B1, bigger model (depth 6, 800 trees, lr 0.03)
  B3  B1, smaller model (depth 3, 600 trees, lr 0.05)
  B4  B1, stronger regularisation (min_child_weight 10, lambda 5)
  B5  average of B1 and B0
Writes artifacts/pyro_search.json."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from joblib import Parallel, delayed

from eval_pyrolysis_variants import folds
from train_pyrolysis import FEATURES, PARAMS, TARGETS, load

ROOT = Path(__file__).parent
CHEM = ["O_diff", "HC_mol", "OC_mol", "fuel_ratio", "VM_frac", "log_rate"]


def chem(d):
    C, H, N, A, VM, FC = (d[c] for c in ["Carbon", "Hydrogen", "Nitrogen", "Ash", "VM", "FC"])
    O = 100 - C - H - N.fillna(0) - A
    return pd.DataFrame({"O_diff": O, "HC_mol": (H / 1.008) / (C / 12.011), "OC_mol": (O / 15.999) / (C / 12.011),
                         "fuel_ratio": FC / VM, "VM_frac": VM / (VM + FC),
                         "log_rate": np.log10(d["Heating Rate (C/min)"].clip(lower=0.01))}, index=d.index)


SET = {
    "B0": (list(FEATURES), {}),
    "B1": (list(FEATURES) + CHEM, {}),
    "B2": (list(FEATURES) + CHEM, dict(max_depth=6, n_estimators=800, learning_rate=0.03)),
    "B3": (list(FEATURES) + CHEM, dict(max_depth=3, n_estimators=600)),
    "B4": (list(FEATURES) + CHEM, dict(min_child_weight=10, reg_lambda=5.0)),
}


def run(d, g, tgt, name, rep):
    cols, extra = SET[name]
    ok = d[tgt].notna().to_numpy()
    x = d.loc[ok, cols].to_numpy(np.float32); y = d.loc[ok, tgt].to_numpy(float); gg = g[ok]
    p = np.zeros(len(y))
    for tr, te in folds(gg, rep):
        m = xgb.XGBRegressor(**{**PARAMS, **extra, "objective": "reg:absoluteerror", "n_jobs": 1, "random_state": rep})
        p[te] = m.fit(x[tr], y[tr]).predict(x[te])
    return pd.Series(p, index=d.index[ok])


def main():
    d, groups, _ = load()
    d = d.join(chem(d)); g = np.asarray(groups)
    jobs = [(t, n, r) for t in TARGETS for n in SET for r in range(3)]
    res = Parallel(n_jobs=8)(delayed(run)(d, g, *j) for j in jobs)
    out = {}
    for t in TARGETS:
        pred = {n: sum(r for (tt, nn, _), r in zip(jobs, res) if tt == t and nn == n) / 3 for n in SET}
        pred["B5"] = (pred["B1"] + pred["B0"]) / 2
        y = d.loc[pred["B0"].index, t].to_numpy(); gg = g[d.index.get_indexer(pred["B0"].index)]
        ug = np.unique(gg); idx = {u: np.flatnonzero(gg == u) for u in ug}
        rng = np.random.default_rng(9)
        samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
        e0 = np.abs(pred["B0"].to_numpy() - y)
        print(f"\n== {t}  ({len(y)} rows, {len(ug)} papers, mean-guess MAE {np.abs(y - y.mean()).mean():.2f})")
        for n, p in pred.items():
            e = np.abs(p.to_numpy() - y)
            ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
            out.setdefault(t, {})[n] = dict(MAE=round(float(e.mean()), 3), gain_vs_B0_95CI=[round(float(v), 3) for v in ci])
            print(f"  {n}  MAE {e.mean():6.3f}  gain vs B0 [{ci[0]:+.3f}, {ci[1]:+.3f}]  {'BETTER' if ci[0] > 0 else ('worse' if ci[1] < 0 else '')}")
    (ROOT / "artifacts/pyro_search.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

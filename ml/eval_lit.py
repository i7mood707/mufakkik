"""Does the literature data help the gasification model? Honest comparison.

A) external test: model trained on Gil et al. only, predicting the 21 literature rows (never seen).
B) combined: Gil + literature, leave-one-group-out (group = Gil biomass, or literature study+feedstock),
   scored separately on Gil rows and on literature rows.
Ridge needs complete rows: missing values (HHV, S) are filled with the training-fold median.
Writes artifacts/lit_eval.json.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import LeaveOneGroupOut

from train_products import DATA, FEATURES, TARGETS, RidgePoint, fit, pick_alpha

ROOT = Path(__file__).parent
LIT = ROOT / "data/gasification_lit/lit_harmonized.csv"
GAS = list(TARGETS)[:4]  # composition targets; literature has no gas yield


def impute(tr, te):
    med = np.nanmedian(tr, axis=0)
    med = np.where(np.isnan(med), 0, med)
    f = lambda a: np.where(np.isnan(a), med, a)
    return f(tr), f(te)


def predict(kind, xtr, ytr, gtr, xte, seed=0):
    if kind == "xgb":
        return fit(xtr, ytr, 0.5, seed).predict(xte)
    a, b = impute(xtr, xte)
    return RidgePoint(a, ytr, pick_alpha(a, ytr, gtr)).predict(b)


def main():
    gil = pd.read_csv(DATA)
    lit = pd.read_csv(LIT)
    gil["group"] = "gil:" + gil["BIOMASS"]
    lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
    both = pd.concat([gil, lit], ignore_index=True)
    is_lit = both["group"].str.startswith("lit:").to_numpy()
    x = both[list(FEATURES)].to_numpy(np.float64)
    g = both["group"].to_numpy()
    xg, gg = x[~is_lit], g[~is_lit]

    res = {}
    for col in GAS:
        y = both[col].to_numpy(np.float64)
        r = {"lit_mean_baseline_MAE": float(np.abs(y[is_lit] - y[~is_lit].mean()).mean())}
        for kind in ("xgb", "ridge"):
            # A) Gil only -> literature rows
            pa = predict(kind, xg, y[~is_lit], gg, x[is_lit])
            # B) combined, leave one group out
            pb = np.zeros(len(y))
            for tr, te in LeaveOneGroupOut().split(x, y, g):
                pb[te] = predict(kind, x[tr], y[tr], g[tr], x[te])
            # Gil-only leave-one-biomass-out, for the Gil rows
            pg = np.zeros((~is_lit).sum())
            for tr, te in LeaveOneGroupOut().split(xg, y[~is_lit], gg):
                pg[te] = predict(kind, xg[tr], y[~is_lit][tr], gg[tr], xg[te])
            r[kind] = {
                "A_gil_only_on_lit_MAE": float(np.abs(pa - y[is_lit]).mean()),
                "B_combined_on_lit_MAE": float(np.abs(pb[is_lit] - y[is_lit]).mean()),
                "gil_only_on_gil_MAE": float(np.abs(pg - y[~is_lit]).mean()),
                "B_combined_on_gil_MAE": float(np.abs(pb[~is_lit] - y[~is_lit]).mean()),
            }
        res[col] = r
        print(f"\n== {col}   (literature rows, mean-of-Gil baseline MAE {r['lit_mean_baseline_MAE']:.2f})")
        for kind in ("xgb", "ridge"):
            k = r[kind]
            print(f"  {kind:5}  on literature: Gil-only {k['A_gil_only_on_lit_MAE']:6.2f} -> combined {k['B_combined_on_lit_MAE']:6.2f}"
                  f"   | on Gil: Gil-only {k['gil_only_on_gil_MAE']:5.2f} -> combined {k['B_combined_on_gil_MAE']:5.2f}")
    (ROOT / "artifacts/lit_eval.json").write_text(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

"""Systematic tuning of the pyrolysis model.

1. 20 % of source papers are held out as a final test set and used ONCE at the end.
2. On the other 80 %, GroupKFold(5) by paper compares feature sets and XGBoost settings
   (median model, absolute error) by random search.
3. The best setting is scored once on the held-out papers, next to the old setting.

Writes artifacts/pyrolysis_tuning.json; train_pyrolysis.py reads it.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from train_pyrolysis import FEATURES, TARGETS, load

ART = Path(__file__).parent / "artifacts"
RNG = np.random.default_rng(0)


def engineered(d: pd.DataFrame) -> pd.DataFrame:
    """Features computed only from the same row's inputs (no new numbers)."""
    e = pd.DataFrame(index=d.index)
    e["H_C_molar"] = (d["Hydrogen"] / 1.008) / (d["Carbon"] / 12.011)
    e["VM_FC"] = d["VM"] / d["FC"]
    e["FC_frac"] = d["FC"] / (d["VM"] + d["FC"])
    e["log_heating_rate"] = np.log10(d["Heating Rate (C/min)"])
    e["log_residence"] = np.log10(d["Residence Time (min)"])
    e["log_particle"] = np.log10(d["Particle Size (mm)"])
    return e.replace([np.inf, -np.inf], np.nan)


RIG = ["Gas Flow Rate (L/min)", "Raw Material Supply (g)"]

SETS = {
    "base": lambda d: d[list(FEATURES)],
    "base+eng": lambda d: pd.concat([d[list(FEATURES)], engineered(d)], axis=1),
}

OLD = dict(n_estimators=400, learning_rate=0.05, max_depth=4, min_child_weight=3, subsample=0.8,
           colsample_bytree=0.8, reg_lambda=1.0)


def sample_params():
    return dict(
        n_estimators=int(RNG.choice([200, 400, 700, 1000])),
        learning_rate=float(RNG.choice([0.02, 0.03, 0.05, 0.08])),
        max_depth=int(RNG.choice([3, 4, 5, 6, 8])),
        min_child_weight=float(RNG.choice([1, 3, 5, 10, 20])),
        subsample=float(RNG.choice([0.6, 0.7, 0.8, 0.9])),
        colsample_bytree=float(RNG.choice([0.5, 0.7, 0.8, 1.0])),
        reg_lambda=float(RNG.choice([0.5, 1, 3, 10])),
        reg_alpha=float(RNG.choice([0, 0.1, 1])),
        gamma=float(RNG.choice([0, 0.1, 0.5])),
    )


def model(p):
    return xgb.XGBRegressor(objective="reg:absoluteerror", n_jobs=8, random_state=42, **p)


def cv_mae(x, y, g, p):
    errs = []
    for tr, te in GroupKFold(n_splits=5).split(x, y, g):
        errs.append(np.abs(model(p).fit(x[tr], y[tr]).predict(x[te]) - y[te]))
    return float(np.concatenate(errs).mean())


def main():
    d, groups, _ = load()
    for c in RIG:
        d[c] = pd.to_numeric(d[c].astype(str).str.replace(r"\s+", "", regex=True).str.replace(r"\.{2,}", ".", regex=True), errors="coerce")
    SETS["base+eng+rig"] = lambda dd: pd.concat([dd[list(FEATURES)], engineered(dd), dd[RIG]], axis=1)

    # held-out papers, same split for both targets
    uniq = np.unique(groups)
    test_groups = set(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=7).split(uniq, groups=uniq).__next__()[1])
    test_groups = {uniq[i] for i in test_groups}
    is_test = np.array([g in test_groups for g in groups])
    print(f"held-out test: {len(test_groups)} papers, {is_test.sum()} rows; development: {(~is_test).sum()} rows")

    result = {}
    for col, (key, _) in TARGETS.items():
        ok = d[col].notna().to_numpy()
        y_all = d[col].to_numpy(np.float64)
        dev, test = ok & ~is_test, ok & is_test
        print(f"\n== {key}: dev {dev.sum()} rows, test {test.sum()} rows")
        best = None
        for name, fn in SETS.items():
            X = fn(d).to_numpy(np.float32)
            old = cv_mae(X[dev], y_all[dev], groups[dev], OLD)
            print(f"  {name:14s} old settings CV MAE {old:.2f}")
            for i in range(25):
                p = sample_params()
                m = cv_mae(X[dev], y_all[dev], groups[dev], p)
                if best is None or m < best[0]:
                    best = (m, name, p)
            print(f"  {name:14s} best so far CV MAE {best[0]:.2f} ({best[1]})")
        cv_best, set_name, params = best
        X = SETS[set_name](d).to_numpy(np.float32)
        Xb = SETS["base"](d).to_numpy(np.float32)
        new = model(params).fit(X[dev], y_all[dev]).predict(X[test])
        old = model(OLD).fit(Xb[dev], y_all[dev]).predict(Xb[test])
        base = np.full(test.sum(), y_all[dev].mean())
        yt = y_all[test]
        r = dict(features=set_name, params=params, cv_mae=round(cv_best, 3),
                 test_mae_new=round(mean_absolute_error(yt, new), 3), test_r2_new=round(r2_score(yt, new), 3),
                 test_mae_old=round(mean_absolute_error(yt, old), 3), test_r2_old=round(r2_score(yt, old), 3),
                 test_mae_mean=round(mean_absolute_error(yt, base), 3))
        print(f"  HELD-OUT TEST: new MAE {r['test_mae_new']} (R2 {r['test_r2_new']}) | old MAE {r['test_mae_old']} "
              f"(R2 {r['test_r2_old']}) | data mean MAE {r['test_mae_mean']}")
        result[key] = r
    result["_split"] = dict(test_papers=sorted(map(str, test_groups)), seed=7)
    (ART / "pyrolysis_tuning.json").write_text(json.dumps(result, indent=2))
    print("\nSaved artifacts/pyrolysis_tuning.json")


if __name__ == "__main__":
    main()

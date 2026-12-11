"""Search for a better gasification model. Every variant is scored the same honest way:
leave-one-group-out (a whole biomass / study+feedstock is hidden), 3 seeds, on the 62 rows the current model
uses; paired bootstrap over groups (1000) of the gain vs V0 (the current model). Extra data, when a variant
uses it, is only ever ADDED to the training folds; scores are always on the same 62 rows.

  V0   current: XGBoost per gas on the 14 raw inputs
  P    + element-balance features (physics_features.py)
  R    gases as log-ratios to CO (H2/CO, CO2/CO, CH4/CO), back-transformed -> sum is 100 by construction
  PR   P + R
  PRx  PR + extra training rows: Pio 2023 + Arena 2015 (external file) + Moreno 2024 steam-only
  Px   P + the same extra rows
  E    average of PR and V0 (simple ensemble)
Writes artifacts/train_search.json.  Usage: python train_search.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import LeaveOneGroupOut

from physics_features import PHYS, physics
from train_products import DATA, FEATURES, LIT

ROOT = Path(__file__).parent
GASES = ["volH2 (%)", "volCO (%)", "volCO2 (%)", "volCH4 (%)"]
CUR = dict(max_depth=2, n_estimators=300, learning_rate=0.05, min_child_weight=2, subsample=0.8,
           colsample_bytree=0.8, reg_lambda=1.0, n_jobs=1, objective="reg:absoluteerror")
EPS = 0.5  # vol %, keeps log-ratios finite (smallest CO in the data is several %)


def load():
    gil = pd.read_csv(DATA); gil["group"] = "gil:" + gil["BIOMASS"]
    lit = pd.read_csv(LIT); lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
    base = pd.concat([gil, lit], ignore_index=True); base["base"] = True
    ext = pd.read_csv(ROOT / "data/gasification_lit/lit_external_test.csv")
    ext["group"] = "ext:" + ext["study"]
    mor = pd.read_csv(ROOT / "data/gasification_steam_moreno2024/moreno_harmonized.csv")
    mor["group"] = "mor:" + mor["study"]
    import os
    # EXTRA=moreno keeps Pio/Arena out of training so they stay an independent external test
    extra = (mor if os.environ.get("EXTRA") == "moreno" else pd.concat([ext, mor], ignore_index=True)).copy()
    extra["base"] = False
    d = pd.concat([base, extra], ignore_index=True)
    return d.join(physics(d))


COMPACT = ["T (K)"] + PHYS + ["ash (%)", "VM (%)"]


def fit_predict(x, y, tr, te, seed, kind="xgb", w=None):
    if kind == "ridge":
        from sklearn.linear_model import RidgeCV
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.impute import SimpleImputer
        m = make_pipeline(SimpleImputer(), StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 20)))
        return m.fit(x[tr], y[tr], ridgecv__sample_weight=None if w is None else w[tr]).predict(x[te])
    m = xgb.XGBRegressor(random_state=seed, **CUR)
    return m.fit(x[tr], y[tr], sample_weight=None if w is None else w[tr]).predict(x[te])


def run(d, cols, ratios, use_extra, seed, kind="xgb", wextra=1.0):
    """Predictions of the 4 gases for the base rows, each from a model that never saw that row's group."""
    rows = d if use_extra else d[d["base"]]
    x = rows[cols].to_numpy(np.float32)
    g = rows["group"].to_numpy(); isbase = rows["base"].to_numpy()
    Y = rows[GASES].to_numpy(float)
    w = np.where(isbase, 1.0, wextra)
    out = np.full((len(rows), 4), np.nan)
    for tr, te in LeaveOneGroupOut().split(x, groups=g):
        te = te[isbase[te]]
        if len(te) == 0:
            continue
        if ratios:
            co = Y[:, 1] + EPS
            L = np.stack([np.log((Y[:, i] + EPS) / co) for i in (0, 2, 3)], 1)
            lp = np.stack([fit_predict(x, L[:, j], tr, te, seed, kind, w) for j in range(3)], 1)
            e = np.exp(lp)  # H2/CO, CO2/CO, CH4/CO
            denom = 1 + e.sum(1)
            out[te] = np.stack([e[:, 0], np.ones(len(te)), e[:, 1], e[:, 2]], 1) / denom[:, None] * 100
        else:
            for j in range(4):
                out[te, j] = fit_predict(x, Y[:, j], tr, te, seed, kind, w)
    return pd.DataFrame(out[isbase], index=rows.index[isbase], columns=GASES)


def main():
    d = load()
    raw, phys = list(FEATURES), list(FEATURES) + PHYS
    spec = {"V0": (raw, False, False), "P": (phys, False, False), "R": (raw, True, False),
            "PR": (phys, True, False), "PRx": (phys, True, True), "Px": (phys, False, True),
            "Q": (COMPACT, False, False), "Qx": (COMPACT, False, True), "QR": (COMPACT, True, False),
            "Pxw": (phys, False, True, "xgb", 0.3), "Qxw": (COMPACT, False, True, "xgb", 0.3),
            "L": (COMPACT, False, False, "ridge"), "LR": (COMPACT, True, False, "ridge"),
            "LRx": (COMPACT, True, True, "ridge", 0.3)}
    jobs = [(k, s) for k in spec for s in range(3)]
    def call(k, s):
        cols, ratios, extra, *rest = spec[k]
        return run(d, cols, ratios, extra, s, *rest)
    res = Parallel(n_jobs=8)(delayed(call)(k, s) for k, s in jobs)
    pred = {k: sum(r for (kk, _), r in zip(jobs, res) if kk == k) / 3 for k in spec}
    pred["E"] = (pred["PR"] + pred["V0"]) / 2
    pred["EQ"] = (pred["Q"] + pred["V0"]) / 2
    pred["EL"] = (pred["LR"] + pred["V0"]) / 2
    b = d[d["base"]]; y = b[GASES]; g = b["group"].to_numpy()
    rng = np.random.default_rng(11); ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
    samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
    out = {}
    print(f"{len(b)} rows, {len(ug)} groups (scored); extra training rows available: {(~d['base']).sum()}")
    for gas in GASES:
        e0 = (pred["V0"][gas] - y[gas]).abs().to_numpy()
        print(f"\n== {gas}   (mean-guess MAE {(y[gas] - y[gas].mean()).abs().mean():.2f})")
        for k, p in pred.items():
            e = (p[gas] - y[gas]).abs().to_numpy()
            ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
            out.setdefault(k, {})[gas] = dict(MAE=round(float(e.mean()), 3), gain_vs_V0_95CI=[round(float(v), 3) for v in ci])
            mark = "BETTER" if ci[0] > 0 else ("worse" if ci[1] < 0 else "")
            print(f"  {k:4s} MAE {e.mean():6.3f}   gain vs V0 [{ci[0]:+.3f}, {ci[1]:+.3f}]  {mark}")
    tot = {k: float(np.mean([out[k][gas]["MAE"] for gas in GASES])) for k in out}
    print("\nmean MAE over the 4 gases:", {k: round(v, 3) for k, v in tot.items()})
    (ROOT / "artifacts/train_search.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

"""Compare model variants on the merged data (Gil + literature), honestly.

Every variant: XGBoost median, current settings, leave-one-group-out, averaged over seeds.
Each variant is compared with V0 (current) by a paired bootstrap over groups (1000 resamples):
95% CI of (MAE V0 - MAE variant); > 0 means the variant is better.
Variants:
  V0 current 14 inputs
  V1 + equilibrium features (eq_H2, eq_CO, eq_CO2, eq_CH4, eq_gas; app computes them with equilibrium.ts)
  V2 residual: learn (measured - equilibrium) with V1 inputs (composition targets only)
  V3 fewer inputs: T, SR, SBR, SA, C, H, O, ash, MC
  V4 V3 + equilibrium features
  V5 V0 + monotone constraints on SR and SBR (more O2 -> more CO2, less CO; more steam -> more H2)
  V6 V0 without SA (SA is computed from SR, SBR and composition; undefined for steam-only runs)
Writes artifacts/variants.json.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import LeaveOneGroupOut

from train_products import DATA, FEATURES, LIT, TARGETS

ROOT = Path(__file__).parent
EQ = ["eq_H2", "eq_CO", "eq_CO2", "eq_CH4", "eq_gas_Nm3_per_kg"]
EQ_OF = {"volH2 (%)": "eq_H2", "volCO (%)": "eq_CO", "volCO2 (%)": "eq_CO2", "volCH4 (%)": "eq_CH4"}
FEW = ["T (K)", "SR", "SBR", "SA", "C (%)", "H (%)", "O (%)", "ash (%)", "MC (%)"]
# +1 rising, -1 falling with the input; only SR and SBR, the textbook directions
MONO = {"volH2 (%)": {"SBR": 1}, "volCO (%)": {"SR": -1}, "volCO2 (%)": {"SR": 1}}
CUR = dict(max_depth=2, n_estimators=300, learning_rate=0.05, min_child_weight=2,
           subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, n_jobs=1, objective="reg:absoluteerror")
SEEDS = 5


def load():
    gil = pd.read_csv(DATA).join(pd.read_csv(ROOT / "data/gasification/equilibrium_features.csv"))
    gil["group"] = "gil:" + gil["BIOMASS"]
    lit = pd.read_csv(LIT).join(pd.read_csv(ROOT / "data/gasification_lit/lit_equilibrium.csv"))
    lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
    parts = [gil, lit]
    import os
    if os.environ.get("EXTRA_LIT"):  # candidate rows under test (eval_add_rows.py); never used by training
        ex = pd.read_csv(os.environ["EXTRA_LIT"])
        ex["group"] = "lit:" + ex["study"] + ":" + ex["feedstock"].str[:20]
        parts.append(ex)
    return pd.concat(parts, ignore_index=True)


def logo(x, y, g, seed, mono=None, offset=None):
    p = np.zeros(len(y))
    off = np.zeros(len(y)) if offset is None else offset
    for tr, te in LeaveOneGroupOut().split(x, y, g):
        m = xgb.XGBRegressor(random_state=seed, monotone_constraints=mono, **CUR)
        p[te] = m.fit(x[tr], y[tr] - off[tr]).predict(x[te]) + off[te]
    return p


def run_variant(df, col, name):
    keep = df[col].notna().to_numpy()
    d = df[keep]
    y, g = d[col].to_numpy(float), d["group"].to_numpy()
    cols, mono, offset = list(FEATURES), None, None
    if name in ("V1", "V2"):
        cols = cols + EQ
    if name == "V2":
        if col not in EQ_OF:
            return None
        eq = d[EQ_OF[col]].to_numpy(float)
        offset = np.where(np.isnan(eq), np.nanmean(eq), eq)  # g2: infeasible equilibrium -> mean
    if name in ("V3", "V4"):
        cols = FEW + (EQ if name == "V4" else [])
    if name == "V6":
        cols = [c for c in cols if c != "SA"]
    if name == "V5":
        if col not in MONO:
            return None
        mono = tuple(MONO[col].get(c, 0) for c in cols)
    x = d[cols].to_numpy(np.float32)
    ps = [logo(x, y, g, s, mono, offset) for s in range(SEEDS)]
    return np.mean(ps, 0)


def main():
    df = load()
    rng = np.random.default_rng(1)
    import sys
    names = sys.argv[1:] or ["V0", "V1", "V2", "V3", "V4", "V5", "V6"]
    jobs = [(col, n) for col in TARGETS for n in names]
    preds = dict(zip(jobs, Parallel(n_jobs=10)(delayed(run_variant)(df, c, n) for c, n in jobs)))
    out = {}
    for col, (key, _) in TARGETS.items():
        keep = df[col].notna().to_numpy()
        y, g = df.loc[keep, col].to_numpy(float), df.loc[keep, "group"].to_numpy()
        ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
        samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
        e0 = np.abs(preds[(col, "V0")] - y)
        out[key] = {}
        print(f"\n== {key} ({len(y)} rows, {len(ug)} groups)")
        for n in names:
            p = preds[(col, n)]
            if p is None:
                continue
            e = np.abs(p - y)
            diff = [e0[s].mean() - e[s].mean() for s in samples]
            ci = np.percentile(diff, [2.5, 97.5])
            out[key][n] = dict(MAE=round(float(e.mean()), 4), gain_vs_V0_95CI=[round(float(v), 4) for v in ci])
            mark = "BETTER" if ci[0] > 0 else ("worse" if ci[1] < 0 else "")
            print(f"  {n}  MAE {e.mean():7.3f}   gain vs V0 95% CI [{ci[0]:+.3f}, {ci[1]:+.3f}]  {mark}")
    (ROOT / "artifacts/variants.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

"""Gas yield via the carbon balance. Target transform (exact round trip, no new numbers):
  k = Y * (CO+CO2+CH4)/100 / 0.022414 / (C/100 * 1000/12.011)   ~ fraction of fuel carbon that ends up in the gas
  Y = k * (C/100 * 1000/12.011) * 0.022414 / ((CO+CO2+CH4)/100)
At prediction time the gas composition is not known, so it comes from the composition model's own
leave-one-group-out prediction (honest). Compared with the direct yield model by paired bootstrap over groups.
Also: Y_direct averaged with Y_carbon. Writes artifacts/yield_carbon.json."""
import json
from pathlib import Path
import numpy as np, pandas as pd, xgboost as xgb
from sklearn.model_selection import LeaveOneGroupOut
from physics_features import PHYS, physics
from train_products import DATA, FEATURES, LIT

ROOT = Path(__file__).parent
CUR = dict(max_depth=2, n_estimators=300, learning_rate=0.05, min_child_weight=2, subsample=0.8, colsample_bytree=0.8, n_jobs=4, objective="reg:absoluteerror")
gil = pd.read_csv(DATA); gil["group"] = "gil:" + gil["BIOMASS"]
lit = pd.read_csv(LIT); lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
d = pd.concat([gil, lit], ignore_index=True); d = d.join(physics(d))
raw, ph = list(FEATURES), list(FEATURES) + PHYS
cgas = lambda df: (df["volCO (%)"] + df["volCO2 (%)"] + df["volCH4 (%)"]) / 100
cfed = lambda df: df["C (%)"] / 100 * 1000 / 12.011
G = d["group"].to_numpy()

def logo(cols, y, rows):
    x = d.loc[rows, cols].to_numpy(np.float32); g = G[rows]; out = np.zeros(len(y))
    for s in range(3):
        for tr, te in LeaveOneGroupOut().split(x, groups=g):
            out[te] += xgb.XGBRegressor(random_state=s, **CUR).fit(x[tr], y[tr]).predict(x[te]) / 3
    return out

ally = np.flatnonzero(d["GAS (m3/kg biom)"].notna().to_numpy())
yrows = d.iloc[ally]
Y = yrows["GAS (m3/kg biom)"].to_numpy()
# honest composition for those rows: carbon-gas fraction predicted leave-one-group-out from ALL composition rows
allc = np.arange(len(d))
cg_pred = pd.Series(logo(ph, cgas(d).to_numpy(), allc), index=d.index).iloc[ally].to_numpy()
k = (Y * cgas(yrows) / 0.022414 / cfed(yrows)).to_numpy()
print("carbon fraction in gas k: min %.2f median %.2f max %.2f" % (k.min(), np.median(k), k.max()))
res = {}
for name, cols in [("raw", raw), ("phys", ph)]:
    yd = logo(cols, Y, ally)
    kp = logo(cols, k, ally)
    yc = kp * cfed(yrows).to_numpy() * 0.022414 / cg_pred
    res[f"direct_{name}"] = yd; res[f"carbon_{name}"] = yc; res[f"avg_{name}"] = (yd + yc) / 2
g = G[ally]; rng = np.random.default_rng(5); ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
e0 = np.abs(res["direct_raw"] - Y); out = {}
print(f"{len(Y)} rows, {len(ug)} groups; mean-guess MAE {np.mean(np.abs(Y - Y.mean())):.3f}")
for kk, p in res.items():
    e = np.abs(p - Y); ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
    out[kk] = dict(MAE=round(float(e.mean()), 4), gain_vs_current_95CI=[round(float(v), 4) for v in ci])
    print(f"  {kk:12s} MAE {e.mean():.4f}  gain vs current [{ci[0]:+.4f}, {ci[1]:+.4f}] {'BETTER' if ci[0] > 0 else ('worse' if ci[1] < 0 else '')}")
(ROOT / "artifacts/yield_carbon.json").write_text(json.dumps(out, indent=2))

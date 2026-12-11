"""Gasification v4 recipes (train_products.RECIPE) with different model sizes / averaging, honest
leave-one-group-out on the 62 main rows, 3 seeds, paired bootstrap over groups vs the deployed v4 settings.
  S0  v4 as deployed (depth 2, 300 trees, lr 0.05)
  S1  depth 1, 600 trees          S2  depth 3, 300 trees
  S3  average of depth 1, 2, 3    S4  depth 2, 300 trees, colsample 0.5 (more decorrelated trees)
  S5  average of 5 seeds of S0 with subsample 0.6 (bagging)
Writes artifacts/gas_ensemble_search.json."""
import json
from pathlib import Path
import numpy as np, pandas as pd, xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import LeaveOneGroupOut
from physics_features import physics
from train_products import DATA, LIT, MORENO, RECIPE

ROOT = Path(__file__).parent
GASES = ["volH2 (%)", "volCO (%)", "volCO2 (%)", "volCH4 (%)"]
BASE = dict(max_depth=2, n_estimators=300, learning_rate=0.05, min_child_weight=2, subsample=0.8,
            colsample_bytree=0.8, reg_lambda=1.0, n_jobs=1, objective="reg:absoluteerror")
SETS = {"S0": [{}], "S1": [dict(max_depth=1, n_estimators=600)], "S2": [dict(max_depth=3)],
        "S3": [dict(max_depth=1, n_estimators=600), {}, dict(max_depth=3)], "S4": [dict(colsample_bytree=0.5)],
        "S5": [dict(subsample=0.6, random_state=k) for k in range(5)]}

gil = pd.read_csv(DATA); gil["group"] = "gil:" + gil["BIOMASS"]
lit = pd.read_csv(LIT); lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
d = pd.concat([gil, lit], ignore_index=True); d = d.join(physics(d))
mor = pd.read_csv(MORENO); mor = mor.join(physics(mor))
g = d["group"].to_numpy()


def run(gas, name, seed):
    cols, extra = RECIPE[gas]
    x = d[cols].to_numpy(np.float32); y = d[gas].to_numpy(float)
    xe, ye = (mor[cols].to_numpy(np.float32), mor[gas].to_numpy(float)) if extra else (None, None)
    p = np.zeros(len(y))
    for tr, te in LeaveOneGroupOut().split(x, groups=g):
        xt, yt = (x[tr], y[tr]) if xe is None else (np.vstack([x[tr], xe]), np.concatenate([y[tr], ye]))
        ps = [xgb.XGBRegressor(**{**BASE, "random_state": seed, **o}).fit(xt, yt).predict(x[te]) for o in SETS[name]]
        p[te] = np.mean(ps, 0)
    return p


def main():
    jobs = [(gs, n, s) for gs in GASES for n in SETS for s in range(3)]
    res = Parallel(n_jobs=8)(delayed(run)(*j) for j in jobs)
    rng = np.random.default_rng(21); ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
    samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
    out = {}
    for gs in GASES:
        y = d[gs].to_numpy()
        pred = {n: np.mean([r for (a, b, _), r in zip(jobs, res) if a == gs and b == n], 0) for n in SETS}
        e0 = np.abs(pred["S0"] - y)
        print(f"\n== {gs}")
        for n, p in pred.items():
            e = np.abs(p - y); ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
            out.setdefault(gs, {})[n] = dict(MAE=round(float(e.mean()), 3), gain_vs_S0_95CI=[round(float(v), 3) for v in ci])
            print(f"  {n} MAE {e.mean():.3f}  gain vs S0 [{ci[0]:+.3f}, {ci[1]:+.3f}] {'BETTER' if ci[0] > 0 else ('worse' if ci[1] < 0 else '')}")
    (ROOT / "artifacts/gas_ensemble_search.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

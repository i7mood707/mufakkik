"""Honest test for new studies with the deployed v4 recipes (train_products.RECIPE, physics inputs, Moreno extra rows).
Leave-one-group-out, 3 seeds. Scores ONLY the old rows (paired bootstrap over old groups, 1000) with vs without the new
study in training; also: model without the study predicting it (is it in-distribution?), and the unseen-rig test
(Pio 2023 + Arena 2015) with vs without. Usage: python eval_add_v4.py "<regex on study name>" """
import sys
import numpy as np, pandas as pd, xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import LeaveOneGroupOut
from physics_features import physics
from train_products import DATA, LIT, MORENO, RECIPE
from gas_ensemble_search import BASE, GASES

pat = sys.argv[1]
gil = pd.read_csv(DATA); gil["group"] = "gil:" + gil["BIOMASS"]; gil["study"] = "Gil 2022"
lit = pd.read_csv(LIT); lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
d = pd.concat([gil, lit], ignore_index=True); d = d.join(physics(d))
mor = pd.read_csv(MORENO); mor = mor.join(physics(mor))
ext = pd.read_csv("data/gasification_lit/lit_external_test.csv"); ext = ext.join(physics(ext))
new = d["study"].str.contains(pat, regex=True).to_numpy()
print(f"new rows {new.sum()} from {sorted(d.loc[new, 'study'].unique())}; old rows {(~new).sum()}")
g = d["group"].to_numpy()

def fit(x, y, seed): return xgb.XGBRegressor(**{**BASE, "random_state": seed}).fit(x, y)

def run(gas, with_new, seed):
    cols, extra = RECIPE[gas]
    x = d[cols].to_numpy(np.float32); y = d[gas].to_numpy(float)
    xe, ye = (mor[cols].to_numpy(np.float32), mor[gas].to_numpy(float)) if extra else (np.empty((0, len(cols)), np.float32), np.empty(0))
    p = np.full(len(y), np.nan)
    for tr, te in LeaveOneGroupOut().split(x, groups=g):
        te = te[~new[te]]
        if not len(te): continue
        tr = tr if with_new else tr[~new[tr]]
        p[te] = fit(np.vstack([x[tr], xe]), np.concatenate([y[tr], ye]), seed).predict(x[te])
    trn = ~new if not with_new else np.ones(len(y), bool)
    m = fit(np.vstack([x[trn], xe]), np.concatenate([y[trn], ye]), seed)
    pext = m.predict(ext[cols].to_numpy(np.float32))
    pnew = fit(np.vstack([x[~new], xe]), np.concatenate([y[~new], ye]), seed).predict(x[new]) if not with_new else None
    return p, pext, pnew

jobs = [(gs, w, s) for gs in GASES for w in (False, True) for s in range(3)]
res = Parallel(n_jobs=8)(delayed(run)(*j) for j in jobs)
old = ~new; go = g[old]; ug = np.unique(go); idx = {u: np.flatnonzero(go == u) for u in ug}
rng = np.random.default_rng(3); samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
for gs in GASES:
    agg = {w: [np.mean([r[i] for (a, b, _), r in zip(jobs, res) if a == gs and b == w], 0) for i in (0, 1)] for w in (False, True)}
    y = d.loc[old, gs].to_numpy(); e0 = np.abs(agg[False][0][old] - y); e1 = np.abs(agg[True][0][old] - y)
    ci = np.percentile([e0[s].mean() - e1[s].mean() for s in samples], [2.5, 97.5])
    ye = ext[gs].to_numpy()
    pn = np.mean([r[2] for (a, b, _), r in zip(jobs, res) if a == gs and b is False], 0)
    yn = d.loc[new, gs].to_numpy()
    print(f"{gs:11s} old rows MAE {e0.mean():.3f} -> {e1.mean():.3f}  gain [{ci[0]:+.3f}, {ci[1]:+.3f}] {'HELPS' if ci[0] > 0 else ('HURTS' if ci[1] < 0 else '')}"
          f" | unseen rigs {np.abs(agg[False][1] - ye).mean():.3f} -> {np.abs(agg[True][1] - ye).mean():.3f}"
          f" | new study predicted by old model MAE {np.abs(pn - yn).mean():.2f} (bias {np.mean(pn - yn):+.2f})")

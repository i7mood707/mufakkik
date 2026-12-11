"""Honest test for new literature rows: does adding a study help the model on the OTHER rows?
Leave-one-group-out on all rows; score only rows NOT in the new study; paired bootstrap over groups (1000).
Also reports how well the model trained without the study predicts it (external check).
Usage: python eval_add_rows.py "<regex on group names of the new study>"
"""
import sys
import numpy as np, pandas as pd
from joblib import Parallel, delayed
from eval_variants import load, logo, TARGETS, FEATURES

pat = sys.argv[1]
df = load()
new = df["group"].str.contains(pat, regex=True).to_numpy()
print(f"new rows: {new.sum()} in groups {sorted(df.loc[new, 'group'].unique())}")
cols = list(FEATURES)

def run(col, with_new):
    keep = df[col].notna().to_numpy() & (with_new | ~new)
    d = df[keep]
    p = np.mean([logo(d[cols].to_numpy(np.float32), d[col].to_numpy(float), d["group"].to_numpy(), s) for s in range(5)], 0)
    return pd.Series(p, index=d.index)

def external(col):
    import xgboost as xgb
    from eval_variants import CUR
    tr = df[col].notna().to_numpy() & ~new; te = df[col].notna().to_numpy() & new
    if te.sum() == 0: return None
    m = xgb.XGBRegressor(**{**CUR, "random_state": 0})
    m.fit(df.loc[tr, cols].to_numpy(np.float32), df.loc[tr, col])
    y = df.loc[te, col].to_numpy(); p = m.predict(df.loc[te, cols].to_numpy(np.float32))
    return np.abs(p - y).mean(), np.abs(y - df.loc[tr, col].mean()).mean()

jobs = [(c, w) for c in TARGETS for w in (False, True)]
res = dict(zip(jobs, Parallel(n_jobs=8)(delayed(run)(c, w) for c, w in jobs)))
rng = np.random.default_rng(5)
for c in TARGETS:
    a, b = res[(c, False)], res[(c, True)].loc[res[(c, False)].index]
    y = df.loc[a.index, c]; g = df.loc[a.index, "group"].to_numpy()
    ea, eb = (a - y).abs().to_numpy(), (b - y).abs().to_numpy()
    ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
    diff = [ea[s].mean() - eb[s].mean() for s in (np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000))]
    lo, hi = np.percentile(diff, [2.5, 97.5])
    ext = external(c)
    mark = "HELPS" if lo > 0 else ("HURTS" if hi < 0 else "")
    print(f"{c:22s} other rows: without {ea.mean():.3f}  with {eb.mean():.3f}  gain CI [{lo:+.3f}, {hi:+.3f}] {mark:6s}"
          + (f" | new study predicted MAE {ext[0]:.3f} (mean-guess {ext[1]:.3f})" if ext else ""))

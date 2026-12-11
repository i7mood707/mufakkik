"""Pyrolysis, more ideas for the weak bio-oil output, same honest test as eval_pyrolysis_variants.py
(GroupKFold(10) by paper x 5 shuffles; paired bootstrap over papers, 95% CI of the gain vs P0).

  P0 current model
  P3 bio-oil = (100 - predicted biochar) x r, r = oil / (100 - char) learned on rows with both
  P4 each paper weighted equally (sample_weight = 1 / rows of that paper), both targets
Scored on rows with BOTH yields, so all variants answer the same question. Writes artifacts/pyrolysis_more.json.
"""

import json
from pathlib import Path

import numpy as np
import xgboost as xgb
from joblib import Parallel, delayed

from eval_pyrolysis_variants import folds
from train_pyrolysis import FEATURES, PARAMS, load

ROOT = Path(__file__).parent
CHAR, OIL = "Biochar Yield (%)", "Bio Oil Yield (%)"


def fit_pred(x, y, tr, te, w=None, seed=0):
    m = xgb.XGBRegressor(**{**PARAMS, "quantile_alpha": 0.5, "n_jobs": 1, "random_state": seed})
    return m.fit(x[tr], y[tr], sample_weight=None if w is None else w[tr]).predict(x[te])


def one(x, char, oil, g, rep):
    n = len(g)
    cnt = {u: c for u, c in zip(*np.unique(g, return_counts=True))}
    w = np.array([1 / cnt[v] for v in g])
    r = oil / np.maximum(100 - char, 1e-6)
    p = {k: np.zeros(n) for k in ["P0_char", "P0_oil", "P3_oil", "P4_char", "P4_oil"]}
    for tr, te in folds(g, rep):
        p["P0_char"][te] = c0 = fit_pred(x, char, tr, te)
        p["P0_oil"][te] = fit_pred(x, oil, tr, te)
        p["P3_oil"][te] = (100 - c0) * fit_pred(x, r, tr, te)
        p["P4_char"][te] = fit_pred(x, char, tr, te, w)
        p["P4_oil"][te] = fit_pred(x, oil, tr, te, w)
    return p


def main():
    d, groups, _ = load()
    ok = (d[CHAR].notna() & d[OIL].notna()).to_numpy()
    x = d.loc[ok, list(FEATURES)].to_numpy(np.float32)
    char, oil, g = d.loc[ok, CHAR].to_numpy(float), d.loc[ok, OIL].to_numpy(float), np.asarray(groups)[ok]
    res = Parallel(n_jobs=5)(delayed(one)(x, char, oil, g, r) for r in range(5))
    p = {k: np.mean([r[k] for r in res], 0) for k in res[0]}
    rng = np.random.default_rng(7)
    ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
    samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
    out = {"rows": int(ok.sum()), "papers": int(len(ug))}
    print(f"{ok.sum()} rows with both yields, {len(ug)} papers")
    for tgt, y, base in [("char", char, "P0_char"), ("oil", oil, "P0_oil")]:
        e0 = np.abs(p[base] - y)
        print(f"\n== {tgt}: mean-baseline MAE {np.abs(y - y.mean()).mean():.2f}")
        for k in [k for k in p if k.endswith(tgt)]:
            e = np.abs(p[k] - y)
            ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
            out[k] = dict(MAE=round(float(e.mean()), 3), gain_vs_P0_95CI=[round(float(v), 3) for v in ci])
            mark = "BETTER" if ci[0] > 0 else ("worse" if ci[1] < 0 else "")
            print(f"  {k:8s} MAE {e.mean():6.2f}  gain vs P0 95% CI [{ci[0]:+.3f}, {ci[1]:+.3f}]  {mark}")
    (ROOT / "artifacts/pyrolysis_more.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

"""Pyrolysis: honest repeated tests of the current model and a physics-constrained variant.

Test: GroupKFold(10) by source paper, repeated with 5 different paper shuffles (= 50 held-out folds).
  P0 current settings
  P1 + monotone constraint: biochar falls with temperature (textbook; slow-pyrolysis char yield
     decreases as final temperature rises)
  P2 + monotone constraint: biochar falls with temperature AND with heating rate
Paired bootstrap over papers (1000): 95% CI of MAE(P0) - MAE(variant), > 0 = variant better.
Also honest coverage of the current low..high interval: q10/q90 + conformal margin computed on
the training papers only, checked on the held-out papers.
Writes artifacts/pyrolysis_variants.json.
"""

import json
from pathlib import Path

import numpy as np
import xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import GroupKFold

from train_products import conformal_margin
from train_pyrolysis import FEATURES, PARAMS, TARGETS, load

ROOT = Path(__file__).parent
MONO = {"P1": {"Temperature (C )": -1}, "P2": {"Temperature (C )": -1, "Heating Rate (C/min)": -1}}


def folds(g, rep):
    # shuffle paper labels so GroupKFold makes a different split each repeat
    u = np.unique(g); perm = dict(zip(u, np.random.default_rng(rep).permutation(len(u))))
    return list(GroupKFold(n_splits=10).split(g, g, np.array([perm[v] for v in g])))


def model(q, mono, cols, seed=0):
    m = tuple(mono.get(c, 0) for c in cols) if mono else None
    return xgb.XGBRegressor(**{**PARAMS, "quantile_alpha": q, "n_jobs": 1, "random_state": seed,
                               "monotone_constraints": m})


def one(x, y, g, cols, rep, mono, coverage):
    p = np.zeros(len(y)); lo = np.zeros(len(y)); hi = np.zeros(len(y))
    for tr, te in folds(g, rep):
        p[te] = model(0.5, mono, cols).fit(x[tr], y[tr]).predict(x[te])
        if coverage:
            # margin from inner predictions on the training papers only
            inner = np.zeros((len(tr), 3))
            for itr, ite in GroupKFold(n_splits=5).split(x[tr], y[tr], g[tr]):
                for j, q in enumerate((0.1, 0.5, 0.9)):
                    inner[ite, j] = model(q, mono, cols).fit(x[tr][itr], y[tr][itr]).predict(x[tr][ite])
            inner.sort(1)
            e = conformal_margin(y[tr], inner)
            lo[te] = model(0.1, mono, cols).fit(x[tr], y[tr]).predict(x[te]) - e
            hi[te] = model(0.9, mono, cols).fit(x[tr], y[tr]).predict(x[te]) + e
    return p, lo, hi


def main():
    d, groups, _ = load()
    cols = list(FEATURES)
    out = {}
    rng = np.random.default_rng(3)
    for col, (key, _) in TARGETS.items():
        ok = d[col].notna().to_numpy()
        x, y, g = d.loc[ok, cols].to_numpy(np.float32), d.loc[ok, col].to_numpy(float), np.asarray(groups)[ok]
        names = ["P0", "P1", "P2"] if key == "biochar_wt_pct" else ["P0"]
        jobs = [(n, r) for n in names for r in range(5)]
        res = Parallel(n_jobs=10)(delayed(one)(x, y, g, cols, r, MONO.get(n), r == 0) for n, r in jobs)
        preds = {n: np.mean([res[i][0] for i, (m, _) in enumerate(jobs) if m == n], 0) for n in names}
        lo0, hi0 = next(res[i][1:] for i, (m, r) in enumerate(jobs) if m == "P0" and r == 0)
        base = np.abs(y - y.mean()).mean()
        ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
        samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
        e0 = np.abs(preds["P0"] - y)
        out[key] = dict(rows=int(len(y)), papers=int(len(ug)), mean_baseline_MAE=round(float(base), 3),
                        honest_coverage_80=round(float(np.mean((y >= lo0) & (y <= hi0))), 3),
                        mean_width=round(float((hi0 - lo0).mean()), 2))
        gain = [np.abs(y[s] - y.mean()).mean() - e0[s].mean() for s in samples]
        out[key]["P0_gain_vs_mean_95CI"] = [round(float(v), 3) for v in np.percentile(gain, [2.5, 97.5])]
        print(f"\n== {key} ({len(y)} rows, {len(ug)} papers)  mean-baseline MAE {base:.2f}")
        print(f"  honest 80% coverage {out[key]['honest_coverage_80']:.0%}, width {out[key]['mean_width']}; "
              f"gain vs mean 95% CI {out[key]['P0_gain_vs_mean_95CI']}")
        for n in names:
            e = np.abs(preds[n] - y)
            ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
            out[key][n] = dict(MAE=round(float(e.mean()), 3), gain_vs_P0_95CI=[round(float(v), 3) for v in ci])
            mark = "BETTER" if ci[0] > 0 else ("worse" if ci[1] < 0 else "")
            print(f"  {n}  MAE {e.mean():6.2f}  gain vs P0 95% CI [{ci[0]:+.3f}, {ci[1]:+.3f}]  {mark}")
    (ROOT / "artifacts/pyrolysis_variants.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

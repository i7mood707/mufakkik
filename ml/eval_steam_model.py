"""Steam-only gasification model (Moreno 2024 data), honest test: leave-one-ARTICLE-out (17 articles),
5 seeds, paired bootstrap over articles (1000) of the gain vs the mean guess; honest coverage of a
q10..q90 range widened by a conformal margin computed on the inner folds only.
Writes artifacts/steam_model_test.json."""
import json
from pathlib import Path
import numpy as np, pandas as pd, xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import LeaveOneGroupOut
from train_products import FEATURES

ROOT = Path(__file__).parent
d = pd.read_csv(ROOT / "data/gasification_steam_moreno2024/moreno_harmonized.csv")
g = d["study"].to_numpy()  # article DOI
X = d[list(FEATURES)].to_numpy(np.float32)
CUR = dict(max_depth=2, n_estimators=300, learning_rate=0.05, min_child_weight=2, subsample=0.8, colsample_bytree=0.8, n_jobs=1)
TG = ["volH2 (%)", "volCO (%)", "volCO2 (%)", "volCH4 (%)"]

def q(a, seed, tr, te, x=X, y=None):
    m = xgb.XGBRegressor(objective="reg:quantileerror", quantile_alpha=a, random_state=seed, **CUR)
    return m.fit(x[tr], y[tr]).predict(x[te])

def one(col, seed):
    y = d[col].to_numpy(float); p = np.zeros((len(y), 3)); margin = np.zeros(len(y))
    for tr, te in LeaveOneGroupOut().split(X, y, g):
        p[te] = np.stack([q(a, seed, tr, te, y=y) for a in (0.1, 0.5, 0.9)], 1)
        # conformal margin from inner leave-one-article-out on the training articles only
        sc = []
        for itr, ite in LeaveOneGroupOut().split(X[tr], y[tr], g[tr]):
            lo = q(0.1, seed, tr[itr], tr[ite], y=y); hi = q(0.9, seed, tr[itr], tr[ite], y=y)
            sc += list(np.maximum(lo - y[tr][ite], y[tr][ite] - hi))
        margin[te] = np.quantile(sc, 0.8)
    return p, margin

res = Parallel(n_jobs=8)(delayed(one)(c, s) for c in TG for s in range(3))
out, rng = {}, np.random.default_rng(3)
ug = np.unique(g); idx = {u: np.flatnonzero(g == u) for u in ug}
samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
for i, c in enumerate(TG):
    rs = res[i * 3:(i + 1) * 3]
    p = np.mean([r[0] for r in rs], 0); mg = np.mean([r[1] for r in rs], 0)
    y = d[c].to_numpy(float)
    base = np.array([y[g != gg].mean() for gg in g])  # mean of the OTHER articles
    e, eb = np.abs(p[:, 1] - y), np.abs(base - y)
    ci = np.percentile([eb[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
    cov = ((y >= p[:, 0] - mg) & (y <= p[:, 2] + mg)).mean()
    out[c] = dict(MAE=round(float(e.mean()), 3), mean_guess_MAE=round(float(eb.mean()), 3),
                  gain_95CI=[round(float(v), 3) for v in ci], honest_coverage_80=round(float(cov), 3))
    mark = "BETTER than mean" if ci[0] > 0 else "not proven"
    print(f"{c:11s} MAE {e.mean():6.2f}  mean-guess {eb.mean():6.2f}  gain CI [{ci[0]:+.2f}, {ci[1]:+.2f}]  {mark:17s} coverage {cov:.0%}")
(ROOT / "artifacts/steam_model_test.json").write_text(json.dumps(out, indent=2))

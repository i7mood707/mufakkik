"""Compare model types for the 30-experiment gasification data.

Every score is leave-one-biomass-out (train on 9 biomasses, test on the 10th, x10).
Ridge alpha is chosen INSIDE each training fold (nested), so the score is not tuned on
the test biomass. Physics features = the app's own equilibrium model (equilibrium.ts),
computed by web/scripts/equilibrium-features.ts.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from train_products import DATA, FEATURES, TARGETS, cross_validate

warnings.filterwarnings("ignore")
ROOT = Path(__file__).parent
EQ = ROOT / "data" / "gasification" / "equilibrium_features.csv"
ALPHAS = [0.1, 0.3, 1, 3, 10, 30, 100]
EQ_FOR = {"volH2 (%)": "eq_H2", "volCO (%)": "eq_CO", "volCO2 (%)": "eq_CO2", "volCH4 (%)": "eq_CH4",
          "GAS (m3/kg biom)": "eq_gas_Nm3_per_kg"}
COND = ["T (K)", "SR", "SBR", "SA"]


def ridge_nested(x, y, g, offset=None):
    """LOGO predictions; alpha picked by inner LOGO on the training fold only."""
    off = np.zeros_like(y) if offset is None else offset
    pred = np.zeros_like(y)
    for tr, te in LeaveOneGroupOut().split(x, y, g):
        best = None
        for a in ALPHAS:
            err = []
            for itr, ite in LeaveOneGroupOut().split(x[tr], y[tr], g[tr]):
                m = make_pipeline(StandardScaler(), Ridge(alpha=a)).fit(x[tr][itr], (y - off)[tr][itr])
                err.append(np.abs(m.predict(x[tr][ite]) + off[tr][ite] - y[tr][ite]))
            e = np.concatenate(err).mean()
            if best is None or e < best[0]:
                best = (e, a)
        m = make_pipeline(StandardScaler(), Ridge(alpha=best[1])).fit(x[tr], (y - off)[tr])
        pred[te] = m.predict(x[te]) + off[te]
    return pred


def gp_logo(x, y, g):
    pred = np.zeros_like(y)
    for tr, te in LeaveOneGroupOut().split(x, y, g):
        k = ConstantKernel() * RBF(length_scale=np.ones(x.shape[1])) + WhiteKernel()
        m = make_pipeline(StandardScaler(), GaussianProcessRegressor(kernel=k, normalize_y=True, n_restarts_optimizer=3, random_state=0))
        pred[te] = m.fit(x[tr], y[tr]).predict(x[te])
    return pred


def main():
    df = pd.read_csv(DATA)
    eq = pd.read_csv(EQ)
    df = pd.concat([df, eq], axis=1)
    g = df["BIOMASS"].to_numpy()
    allf = df[list(FEATURES)].to_numpy(float)
    cond = df[COND].to_numpy(float)
    eqx = eq.to_numpy(float)

    rows, best = [], {}
    for col, (key, _) in TARGETS.items():
        y = df[col].to_numpy(float)
        cands = {
            "data mean": np.array([y[g != b].mean() for b in g]),
            "XGBoost (current)": cross_validate(allf.astype(np.float32), y.astype(np.float32), g, 42)[0][:, 1],
            "ridge, all 14": ridge_nested(allf, y, g),
            "ridge, conditions": ridge_nested(cond, y, g),
            "ridge, conditions+equilibrium": ridge_nested(np.hstack([cond, eqx]), y, g),
            "ridge, all+equilibrium": ridge_nested(np.hstack([allf, eqx]), y, g),
            "equilibrium + ridge correction": ridge_nested(np.hstack([cond, allf]), y, g, offset=df[EQ_FOR[col]].to_numpy(float)),
            "gaussian process, conditions+C,H,O,ash,MC": gp_logo(df[COND + ["C (%)", "H (%)", "O (%)", "ash (%)", "MC (%)"]].to_numpy(float), y, g),
        }
        base = np.abs(cands["data mean"] - y).mean()
        print(f"\n{key}  (data-mean MAE {base:.3f})")
        for name, p in cands.items():
            mae = np.abs(p - y).mean()
            r2 = 1 - ((p - y) ** 2).sum() / ((y - y.mean()) ** 2).sum()
            print(f"  {name:42s} MAE {mae:7.3f}  skill {1 - mae / base:+5.0%}  R2 {r2:5.2f}")
            rows.append(dict(target=key, model=name, mae=mae, r2=r2, skill=1 - mae / base))
        top = min(((n, np.abs(p - y).mean()) for n, p in cands.items()), key=lambda t: t[1])
        best[key] = top[0]
        print(f"  -> best: {top[0]}")
    (ROOT / "artifacts" / "products_tuning.json").write_text(json.dumps(dict(best=best, scores=rows), indent=2))


if __name__ == "__main__":
    main()

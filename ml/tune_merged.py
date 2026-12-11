"""Honest, repeated testing of the gasification model on the merged data (Gil + literature).

1. Nested settings search: outer leave-one-group-out; inside each outer training set an inner
   leave-one-group-out picks the XGBoost settings. The outer score never sees the data used to choose.
2. Stability: the chosen settings re-run with many random seeds.
3. Bootstrap over groups (1000 resamples): confidence interval of the MAE.
4. Coverage: q10..q90 widened by a conformal margin computed ONLY from inner predictions,
   then checked on the outer held-out group: does about 80 % really fall inside?
Writes artifacts/merged_tuning.json. Run: python tune_merged.py [--seeds 20]
"""

import argparse
import itertools
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from joblib import Parallel, delayed
from sklearn.model_selection import LeaveOneGroupOut

from train_products import DATA, FEATURES, LIT, TARGETS, conformal_margin

ROOT = Path(__file__).parent
GRID = [dict(max_depth=d, n_estimators=n, learning_rate=lr, min_child_weight=mcw)
        for d, n, lr, mcw in itertools.product([1, 2, 3], [150, 400], [0.03, 0.1], [1, 3])]
BASE = dict(subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, n_jobs=1)
LEVEL = 0.8  # conformal level used for the margin; set by --level
CURRENT = dict(max_depth=2, n_estimators=300, learning_rate=0.05, min_child_weight=2)


def model(cfg, q, seed):
    return xgb.XGBRegressor(objective="reg:quantileerror", quantile_alpha=q, random_state=seed, **BASE, **cfg)


def logo_pred(x, y, g, cfg, q=0.5, seed=0):
    p = np.zeros(len(y))
    for tr, te in LeaveOneGroupOut().split(x, y, g):
        p[te] = model(cfg, q, seed).fit(x[tr], y[tr]).predict(x[te])
    return p


def outer_fold(x, y, g, tr, te):
    """Pick settings on tr by inner LOGO, then predict te (median and widened q10/q90)."""
    errs = [np.abs(logo_pred(x[tr], y[tr], g[tr], c) - y[tr]).mean() for c in GRID]
    best = GRID[int(np.argmin(errs))]
    med = model(best, 0.5, 0).fit(x[tr], y[tr]).predict(x[te])
    inner = np.stack([logo_pred(x[tr], y[tr], g[tr], best, q) for q in (0.1, 0.5, 0.9)], 1)
    inner.sort(1)
    e = conformal_margin(y[tr], inner, LEVEL)
    lo = model(best, 0.1, 0).fit(x[tr], y[tr]).predict(x[te]) - e
    hi = model(best, 0.9, 0).fit(x[tr], y[tr]).predict(x[te]) + e
    return te, med, np.minimum(lo, med), np.maximum(hi, med), best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--level", type=float, default=0.8)
    ap.add_argument("--out", default="merged_tuning.json")
    args = ap.parse_args()
    global LEVEL
    LEVEL = args.level
    t0 = time.time()

    gil = pd.read_csv(DATA); gil["group"] = "gil:" + gil["BIOMASS"]
    lit = pd.read_csv(LIT); lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
    df = pd.concat([gil, lit], ignore_index=True)
    rng = np.random.default_rng(0)
    out = {}
    for col, (key, unit) in TARGETS.items():
        keep = df[col].notna().to_numpy()
        x = df.loc[keep, list(FEATURES)].to_numpy(np.float32)
        y = df.loc[keep, col].to_numpy(np.float64)
        g = df.loc[keep, "group"].to_numpy()
        is_lit = np.char.startswith(g.astype(str), "lit:")
        splits = list(LeaveOneGroupOut().split(x, y, g))

        # 1+4. nested search with honest coverage
        res = Parallel(n_jobs=10)(delayed(outer_fold)(x, y, g, tr, te) for tr, te in splits)
        med, lo, hi = np.zeros(len(y)), np.zeros(len(y)), np.zeros(len(y))
        chosen = []
        for te, m, l, h, best in res:
            med[te], lo[te], hi[te] = m, l, h
            chosen.append(best)
        base = np.zeros(len(y))
        for tr, te in splits:
            base[te] = y[tr].mean()
        nested_mae = np.abs(med - y).mean()
        cover = float(np.mean((y >= lo) & (y <= hi)))

        # 2. seeds: current settings vs most-chosen settings, plain LOGO
        tally = pd.Series([json.dumps(c, sort_keys=True) for c in chosen]).value_counts()
        pick = json.loads(tally.index[0])
        def seeds_mae(cfg):
            ps = Parallel(n_jobs=10)(delayed(logo_pred)(x, y, g, cfg, 0.5, s) for s in range(args.seeds))
            return np.array([np.abs(p - y).mean() for p in ps]), np.mean(ps, 0)
        cur_s, cur_p = seeds_mae(CURRENT)
        pick_s, pick_p = seeds_mae(pick)

        # 3. bootstrap over groups: MAE of nested predictions and of the mean baseline
        ug = np.unique(g)
        idx = {u: np.flatnonzero(g == u) for u in ug}
        boot, boot_gain = [], []
        for _ in range(args.boot):
            s = np.concatenate([idx[u] for u in rng.choice(ug, len(ug))])
            boot.append(np.abs(med[s] - y[s]).mean())
            boot_gain.append(np.abs(base[s] - y[s]).mean() - np.abs(med[s] - y[s]).mean())
        ci = np.percentile(boot, [2.5, 97.5]); gci = np.percentile(boot_gain, [2.5, 97.5])

        out[key] = dict(
            unit=unit, n=int(len(y)), groups=int(len(ug)),
            mean_baseline_MAE=round(float(np.abs(base - y).mean()), 4),
            nested_MAE=round(float(nested_mae), 4), nested_MAE_95CI=[round(float(v), 4) for v in ci],
            gain_vs_baseline_95CI=[round(float(v), 4) for v in gci],
            nested_MAE_gil=round(float(np.abs(med - y)[~is_lit].mean()), 4),
            nested_MAE_lit=round(float(np.abs(med - y)[is_lit].mean()), 4) if is_lit.any() else None,
            honest_coverage_80=round(cover, 3), mean_width=round(float((hi - lo).mean()), 4),
            current_settings_MAE_over_seeds=[round(float(cur_s.mean()), 4), round(float(cur_s.std()), 4)],
            picked_settings=pick, picked_MAE_over_seeds=[round(float(pick_s.mean()), 4), round(float(pick_s.std()), 4)],
            times_picked=int(tally.iloc[0]), outer_folds=len(splits),
        )
        o = out[key]
        print(f"\n== {key} ({o['n']} rows, {o['groups']} groups)   {time.time() - t0:.0f}s")
        print(f"  mean baseline MAE          {o['mean_baseline_MAE']}")
        print(f"  nested MAE                 {o['nested_MAE']}  95% CI {o['nested_MAE_95CI']}  (Gil {o['nested_MAE_gil']}, lit {o['nested_MAE_lit']})")
        print(f"  gain over baseline 95% CI  {o['gain_vs_baseline_95CI']}  (>0 = better than the average)")
        print(f"  80% interval, honest cover {o['honest_coverage_80']:.0%}   mean width {o['mean_width']}")
        print(f"  current settings, {args.seeds} seeds: {o['current_settings_MAE_over_seeds']}")
        print(f"  picked {pick} ({o['times_picked']}/{o['outer_folds']} folds), seeds: {o['picked_MAE_over_seeds']}")
    (ROOT / "artifacts" / args.out).write_text(json.dumps(out, indent=2))
    print(f"\nsaved artifacts/merged_tuning.json  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()

"""Honest test of "pick the best recipe per gas": the choice itself is learned inside each training set.

Outer loop: hide one group (biomass / study+feedstock) of the 62 rows.
  Inner loop (training groups only): leave-one-group-out MAE of every candidate recipe, per gas.
  Pick the recipe with the lowest inner MAE for each gas, fit it on the whole training set, predict the hidden group.
Compare these predictions with V0 (current model) by paired bootstrap over groups (1000).
Also reports which recipe the FULL data picks (that is what would be deployed).
Writes artifacts/nested_select.json.
"""
import json
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed

from physics_features import PHYS
from train_products import FEATURES
from train_search import COMPACT, GASES, fit_predict, load

ROOT = Path(__file__).parent
RAW, PH = list(FEATURES), list(FEATURES) + PHYS
CANDS = {"V0": (RAW, False, 1.0), "P": (PH, False, 1.0), "Px": (PH, True, 1.0), "Pxw": (PH, True, 0.3), "Qx": (COMPACT, True, 1.0)}
SEEDS = (0, 1)


def predict(d, cand, gas, train_idx, test_idx):
    cols, extra, wx = CANDS[cand]
    tr = list(train_idx) + (list(np.flatnonzero(~d["base"].to_numpy())) if extra else [])
    tr = np.array(tr); x = d[cols].to_numpy(np.float32); y = d[gas].to_numpy(float)
    w = np.where(d["base"].to_numpy(), 1.0, wx)
    return np.mean([fit_predict(x, y, tr, np.asarray(test_idx), s, "xgb", w) for s in SEEDS], 0)


def outer(d, base_idx, groups, hidden):
    tr = base_idx[groups != hidden]; te = base_idx[groups == hidden]
    gtr = groups[groups != hidden]
    choice, pred = {}, {}
    for gas in GASES:
        inner = {}
        for c in CANDS:
            err = []
            for h in np.unique(gtr):
                itr, ite = tr[gtr != h], tr[gtr == h]
                err.append(np.abs(predict(d, c, gas, itr, ite) - d[gas].to_numpy()[ite]))
            inner[c] = np.concatenate(err).mean()
        best = min(inner, key=inner.get)
        choice[gas] = best
        pred[gas] = predict(d, best, gas, tr, te)
    return hidden, te, choice, pred


def main():
    d = load()
    base_idx = np.flatnonzero(d["base"].to_numpy()); groups = d["group"].to_numpy()[base_idx]
    res = Parallel(n_jobs=8)(delayed(outer)(d, base_idx, groups, h) for h in np.unique(groups))
    n = len(d)
    P = {g: np.full(n, np.nan) for g in GASES}; V0 = {g: np.full(n, np.nan) for g in GASES}
    picks = {g: {} for g in GASES}
    for hidden, te, choice, pred in res:
        for gas in GASES:
            P[gas][te] = pred[gas]
            picks[gas][choice[gas]] = picks[gas].get(choice[gas], 0) + 1
    for gas in GASES:  # V0 the same way (plain leave-one-group-out)
        for h in np.unique(groups):
            V0[gas][base_idx[groups == h]] = predict(d, "V0", gas, base_idx[groups != h], base_idx[groups == h])
    rng = np.random.default_rng(13); ug = np.unique(groups); idx = {u: np.flatnonzero(groups == u) for u in ug}
    samples = [np.concatenate([idx[u] for u in rng.choice(ug, len(ug))]) for _ in range(1000)]
    out = {}
    for gas in GASES:
        y = d[gas].to_numpy()[base_idx]
        e0 = np.abs(V0[gas][base_idx] - y); e = np.abs(P[gas][base_idx] - y)
        ci = np.percentile([e0[s].mean() - e[s].mean() for s in samples], [2.5, 97.5])
        out[gas] = dict(V0_MAE=round(float(e0.mean()), 3), selected_MAE=round(float(e.mean()), 3),
                        gain_95CI=[round(float(v), 3) for v in ci], picks_in_outer_folds=picks[gas])
        mark = "BETTER" if ci[0] > 0 else ("worse" if ci[1] < 0 else "")
        print(f"{gas:11s} V0 {e0.mean():.3f}  learned-choice {e.mean():.3f}  gain [{ci[0]:+.3f}, {ci[1]:+.3f}] {mark:6s} picks {picks[gas]}")
    (ROOT / "artifacts/nested_select.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

"""Pyrolysis products model: biochar and bio-oil yield, XGBoost quantile regression.

Data: data/pyrolysis/SI_Data.xlsx (+ SI_Data_References.xlsx)
  Abaei, S. (supervisor Tavakoli, O.) (2024), "Machine Learning-Driven Insights to Capture
  Hidden Feedstock Effect in the Pyrolysis Process and Real-World Optimization for Biochar
  and Bio-Oil Yields", Zenodo, doi:10.5281/zenodo.13645157, CC BY 4.0.
  Experiments compiled from published papers; each row cites its paper.

Cleaning (logged when run): numbers stored as text with a stray line break or space
("47.8\\n4" -> 47.84, "31. 99" -> 31.99) or a doubled point ("53..5" -> 53.5).
Oxygen is not used: the papers mix bases (C+H+N+O sums 34-115 %), and O is usually
"by difference". Lab-rig settings (sample mass, gas flow) are not used either: a
processor would not know them.

Evaluation: GroupKFold by source paper, so scores are for labs the model never saw.
Gas yield is not modelled: in most papers it is 100 - char - oil, and the app shows it
that way, labelled "by difference".

Output: artifacts/pyrolysis.onnx  input "features" [N, F] float32 (NaN = unknown)
        artifacts/pyrolysis.json
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold

from train_products import QUANTILES, conformal_margin, to_onnx

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "pyrolysis" / "SI_Data.xlsx"
REFS = ROOT / "data" / "pyrolysis" / "SI_Data_References.xlsx"
ART = ROOT / "artifacts"

FEATURES = {
    "Temperature (C )": "T_C",
    "Heating Rate (C/min)": "heating_rate_C_per_min",
    "Residence Time (min)": "residence_time_min",
    "Particle Size (mm)": "particle_size_mm",
    "Moisture (%)": "moisture_pct",
    "Carbon": "C_pct",
    "Hydrogen": "H_pct",
    "Nitrogen": "N_pct",
    "Ash": "ash_pct",
    "VM": "VM_pct",
    "FC": "FC_pct",
}
TARGETS = {
    "Biochar Yield (%)": ("biochar_wt_pct", "wt % of feed"),
    "Bio Oil Yield (%)": ("bio_oil_wt_pct", "wt % of feed"),
}
PARAMS = dict(objective="reg:quantileerror", n_estimators=400, learning_rate=0.05, max_depth=4,
              min_child_weight=3, subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, n_jobs=4)


def to_number(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return np.nan, False
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v), False
    s = re.sub(r"\s+", "", str(v))
    s = re.sub(r"\.{2,}", ".", s)
    try:
        return float(s), True
    except ValueError:
        return np.nan, True


def load():
    d = pd.read_excel(DATA)
    fixed = {}
    for col in [*FEATURES, *TARGETS]:
        vals = [to_number(v) for v in d[col]]
        d[col] = [v for v, _ in vals]
        fixed[col] = sum(f for _, f in vals)
    groups = np.where(d["References 1"].notna(), "ref" + d["References 1"].astype("Int64").astype(str),
                      "feed:" + d["Feed Stock Type"].astype(str))
    return d, groups, fixed


def fit(x, y, q, seed=42):
    m = xgb.XGBRegressor(quantile_alpha=q, random_state=seed, **PARAMS)
    m.fit(x, y)
    return m


def main():
    d, groups, fixed = load()
    print(f"{len(d)} rows, {d['Feed Stock Type'].nunique()} feedstock types, {len(set(groups))} source groups")
    print("Cells cleaned from text: " + ", ".join(f"{c} {n}" for c, n in fixed.items() if n))

    x_all = d[list(FEATURES)].to_numpy(np.float32)
    report, final, margins = {}, {}, {}
    print("\nGroupKFold by source paper (5 folds):")
    print(f"  {'target':16s} {'rows':>5s} {'MAE':>6s} {'base MAE':>9s} {'R2':>5s} {'raw q10..q90':>13s} {'widen by':>9s}")
    for col, (key, unit) in TARGETS.items():
        ok = d[col].notna().to_numpy()
        x, y, g = x_all[ok], d[col].to_numpy(np.float32)[ok], groups[ok]
        pred = np.zeros((len(y), 3))
        base = np.zeros(len(y))
        for tr, te in GroupKFold(n_splits=5).split(x, y, g):
            for j, q in enumerate(QUANTILES):
                pred[te, j] = fit(x[tr], y[tr], q).predict(x[te])
            base[te] = y[tr].mean()
        pred.sort(axis=1)
        mae, r2, bmae = mean_absolute_error(y, pred[:, 1]), r2_score(y, pred[:, 1]), mean_absolute_error(y, base)
        cover = float(np.mean((y >= pred[:, 0]) & (y <= pred[:, 2])))
        e = conformal_margin(y, pred)
        print(f"  {key:16s} {len(y):5d} {mae:6.2f} {bmae:9.2f} {r2:5.2f} {cover:13.0%} {e:9.2f}")
        report[key] = dict(unit=unit, rows=int(len(y)), mae=round(float(mae), 3), baseline_mae=round(float(bmae), 3),
                           r2=round(float(r2), 3), raw_coverage_q10_q90=round(cover, 3),
                           conformal_margin=round(e, 3), target_coverage=0.8)
        final[key] = [fit(x, y, q) for q in QUANTILES]
        margins[key] = e

    ART.mkdir(exist_ok=True)
    path = ART / "pyrolysis.onnx"
    to_onnx(final, margins, x_all.shape[1], path)
    sess = ort.InferenceSession(str(path))
    probe = x_all[:200]
    got = sess.run(None, {"features": probe})
    worst = 0.0
    for (key, per_q), out in zip(final.items(), got):
        ref = np.sort(np.stack([m.predict(probe) for m in per_q], axis=1), axis=1)
        ref = np.maximum(ref + np.array([-margins[key], 0, margins[key]]), 0)
        worst = max(worst, float(np.abs(ref - out).max()))
    print(f"\nONNX vs XGBoost max difference (incl. missing inputs): {worst:.2e}  ({path.stat().st_size / 1024:.0f} KB)")
    assert worst < 1e-3

    refs = pd.read_excel(REFS)
    num = lambda c: pd.to_numeric(d[c], errors="coerce")
    meta = dict(
        source="Abaei & Tavakoli (2024), Zenodo doi:10.5281/zenodo.13645157, CC BY 4.0; "
               f"{len(refs)} source papers listed in SI_Data_References.xlsx",
        input=dict(name="features", order=list(FEATURES.values()), csv_columns=list(FEATURES),
                   missing="NaN allowed for any input"),
        outputs={k: dict(columns=["low", "likely", "high"], unit=v["unit"]) for k, v in report.items()},
        gas="not modelled; show as 100 - biochar - bio-oil, labelled 'by difference'",
        valid_ranges={FEATURES[c]: [float(num(c).min()), float(num(c).max())] for c in FEATURES},
        cross_validation="GroupKFold(5) by source paper",
        scores=report,
        # eval_pyrolysis_variants.py: 50 held-out paper folds, bootstrap over papers
        reliability={"biochar_wt_pct": "better_than_average", "bio_oil_wt_pct": "not_proven"},
        honest_test="artifacts/pyrolysis_variants.json",
        feedstock_types=sorted(d["Feed Stock Type"].astype(str).unique().tolist()),
    )
    (ART / "pyrolysis.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"Saved {path} and pyrolysis.json")


if __name__ == "__main__":
    main()

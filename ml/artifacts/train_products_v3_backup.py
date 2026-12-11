"""Gasification products model: XGBoost quantile regression (q10 / q50 / q90).

Data: data/gasification/data_GASIF_biomass.csv
  Gil, Jablonka, Garcia, Pevida, Smit (2022), "Biomass properties and
  gasification results dataset", Zenodo, doi:10.5281/zenodo.7358117, CC BY 4.0.
  30 experiments, 10 biomasses, one oxygen-steam gasifier.

Evaluation: GroupKFold by biomass, so every score is for a biomass the model
never saw. A "predict the training mean" baseline is reported next to it.

Output: artifacts/products.onnx  input "features" [N, F] float32
                                 one output per target, [N, 3] = q10, q50, q90
        artifacts/products.json  feature order, targets, units, CV scores, source
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import pandas as pd
import xgboost as xgb
from onnx import TensorProto, helper
from onnxmltools import convert_xgboost
from onnxmltools.convert.common.data_types import FloatTensorType
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "gasification" / "data_GASIF_biomass.csv"
# Air / air-steam / O2-steam fluidized-bed runs from 5 studies, converted by harmonize_lit.py
LIT = ROOT / "data" / "gasification_lit" / "lit_harmonized.csv"
ART = ROOT / "artifacts"

# Column in the CSV -> name used in the app. Units are the CSV's own.
FEATURES = {
    "C (%)": "C_pct", "H (%)": "H_pct", "N (%)": "N_pct", "S (%)": "S_pct", "O (%)": "O_pct",
    "ash (%)": "ash_pct", "VM (%)": "VM_pct", "FC (%)": "FC_pct", "MC (%)": "MC_pct",
    "HHVbiom (MJ/kg)": "HHV_MJ_per_kg",
    "T (K)": "T_K", "SR": "SR", "SA": "SA", "SBR": "SBR",
}
TARGETS = {
    "volH2 (%)": ("H2_vol_pct", "vol %"),
    "volCO (%)": ("CO_vol_pct", "vol %"),
    "volCO2 (%)": ("CO2_vol_pct", "vol %"),
    "volCH4 (%)": ("CH4_vol_pct", "vol %"),
    "GAS (m3/kg biom)": ("gas_yield_m3_per_kg", "m3 per kg biomass"),
}
QUANTILES = (0.1, 0.5, 0.9)
PARAMS = dict(objective="reg:quantileerror", n_estimators=300, learning_rate=0.05,
              max_depth=2, min_child_weight=2, subsample=0.8, colsample_bytree=0.8,
              reg_lambda=1.0, n_jobs=4)


def fit(x, y, q, seed):
    m = xgb.XGBRegressor(quantile_alpha=q, random_state=seed, **PARAMS)
    m.fit(x, y)
    return m


def cross_validate(x, y, groups, seed):
    folds = GroupKFold(n_splits=len(np.unique(groups)))
    pred = np.zeros((len(y), len(QUANTILES)))
    base = np.zeros(len(y))
    for tr, te in folds.split(x, y, groups):
        for j, q in enumerate(QUANTILES):
            pred[te, j] = fit(x[tr], y[tr], q, seed).predict(x[te])
        base[te] = y[tr].mean()
    pred.sort(axis=1)  # keep q10 <= q50 <= q90
    return pred, base


def conformal_margin(y, pred, level=0.8):
    """Conformalized quantile regression: how far to widen q10..q90 so that about
    `level` of the held-out biomasses fall inside, measured on the CV predictions."""
    scores = np.maximum(pred[:, 0] - y, y - pred[:, 2])
    n = len(y)
    k = min(n, int(np.ceil((n + 1) * level)))
    return float(np.sort(scores)[k - 1])


def relabel_for_converter(m, n_features):
    # The converter only knows standard objectives. Quantile trees use an identity
    # link like squared error, so relabel a copy of the saved model for conversion.
    raw = json.loads(m.get_booster().save_raw("json"))
    raw["learner"]["objective"] = {"name": "reg:squarederror",
                                   "reg_loss_param": {"scale_pos_weight": "1"}}
    wrapped = xgb.XGBRegressor()
    wrapped.load_model(bytearray(json.dumps(raw).encode()))
    assert wrapped.n_features_in_ == n_features
    return wrapped


class RidgePoint:
    """Standardize + ridge, folded into y = x @ w + b. Point model: low = likely = high
    before the conformal margin is added."""

    def __init__(self, x, y, alpha):
        from sklearn.linear_model import Ridge
        mu, sd = x.mean(0), x.std(0)
        sd[sd == 0] = 1
        r = Ridge(alpha=alpha).fit((x - mu) / sd, y)
        self.alpha = alpha
        self.w = (r.coef_ / sd).astype(np.float64)
        self.b = float(r.intercept_ - (r.coef_ * mu / sd).sum())

    def predict(self, x):
        return x.astype(np.float64) @ self.w + self.b


def pick_alpha(x, y, groups, alphas=(0.1, 0.3, 1, 3, 10, 30, 100)):
    from sklearn.model_selection import LeaveOneGroupOut
    def err(a):
        e = [np.abs(RidgePoint(x[tr], y[tr], a).predict(x[te]) - y[te]) for tr, te in LeaveOneGroupOut().split(x, y, groups)]
        return np.concatenate(e).mean()
    return min(alphas, key=err)


def to_onnx(models, margins, n_features, path):
    """One ONNX graph: shared input, per target a [N,3] output (low, likely, high)."""
    nodes, inits, outputs = [], [], []
    for key, per_q in models.items():
        parts = []
        if isinstance(per_q, RidgePoint):
            inits.append(helper.make_tensor(key + "_W", TensorProto.FLOAT, [n_features, 1], per_q.w.tolist()))
            inits.append(helper.make_tensor(key + "_b", TensorProto.FLOAT, [1], [per_q.b]))
            nodes.append(helper.make_node("MatMul", ["features", key + "_W"], [key + "_mm"]))
            nodes.append(helper.make_node("Add", [key + "_mm", key + "_b"], [key + "_pt"]))
            parts = [key + "_pt"] * 3
        for j, m in enumerate([] if isinstance(per_q, RidgePoint) else per_q):
            wrapped = relabel_for_converter(m, n_features)
            sub = convert_xgboost(wrapped, initial_types=[("features", FloatTensorType([None, n_features]))],
                                  target_opset=15)
            prefix = f"{key}_q{j}_"
            sub = onnx.compose.add_prefix(sub, prefix)
            g = sub.graph
            nodes.append(helper.make_node("Identity", ["features"], [prefix + "features"]))
            nodes.extend(g.node)
            inits.extend(g.initializer)
            out = g.output[0].name
            flat = prefix + "col"
            nodes.append(helper.make_node("Reshape", [out, "shape_col"], [flat]))
            parts.append(flat)
        nodes.append(helper.make_node("Concat", parts, [key + "_raw"], axis=1))
        # sort the three columns so q10 <= q50 <= q90, as in cross-validation
        nodes.append(helper.make_node("TopK", [key + "_raw", "k3"], [key + "_desc", key + "_idx"],
                                      axis=1, largest=1, sorted=1))
        nodes.append(helper.make_node("Slice", [key + "_desc", "rev_s", "rev_e", "axis1", "rev_step"], [key + "_sorted"]))
        # widen by the conformal margin, and never below zero (volumes and yields)
        e = margins[key]
        inits.append(helper.make_tensor(key + "_widen", TensorProto.FLOAT, [1, 3], [-e, 0.0, e]))
        nodes.append(helper.make_node("Add", [key + "_sorted", key + "_widen"], [key + "_wide"]))
        nodes.append(helper.make_node("Relu", [key + "_wide"], [key]))
        outputs.append(helper.make_tensor_value_info(key, TensorProto.FLOAT, [None, 3]))
    inits += [
        helper.make_tensor("shape_col", TensorProto.INT64, [2], [-1, 1]),
        helper.make_tensor("k3", TensorProto.INT64, [1], [3]),
        helper.make_tensor("rev_s", TensorProto.INT64, [1], [-1]),
        helper.make_tensor("rev_e", TensorProto.INT64, [1], [-(2**62)]),
        helper.make_tensor("axis1", TensorProto.INT64, [1], [1]),
        helper.make_tensor("rev_step", TensorProto.INT64, [1], [-1]),
    ]
    graph = helper.make_graph(nodes, "products",
                              [helper.make_tensor_value_info("features", TensorProto.FLOAT, [None, n_features])],
                              outputs, inits)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17), helper.make_opsetid("ai.onnx.ml", 3)])
    model.ir_version = 8
    onnx.checker.check_model(model)
    onnx.save(model, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--gil-only", action="store_true", help="old model: Gil et al. data only")
    args = ap.parse_args()

    df = pd.read_csv(DATA)
    df["group"] = "gil:" + df["BIOMASS"]
    with_lit = not args.gil_only and LIT.exists()
    if with_lit:
        lit = pd.read_csv(LIT)
        lit["group"] = "lit:" + lit["study"] + ":" + lit["feedstock"].str[:20]
        df = pd.concat([df, lit], ignore_index=True)
    print(f"{len(df)} experiments, {df['group'].nunique()} groups (biomass or study+feedstock)")
    print("\nRanges in the data (the model should not be trusted outside them):")
    for col in [*FEATURES, *TARGETS]:
        print(f"  {col:20s} {df[col].min():9.3f} .. {df[col].max():9.3f}")

    x_all = df[list(FEATURES)].to_numpy(np.float32)
    all_groups = df["group"].to_numpy()

    tuning = ART / "products_tuning.json"
    choice = json.loads(tuning.read_text())["best"] if tuning.exists() else {}
    report, final, margins = {}, {}, {}
    print("\nLeave-one-biomass-out cross-validation:")
    print(f"  {'target':22s} {'MAE':>7s} {'base MAE':>9s} {'R2':>6s} {'raw q10..q90':>13s} {'widen by':>9s} {'avg width':>10s}")
    for col, (key, unit) in TARGETS.items():
        keep = df[col].notna().to_numpy()  # literature rows have no gas yield
        x, y, groups = x_all[keep], df[col].to_numpy(np.float32)[keep], all_groups[keep]
        # tune_products.py chose ridge for CO/CO2 on Gil data alone; on the literature rows that
        # ridge extrapolated badly (eval_lit.py), so with the merged data every target is XGBoost.
        use_ridge = (not with_lit) and choice.get(key) == "ridge, all 14"
        if use_ridge:
            from tune_products import ridge_nested
            p = ridge_nested(x.astype(float), y.astype(float), groups)
            pred = np.stack([p, p, p], axis=1)
            base = np.array([y[groups != gg].mean() for gg in groups])
        else:
            pred, base = cross_validate(x, y, groups, args.seed)
        mae, r2 = mean_absolute_error(y, pred[:, 1]), r2_score(y, pred[:, 1])
        bmae = mean_absolute_error(y, base)
        cover = float(np.mean((y >= pred[:, 0]) & (y <= pred[:, 2])))
        # level 0.85: with 0.8 the honest (nested) coverage was only 74-80 %; 0.85 gives 79-87 %
        # (tune_merged.py --level 0.85), so the shown range really holds about 80 % of the cases
        e = conformal_margin(y, pred, 0.85 if with_lit else 0.8)
        width = float(np.mean(pred[:, 2] - pred[:, 0]) + 2 * e)
        kind = "ridge" if use_ridge else "xgboost"
        print(f"  {key:22s} {mae:7.3f} {bmae:9.3f} {r2:6.2f} {cover:13.0%} {e:9.3f} {width:10.3f}  {kind}")
        report[key] = dict(unit=unit, mae=round(float(mae), 4), baseline_mae=round(float(bmae), 4),
                           r2=round(float(r2), 3), raw_coverage_q10_q90=round(cover, 3),
                           conformal_margin=round(e, 4), mean_interval_width=round(width, 4),
                           target_coverage=0.8, model=kind)
        if use_ridge:
            final[key] = RidgePoint(x.astype(np.float64), y.astype(np.float64), pick_alpha(x.astype(np.float64), y.astype(np.float64), groups))
            report[key]["ridge_alpha"] = final[key].alpha
        else:
            final[key] = [fit(x, y, q, args.seed) for q in QUANTILES]
        margins[key] = e
        report[key]["n_rows"] = int(keep.sum())

    ART.mkdir(exist_ok=True)
    onnx_path = ART / "products.onnx"
    to_onnx(final, margins, x_all.shape[1], onnx_path)
    x = x_all

    sess = ort.InferenceSession(str(onnx_path))
    got = sess.run(None, {"features": x})
    worst = 0.0
    for (key, per_q), out in zip(final.items(), got):
        if isinstance(per_q, RidgePoint):
            ref = np.repeat(per_q.predict(x)[:, None], 3, axis=1)
        else:
            ref = np.sort(np.stack([m.predict(x) for m in per_q], axis=1), axis=1)
        ref = np.maximum(ref + np.array([-margins[key], 0, margins[key]]), 0)
        worst = max(worst, float(np.abs(ref - out).max()))
    print(f"\nONNX vs XGBoost max difference: {worst:.2e}  ({onnx_path.stat().st_size / 1024:.0f} KB)")
    assert worst < 1e-3

    meta = dict(
        source="Gil et al. (2022) Biomass properties and gasification results dataset, "
               "doi:10.5281/zenodo.7358117, CC BY 4.0"
               + ("; Garrett et al. (2026) Biomass 6(6):103 Supplementary File S1, doi:10.3390/biomass6060103, "
                  "CC BY (21 runs from 5 studies, converted by harmonize_lit.py)" if with_lit else ""),
        process=("fluidized-bed gasification with air, air+steam, O2+steam; gas yield from Gil and Milcak runs"
                 if with_lit else "oxygen-steam gasification, one experimental setup"),
        input=dict(name="features", order=list(FEATURES.values()), csv_columns=list(FEATURES)),
        outputs={k: dict(columns=["low", "likely", "high"], unit=v["unit"]) for k, v in report.items()},
        interval="per target: XGBoost q10/q50/q90 or ridge point (see scores.*.model), widened by a "
                 "conformal margin from leave-one-group-out predictions; honest nested coverage 79-87 % "
                 "(tune_merged.py --level 0.85)",
        model_choice=("XGBoost for every target (ridge extrapolated badly on literature rows, eval_lit.py)"
                      if with_lit else "tune_products.py: best of 8 model types per target, leave-one-biomass-out"),
        valid_ranges={FEATURES.get(c, c): [float(df[c].min()), float(df[c].max())] for c in FEATURES},
        # gas yield is known for fewer runs than the composition: its own ranges
        valid_ranges_gas_yield={FEATURES.get(c, c): [float(df.loc[df["GAS (m3/kg biom)"].notna(), c].min()),
                                float(df.loc[df["GAS (m3/kg biom)"].notna(), c].max())] for c in FEATURES},
        cross_validation="leave one group out: a Gil biomass, or one literature study+feedstock",
        scores=report,
        # from tune_merged.py: is the model better than predicting the average? (bootstrap 95% CI of the gain)
        reliability={k: ("better_than_average" if v["gain_vs_baseline_95CI"][0] > 0 else "not_proven")
                     for k, v in (json.loads((ART / "merged_tuning.json").read_text()).items()
                                  if with_lit and (ART / "merged_tuning.json").exists() else [])},
        n_experiments=len(df), n_groups=int(df["group"].nunique()),
    )
    (ART / "products.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"Saved {onnx_path} and products.json")


if __name__ == "__main__":
    main()

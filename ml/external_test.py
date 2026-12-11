"""Run the DEPLOYED model (web/public/models/products.onnx) on rows it was never trained on
(data/gasification_lit/lit_external_test.csv): MAE, mean-guess MAE, and how often the truth falls in the
app's low..high range. Writes artifacts/external_test.json."""
import json
from pathlib import Path
import numpy as np, onnxruntime as ort, pandas as pd

ROOT = Path(__file__).parent
import sys
from physics_features import physics
WEB = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "web/public/models"
meta = json.loads((WEB / "products.json").read_text())
ext = pd.read_csv(ROOT / "data/gasification_lit/lit_external_test.csv")
ext = ext.join(physics(ext))
train = pd.concat([pd.read_csv(ROOT / "data/gasification/data_GASIF_biomass.csv"), pd.read_csv(ROOT / "data/gasification_lit/lit_harmonized.csv")])
col = {"C_pct": "C (%)", "H_pct": "H (%)", "N_pct": "N (%)", "S_pct": "S (%)", "O_pct": "O (%)", "ash_pct": "ash (%)",
       "VM_pct": "VM (%)", "FC_pct": "FC (%)", "MC_pct": "MC (%)", "HHV_MJ_per_kg": "HHVbiom (MJ/kg)", "T_K": "T (K)",
       "SR": "SR", "SA": "SA", "SBR": "SBR"}
x = np.stack([ext[col.get(k, k)].to_numpy(float) for k in meta["input"]["order"]], 1).astype(np.float32)
s = ort.InferenceSession(str(WEB / "products.onnx"))
out = dict(zip([o.name for o in s.get_outputs()], s.run(None, {meta["input"]["name"]: x})))
tgt = {"H2_vol_pct": "volH2 (%)", "CO_vol_pct": "volCO (%)", "CO2_vol_pct": "volCO2 (%)", "CH4_vol_pct": "volCH4 (%)", "gas_yield_m3_per_kg": "GAS (m3/kg biom)"}
rep = {"rows": len(ext), "studies": sorted(ext["study"].unique())}
for k, c in tgt.items():
    y = ext[c].to_numpy(float); ok = ~np.isnan(y); r = out[k][ok]; y = y[ok]
    mae = float(np.abs(r[:, 1] - y).mean()); base = float(np.abs(y - train[c].mean()).mean())
    cov = float(((y >= r[:, 0]) & (y <= r[:, 2])).mean())
    rep[k] = dict(MAE=round(mae, 3), mean_guess_MAE=round(base, 3), inside_range=round(cov, 2),
                  rows=[f"{a:.2f} [{lo:.2f} {mid:.2f} {hi:.2f}]" for a, (lo, mid, hi) in zip(y, r)])
    print(f"{k:22s} MAE {mae:6.3f}  mean-guess {base:6.3f}  truth inside low..high: {cov:.0%}")
    for row in rep[k]["rows"]: print("     true [low likely high]:", row)
(WEB / "external_test.json" if len(sys.argv) > 1 else ROOT / "artifacts/external_test.json").write_text(json.dumps(rep, indent=2))

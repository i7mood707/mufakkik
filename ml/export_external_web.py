"""Export the external-test runs (data/gasification_lit/lit_external_test.csv, never used in training) for the
web test page: the exact 20-feature vector the deployed model gets (same code path as external_test.py) plus
the measured gas, so the browser can run the model and compare. Writes web/public/data/external_test.json."""
import json, math
from pathlib import Path
import pandas as pd
from physics_features import physics

ROOT = Path(__file__).parent
WEB = ROOT.parent / "web/public"
meta = json.loads((WEB / "models/products.json").read_text())
ext = pd.read_csv(ROOT / "data/gasification_lit/lit_external_test.csv")
ext = ext.join(physics(ext))
col = {"C_pct": "C (%)", "H_pct": "H (%)", "N_pct": "N (%)", "S_pct": "S (%)", "O_pct": "O (%)", "ash_pct": "ash (%)",
       "VM_pct": "VM (%)", "FC_pct": "FC (%)", "MC_pct": "MC (%)", "HHV_MJ_per_kg": "HHVbiom (MJ/kg)", "T_K": "T (K)",
       "SR": "SR", "SA": "SA", "SBR": "SBR"}
num = lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), 6)
runs = []
for _, r in ext.iterrows():
    runs.append({
        "id": r["BIOMASS"], "study": r["study"], "feedstock": r["feedstock"],
        "T_C": num(r["T (K)"] - 273.15), "ER": num(r["SR"]), "SBR": num(r["SBR"]),
        "features": [num(r[col.get(k, k)]) for k in meta["input"]["order"]],
        "measured": {"H2": num(r["volH2 (%)"]), "CO": num(r["volCO (%)"]), "CO2": num(r["volCO2 (%)"]),
                     "CH4": num(r["volCH4 (%)"]), "gas": num(r["GAS (m3/kg biom)"])},
        "flags": r["flags"] if isinstance(r["flags"], str) else "",
    })
train = pd.concat([pd.read_csv(ROOT / "data/gasification/data_GASIF_biomass.csv"), pd.read_csv(ROOT / "data/gasification_lit/lit_harmonized.csv")])
tcol = {"H2": "volH2 (%)", "CO": "volCO (%)", "CO2": "volCO2 (%)", "CH4": "volCH4 (%)", "gas": "GAS (m3/kg biom)"}
train_mean = {k: round(float(train[c].mean()), 4) for k, c in tcol.items()}  # the "guess the average" baseline
out = {"train_mean": train_mean, "note": "Runs never used in training (ml/MODEL_CARD.md, external test). features follow products.json input.order; null = not reported.",
       "order": meta["input"]["order"], "runs": runs}
(WEB / "data").mkdir(exist_ok=True)
(WEB / "data/external_test.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(len(runs), "runs ->", WEB / "data/external_test.json")

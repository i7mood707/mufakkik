"""Moreno & Sanchez 2024, "Data for the enhancement of predictive models for steam biomass gasification",
Mendeley Data 10.17632/2zc2hw7xvk (CC BY 4.0): 103 steam-gasification runs from 17 articles (DOI per row).
Files checked against the published sha256 (Training dataset.xlsx 066f642a..., Validation.xlsx 50703433...).

Mechanical conversions only, into the columns of data_GASIF_biomass.csv:
  * ultimate analysis: dry basis incl. ash (stated by the authors; every row closes to 100) -> as is
  * proximate analysis, per row: ash+VM+FC = 100 -> dry, as is; ash+VM+FC+M = 100 -> as received,
    VM and FC x 100/(100-M) (flagged); closes neither -> VM, FC left empty (flagged)
  * gas: H2+CO+CO2+CH4 renormalized to 100 (some rows still hold N2 / C2+); rows without CO/CO2/CH4 dropped
  * steam only: SR = 0, SA undefined (empty), SBR = S/B as given; T degC -> K; HHV not given -> empty
  * gas yield: basis not stated in the dataset -> not used
Group = article DOI. Run: python harmonize_moreno.py -> data/gasification_steam_moreno2024/moreno_harmonized.csv
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
SRC = ROOT / "data/gasification_steam_moreno2024/Training dataset.xlsx"
OUT = ROOT / "data/gasification_steam_moreno2024/moreno_harmonized.csv"


def main():
    d = pd.read_excel(SRC, header=1)
    d.columns = [str(c).strip() for c in d.columns]
    d = d.rename(columns={d.columns[-1]: "DOI"}).dropna(subset=["C"])
    rows, dropped = [], 0
    for _, r in d.iterrows():
        if r[["H2", "CO", "CO2", "CH4"]].isna().any():
            dropped += 1; continue
        flags = []
        vm, fc, m, ash = r["Volatile matter"], r["Fixed carbon"], r["Moisture"], r["Ash"]
        if abs(ash + vm + fc - 100) <= 0.6:
            pass
        elif abs(ash + vm + fc + m - 100) <= 0.6:
            vm, fc = vm * 100 / (100 - m), fc * 100 / (100 - m)
            flags.append("VM, FC as received -> dry")
        else:
            vm = fc = np.nan
            flags.append("proximate analysis does not close -> VM, FC empty")
        tot = r["H2"] + r["CO"] + r["CO2"] + r["CH4"]
        if abs(tot - 100) > 1.5:
            flags.append(f"gas renormalized from sum {tot:.1f}")
        feed = f"C{r['C']:.1f}H{r['H']:.2f}A{ash:.1f}"
        rows.append({
            "BIOMASS": f"m:{r['DOI']}:{feed}", "study": f"Moreno2024 {r['DOI']}", "feedstock": feed,
            "SA": np.nan, "SBR": r["S/B"], "HHVbiom (MJ/kg)": np.nan, "T (K)": r["Temperature (°C)"] + 273.15, "SR": 0.0,
            "C (%)": r["C"], "N (%)": r["N"], "H (%)": r["H"], "S (%)": r["S"], "O (%)": r["O"], "ash (%)": ash,
            "VM (%)": vm, "FC (%)": fc, "MC (%)": m,
            "volCO2 (%)": r["CO2"] / tot * 100, "volCO (%)": r["CO"] / tot * 100,
            "volCH4 (%)": r["CH4"] / tot * 100, "volH2 (%)": r["H2"] / tot * 100,
            "GAS (m3/kg biom)": np.nan, "reactor": r["Gasifier type"], "flags": "; ".join(flags),
        })
    out = pd.DataFrame(rows).round(4)
    out.to_csv(OUT, index=False)
    print(f"kept {len(out)} rows from {out.study.nunique()} articles, dropped {dropped} (no CO/CO2/CH4) -> {OUT.name}")
    print(out["flags"].str.split("; ").explode().str.replace(r"from sum .*", "", regex=True).value_counts().to_string())


if __name__ == "__main__":
    main()

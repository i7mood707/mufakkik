"""Element-balance features computed ONLY from the model inputs (no new numbers): what goes into the reactor
per mole of carbon in the fuel. Same formulas in web/lib/products.ts (physicsFeatures); keep them in sync.

  per kg dry fuel:  nC = C*10/12.011, nH = H*10/1.008, nO = O*10/15.999   (mol)
  stoich O2        = nC + nH/4 + S*10/32.06 - nO/2                          (mol O2 / kg dry)
  O2 from agent    = SR * stoich
  steam            = SBR * 1000/18.015 * kg_fed_per_kg_dry,  kg_fed_per_kg_dry = 100/(100-MC)
  moisture         = MC/(100-MC) * 1000/18.015
  features:  H/C fuel, O/C fuel, O2 agent / C, H2O (steam + moisture) / C,
             total O / C  = (nO + 2*O2 agent + H2O) / nC,  total H / C = (nH + 2*H2O) / nC
"""
import numpy as np
import pandas as pd

MW_C, MW_H, MW_O, MW_S, MW_H2O = 12.011, 1.008, 15.999, 32.06, 18.015
PHYS = ["HC_fuel", "OC_fuel", "O2agent_per_C", "H2O_per_C", "O_total_per_C", "H_total_per_C"]


def physics(df: pd.DataFrame) -> pd.DataFrame:
    C, H, O = df["C (%)"], df["H (%)"], df["O (%)"]
    S = df["S (%)"].fillna(0)
    mc = df["MC (%)"].fillna(0)
    nC, nH, nO = C * 10 / MW_C, H * 10 / MW_H, O * 10 / MW_O
    stoich = nC + nH / 4 + S * 10 / MW_S - nO / 2
    o2 = df["SR"] * stoich
    h2o = df["SBR"] * 1000 / MW_H2O * 100 / (100 - mc) + mc / (100 - mc) * 1000 / MW_H2O
    return pd.DataFrame({
        "HC_fuel": nH / nC, "OC_fuel": nO / nC, "O2agent_per_C": o2 / nC, "H2O_per_C": h2o / nC,
        "O_total_per_C": (nO + 2 * o2 + h2o) / nC, "H_total_per_C": (nH + 2 * h2o) / nC,
    }, index=df.index)

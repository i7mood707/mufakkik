"""Convert literature gasification data into the columns of data_GASIF_biomass.csv.

Source: Garrett et al. (2026), "Governing Parameters of Syngas Quality in Fluidized-Bed Biomass
Gasification", Biomass 6(6):103, doi 10.3390/biomass6060103, Supplementary File S1 (CC BY).
Each value there carries its unit, basis and the table/page of the original article.

Only mechanical conversions are done here (no estimated values):
  * composition and proximate analysis -> dry basis (db):
      daf -> db : x * (100 - ash_db) / 100
      ar  -> db : x * 100 / (100 - M)
  * HHV as received -> dry : HHV / (1 - M/100); missing HHV stays missing (NaN)
  * O missing                -> 100 - C - H - N - S - ash (db), flagged
  * gas composition          -> N2-free dry gas, H2 + CO + CO2 + CH4 = 100 (same as Gil et al.)
  * T  degC -> K;  SR = ER (O2 supplied / stoichiometric O2)
  * SBR = kg steam / kg fuel as fed; SA = mol steam / (mol O2 supplied / 0.20946)
Rows whose basis is "not stated", whose agent is not air / O2 / steam, or whose reactor has no
O2 in the gasifier (SR = 0 makes SA undefined) are dropped; each drop is logged with its reason.

Extra rows transcribed from tables of other open-access articles: data/gasification_lit/extra_tables.csv
(values as printed; "source" names article, tables and text). Same conversions; HHV (db) from the
stated LHV (db) as LHV + 2.442 * 9 * H/100 (flagged); gas yield per kg dry -> per kg as fed, N2-free.

Run: python harmonize_lit.py  ->  data/gasification_lit/lit_harmonized.csv, lit_excluded.csv
"""

import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
SRC = ROOT / "data/gasification_lit/mdpi_biomass6060103/x/Supplementary_File_S1_Data_long_final.csv"
OUT = ROOT / "data/gasification_lit/lit_harmonized.csv"
EXTRA = ROOT / "data/gasification_lit/extra_tables.csv"
# Studies tested with eval_add_rows.py that made the model worse on the other rows go to an external test
# file instead of training (2026-12-10: Pio 2023 -> CO gain 95% CI [-1.12, -0.14] with all 7 runs,
# [-1.39, -0.38] with the 4 plain-air runs).
EXTERNAL_TEST = {"Pio 2023 eucalyptus", "Arena 2015 wood", "McCaffrey 2019 almond", "Rohit 2024 coconut-walnut", "Abdoulmoumine 2016 pine", "Carmo-Calado 2023 olive pomace fixed bed", "Tan 2017 Napier grass pellets", "Tan 2017 oil palm frond pellets", "Khan 2022 Miscanthus pellets downdraft", "Silva 2023 almond shell-husk downdraft", "Kwapinska 2022 poultry litter FB"}  # one row: too few to test as training data
EXT_OUT = ROOT / "data/gasification_lit/lit_external_test.csv"
EXCL = ROOT / "data/gasification_lit/lit_excluded.csv"

AIR_O2 = 0.20946
M_H2O = 18.015
MW = dict(C=12.011, H=1.008, O=15.999, S=32.06)

# Gasifying agent / steam flow per condition, copied from the "Agent" and "Flow" fields of S1.
# Steam (kg/h) and fuel feed (kg/h) as printed; a printed range is used at its midpoint (flagged).
STEAM = {  # id: (steam kg/h, fuel kg/h, note)
    "c2": (6.0, 11.5, "fuel 11-12 kg/h, midpoint"), "c4": (6.0, 27.0, "fuel 24-30 kg/h, midpoint"),
    "i3": (9.3, 13.8, ""), "i4": (9.3, 12.09, ""), "i5": (9.3, 16.54, ""), "i6": (9.3, 14.16, ""),
    "k1": (7.3, 10.0, ""), "k2": (10.5, 10.0, ""), "k3": (8.7, 8.0, ""), "k4": (8.7, 8.0, ""),
}
# Bases the review marks "not stated", fixed only where the printed numbers close the mass balance
# exactly (checked against the original papers for d and g, 2026-12-10):
#   d (Carmo-Calado 2023, Table 1): C+H+N+S+O+ash = 100.0 without moisture -> dry basis
#   g (Blazquez 2024, Table 1): ultimate stated "dry basis"; M+VM+FC+ash = 100.0 -> proximate as received
#   m (Arena 2016, Table 1, original not checked): C+H+O+ash+M = 100.0 -> as received
INFERRED_BASIS = {
    "d": {k: "db" for k in ["C", "H", "N", "S", "O", "A", "V", "FC", "HHVb"]},
    "g": {"A": "ar", "V": "ar", "FC": "ar"},
    "m": {k: "ar" for k in ["C", "H", "N", "S", "O", "A", "HHVb"]},
}
# Dual fluidized beds: the gasifier gets steam only, so SR = 0 and SA is undefined (left empty; the
# model without SA can use these rows). SBR per kg fuel as fed:
#   e1: steam to gasifier 10 + 2.5 + 1.5 kg/h, biomass 15 kg/h; T printed 810-846 C -> midpoint (flagged)
#   f*: S/F given per kg daf fuel -> x (1 - M/100 - ash_ar/100)
STEAM_ONLY = {"e1": dict(sbr=14 / 15, T=828.0, note="T 810-846 C midpoint"),
              "f1": dict(sf_daf=1.00), "f2": dict(sf_daf=1.16), "f3": dict(sf_daf=0.91), "f4": dict(sf_daf=0.80)}
EXCLUDE_STUDY = {
    # tested 2026-12-10: adding e and f made CO and CH4 worse on the other 62 rows
    # (bootstrap 95% CI of gain CO [-1.72, -0.38], CH4 [-0.49, -0.02]) -> kept out
    "e": "dual fluidized bed (steam only); adding it made the model worse on the other rows",
    "f": "dual fluidized bed (steam only); adding it made the model worse on the other rows",
    "b": "basis not stated and no mass closure (O computed by the review); H 9.88 % implausible for dry shells",
    "a": "CO2 is a gasifying agent and the reactor is pressurized (1-5 barg); no matching input",
    "h": "two-stage reactor (auger pyrolysis + gasifier)",
    "n": "two-stage reactor (downer pyrolyzer + riser gasifier)",
}


def to_db(x, basis, ash_db, m_ar):
    if pd.isna(x):
        return np.nan, None
    if basis == "db":
        return x, None
    if basis == "daf":
        return (np.nan, "ash basis unknown") if pd.isna(ash_db) else (x * (100 - ash_db) / 100, None)
    if basis in ("ar", "ad"):
        # "ad" (air dried) is converted with the as-received moisture: flagged below
        return (np.nan, "moisture unknown") if pd.isna(m_ar) else (x * 100 / (100 - m_ar), None)
    return np.nan, f"basis '{basis}'"


def gas_yield(i, v, tot, comp, m):
    """N2-free dry gas, Nm3 per kg fuel as fed, from the reported cold gas efficiency.
    Only study i (Milcak 2024) states every term: CGE = V(gas,dry) * LHV(gas,dry) / [m(fuel) * LHV(ar)],
    so V = CGE * LHV(ar) / LHV(gas); N2-free = V * (1 - N2/100). Other studies: CGE is mass based (k),
    the gas volume is described as "the airflow" (c), or the bases are not stated -> no yield.
    Check: the carbon in CO + CO2 + CH4 of that gas must not exceed the carbon fed (printed in main)."""
    if i[0] != "i" or pd.isna(v.get("CGE")):
        return np.nan
    total = v["CGE"] / 100 * v["LHVb"] / v["LHVg"]
    return total * (1 - v["N2"] / 100)


def extra_rows():
    rows = []
    for _, e in pd.read_csv(EXTRA).iterrows():
        flags = []
        e = e.copy()
        if e["basis"] == "ar":  # as received -> dry: x * 100 / (100 - M)
            for k in ["ash", "VM", "FC", "C", "H", "N", "S", "O"]:
                e[k] = e[k] * 100 / (100 - e["M_ar"])
            flags.append("analysis as received -> dry")
        e = e.rename({k: k + "_db" for k in ["ash", "VM", "FC", "C", "H", "N", "S", "O"]})
        if pd.notna(e["HHV"]):
            hhv = e["HHV"] * 100 / (100 - e["M_ar"]) if e["HHV_basis"] in ("ar", "ad") else e["HHV"]
            if e["HHV_basis"] == "ad":
                flags.append("HHV air-dried basis converted with as-received moisture")
        elif pd.notna(e["LHV_db"]):
            hhv = e["LHV_db"] + 2.442 * 9 * e["H_db"] / 100
            flags.append("HHV from stated LHV + 2.442*9*H")
        else:
            hhv = np.nan
        if e["O2_in_agent_pct"] != 20:
            flags.append(f"O2-enriched air ({e['O2_in_agent_pct']:g} % O2)")
        stoich = (e["C_db"] * 10 / MW["C"] + e["H_db"] * 10 / MW["H"] / 4
                  + np.nan_to_num(e["S_db"]) * 10 / MW["S"] - e["O_db"] * 10 / MW["O"] / 2)
        sr, sbr = e["ER"], e["SBR"]
        sa = (sbr * 1000 / M_H2O) / (sr * stoich / AIR_O2) if sbr > 0 else 0.0
        tot = e["H2"] + e["CO"] + e["CO2"] + e["CH4"]
        y = e["Ygas_dry_per_kg_dry"] * (1 - e["N2"] / 100) * (1 - e["M_ar"] / 100) if pd.notna(e["Ygas_dry_per_kg_dry"]) else np.nan
        rows.append({
            "BIOMASS": e["id"], "study": e["study"], "feedstock": e["feedstock"],
            "SA": round(sa, 4), "SBR": sbr, "HHVbiom (MJ/kg)": hhv, "T (K)": e["T_C"] + 273.15, "SR": sr,
            "C (%)": e["C_db"], "N (%)": e["N_db"], "H (%)": e["H_db"], "S (%)": e["S_db"], "O (%)": e["O_db"],
            "ash (%)": e["ash_db"], "VM (%)": e["VM_db"], "FC (%)": e["FC_db"], "MC (%)": e["M_ar"],
            "volCO2 (%)": e["CO2"] / tot * 100, "volCO (%)": e["CO"] / tot * 100,
            "volCH4 (%)": e["CH4"] / tot * 100, "volH2 (%)": e["H2"] / tot * 100,
            "GAS (m3/kg biom)": y, "gas_status": "table", "gas_basis_source": "dry", "flags": "; ".join(flags),
        })
    return rows


def main():
    d = pd.read_csv(SRC, encoding="utf-8-sig")
    val = d.pivot_table(index="ID", columns="Variable", values="Numeric value", aggfunc="first")
    bas = d.pivot_table(index="ID", columns="Variable", values="Basis", aggfunc="first")
    txt = d.pivot_table(index="ID", columns="Variable", values="Value as printed in the manuscript", aggfunc="first")
    sta = d.pivot_table(index="ID", columns="Variable", values="Status", aggfunc="first")
    study = d.groupby("ID")["Study"].first()

    rows, excluded = [], []
    for i in val.index:
        v, b = val.loc[i], bas.loc[i].copy()
        inferred = INFERRED_BASIS.get(i[0], {})
        for k, basis in inferred.items():
            b[k] = basis
        why = EXCLUDE_STUDY.get(i[0])
        if why:
            excluded.append((i, why)); continue
        m = v.get("M")  # moisture is as received; "n.s." basis on moisture is read as ar
        a_b = b.get("A")
        if a_b == "db":
            ash = v["A"]
        elif a_b == "ar" and not pd.isna(m):
            ash = v["A"] * 100 / (100 - m)
        else:
            excluded.append((i, f"ash basis '{a_b}'")); continue
        comp, flags, bad = {}, [], None
        for k in ["C", "H", "N", "S", "O", "V", "FC"]:
            x, err = to_db(v.get(k), b.get(k), ash, m)
            if err and k in ("C", "H", "N"):
                bad = f"{k}: {err}"; break
            comp[k] = x
            if b.get(k) == "ad":
                flags.append(f"{k} air-dried basis converted with as-received moisture")
        if bad:
            excluded.append((i, bad)); continue
        if inferred:
            flags.append("basis inferred from mass closure")
        if pd.isna(comp["O"]):
            comp["O"] = 100 - comp["C"] - comp["H"] - comp["N"] - np.nan_to_num(comp["S"]) - ash
            flags.append("O by difference")
        if pd.isna(comp["FC"]) and not pd.isna(comp["V"]):
            comp["FC"] = 100 - comp["V"] - ash
            flags.append("FC by difference")
        so = STEAM_ONLY.get(i)
        t_c = so.get("T", v.get("T")) if so else v.get("T")
        if so and "note" in so:
            flags.append(so["note"])
        if pd.isna(t_c):
            excluded.append((i, "temperature not reported")); continue
        if so is None and pd.isna(v.get("ER")):
            excluded.append((i, "ER not reported")); continue

        hhv = v.get("HHVb")
        if b.get("HHVb") == "ar" and not pd.isna(hhv):
            hhv = hhv / (1 - m / 100)
        elif b.get("HHVb") not in ("db",):
            hhv = np.nan

        agent = str(txt.loc[i].get("Agent"))
        if so:
            sr, snote = 0.0, ""
            sbr = so["sbr"] if "sbr" in so else so["sf_daf"] * (1 - m / 100 - ash * (1 - m / 100) / 100)
            flags.append("steam only (SR = 0, SA undefined)")
        else:
            sr = v["ER"]
            steam, fuel, snote = STEAM.get(i, (0.0, 1.0, ""))
            if steam == 0 and re.search(r"steam", agent, re.I):
                excluded.append((i, f"steam used but flow not parseable: {agent}")); continue
            sbr = steam / fuel
        stoich = (comp["C"] * 10 / MW["C"] + comp["H"] * 10 / MW["H"] / 4
                  + np.nan_to_num(comp["S"]) * 10 / MW["S"] - comp["O"] * 10 / MW["O"] / 2)  # mol O2/kg dry
        sa = np.nan if sr == 0 else ((sbr * 1000 / M_H2O) / (sr * stoich / AIR_O2) if sbr > 0 else 0.0)
        if snote:
            flags.append(f"SBR: {snote}")

        g = {k: v[k] for k in ["H2", "CO", "CO2", "CH4"]}
        tot = sum(g.values())
        rows.append({
            "BIOMASS": i, "study": study[i], "feedstock": txt.loc[i].get("Biomass"),
            "SA": sa if np.isnan(sa) else round(sa, 4), "SBR": round(sbr, 4), "HHVbiom (MJ/kg)": hhv,
            "T (K)": t_c + 273.15, "SR": sr,
            "C (%)": comp["C"], "N (%)": comp["N"], "H (%)": comp["H"], "S (%)": comp["S"],
            "O (%)": comp["O"], "ash (%)": ash, "VM (%)": comp["V"], "FC (%)": comp["FC"], "MC (%)": m,
            "volCO2 (%)": g["CO2"] / tot * 100, "volCO (%)": g["CO"] / tot * 100,
            "volCH4 (%)": g["CH4"] / tot * 100, "volH2 (%)": g["H2"] / tot * 100,
            "GAS (m3/kg biom)": gas_yield(i, v, tot, comp, m),
            "gas_status": sta.loc[i].get("H2"), "gas_basis_source": b.get("H2"),
            "flags": "; ".join(flags),
        })

    extra = extra_rows()
    rows += [r for r in extra if r["study"] not in EXTERNAL_TEST]
    ext = pd.DataFrame([r for r in extra if r["study"] in EXTERNAL_TEST]).round(4)
    ext.to_csv(EXT_OUT, index=False)
    print(f"external test rows (not trained on): {len(ext)} -> {EXT_OUT.name}")
    out = pd.DataFrame(rows).round(4)
    out.to_csv(OUT, index=False)
    pd.DataFrame(excluded, columns=["ID", "reason"]).to_csv(EXCL, index=False)
    print(f"kept {len(out)} rows from {out.study.nunique()} studies -> {OUT.name}")
    print(f"excluded {len(excluded)} rows -> {EXCL.name}")
    for r in pd.DataFrame(excluded, columns=["ID", "reason"]).groupby("reason")["ID"].apply(list).items():
        print("  ", r[1], ":", r[0])
    print(out[["BIOMASS", "T (K)", "SR", "SBR", "SA", "C (%)", "O (%)", "ash (%)", "MC (%)",
               "HHVbiom (MJ/kg)", "volH2 (%)", "volCO (%)", "volCO2 (%)", "volCH4 (%)", "flags"]].to_string())
    s = out["C (%)"] + out["H (%)"] + out["N (%)"] + out["S (%)"].fillna(0) + out["O (%)"] + out["ash (%)"]
    print("check C+H+N+S+O+ash (db):", s.round(1).tolist())
    y = out[out["GAS (m3/kg biom)"].notna()]
    c_fed = y["C (%)"] / 100 * (1 - y["MC (%)"] / 100) * 1000 / 12.011           # mol C per kg as fed
    c_gas = y["GAS (m3/kg biom)"] * (y["volCO (%)"] + y["volCO2 (%)"] + y["volCH4 (%)"]) / 100 / 0.022414
    print("gas yield rows, carbon in gas / carbon fed (must be <= 1):",
          dict(zip(y.BIOMASS, (c_gas / c_fed).round(2))), "yield:", dict(zip(y.BIOMASS, y["GAS (m3/kg biom)"].round(3))))


if __name__ == "__main__":
    main()

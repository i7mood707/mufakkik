"""التغويز بالهواء (+ بخار اختياري).

الآن: معادلات اتجاه بسيطة مُعايَرة تقريبياً على الكتلة الحيوية (ذروة H2 قرب 900°C).
لاحقاً: توازن Cantera + موازنة العناصر والطاقة، ثم تصحيح ML عبر models.apply_correction.
"""
from core import models

_BAND = {"H2": 3.0, "CO": 3.0, "CO2": 2.5, "CH4": 1.5, "N2": 4.0}  # ± نقاط مئوية


def run(fs: dict, T_C: float, ER: float, SB: float = 0) -> dict:
    """STUB: replace with real model
    fs: مادة من feedstock.get — T_C: الحرارة °C — ER: نسبة المكافئ — SB: نسبة البخار/الكتلة."""
    dT = T_C - 900
    # نسبة H/C الكتلية: البلاستيك الغني بالهيدروجين يعطي H2 أكثر
    hc = fs["H"] / fs["C"] if fs["C"] else 0.125
    h_boost = max(0.7, min(1.4, 1 + 0.5 * (hc - 0.125) / 0.125))
    wet = fs["moisture"] / 100

    h2 = (15 - 0.00015 * dT**2 - 20 * (ER - 0.3) + 8 * SB) * h_boost + 4 * wet
    co = 18 - 0.0001 * dT**2 - 15 * (ER - 0.3) - 3 * SB - 6 * wet
    co2 = 13 - 0.01 * dT + 20 * (ER - 0.3) + 3 * SB + 4 * wet
    ch4 = 3 - 0.006 * dT
    comp = {"H2": h2, "CO": co, "CO2": co2, "CH4": ch4}
    comp = {k: max(0.5, v) for k, v in comp.items()}
    comp["N2"] = max(20.0, 100 - sum(comp.values()))  # الهواء يجلب النيتروجين
    total = sum(comp.values())
    comp = {k: round(v * 100 / total, 1) for k, v in comp.items()}

    lhv = (10.8 * comp["H2"] + 12.6 * comp["CO"] + 35.8 * comp["CH4"]) / 100  # MJ/Nm3
    # كفاءة الغاز البارد: ذروة قرب ER≈0.28 و900°C، وتنخفض مع الرطوبة والبخار
    cge = 72 - 0.0003 * dT**2 - 150 * (ER - 0.28) ** 2 - 25 * wet - 5 * SB
    cge = max(10.0, min(85.0, cge))
    hhv_ar = fs["HHV"] * (1 - wet)
    gas_energy = cge / 100 * hhv_ar           # MJ/kg مادة كما هي
    gas_yield = gas_energy / lhv if lhv else 0  # Nm3/kg

    result = {
        "composition_pct": comp,
        "band_pct": dict(_BAND),
        "gas_LHV_MJ_Nm3": round(lhv, 2),
        "cold_gas_eff_pct": round(cge, 1),
        "gas_energy_MJ_per_kg": round(gas_energy, 2),
        "H2_g_per_kg": round(comp["H2"] / 100 * gas_yield * 89.9, 1),
        "autothermal": ER >= 0.25 and fs["moisture"] < 30,
        "source": "stub",
    }
    return models.apply_correction("gasification", fs, {"T_C": T_C, "ER": ER, "SB": SB}, result)

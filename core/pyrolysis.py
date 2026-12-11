"""الانحلال الحراري (بدون أكسجين): فحم حيوي + زيت + غاز."""
from core import models

_BAND = {"char": 4.0, "oil": 6.0, "gas": 5.0}  # ± نقاط مئوية


def run(fs: dict, T_C: float, rate: str = "slow") -> dict:
    """STUB: replace with real model
    rate: "slow" (فحم أكثر) أو "fast" (زيت أكثر). النسب على أساس جاف."""
    plastic = fs["category"] == "plastic"
    if plastic:
        # البلاستيك يتطاير تقريباً كله: الفحم ≈ الرماد
        char = fs["ash"] + 2
        oil = (80 if rate == "fast" else 70) - 0.0006 * (T_C - 480) ** 2
    elif rate == "fast":
        char = 15 - 0.02 * (T_C - 500)
        oil = 60 - 0.0006 * (T_C - 500) ** 2
    else:
        char = 35 - 0.04 * (T_C - 400)
        oil = 32 - 0.0004 * (T_C - 450) ** 2
    char = max(fs["ash"] + 1, min(45, char))
    oil = max(5, oil)
    gas = max(5, 100 - char - oil)
    total = char + oil + gas
    y = {"char": round(char * 100 / total, 1), "oil": round(oil * 100 / total, 1),
         "gas": round(gas * 100 / total, 1)}

    dry = 1 - fs["moisture"] / 100
    oil_kg = y["oil"] / 100 * dry
    oil_hhv = 42 if plastic else 17  # MJ/kg للزيت الناتج (تقريبي)
    result = {
        "yields_pct": y,
        "band_pct": dict(_BAND),
        "oil_kg_per_kg": round(oil_kg, 3),
        "char_kg_per_kg": round(y["char"] / 100 * dry, 3),
        "oil_energy_MJ_per_kg": round(oil_kg * oil_hhv, 2),
        "source": "stub",
    }
    return models.apply_correction("pyrolysis", fs, {"T_C": T_C, "rate": rate}, result)

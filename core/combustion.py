"""الحرق المباشر (المحارق): حرارة + غازات مداخن."""


def run(fs: dict, excess_air: float = 1.5) -> dict:
    """STUB: replace with real model
    موازنة عناصر مبسطة. excess_air = نسبة الهواء الفعلي إلى النظري."""
    dry = 1 - fs["moisture"] / 100
    C, H, O, N, S, Cl = (fs[k] / 100 for k in ("C", "H", "O", "N", "S", "Cl"))

    # القيمة الحرارية الدنيا للمادة كما هي (نطرح حرارة تبخر الماء)
    water_kg = fs["moisture"] / 100 + 9 * H * dry
    lhv_ar = max(0.0, fs["HHV"] * dry - 2.44 * water_kg)

    # الأكسجين النظري (kmol/kg جاف) والهواء
    o2 = max(0.0, C / 12 + H / 4 - O / 32 + S / 32)
    air_kg = o2 * excess_air * 32 / 0.233 * dry

    # غازات المداخن (kmol/kg مادة كما هي)
    flue = {
        "CO2": C / 12 * dry,
        "H2O": H / 2 * dry + fs["moisture"] / 100 / 18,
        "O2": (excess_air - 1) * o2 * dry,
        "N2": (3.76 * o2 * excess_air + N / 28) * dry,
        "SO2": S / 32 * dry,
        "HCl": Cl / 35.5 * dry,
    }
    tot = sum(flue.values()) or 1
    return {
        "heat_MJ_per_kg": round(lhv_ar, 2),
        "flue_vol_pct": {k: round(v * 100 / tot, 2) for k, v in flue.items()},
        "air_kg_per_kg": round(air_kg, 2),
    }

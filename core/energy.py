"""تحويل الطاقة إلى kWh ولترات ديزل مكافئة."""

# كفاءات تحويل مفترضة إلى كهرباء (تُعرض في الواجهة داخل expander)
EFFICIENCY = {"combustion": 0.20, "gasification": 0.28, "pyrolysis": 0.30}
DIESEL_KWH_PER_L = 3.3  # مولد ديزل: كهرباء لكل لتر

ASSUMPTIONS_AR = [
    "كفاءة تحويل الحرق إلى كهرباء: 20%",
    "كفاءة تحويل غاز التغويز إلى كهرباء: 28%",
    "كفاءة تحويل زيت الانحلال الحراري إلى كهرباء: 30%",
    "مولد الديزل ينتج 3.3 kWh كهرباء لكل لتر",
]


def summary(process: str, MJ_per_kg: float, mass_kg: float) -> dict:
    """STUB: replace with real model
    process: gasification|pyrolysis|combustion — MJ_per_kg: طاقة المنتج لكل kg مادة."""
    thermal = MJ_per_kg * mass_kg / 3.6  # 1 kWh = 3.6 MJ
    electric = thermal * EFFICIENCY.get(process, 0.2)
    return {
        "thermal_kWh": round(thermal, 1),
        "electric_kWh": round(electric, 1),
        "diesel_L": round(electric / DIESEL_KWH_PER_L, 1),
    }

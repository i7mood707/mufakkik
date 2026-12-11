"""دوال وبيانات مشتركة بين صفحات الواجهة (ليست جزءاً من المحرك)."""
import streamlit as st

from core import energy, feedstock, optimizer

# مفتاح الطاقة المستخدمة لكل عملية
MJ_KEY = {"gasification": "gas_energy_MJ_per_kg", "pyrolysis": "oil_energy_MJ_per_kg", "combustion": "heat_MJ_per_kg"}
ENERGY_UNC = 0.15  # ±15% عدم يقين في الطاقة (تقديري حتى تتوفر نماذج مُعايَرة)

# أحياء ومناطق تجريبية حول الرياض (إحداثيات تقريبية)
DISTRICTS = {
    "العليا": (24.6905, 46.6850),
    "الملز": (24.6600, 46.7330),
    "النسيم": (24.7330, 46.8170),
    "السلي": (24.6560, 46.8300),
    "العزيزية": (24.5870, 46.7600),
    "الشفا": (24.5600, 46.7100),
    "النرجس": (24.8370, 46.6720),
    "الدرعية": (24.7340, 46.5750),
    "المزاحمية (مزارع)": (24.4750, 46.2650),
    "الخرج (مزارع)": (24.1500, 47.3000),
}

SOURCE_TYPES = {
    "منزل": ["food_waste", "cardboard", "pet", "hdpe", "ldpe", "pp", "ps", "mixed_plastic"],
    "مزرعة": ["palm_fronds", "date_pits", "straw", "animal_manure", "wood_chips"],
    "مطعم": ["food_waste", "cardboard", "pet", "pp", "ps", "mixed_plastic"],
    "منشأة أخرى": None,  # None = كل المواد
}

# عروض تجريبية (تُعرض دائماً بوسم «تجريبي») — الكمية kg/شهر كنطاق
DEMO_LISTINGS = [
    {"fs_id": "palm_fronds", "source": "مزرعة", "district": "الخرج (مزارع)", "kg_min": 4000, "kg_max": 6000},
    {"fs_id": "date_pits", "source": "مزرعة", "district": "المزاحمية (مزارع)", "kg_min": 1500, "kg_max": 2500},
    {"fs_id": "animal_manure", "source": "مزرعة", "district": "المزاحمية (مزارع)", "kg_min": 8000, "kg_max": 12000},
    {"fs_id": "food_waste", "source": "مطعم", "district": "العليا", "kg_min": 1200, "kg_max": 1800},
    {"fs_id": "cardboard", "source": "مطعم", "district": "الملز", "kg_min": 600, "kg_max": 900},
    {"fs_id": "hdpe", "source": "منشأة أخرى", "district": "السلي", "kg_min": 2000, "kg_max": 3000},
    {"fs_id": "mixed_plastic", "source": "منشأة أخرى", "district": "النسيم", "kg_min": 3000, "kg_max": 5000},
    {"fs_id": "wood_chips", "source": "منشأة أخرى", "district": "الشفا", "kg_min": 2500, "kg_max": 3500},
]


@st.cache_data(show_spinner=False)
def best_route(fs_id: str, goal: str = "electricity", devices: tuple = None) -> dict:
    return optimizer.recommend(feedstock.get(fs_id), goal, list(devices) if devices else None)


def energy_of(c: dict, mass_kg: float) -> dict:
    """energy.summary لنتيجة من optimizer (best أو عنصر من per_process)."""
    return energy.summary(c["process"], c["result"][MJ_KEY[c["process"]]], mass_kg)


def energy_range(c: dict, kg_min: float, kg_max: float) -> dict:
    """نطاق الكهرباء والديزل لكمية بين kg_min و kg_max مع عدم اليقين."""
    lo, hi = energy_of(c, kg_min), energy_of(c, kg_max)
    return {
        "kWh": (lo["electric_kWh"] * (1 - ENERGY_UNC), hi["electric_kWh"] * (1 + ENERGY_UNC)),
        "diesel_L": (lo["diesel_L"] * (1 - ENERGY_UNC), hi["diesel_L"] * (1 + ENERGY_UNC)),
    }


def fmt_range(lo: float, hi: float, fmt: str = "{:,.0f}") -> str:
    a, b = fmt.format(max(0, lo)), fmt.format(hi)
    return a if a == b else f"{a} – {b}"


def listings() -> list:
    """عروض هذه الجلسة (يضيفها صاحب المخلفات)."""
    return st.session_state.setdefault("listings", [])

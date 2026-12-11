"""الأجهزة المتاحة وحدود تشغيلها.

T: مدى الحرارة °C — ER: مدى نسبة المكافئ — SB: مدى نسبة البخار/الكتلة — rates: سرعات التسخين.
القيم None تعني أن المتغير لا ينطبق على الجهاز.
"""

EQUIPMENT = {
    "downdraft": {
        "name_ar": "مُغوِّز سفلي السحب (Downdraft)",
        "process": "gasification",
        "T": (750, 1000), "ER": (0.20, 0.40), "SB": (0.0, 0.0), "rates": None,
    },
    "fluidized_bed": {
        "name_ar": "مُغوِّز بطبقة مميَّعة (Fluidized bed)",
        "process": "gasification",
        "T": (700, 950), "ER": (0.20, 0.45), "SB": (0.0, 1.0), "rates": None,
    },
    "pyro_kiln": {
        "name_ar": "فرن انحلال حراري بطيء (فحم حيوي)",
        "process": "pyrolysis",
        "T": (350, 650), "ER": None, "SB": None, "rates": ["slow"],
    },
    "rotary_kiln": {
        "name_ar": "فرن دوّار",
        "process": "pyrolysis",
        "T": (400, 700), "ER": None, "SB": None, "rates": ["slow", "fast"],
    },
    "fast_pyro": {
        "name_ar": "مفاعل انحلال حراري سريع (زيت)",
        "process": "pyrolysis",
        "T": (450, 600), "ER": None, "SB": None, "rates": ["fast"],
    },
    "incinerator": {
        "name_ar": "محرقة مع استرجاع حرارة",
        "process": "combustion",
        "T": (850, 1100), "ER": None, "SB": None, "rates": None,
        "excess_air": (1.3, 2.0),
    },
}

PROCESS_AR = {"gasification": "التغويز", "pyrolysis": "الانحلال الحراري", "combustion": "الحرق"}

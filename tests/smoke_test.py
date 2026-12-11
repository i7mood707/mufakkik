"""اختبار سريع: يشغّل كل صفحة ويتأكد أنها بلا أخطاء، ويفحص عقد المحرك.

التشغيل من جذر المشروع:
    py -3.11 -m pytest tests/smoke_test.py     (إذا كان pytest مثبتاً)
    py -3.11 tests/smoke_test.py               (بدون pytest)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

from core import (combustion, energy, feedstock, gasification, models, optimizer,  # noqa: E402
                  pyrolysis, warnings)

PAGES = ["home", "owner", "processor", "market", "lab"]


def test_pages_run():
    # نشغّل app.py (حتى تُعرَّف صفحات st.navigation) ثم ننتقل لكل صفحة
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception, f"home: {at.exception}"
    for p in PAGES[1:]:
        at.switch_page(f"views/{p}.py").run()
        assert not at.exception, f"{p}: {at.exception}"


def test_engine_contract():
    fs = feedstock.get("palm_fronds")
    assert fs["test_only"] is True
    assert all(not m["test_only"] for m in feedstock.all(include_test=False))
    g = gasification.run(fs, 900, 0.3)
    assert set(g["composition_pct"]) == {"H2", "CO", "CO2", "CH4", "N2"}
    assert abs(sum(g["composition_pct"].values()) - 100) < 1
    for k in ("band_pct", "gas_LHV_MJ_Nm3", "cold_gas_eff_pct", "gas_energy_MJ_per_kg",
              "H2_g_per_kg", "autothermal", "source"):
        assert k in g
    p = pyrolysis.run(fs, 500, "fast")
    assert set(p["yields_pct"]) == {"char", "oil", "gas"}
    assert {"heat_MJ_per_kg", "flue_vol_pct", "air_kg_per_kg"} <= set(combustion.run(fs))
    r = optimizer.recommend(fs, "hydrogen")
    assert r["best"]["process"] == "gasification" and isinstance(r["why"], str)
    assert optimizer.recommend(fs, "hydrogen", ["pyro_kiln"])["best"] is None
    assert warnings.check(fs)[-1][0] == "info"
    assert set(energy.summary("gasification", 10, 1000)) == {"thermal_kWh", "electric_kWh", "diesel_L"}
    assert models.classify_image(b"") is None and isinstance(models.model_status(), dict)


if __name__ == "__main__":
    test_engine_contract()
    test_pages_run()
    print("all smoke tests passed")

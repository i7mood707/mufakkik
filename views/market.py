"""السوق (تجريبي): خريطة عروض المخلفات حول الرياض + جدول + نموذج طلب للمعالِجين.

كل البيانات هنا تجريبية: عروض توضيحية ثابتة + عروض هذه الجلسة من صفحة صاحب المخلفات.
"""
from datetime import datetime

import pandas as pd
import streamlit as st

from core import feedstock
from core.equipment import EQUIPMENT, PROCESS_AR
from views.common import (DEMO_LISTINGS, DISTRICTS, best_route, energy_range, fmt_range, listings)
from views.style import BRAND, page_header, pill, section

DEMO_COLOR = "#8A948EBB"          # رمادي: عروض توضيحية
SESSION_COLOR = BRAND["colors"]["chart"] + "DD"  # أخضر: عروضك
CATEGORY_AR = {"biomass": "كتلة حيوية", "organic": "عضوية رطبة", "paper": "ورق", "plastic": "بلاستيك"}

page_header("السوق (تجريبي)", "خريطة عروض المخلفات حول الرياض، وطلبات المعالِجين. كل البيانات هنا للعرض التجريبي.",
            kicker="MODULE 04 · MARKETPLACE")
st.warning("صفحة تجريبية: العروض التوضيحية ليست حقيقية، وعروضك محفوظة في هذه الجلسة فقط.")


def _rows():
    """يجمع العروض التوضيحية وعروض الجلسة في صفوف موحّدة."""
    rows = []
    all_items = [(d, True) for d in DEMO_LISTINGS] + [(d, False) for d in listings()]
    for i, (d, demo) in enumerate(all_items):
        fs = feedstock.get(d["fs_id"])
        best = best_route(fs["id"])["best"]
        e = energy_range(best, d["kg_min"], d["kg_max"])
        lat, lon = DISTRICTS[d["district"]]
        # إزاحة صغيرة ثابتة حتى لا تتطابق النقاط في نفس الحي
        lat += ((i * 37) % 11 - 5) * 0.004
        lon += ((i * 53) % 11 - 5) * 0.004
        rows.append({
            "lat": lat, "lon": lon,
            "color": DEMO_COLOR if demo else SESSION_COLOR,
            "size": 1500 + min(d["kg_max"], 12000) / 5,
            "المادة": fs["name_ar"], "الفئة": CATEGORY_AR.get(fs["category"], fs["category"]),
            "المصدر": d["source"], "الموقع": d["district"],
            "الكمية (kg/شهر)": fmt_range(d["kg_min"], d["kg_max"]),
            "كهرباء ممكنة (kWh/شهر)": fmt_range(*e["kWh"]),
            "أفضل مسار": PROCESS_AR[best["process"]],
            "النوع": "تجريبي" if demo else "عرضك (تجريبي)",
        })
    return pd.DataFrame(rows)


df = _rows()

# ======================= 01 الخريطة =======================
section("01", "خريطة العروض")
cats = st.multiselect("تصفية حسب الفئة", sorted(df["الفئة"].unique()), placeholder="كل الفئات")
view = df[df["الفئة"].isin(cats)] if cats else df
st.html(pill(f"● تجريبي ({(view['النوع'] == 'تجريبي').sum()})", "gray")
        + pill(f"● عروضك ({(view['النوع'] != 'تجريبي').sum()})", "green"))
st.map(view, latitude="lat", longitude="lon", color="color", size="size", zoom=8, height=420)
if not listings():
    st.caption("لا توجد عروض منك بعد.")
    st.page_link("views/owner.py", label="أضف عرضاً من صفحة صاحب المخلفات", icon=":material/add_location_alt:")

# ======================= 02 الجدول =======================
section("02", "جدول العروض", "الكمية والكهرباء نطاقات تقديرية. لا تُعرض أي قيمة مالية.")
cols = ["النوع", "المادة", "المصدر", "الموقع", "الكمية (kg/شهر)", "كهرباء ممكنة (kWh/شهر)", "أفضل مسار"]
st.table(view[cols].set_index("النوع"))

# ======================= 03 طلب معالِج =======================
section("03", "طلب مواد (للمعالِجين)", "سجّل نوع المادة التي تبحث عنها — تُحفظ في هذه الجلسة فقط (تجريبي).")
names = {m["id"]: m["name_ar"] for m in feedstock.all(include_test=False)}
with st.form("request"):
    f1, f2 = st.columns(2)
    want = f1.selectbox("المادة المطلوبة", list(names), format_func=names.get)
    tons = f2.number_input("الكمية المطلوبة (طن/شهر)", min_value=0.1, value=5.0, step=0.5)
    f3, f4 = st.columns(2)
    where = f3.selectbox("موقع المعالجة", list(DISTRICTS))
    device = f4.selectbox("الجهاز", list(EQUIPMENT), format_func=lambda k: EQUIPMENT[k]["name_ar"])
    sent = st.form_submit_button("سجّل الطلب", type="primary", icon=":material/send:")

reqs = st.session_state.setdefault("requests", [])
if sent:
    reqs.append({"المادة": names[want], "الكمية (طن/شهر)": f"{tons:g}", "الموقع": where,
                 "الجهاز": EQUIPMENT[device]["name_ar"], "الوقت": datetime.now().strftime("%H:%M")})
    matches = df[(df["المادة"] == names[want])]
    st.success(f"تم تسجيل الطلب (تجريبي). عروض مطابقة على الخريطة: {len(matches)}.")
if reqs:
    st.table(pd.DataFrame(reqs).set_index("المادة"))

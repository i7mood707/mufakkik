"""صفحة صاحب المخلفات: اختر مخلفاتك ← اعرف الطاقة الممكنة ← اعرضها على الخريطة.

النتائج بالكيلوواط-ساعة ولترات الديزل فقط (لا قيمة مالية بالريال).
"""
from datetime import datetime

import streamlit as st

from core import energy, feedstock, models, warnings
from core.equipment import EQUIPMENT, PROCESS_AR
from views.common import (DISTRICTS, ENERGY_UNC, SOURCE_TYPES, best_route, energy_range, fmt_range,
                          listings)
from views.style import page_header, pill, rec_card, section, show_warnings, subhead

PERIOD = {"شهرياً": 1.0, "أسبوعياً": 52 / 12, "يومياً": 30.0}  # مُعامل التحويل إلى kg/شهر

page_header("صاحب المخلفات", "اختر نوع مخلفاتك وكميتها، واعرف كم كهرباء يمكن أن تُنتج منها، ثم اعرضها للمعالِجين.",
            kicker="MODULE 01 · WASTE OWNER")

# ======================= 00 المصدر والمادة =======================
section("00", "مخلفاتك")
c1, c2 = st.columns(2)
with c1:
    source = st.radio("مصدر المخلفات", list(SOURCE_TYPES), horizontal=True)
allowed = SOURCE_TYPES[source]
materials = [m for m in feedstock.all() if allowed is None or m["id"] in allowed]
names = {m["id"]: m["name_ar"] for m in materials}
with c2:
    know_code = st.toggle("أعرف رمز إعادة تدوير البلاستيك (1–7)")

if know_code:
    code = st.selectbox("رمز إعادة التدوير المطبوع داخل المثلث", list(range(1, 8)))
    fs = feedstock.by_resin_code(code)
    st.caption(f"المادة: {fs['name_ar']}")
else:
    fs_id = st.selectbox("نوع المخلفات", list(names), format_func=names.get)
    fs = feedstock.get(fs_id)

with st.expander("تعرّف على المادة من صورة (تجريبي)"):
    img = st.file_uploader("صورة للمخلفات", type=["jpg", "jpeg", "png"])
    if img is not None:
        guess = models.classify_image(img.getvalue())
        if guess is None:
            st.info("نموذج التعرّف على الصور قيد التطوير — اختر نوع المادة يدوياً حالياً.")
        else:
            st.success(f"المادة المتوقعة: {feedstock.get(guess)['name_ar']}")

# ======================= الكمية =======================
subhead("الكمية")
q1, q2 = st.columns([2, 1])
with q1:
    mode = st.radio("طريقة إدخال الوزن", ["قيمة محددة", "نطاق تقريبي (من – إلى)"], horizontal=True)
with q2:
    period = st.selectbox("الفترة", list(PERIOD))
if mode == "قيمة محددة":
    kg = st.number_input("الوزن (kg)", min_value=1.0, value=500.0, step=50.0)
    kg_min = kg_max = kg
else:
    r1, r2 = st.columns(2)
    kg_min = r1.number_input("من (kg)", min_value=1.0, value=300.0, step=50.0)
    kg_max = r2.number_input("إلى (kg)", min_value=1.0, value=700.0, step=50.0)
    if kg_max < kg_min:
        st.warning("الحد الأعلى أقل من الأدنى — تم تبديلهما.")
        kg_min, kg_max = kg_max, kg_min
f = PERIOD[period]
m_min, m_max = kg_min * f, kg_max * f  # kg/شهر
st.caption(f"تعادل {fmt_range(m_min, m_max)} kg شهرياً")

# ======================= 01 الطاقة الممكنة =======================
section("01", "كم طاقة يمكن أن تُنتج مخلفاتك؟", f"نطاقات تقديرية شهرية (تشمل ±{ENERGY_UNC:.0%} عدم يقين).")
rec = best_route(fs["id"], "electricity")
best = rec["best"]
e = energy_range(best, m_min, m_max)

rec_card("BEST ROUTE FOR ELECTRICITY",
         f"{PROCESS_AR[best['process']]} — {EQUIPMENT[best['equipment']]['name_ar']}"
         + pill("تقدير أولي", "gray"),
         "هذا أفضل مسار لتحويل مخلفاتك إلى كهرباء حسب المحاكاة. القرار النهائي للمعالِج بعد فحص المادة.")
m1, m2 = st.columns(2)
m1.metric("كهرباء شهرياً", f"{fmt_range(*e['kWh'])} kWh")
m2.metric("ديزل مكافئ شهرياً", f"{fmt_range(*e['diesel_L'])} L")

subhead("المقارنة بين طرق المعالجة (كهرباء شهرياً)")
cols = st.columns(3)
for col, proc in zip(cols, ("gasification", "pyrolysis", "combustion")):
    c = rec["per_process"].get(proc)
    if c:
        r = energy_range(c, m_min, m_max)
        col.metric(PROCESS_AR[proc], f"{fmt_range(*r['kWh'])} kWh")

with st.expander("الافتراضات المستخدمة في الحساب"):
    for a in energy.ASSUMPTIONS_AR:
        st.markdown(f"- {a}")
    st.markdown(f"- الحسابات على المادة كما هي (رطوبة {fs['moisture']:.0f}%)")
    st.markdown("- لا تُعرض أي قيمة مالية؛ السعر يُتفق عليه بين الطرفين")

show_warnings(warnings.check(fs))

# ======================= 02 اعرض مخلفاتك =======================
section("02", "اعرض مخلفاتك للمعالِجين", "العرض يُحفظ في هذه الجلسة فقط ويظهر في صفحة السوق (تجريبي).")
with st.form("listing"):
    l1, l2 = st.columns(2)
    district = l1.selectbox("الموقع (حي/منطقة)", list(DISTRICTS))
    alias = l2.text_input("اسم مختصر للعرض (اختياري)", placeholder="مثال: مزرعة النخيل")
    submitted = st.form_submit_button("اعرض مخلفاتي", type="primary", icon=":material/add_location_alt:")

if submitted:
    lat, lon = DISTRICTS[district]
    listings().append({
        "fs_id": fs["id"], "source": source, "district": district, "alias": alias.strip(),
        "kg_min": round(m_min), "kg_max": round(m_max), "lat": lat, "lon": lon,
        "kWh_min": round(e["kWh"][0]), "kWh_max": round(e["kWh"][1]),
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    st.success(f"تم عرض «{fs['name_ar']}» في {district}. لديك {len(listings())} عرض في هذه الجلسة.")
    st.page_link("views/market.py", label="افتح السوق لرؤية عرضك على الخريطة", icon=":material/map:")

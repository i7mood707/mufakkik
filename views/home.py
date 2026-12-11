"""الصفحة الرئيسية: من أنت؟ + كيف يعمل المحرك + حالة النماذج."""
import streamlit as st

from core import feedstock, models
from core.equipment import EQUIPMENT
from views.style import BRAND, page_header, pill, section

page_header(BRAND["name_ar"], "اعرف كم طاقة في مخلفاتك، وأفضل طريقة لمعالجتها، بالحساب العلمي قبل أي استثمار.",
            kicker="WASTE-TO-ENERGY SIMULATOR")

# ======================= من أنت؟ =======================
section("01", "من أنت؟")
c1, c2 = st.columns(2)
with c1, st.container(border=True):
    st.html('<div class="mf-kicker">FOR WASTE OWNERS</div>'
            '<h4 style="margin:0 0 6px">عندي مخلفات</h4>'
            '<p style="margin:0 0 10px">منزل أو مزرعة أو مطعم: اختر مخلفاتك وكميتها، واعرف كم كهرباء '
            'ولتر ديزل مكافئ يمكن أن تُنتج، ثم اعرضها على الخريطة للمعالِجين.</p>')
    st.page_link("views/owner.py", label="ابدأ كصاحب مخلفات", icon=":material/arrow_back:")
with c2, st.container(border=True):
    st.html('<div class="mf-kicker">FOR PROCESSORS</div>'
            '<h4 style="margin:0 0 6px">عندي جهاز معالجة</h4>'
            '<p style="margin:0 0 10px">مُغوِّز أو فرن انحلال حراري أو محرقة: أدخل المادة والهدف، واحصل على '
            'أفضل عملية وظروف تشغيل ونواتج متوقعة بنطاقات ثقة وتحذيرات.</p>')
    st.page_link("views/processor.py", label="ابدأ كمعالِج", icon=":material/arrow_back:")

# ---- شريط أرقام سريع ----
s1, s2, s3 = st.columns(3)
s1.metric("مواد خام في قاعدة البيانات", f"{len(feedstock.all(include_test=False))}")
s2.metric("أجهزة معالجة", f"{len(EQUIPMENT)}")
s3.metric("عمليات حرارية", "3")

# ======================= كيف يعمل المحرك =======================
section("02", "كيف يعمل المحرك؟", "محرك هجين: الفيزياء أولاً، ثم يصحّحها الذكاء الاصطناعي.")
STEPS = [
    ("01", "الفيزياء والكيمياء",
     "موازنة العناصر (C، H، O، N، S، Cl) والطاقة، وتوازن كيميائي (Cantera) لتقدير تركيب الغاز والنواتج."),
    ("02", "تصحيح بالذكاء الاصطناعي",
     "نماذج تعلّم آلي تُدرَّب على بيانات تجارب منشورة وتصحّح انحراف المعادلات، مع تحقق Group K-Fold."),
    ("03", "توصية وتحذيرات",
     "بحث عن أفضل ظروف تشغيل ضمن حدود الجهاز، مع نطاقات ثقة وتحذيرات سلامة (كلور، كبريت، رطوبة، رماد)."),
]
for col, (n, title, body) in zip(st.columns(3), STEPS):
    with col, st.container(border=True):
        st.html(f'<div class="mf-kicker">STEP {n}</div><h4 style="margin:0 0 6px">{title}</h4>'
                f'<p style="margin:0;font-size:.92rem">{body}</p>')

# ======================= حالة النماذج =======================
with st.expander("حالة نماذج الذكاء الاصطناعي"):
    for name, ready in models.model_status().items():
        tag = pill("جاهز", "green") if ready else pill("لاحقاً — تُستخدم المعادلات حالياً", "gray")
        st.html(f"<div style='padding:4px 0'>{name} {tag}</div>")

st.caption("كل النتائج تقديرات للمحاكاة وليست بديلاً عن دراسة هندسية مختصة.")

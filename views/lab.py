"""المختبر: اختبار سعف النخيل مقابل النطاقات المُبلغ عنها (جامعة الملك عبدالعزيز).

سعف النخيل مادة test_only: تُستخدم للاختبار فقط ولا تدخل في تدريب أي نموذج أبداً.
"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import feedstock, gasification
from views.style import BRAND, page_header, pill, section, style_fig, subhead

ER = 0.30
TEMPS = list(range(700, 1001, 25))
# النطاقات المُبلغ عنها لتغويز سعف النخيل (KAU) — % حجمي
REF = {"H2": (6, 18), "CO": (8, 20)}
REF_BEST_T = 900
SERIES = {"H2": ("H₂", "#178A5A"), "CO": ("CO", "#6a4ce2")}  # ألوان مُتحقق منها (تباين + عمى ألوان)
CV_FILE = Path(__file__).resolve().parent.parent / "ml" / "artifacts" / "group_kfold_results.csv"

page_header("المختبر", "اختبار المحرك على سعف النخيل ومقارنة التنبؤ بالنطاقات المرجعية المنشورة.",
            kicker="MODULE 03 · VALIDATION LAB")

fs = feedstock.get("palm_fronds")
st.html(pill("TEST ONLY", "earth") + pill("لا يُستخدم في التدريب أبداً", "red")
        + pill(f"ER = {ER:.2f}", "gray") + pill("700–1000 °C", "gray"))
if not fs["test_only"]:
    st.error("خطأ في البيانات: سعف النخيل يجب أن يكون test_only=1 في data/feedstocks.csv")

runs = [gasification.run(fs, T, ER) for T in TEMPS]

# ======================= 01 الرسم =======================
section("01", "التنبؤ مقابل النطاق المرجعي",
        "الخط: تنبؤ المحرك مع نطاق عدم اليقين. المنطقة الرمادية: النطاق المُبلغ عنه. الخط المتقطع: أفضل حرارة مُبلغ عنها.")


def gas_chart(gas: str):
    label, color = SERIES[gas]
    y = [r["composition_pct"][gas] for r in runs]
    b = [r["band_pct"][gas] for r in runs]
    lo, hi = REF[gas]
    fig = go.Figure()
    fig.add_hrect(y0=lo, y1=hi, fillcolor="#8A948E", opacity=0.14, line_width=0)
    fig.add_annotation(x=TEMPS[0], y=hi, text=f"KAU {lo}–{hi}%", showarrow=False, xanchor="left",
                       yanchor="bottom", font=dict(size=11, color=BRAND["colors"]["muted"]))
    fig.add_vline(x=REF_BEST_T, line_dash="dash", line_color=BRAND["colors"]["ink2"], line_width=1)
    # نطاق عدم اليقين حول التنبؤ
    fig.add_trace(go.Scatter(x=TEMPS + TEMPS[::-1], y=[v + d for v, d in zip(y, b)] + [v - d for v, d in zip(y, b)][::-1],
                             fill="toself", fillcolor=color, opacity=0.15, line=dict(width=0), hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=TEMPS, y=y, mode="lines+markers", line=dict(color=color, width=2),
                             marker=dict(size=8, color=color, line=dict(color="#fff", width=2)),
                             hovertemplate="%{x} °C: %{y:.1f}%<extra>" + label + "</extra>"))
    fig = style_fig(fig, f"{label} (% حجمي)", 300)
    fig.update_xaxes(title=dict(text="درجة الحرارة (°C)", font=dict(size=12)), dtick=50)
    fig.update_yaxes(range=[0, max(hi, max(y)) + 6])
    return fig, y


cols = st.columns(2)
preds = {}
for col, gas in zip(cols, ("H2", "CO")):
    with col:
        subhead(f"{SERIES[gas][0]} مقابل الحرارة")
        fig, preds[gas] = gas_chart(gas)
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"lab_{gas}")

# ======================= 02 المؤشرات =======================
section("02", "مؤشرات المطابقة")
peak_T = TEMPS[max(range(len(TEMPS)), key=lambda i: preds["H2"][i])]
m = st.columns(3)
for col, gas in zip(m[:2], ("H2", "CO")):
    lo, hi = REF[gas]
    inside = sum(lo <= v <= hi for v in preds[gas])
    col.metric(f"نقاط {SERIES[gas][0]} داخل النطاق", f"{inside}/{len(TEMPS)}")
m[2].metric("حرارة ذروة H₂ المتوقعة", f"{peak_T} °C")
m[2].caption(f"المرجع ~{REF_BEST_T} °C · الفرق {abs(peak_T - REF_BEST_T)} °C")

table = pd.DataFrame({
    "T (°C)": TEMPS,
    "H₂ %": [f"{v:.1f}" for v in preds["H2"]],
    "CO %": [f"{v:.1f}" for v in preds["CO"]],
    "داخل نطاق H₂": ["✓" if REF["H2"][0] <= v <= REF["H2"][1] else "✗" for v in preds["H2"]],
    "داخل نطاق CO": ["✓" if REF["CO"][0] <= v <= REF["CO"][1] else "✗" for v in preds["CO"]],
})
with st.expander("جدول القيم"):
    st.table(table.set_index("T (°C)"))

# ======================= 03 التحقق المتقاطع =======================
section("03", "نتائج التحقق المتقاطع (Group K-Fold)",
        "تُقسَّم البيانات حسب المادة الخام حتى لا يرى النموذج نفس المادة في التدريب والاختبار.")
if CV_FILE.exists():
    cv = pd.read_csv(CV_FILE)
    st.table(cv)
    num = cv.select_dtypes("number")
    if not num.empty:
        st.caption("المتوسط: " + " · ".join(f"{c} {v:.2f}" for c, v in num.mean().items()))
else:
    st.table(pd.DataFrame({
        "Fold": [1, 2, 3, 4, 5],
        "المجموعة المستبعدة": ["—"] * 5,
        "MAE H₂ (pts)": ["—"] * 5, "MAE CO (pts)": ["—"] * 5, "MAE CH₄ (pts)": ["—"] * 5,
    }).set_index("Fold"))
    st.caption(f"لم تُدرَّب النماذج بعد. ضع النتائج في {CV_FILE.relative_to(CV_FILE.parents[2]).as_posix()} "
               "وستظهر هنا تلقائياً.")

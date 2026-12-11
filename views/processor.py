"""صفحة المعالِج: المادة + الهدف ← أفضل عملية وجهاز وظروف تشغيل ونواتج متوقعة."""
import pandas as pd
import streamlit as st

from core import energy, feedstock, gasification, optimizer, warnings
from core.equipment import EQUIPMENT, PROCESS_AR
from views.style import bar_with_band, page_header, pill, rec_card, section, show_warnings, subhead

# على المحور نكتب الصيغ الكيميائية فقط (أوضح وأقصر)
GAS_AR = {"H2": "H₂", "CO": "CO", "CO2": "CO₂", "CH4": "CH₄", "N2": "N₂"}
PYRO_AR = {"char": "فحم حيوي", "oil": "زيت", "gas": "غاز"}
RATE_AR = {"slow": "بطيء", "fast": "سريع"}
# مفتاح الطاقة المستخدمة لكل عملية
MJ_KEY = {"gasification": "gas_energy_MJ_per_kg", "pyrolysis": "oil_energy_MJ_per_kg", "combustion": "heat_MJ_per_kg"}
ENERGY_UNC = 0.15  # ±15% عدم يقين في الطاقة (تقديري حتى تتوفر نماذج مُعايَرة)


@st.cache_data(show_spinner=False)
def _recommend(fs_id, goal, devices):
    return optimizer.recommend(feedstock.get(fs_id), goal, list(devices) if devices else None)


def _rng(v, rel, fmt="{:,.0f}"):
    """يحوّل قيمة إلى نص نطاق «أدنى – أعلى»."""
    return f"{fmt.format(max(0, v * (1 - rel)))} – {fmt.format(v * (1 + rel))}"


def _conditions_ar(cond: dict) -> list:
    out = []
    if "T_C" in cond:
        out.append(("درجة الحرارة", f"{cond['T_C']} °C"))
    if "ER" in cond:
        out.append(("نسبة المكافئ ER", f"{cond['ER']:.2f}"))
    if "SB" in cond:
        out.append(("نسبة البخار/الكتلة S/B", f"{cond['SB']:.2f}"))
    if "rate" in cond:
        out.append(("سرعة التسخين", RATE_AR[cond["rate"]]))
    if "excess_air" in cond:
        out.append(("نسبة الهواء الزائد", f"{cond['excess_air']:.1f}×"))
    return out


def _product(goal, c):
    """الناتج الرئيسي للهدف لكل طن: (الاسم، القيمة، الوحدة، النطاق النسبي)."""
    r = c["result"]
    if goal == "hydrogen":
        rel = r["band_pct"]["H2"] / max(r["composition_pct"]["H2"], 0.1)
        return "هيدروجين", r["H2_g_per_kg"], "kg/t", rel
    if goal == "oil":
        rel = r["band_pct"]["oil"] / max(r["yields_pct"]["oil"], 0.1)
        return "زيت وقود", r["oil_kg_per_kg"] * 1000, "kg/t", rel
    if goal == "biochar":
        rel = r["band_pct"]["char"] / max(r["yields_pct"]["char"], 0.1)
        return "فحم حيوي", r["char_kg_per_kg"] * 1000, "kg/t", rel
    return None


def _energy(c, mass_kg):
    return energy.summary(c["process"], c["result"][MJ_KEY[c["process"]]], mass_kg)


# ======================= المدخلات =======================
page_header("المعالِج", "أدخل المادة والهدف، ونقترح أفضل عملية وظروف تشغيل مع النواتج المتوقعة ونطاقات الثقة.",
            kicker="MODULE 02 · PROCESS OPTIMIZER")
section("00", "المدخلات")

materials = feedstock.all()
names = {m["id"]: m["name_ar"] for m in materials}

c1, c2 = st.columns(2)
with c1:
    fs_id = st.selectbox("المادة الخام", list(names), format_func=names.get)
    tons = st.number_input("الكمية (طن/شهر)", min_value=0.1, value=10.0, step=1.0)
with c2:
    goal = st.selectbox("الهدف", list(optimizer.GOAL_AR), format_func=optimizer.GOAL_AR.get)
    mode = st.radio("الأجهزة", ["اقترح لي أفضل جهاز", "أجهزتي"], horizontal=True)

owned = None
if mode == "أجهزتي":
    owned = st.multiselect("اختر الأجهزة التي تملكها", list(EQUIPMENT),
                           format_func=lambda k: EQUIPMENT[k]["name_ar"], default=["downdraft"],
                           placeholder="اختر جهازاً")
    if not owned:
        st.warning("اختر جهازاً واحداً على الأقل.")
        st.stop()

fs = feedstock.get(fs_id)
rec = _recommend(fs_id, goal, tuple(owned) if owned else None)
full = rec if owned is None else _recommend(fs_id, goal, None)
best = rec["best"]

# ======================= التوصية =======================
section("01", "التوصية")
if best is None:
    st.error(rec["why"])
    show_warnings(warnings.check(fs))
    st.stop()

dev = EQUIPMENT[best["equipment"]]
src = best["result"].get("source", "")
rec_card(
    "RECOMMENDED ROUTE",
    f"{PROCESS_AR[best['process']]} — {dev['name_ar']}"
    + pill("تقدير أولي" if src == "stub" else src, "gray"),
    rec["why"],
)

# تنبيه إذا كان جهاز لا يملكه المعالج أفضل بوضوح
if owned is not None and full["best"] and full["best"]["equipment"] not in owned \
        and full["best"]["score"] > best["score"] * 1.1:
    fb = full["best"]
    gain = (fb["score"] / best["score"] - 1) * 100
    st.info(f"لو توفّر لديك {EQUIPMENT[fb['equipment']]['name_ar']} لارتفع الناتج بنحو {gain:.0f}%.")

# ---- ظروف التشغيل المثلى ----
subhead("ظروف التشغيل المثلى")
conds = _conditions_ar(best["conditions"])
for col, (label, val) in zip(st.columns(len(conds)), conds):
    col.metric(label, val)

# ---- الطاقة والنواتج ----
per_ton = _energy(best, 1000)
monthly = _energy(best, tons * 1000)
section("02", "الطاقة والنواتج المتوقعة", f"القيم نطاقات تقديرية (±{ENERGY_UNC:.0%} للطاقة، ونطاق النموذج للنواتج).")
m1, m2, m3 = st.columns(3)
m1.metric("كهرباء لكل طن", f"{_rng(per_ton['electric_kWh'], ENERGY_UNC)} kWh")
m2.metric("ديزل مكافئ لكل طن", f"{_rng(per_ton['diesel_L'], ENERGY_UNC)} L")
m3.metric(f"كهرباء شهرياً ({tons:g} طن)", f"{_rng(monthly['electric_kWh'], ENERGY_UNC)} kWh")
prod = _product(goal, best)
if prod:
    name, val, unit, rel = prod
    p1, p2 = st.columns(2)
    p1.metric(f"{name} لكل طن", f"{_rng(val, rel)} {unit}")
    p2.metric(f"{name} شهرياً", f"{_rng(val * tons / 1000, rel, '{:,.2f}')} t")

with st.expander("الافتراضات المستخدمة في حساب الطاقة"):
    for a in energy.ASSUMPTIONS_AR:
        st.markdown(f"- {a}")
    st.markdown(f"- الطاقة الحرارية لكل طن: {per_ton['thermal_kWh']:,.0f} kWh "
                f"(من {MJ_KEY[best['process']]})")
    st.markdown("- القيم محسوبة على المادة كما هي (شاملة الرطوبة)")

# ---- رسم النواتج ----
r = best["result"]
if best["process"] == "gasification":
    subhead("تركيب الغاز الناتج — % حجمي، مع نطاق ±")
    fig = bar_with_band(r["composition_pct"], r["band_pct"], "% حجمي", GAS_AR)
    g1, g2, g3 = st.columns(3)
    g1.metric("القيمة الحرارية للغاز", f"{r['gas_LHV_MJ_Nm3']:.2f} MJ/Nm³")
    g2.metric("كفاءة الغاز البارد", f"{r['cold_gas_eff_pct']:.0f}%")
    g3.metric("ذاتي الحرارة؟", "نعم" if r["autothermal"] else "يحتاج حرارة خارجية")
elif best["process"] == "pyrolysis":
    subhead("توزيع النواتج — % وزني على أساس جاف، مع نطاق ±")
    fig = bar_with_band(r["yields_pct"], r["band_pct"], "% وزني", PYRO_AR)
else:
    subhead("غازات المداخن — % حجمي")
    fig = bar_with_band(r["flue_vol_pct"], {}, "% حجمي")
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="main_chart")

# ======================= مقارنة العمليات =======================
section("03", "مقارنة العمليات الثلاث", "أفضل نتيجة لكل عملية من بين كل الأجهزة" + (" (✓ = تملكه)" if owned else ""))
rows = []
for proc in ("gasification", "pyrolysis", "combustion"):
    c = full["per_process"].get(proc)
    if not c:
        continue
    e = _energy(c, 1000)
    # صيغة مختصرة للجدول: 900 °C · ER 0.30 · S/B 0.00
    cd = c["conditions"]
    parts = [f"{cd['T_C']} °C"]
    if "ER" in cd:
        parts += [f"ER {cd['ER']:.2f}", f"S/B {cd['SB']:.2f}"]
    if "rate" in cd:
        parts.append(RATE_AR[cd["rate"]])
    if "excess_air" in cd:
        parts.append(f"λ {cd['excess_air']:.1f}")
    cond_txt = " · ".join(parts)
    mark = " ✓" if owned and c["equipment"] in owned else ""
    rows.append({
        "العملية": PROCESS_AR[proc],
        "الجهاز": EQUIPMENT[c["equipment"]]["name_ar"] + mark,
        "الظروف": cond_txt,
        f"ناتج الهدف ({optimizer.GOAL_UNITS[goal]})": f"{c['score']:.2f}",
        "كهرباء (kWh/طن)": _rng(e["electric_kWh"], ENERGY_UNC),
        "ديزل (لتر/طن)": _rng(e["diesel_L"], ENERGY_UNC),
    })
df = pd.DataFrame(rows)
st.table(df.set_index("العملية"))

# ======================= التحذيرات =======================
section("04", "التحذيرات والسلامة")
show_warnings(warnings.check(fs, best["process"], best["conditions"].get("T_C")))


# ======================= ماذا لو؟ =======================
@st.fragment
def what_if():
    """يتحدث وحده عند تحريك المنزلقات بدون إعادة حساب الصفحة كلها."""
    section("05", "ماذا لو؟ — تحليل حساسية التغويز", "حرّك المنزلقات لترى تغيّر تركيب الغاز مباشرة.")
    base = best["conditions"] if best["process"] == "gasification" else {"T_C": 850, "ER": 0.3, "SB": 0.0}
    s1, s2, s3 = st.columns(3)
    T = s1.slider("درجة الحرارة (°C)", 650, 1050, int(base["T_C"]), 10)
    ER = s2.slider("نسبة المكافئ ER", 0.15, 0.50, float(base["ER"]), 0.01)
    SB = s3.slider("نسبة البخار/الكتلة S/B", 0.0, 1.0, float(base["SB"]), 0.05)
    g = gasification.run(fs, T, ER, SB)
    w1, w2, w3 = st.columns(3)
    w1.metric("القيمة الحرارية", f"{g['gas_LHV_MJ_Nm3']:.2f} MJ/Nm³")
    w2.metric("كفاءة الغاز البارد", f"{g['cold_gas_eff_pct']:.0f}%")
    w3.metric("هيدروجين", f"{g['H2_g_per_kg']:.0f} kg/t")
    st.plotly_chart(bar_with_band(g["composition_pct"], g["band_pct"], "% حجمي", GAS_AR),
                    width="stretch", config={"displayModeBar": False}, key="whatif_chart")
    if T < 800:
        st.warning(f"حرارة {T}°C أقل من 800°C: قطران (tar) مرتفع.")
    if not g["autothermal"]:
        st.info("بهذه الظروف قد يحتاج المفاعل حرارة خارجية (ER منخفض أو رطوبة عالية).")


what_if()

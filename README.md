# مُفكِّك (Mufakkik) — محاكي تحويل المخلفات إلى طاقة

منصة لتحدي الطاقة (موهبة). تساعد طرفين:

- **صاحب المخلفات** (منزل، مزرعة، مطعم): يختار مخلفاته وكميتها، ويعرف كم كهرباء (kWh) ولتر ديزل مكافئ يمكن أن تُنتج، ثم يعرضها على الخريطة.
- **المعالِج** (يملك مُغوِّزاً أو فرن انحلال حراري أو محرقة): يدخل المادة والهدف، فيحصل على أفضل عملية وظروف تشغيل ونواتج متوقعة بنطاقات ثقة وتحذيرات سلامة.

المحرك **هجين**: معادلات فيزيائية/كيميائية أولاً، ثم نماذج تعلّم آلي تصحّحها لاحقاً — **بدون أي تغيير في الواجهة**.

> الحالة الحالية: كل دوال المحرك نماذج أولية مبسطة (`STUB: replace with real model`) تعطي قيماً معقولة واتجاهات صحيحة، حتى تُستبدل بـ Cantera ونماذج ML.

---

## التشغيل محلياً

يحتاج Python 3.11 أو أحدث.

```powershell
py -3.11 -m pip install -r requirements.txt
py -3.11 -m streamlit run app.py
```

ثم افتح http://localhost:8501

اختبار سريع (يشغّل كل الصفحات ويفحص عقد المحرك):

```powershell
py -3.11 tests/smoke_test.py
```

> ملاحظة: Streamlit لا يعيد تحميل `views/style.py` دائماً عند تعديله — أعد تشغيل الخادم بعد تعديل التنسيق.

## هيكل المشروع

```
app.py                  # st.navigation + inject_css()
views/
  style.py              # الهوية (BRAND) + CSS من اليمين لليسار + دوال عرض مساعدة
  common.py             # بيانات ودوال مشتركة للواجهة (أحياء الرياض، عروض تجريبية، نطاقات الطاقة)
  home.py  owner.py  processor.py  market.py  lab.py
core/                   # المحرك — الواجهة تستدعي هذه الدوال فقط
  feedstock.py  gasification.py  pyrolysis.py  combustion.py
  optimizer.py  equipment.py  warnings.py  energy.py  models.py
data/feedstocks.csv     # التحليل العنصري للمواد
ml/artifacts/           # ملفات النماذج المدرّبة لاحقاً
static/fonts/           # ملفات خط Ramis
static/brand/           # الشعار (logo.png)
tests/smoke_test.py
```

## عقد المحرك (لا تغيّر الأسماء أو أشكال النتائج)

| الدالة | ترجع |
|---|---|
| `feedstock.get(id)` / `all(include_test=True)` / `by_resin_code(n)` | `dict(id,name_ar,category,C,H,O,N,S,Cl,ash,moisture,HHV,test_only)` |
| `gasification.run(fs, T_C, ER, SB=0)` | `composition_pct{H2,CO,CO2,CH4,N2}, band_pct, gas_LHV_MJ_Nm3, cold_gas_eff_pct, gas_energy_MJ_per_kg, H2_g_per_kg, autothermal, source` |
| `pyrolysis.run(fs, T_C, rate)` | `yields_pct{char,oil,gas}, band_pct, oil_kg_per_kg, char_kg_per_kg, oil_energy_MJ_per_kg, source` |
| `combustion.run(fs, excess_air=1.5)` | `heat_MJ_per_kg, flue_vol_pct, air_kg_per_kg` |
| `equipment.EQUIPMENT` | الأجهزة وحدود تشغيلها |
| `optimizer.recommend(fs, goal, equipment=None)` | `best{process,equipment,conditions,score,result}\|None, per_process, why` |
| `warnings.check(fs, process=None, T_C=None)` | `[(level, msg_ar)]` |
| `energy.summary(process, MJ_per_kg, mass_kg)` | `thermal_kWh, electric_kWh, diesel_L` |
| `models.model_status()` / `classify_image()` / `estimate_quantity()` | حالة النماذج / `None` حالياً |

بيانات `data/feedstocks.csv`: العناصر والرماد % وزني على أساس جاف، الرطوبة % كما هي، و`HHV` بوحدة MJ/kg على أساس جاف.

## كيف تضيف نموذج ذكاء اصطناعي

كل دالة فيزيائية تمرّر نتيجتها على `models.apply_correction(process, fs, inputs, result)`. اليوم ترجع النتيجة كما هي.

1. درّب النموذج واحفظه في `ml/artifacts/` بالاسم المتوقع:
   - `gasification_correction.joblib`
   - `pyrolysis_correction.joblib`
   - `image_classifier.onnx`
   - `quantity_estimator.onnx`
2. أكمل `apply_correction` في `core/models.py`، مثلاً:

```python
import joblib
_GASIF = None

def apply_correction(process, fs, inputs, result):
    global _GASIF
    path = ARTIFACTS / "gasification_correction.joblib"
    if process != "gasification" or not path.exists():
        return result
    _GASIF = _GASIF or joblib.load(path)
    x = [[fs["C"], fs["H"], fs["O"], fs["ash"], fs["moisture"], inputs["T_C"], inputs["ER"], inputs["SB"]]]
    delta = _GASIF.predict(x)[0]            # تصحيح لكل غاز بالنقاط المئوية
    for gas, d in zip(("H2", "CO", "CO2", "CH4"), delta):
        result["composition_pct"][gas] = max(0.0, result["composition_pct"][gas] + d)
    result["source"] = "physics+ML"
    return result
```

3. ستظهر حالة النموذج «جاهز» في الصفحة الرئيسية تلقائياً، وتتغير الأرقام في كل الصفحات.
4. نتائج التحقق المتقاطع: ضعها في `ml/artifacts/group_kfold_results.csv` (أعمدة مثل `fold, held_out_group, MAE_H2, MAE_CO`) وستظهر في صفحة المختبر.

> **مهم:** `palm_fronds` (سعف النخيل) مادة `test_only=1` — للاختبار في صفحة المختبر فقط، ولا تُستخدم في التدريب أبداً. استخدم `feedstock.all(include_test=False)` عند بناء بيانات التدريب.

## الهوية البصرية

كل ما يخص الهوية في `BRAND` داخل `views/style.py` (الاسم، الشعار، الألوان، الخط):

- **الشعار:** ضع `static/brand/logo.png` وسيظهر بدل الشعار النصي.
- **الخط Ramis:** فك الضغط وضع الملفات في `static/fonts/` بأسماء `Ramis.woff2` أو `Ramis.otf` أو `Ramis.ttf`. بدونها يُستخدم IBM Plex Sans Arabic.
- **الألوان:** غيّر `BRAND["colors"]` و`.streamlit/config.toml` معاً.

## النشر على Streamlit Community Cloud

1. ادفع المشروع إلى GitHub (المستودع الحالي جاهز).
2. ادخل https://share.streamlit.io وسجّل بحساب GitHub.
3. **Create app** ← اختر المستودع والفرع `main` والملف الرئيسي `app.py`.
4. من **Advanced settings** اختر Python 3.11 أو أحدث.
5. **Deploy**. أي دفع جديد إلى `main` يحدّث الموقع تلقائياً.

ملف `.streamlit/config.toml` (الألوان + تفعيل مجلد `static/`) يُقرأ تلقائياً عند النشر.

---

جميع النتائج تقديرات للمحاكاة وليست بديلاً عن دراسة هندسية مختصة.

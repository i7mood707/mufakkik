"""الهوية البصرية + CSS للاتجاه من اليمين لليسار + دوال عرض مساعدة.

الطابع: علمي/هندسي هادئ — خلفية محايدة، بطاقات بيضاء بحدود رفيعة، أرقام بخط أحادي المسافة،
أخضر عميق للهوية، وأوكر ترابي للتمييز فقط.
الهوية ما زالت قيد التصميم: كل ما يخصها في BRAND أدناه (الاسم، الشعار، الألوان، الخط).
"""
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent

BRAND = {
    "name_ar": "مُفكِّك",
    "name_en": "MUFAKKIK",
    "tagline": "محاكي تحويل المخلفات إلى طاقة — بالحساب قبل الاستثمار",
    # ضع ملف الشعار هنا لاحقاً (png أو svg) وسيظهر تلقائياً بدل الشعار النصي
    "logo": ROOT / "static" / "brand" / "logo.png",
    "colors": {
        "ink": "#12201A",        # النص الأساسي (أخضر-أسود)
        "ink2": "#3C4A43",       # نص ثانوي
        "muted": "#6B7770",      # تسميات وتعليقات
        "bg": "#F5F6F3",         # خلفية الصفحة
        "surface": "#FFFFFF",    # البطاقات
        "line": "#DDE2DC",       # الحدود
        "line2": "#EDF0EC",      # خطوط الشبكة
        "primary": "#1F6B4A",    # أخضر الهوية (أزرار، عناوين)
        "primary_ink": "#134A33",
        "primary_tint": "#E8F2EC",
        "chart": "#178A5A",      # لون الرسوم (مُتحقق من التباين والتشبّع)
        "accent": "#B7791F",     # أوكر ترابي — للتمييز فقط
    },
    # خط Ramis: فك الضغط وضع الملفات في static/fonts/ بهذه الأسماء.
    # إذا لم توجد، يُستخدم IBM Plex Sans Arabic من Google Fonts.
    "font_files": ["fonts/Ramis.woff2", "fonts/Ramis.otf", "fonts/Ramis.ttf"],
}

_LEVEL = {"error": st.error, "warning": st.warning, "info": st.info}


def _font_face() -> str:
    srcs = []
    for rel in BRAND["font_files"]:
        if (ROOT / "static" / rel).exists():
            fmt = {"woff2": "woff2", "otf": "opentype", "ttf": "truetype"}[rel.rsplit(".", 1)[1]]
            srcs.append(f"url('app/static/{rel}') format('{fmt}')")
    if not srcs:
        return ""
    return f"@font-face {{font-family:'Ramis'; src:{', '.join(srcs)}; font-display:swap;}}"


def inject_css():
    """يُستدعى مرة واحدة في app.py قبل عرض أي صفحة."""
    c = BRAND["colors"]
    st.html(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
{_font_face()}
:root {{
  --mf-ink:{c['ink']}; --mf-ink2:{c['ink2']}; --mf-muted:{c['muted']};
  --mf-bg:{c['bg']}; --mf-surface:{c['surface']}; --mf-line:{c['line']}; --mf-line2:{c['line2']};
  --mf-primary:{c['primary']}; --mf-primary-ink:{c['primary_ink']}; --mf-primary-tint:{c['primary_tint']};
  --mf-accent:{c['accent']};
  --mf-font:'Ramis','IBM Plex Sans Arabic',system-ui,sans-serif;
  --mf-mono:'IBM Plex Mono','IBM Plex Sans Arabic',ui-monospace,monospace;
}}

/* ---- الاتجاه من اليمين لليسار ----
   نطبّقه على المحتوى الداخلي فقط: تطبيقه على الحاوية الخارجية يكسر طيّ القائمة الجانبية في الجوال */
[data-testid="stMain"], [data-testid="stSidebarContent"] {{ direction: rtl; }}
[data-testid="stMain"] *, [data-testid="stSidebarContent"] * {{ text-align: right; }}
[data-testid="stMainBlockContainer"] {{ max-width: 1120px; padding-top: 4.5rem; }}

/* ---- الخط (مع إبقاء خط الأيقونات كما هو) ---- */
html, body, [data-testid="stAppViewContainer"] :is(p, h1, h2, h3, h4, h5, h6, label, li, button,
  input, textarea, div, a, th, td, span) {{ font-family: var(--mf-font); }}
/* قوائم الاختيار المنسدلة تظهر خارج الصفحة الرئيسية */
[data-baseweb="popover"] li {{ direction: rtl; text-align: right; font-family: var(--mf-font); }}
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: 'Material Symbols Rounded' !important; }}
h1, h2, h3, h4 {{ color: var(--mf-ink); letter-spacing: 0; }}
p, li {{ color: var(--mf-ink2); line-height: 1.75; }}
button p, [data-testid="stAlert"] p {{ color: inherit; }}  /* نص الأزرار والتنبيهات يرث لونه */

/* ---- عناصر تبقى من اليسار لليمين ---- */
[data-testid="stSlider"] [data-baseweb="slider"], [data-testid="stSliderTickBar"],
.js-plotly-plot, [data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"],
[data-testid="stArrowVegaLiteChart"], [data-testid="stDataFrame"],
[data-testid="stDeckGlJsonChart"], [data-testid="stMap"], [data-testid="stCode"], pre, code {{
  direction: ltr !important;
}}
[data-testid="stDataFrame"] *, [data-testid="stCode"] *, .js-plotly-plot * {{ text-align: left; }}
[data-testid="stSliderThumbValue"], [data-testid="stSliderTickBar"] * {{ font-family: var(--mf-mono) !important; font-size: .8rem; }}

/* ---- القائمة الجانبية ---- */
[data-testid="stSidebar"] {{ background: var(--mf-surface); border-inline-end: 1px solid var(--mf-line); }}
[data-testid="stSidebarNav"] a {{ border-radius: 6px; }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{ background: var(--mf-primary-tint); }}
[data-testid="stSidebarNav"] a[aria-current="page"] span {{ color: var(--mf-primary-ink); font-weight: 600; }}

/* ---- بطاقات المقاييس: تسمية صغيرة + رقم بخط أحادي المسافة ---- */
[data-testid="stMetric"] {{
  background: var(--mf-surface); border: 1px solid var(--mf-line); border-radius: 8px;
  padding: 12px 14px; border-inline-start: 3px solid var(--mf-primary);
}}
[data-testid="stMetricLabel"] p {{ color: var(--mf-muted); font-size: .8rem; font-weight: 500; }}
/* القيمة رقم + وحدة: نكتبها من اليسار لليمين حتى لا تنقلب «900 °C» */
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{
  direction: ltr; text-align: right; color: var(--mf-ink);
  font-family: var(--mf-mono) !important; font-variant-numeric: tabular-nums;
}}
[data-testid="stMetricValue"] {{ font-size: 1.45rem; font-weight: 500; }}

/* ---- الجداول ---- */
[data-testid="stTable"] table {{ border-collapse: collapse; background: var(--mf-surface); font-size: .88rem; }}
[data-testid="stTable"] th {{ background: var(--mf-bg); color: var(--mf-muted); font-weight: 600;
  border-bottom: 1px solid var(--mf-line) !important; }}
[data-testid="stTable"] td {{ border-color: var(--mf-line2) !important; font-variant-numeric: tabular-nums;
  unicode-bidi: plaintext; }}  /* خلايا الأرقام تُقرأ من اليسار لليمين تلقائياً */

/* ---- التنبيهات والموسّعات ---- */
[data-testid="stAlert"] > div {{ border-radius: 8px; }}
[data-testid="stExpander"] details {{ border-color: var(--mf-line); border-radius: 8px; background: var(--mf-surface); }}

/* ---- ترويسة الصفحة: ورق رسم بياني خفيف + خط علوي ---- */
.mf-header {{
  position: relative; background-color: var(--mf-surface);
  background-image: linear-gradient(var(--mf-line2) 1px, transparent 1px),
                    linear-gradient(90deg, var(--mf-line2) 1px, transparent 1px);
  background-size: 22px 22px; background-position: -1px -1px;
  border: 1px solid var(--mf-line); border-top: 3px solid var(--mf-primary);
  border-radius: 8px; padding: 22px 24px 20px; margin-bottom: 26px;
}}
.mf-kicker {{ font-family: var(--mf-mono); font-size: .72rem; letter-spacing: .08em;
  color: var(--mf-primary); margin: 0 0 8px; direction: ltr; text-align: right; }}
.mf-header h1 {{ font-size: 1.9rem; font-weight: 700; margin: 0 0 6px; padding: 0; color: var(--mf-ink); }}
.mf-header p {{ margin: 0; color: var(--mf-ink2); font-size: 1rem; max-width: 62ch; }}

/* ---- عنوان قسم مرقّم ---- */
.mf-section {{ display: flex; align-items: baseline; gap: 10px; margin: 30px 0 4px;
  padding-bottom: 8px; border-bottom: 1px solid var(--mf-line); }}
.mf-section .num {{ font-family: var(--mf-mono); font-size: .8rem; color: var(--mf-accent); font-weight: 500; }}
.mf-section h3 {{ margin: 0; padding: 0; font-size: 1.2rem; font-weight: 600; }}
.mf-section-cap {{ color: var(--mf-muted); font-size: .85rem; margin: 6px 0 12px; }}

/* ---- لوحات ---- */
.mf-card {{ background: var(--mf-surface); border: 1px solid var(--mf-line); border-radius: 8px;
  padding: 16px 18px; margin-bottom: 12px; }}
.mf-rec {{ background: var(--mf-primary-tint); border: 1px solid #CFE3D7;
  border-inline-start: 4px solid var(--mf-primary); border-radius: 8px; padding: 16px 18px; margin: 10px 0 16px; }}
.mf-rec .lbl {{ font-family: var(--mf-mono); font-size: .72rem; letter-spacing: .08em; color: var(--mf-primary); }}
.mf-rec h4 {{ margin: 4px 0 8px; font-size: 1.15rem; color: var(--mf-primary-ink); }}
.mf-rec p {{ margin: 0; color: var(--mf-ink2); }}
.mf-subhead {{ font-size: .85rem; font-weight: 600; color: var(--mf-ink); margin: 16px 0 8px; }}

/* ---- شارات ---- */
.mf-pill {{ display:inline-block; padding: 1px 8px; border-radius: 4px; font-size: .72rem;
  font-weight: 500; margin-inline-start: 6px; vertical-align: middle; border: 1px solid transparent; }}
.mf-pill.green {{ background: var(--mf-primary-tint); color: var(--mf-primary-ink); border-color: #CFE3D7; }}
.mf-pill.earth {{ background: #FBF3E4; color: #7A4F12; border-color: #EBD8B5; }}
.mf-pill.gray {{ background: var(--mf-bg); color: var(--mf-muted); border-color: var(--mf-line); }}
.mf-pill.red {{ background: #FBEAE8; color: #9F2A1F; border-color: #F0CBC6; }}

/* ---- شعار نصي مؤقت في القائمة الجانبية ---- */
.mf-brand {{ display:flex; align-items:center; gap:10px; padding: 4px 0 10px; }}
.mf-brand .mark {{ width:34px; height:34px; border-radius:6px; background: var(--mf-primary); color:#fff;
  display:flex; align-items:center; justify-content:center; font-weight:700; font-size:1.05rem; }}
.mf-brand .name {{ font-weight:700; color: var(--mf-ink); font-size:1.1rem; line-height:1.1; }}
.mf-brand .en {{ font-family: var(--mf-mono); font-size:.65rem; letter-spacing:.12em; color: var(--mf-muted); }}

/* ---- الجوال ---- */
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"] {{ padding-top: 4rem; }}
  .mf-header {{ padding: 18px 16px; }}
  .mf-header h1 {{ font-size: 1.5rem; }}
  [data-testid="stMetricValue"] {{ font-size: 1.25rem; }}
}}
</style>
""")


def brand_sidebar():
    """الشعار في القائمة الجانبية: صورة إن وُجدت، وإلا شعار نصي مؤقت."""
    if BRAND["logo"].exists():
        st.logo(str(BRAND["logo"]))
        return
    with st.sidebar:
        st.html(f'<div class="mf-brand"><div class="mark">م</div><div>'
                f'<div class="name">{BRAND["name_ar"]}</div><div class="en">{BRAND["name_en"]}</div>'
                f'</div></div>')
        st.caption(BRAND["tagline"])


def page_header(title: str, subtitle: str = "", kicker: str = ""):
    """ترويسة الصفحة. kicker: سطر صغير أعلى العنوان، مثل «MODULE 02 · PROCESSOR»."""
    k = f'<div class="mf-kicker">{kicker}</div>' if kicker else ""
    st.html(f'<div class="mf-header">{k}<h1>{title}</h1><p>{subtitle}</p></div>')


hero = page_header  # اسم قديم — الصفحات التي لم تُحدَّث بعد ما زالت تعمل


def section(num: str, title: str, caption: str = ""):
    """عنوان قسم مرقّم مثل «01  التوصية» مع خط سفلي."""
    st.html(f'<div class="mf-section"><span class="num">{num}</span><h3>{title}</h3></div>'
            + (f'<div class="mf-section-cap">{caption}</div>' if caption else ""))


def subhead(text: str):
    st.html(f'<div class="mf-subhead">{text}</div>')


def rec_card(label: str, title_html: str, body: str):
    """لوحة التوصية الرئيسية."""
    st.html(f'<div class="mf-rec"><div class="lbl">{label}</div><h4>{title_html}</h4><p>{body}</p></div>')


def pill(text: str, kind: str = "green") -> str:
    """يرجع HTML لشارة صغيرة. kind: green|earth|gray|red."""
    return f'<span class="mf-pill {kind}">{text}</span>'


def card(html_body: str):
    st.html(f'<div class="mf-card">{html_body}</div>')


def bar_with_band(values: dict, bands: dict, y_title: str, labels: dict = None, height: int = 300):
    """أعمدة لسلسلة واحدة مع نطاق ± (error bars). values/bands: {اسم: قيمة}. يرجع plotly figure."""
    import plotly.graph_objects as go

    keys = list(values)
    names = [labels.get(k, k) if labels else k for k in keys]
    c = BRAND["colors"]
    fig = go.Figure(go.Bar(
        x=names, y=[values[k] for k in keys],
        error_y=dict(type="data", array=[bands.get(k, 0) for k in keys],
                     color=c["ink2"], thickness=1.5, width=6),
        marker=dict(color=c["chart"], cornerradius=4),
        width=0.55,
        hovertemplate="%{x}: %{y:.1f} ± %{error_y.array:.1f}<extra></extra>",
    ))
    return style_fig(fig, y_title, height)


def style_fig(fig, y_title: str = "", height: int = 300):
    """تنسيق موحّد لكل رسومات plotly: محاور هادئة، شبكة خفيفة، أرقام بخط أحادي."""
    c = BRAND["colors"]
    axis = dict(linecolor=c["line"], tickcolor=c["line"], ticks="outside", ticklen=4,
                tickfont=dict(family="IBM Plex Mono, IBM Plex Sans Arabic", size=12, color=c["ink2"]))
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), bargap=0.35,
        paper_bgcolor=c["surface"], plot_bgcolor=c["surface"],
        font=dict(family="IBM Plex Sans Arabic, sans-serif", color=c["ink2"], size=13),
        hoverlabel=dict(bgcolor=c["ink"], font=dict(color="#fff", family="IBM Plex Mono, IBM Plex Sans Arabic")),
        showlegend=False,
    )
    fig.update_xaxes(**axis, showgrid=False)
    fig.update_yaxes(**axis, title=dict(text=y_title, font=dict(size=12, color=c["muted"])),
                     gridcolor=c["line2"], zeroline=True, zerolinecolor=c["line"])
    return fig


def show_warnings(items: list):
    """يعرض قائمة warnings.check() — كل عنصر (level, msg_ar)."""
    for level, msg in items:
        _LEVEL.get(level, st.info)(msg)

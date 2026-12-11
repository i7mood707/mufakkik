"""نقطة الدخول: streamlit run app.py"""
import streamlit as st

from views.style import BRAND, brand_sidebar, inject_css

st.set_page_config(page_title=BRAND["name_ar"], page_icon=":material/recycling:", layout="wide")
inject_css()
brand_sidebar()

# أيقونات Material بخط رفيع بدل الإيموجي — مظهر أكثر احترافية
pages = [
    st.Page("views/home.py", title="الرئيسية", icon=":material/home:", default=True),
    st.Page("views/owner.py", title="صاحب المخلفات", icon=":material/delete:"),
    st.Page("views/processor.py", title="المعالِج", icon=":material/factory:"),
    st.Page("views/market.py", title="السوق (تجريبي)", icon=":material/map:"),
    st.Page("views/lab.py", title="المختبر", icon=":material/science:"),
]
st.navigation(pages).run()

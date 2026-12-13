"""QuantMesh — Streamlit entry point.  Run: streamlit run app.py"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="QuantMesh", page_icon="📈", layout="wide", initial_sidebar_state="expanded")

from frontend.navigation import render_sidebar, render_page  # noqa: E402
from frontend.state import init_state  # noqa: E402

st.markdown("""
<style>
[data-testid="stSidebar"] { background-color: #16243B; }
[data-testid="stSidebar"] * { color: #E5EAF2 !important; }
[data-testid="stSidebar"] .stRadio label p { font-size: 0.96rem; }
[data-testid="stSidebar"] hr { border-color: #2C3E5C; }
.qm-card { background: #F5F7FA; border: 1px solid #E2E8F0; border-radius: 10px; padding: 14px 16px; }
.qm-card .label { font-size: 0.82rem; color: #5B6B82; }
.qm-card .value { font-size: 1.45rem; font-weight: 600; color: #1F2937; }
.qm-blue { background: #EAF1FB; } .qm-green { background: #E8F5F1; } .qm-amber { background: #FDF4E7; }
.qm-violet { background: #F1EDF8; }
.qm-pos { color: #16856B; font-weight: 600; } .qm-neg { color: #C24141; font-weight: 600; }
.qm-scale { display:flex; justify-content:space-between; font-size:0.82rem; color:#5B6B82; margin-top:-10px; }
</style>
""", unsafe_allow_html=True)

init_state()
page = render_sidebar()
render_page(page)

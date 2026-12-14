"""QuantMesh — Streamlit entry point.  Run: streamlit run app.py"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="QuantMesh", page_icon="📈", layout="wide", initial_sidebar_state="collapsed")
from frontend.planner import main

main()

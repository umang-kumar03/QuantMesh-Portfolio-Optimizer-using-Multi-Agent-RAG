"""Optional guest deployment with upload-only analysis and no account or journal store."""
import streamlit as st

from quantmesh.research_ui import render

st.set_page_config(page_title="QuantMesh | Research Demo", page_icon="◈", layout="wide")
st.title("QuantMesh")
render(upload_only=True)

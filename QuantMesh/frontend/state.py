"""Streamlit session-state helpers and cached loaders shared by pages."""
from __future__ import annotations

import uuid

import pandas as pd
import streamlit as st

from quantmesh.config import get_settings


def init_state() -> None:
    s = get_settings()
    defaults = {
        "nav": "Home",
        "result": None,
        "custom_stocks": [],
        "selected_stocks": list(s.raw["app"]["default_stocks"]),
        "session_id": "s" + uuid.uuid4().hex[:15],   # isolates uploaded documents per browser session
        "rag_questions": [],
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def result() -> dict | None:
    r = st.session_state.get("result")
    return r if r and r.get("status") == "completed" else None


def need_result(section: str) -> dict | None:
    r = st.session_state.get("result")
    if r is None:
        st.info(f"Run a portfolio analysis from **Portfolio Builder** to see {section}.")
        return None
    if r["status"] != "completed":
        st.error(f"The last analysis failed: {r.get('error')}")
        return None
    return r


@st.cache_data(show_spinner=False)
def read_metrics_csv(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_csv(path)


def metrics_file(name: str) -> pd.DataFrame | None:
    from quantmesh.ml.registry import load_artifact

    if not get_settings().is_demo and load_artifact() is None:
        return None
    p = get_settings().metrics_dir / name
    if not p.exists():
        return None
    return read_metrics_csv(str(p), p.stat().st_mtime)


def demo_banner() -> None:
    if get_settings().is_demo:
        st.warning("**OFFLINE DEMO MODE — SYNTHETIC DATA.** Prices, forecasts and backtests on this screen are "
                   "generated for demonstration and are not real market results. Restart in live mode "
                   "for genuine market results.", icon="⚠️")


def forecast_method(status: dict) -> str:
    eligibility = status.get("eligibility", {})
    if any(eligibility.get(group) for group in ("seen", "unseen")):
        return f"{status['model_name']} for eligible stocks and statistical fallback for the rest."
    return "Statistical fallback (shrunk historical mean). Each stock’s estimate is blended with a pooled mean."

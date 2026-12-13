"""Sidebar with exactly 11 sections and page dispatch."""
from __future__ import annotations

import streamlit as st

from quantmesh.config import get_settings

SECTIONS = ["Home", "Portfolio Builder", "Data & Features", "Market Analysis", "Model Performance",
            "Risk Analysis", "Portfolio Results", "Backtesting", "Financial RAG", "AI Agents", "About"]


def render_sidebar() -> str:
    with st.sidebar:
        st.markdown("## QuantMesh")
        st.caption("Portfolio Optimization & Financial Decision Intelligence")
        st.divider()
        page = st.radio("Navigation", SECTIONS, key="nav", label_visibility="collapsed")
        st.divider()
        s = get_settings()
        with st.expander("Data source", expanded=False):
            st.caption(f"Mode: **{'SYNTHETIC DEMO' if s.is_demo else 'Live — Yahoo Finance'}**")
        st.caption("Educational project · not investment advice")
    return page


def goto(page: str) -> None:
    """Use as a button on_click callback (runs before widgets are re-created)."""
    st.session_state["nav"] = page


def render_page(page: str) -> None:
    from frontend.pages import (
        about,
        agents,
        backtesting,
        builder,
        data_features,
        home,
        market,
        model_performance,
        rag,
        results,
        risk,
    )
    {
        "Home": home.render, "Portfolio Builder": builder.render, "Data & Features": data_features.render,
        "Market Analysis": market.render, "Model Performance": model_performance.render, "Risk Analysis": risk.render,
        "Portfolio Results": results.render, "Backtesting": backtesting.render, "Financial RAG": rag.render,
        "AI Agents": agents.render, "About": about.render,
    }[page]()

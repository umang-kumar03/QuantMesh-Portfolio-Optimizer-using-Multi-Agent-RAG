"""Small reusable UI pieces."""
from __future__ import annotations

import streamlit as st


def card(label: str, value: str, tone: str = "blue") -> None:
    st.markdown(f'<div class="qm-card qm-{tone}"><div class="label">{label}</div>'
                f'<div class="value">{value}</div></div>', unsafe_allow_html=True)


def cards(items: list[tuple[str, str]], tones=("blue", "green", "amber", "violet")) -> None:
    cols = st.columns(len(items))
    for i, (col, (label, value)) in enumerate(zip(cols, items)):
        with col:
            card(label, value, tones[i % len(tones)])


def header(title: str, subtitle: str | None = None) -> None:
    st.title(title)
    if subtitle:
        st.caption(subtitle)

from __future__ import annotations

import pandas as pd
import streamlit as st

from quantmesh.agents.workflow import AGENT_KIND, AGENTS


def render() -> None:
    st.title("AI Agents")
    st.caption("Genuine execution log of the LangGraph workflow for your last analysis.")
    st.code("User Input → Supervisor → Data Intelligence → Quantitative Analysis → Financial RAG (optional) → "
            "Portfolio Strategy → Recommendation", language=None)
    r = st.session_state.get("result")
    if r is None:
        st.info("No workflow has run in this session yet. Run an analysis from Portfolio Builder.")
        st.dataframe(pd.DataFrame({"Agent": AGENTS, "Type": [AGENT_KIND[a] for a in AGENTS], "Status": "Not run"}),
                     hide_index=True, width="stretch")
        return
    logs = r["logs"]
    status = {a: "Not run" for a in AGENTS}
    for row in logs.itertuples():
        status[row.Agent] = row.Status
    for a in AGENTS:
        icon = {"Completed": "✅", "Skipped": "⏭️", "Not run": "⚪"}.get(status[a], "❌")
        st.markdown(f"{icon} **{a}** — {status[a]}")
    st.divider()
    for row in logs.itertuples():
        with st.expander(f"{row.Agent} · {row.Status} · {row.Duration_Seconds:.2f}s"):
            st.markdown(f"**Type:** {AGENT_KIND.get(row.Agent, '-')}  \n**Task:** {row.Task}  \n"
                        f"**Started (UTC):** {row.Started_At}  \n**Data received:** {row.Input_Summary}  \n"
                        f"**Output:** {row.Output_Summary or '-'}")
            if row.Warnings:
                st.warning(row.Warnings)
            if row.Error:
                st.error(row.Error)
    st.caption("All numbers are produced by deterministic Python functions. The supervisor is a rule-based router; only "
               "the RAG agent may call an LLM, and only for wording answers from retrieved text.")

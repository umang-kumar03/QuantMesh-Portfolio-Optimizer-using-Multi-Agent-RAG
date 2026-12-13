from __future__ import annotations

import pandas as pd
import streamlit as st

from quantmesh.config import get_settings
from quantmesh.rag.documents import DocumentError
from quantmesh.rag.llm import llm_available

SUGGESTED = ["What are the major financial risks?", "Has company revenue increased?",
             "What is the company's debt position?", "What are the major management concerns?",
             "Summarize the company's financial performance.", "What risks should an investor consider?"]


@st.cache_resource(show_spinner=False)
def _finsight(session_id: str):
    from quantmesh.rag.finsight import FinSight
    return FinSight(session_id)


def render() -> None:
    st.title("Financial RAG — FinSight")
    st.caption("Optional document intelligence. Supplementary only: it never changes portfolio weights.")
    s = get_settings()
    st.markdown(f"**LLM:** {'configured (' + s.env.get('LLM_PROVIDER', '') + ')' if llm_available() else 'not configured — answers are extractive quotes with page citations'}")
    try:
        fs = _finsight(st.session_state["session_id"])
    except Exception as exc:
        st.error(f"FinSight could not start: {exc}. Install the optional RAG dependencies (requirements-rag.txt).")
        return
    if fs.embedder.is_fallback:
        st.warning("Sentence Transformers model unavailable — using the labelled lexical (hashed TF) embedding fallback.")
    else:
        st.caption(f"Embeddings: {fs.embedder.method}")

    files = st.file_uploader("Upload financial PDFs (annual reports, results, presentations)", type=["pdf"],
                             accept_multiple_files=True)
    if files and st.button("Process documents", type="primary"):
        for f in files:
            with st.spinner(f"Indexing {f.name}…"):
                try:
                    info = fs.ingest(f.getvalue(), f.name)
                    st.success(f"{info['file_name']}: {info['status']} ({info.get('pages', '-')} pages, "
                               f"{info.get('chunks', '-')} chunks)")
                    if info.get("suspicious_instruction_pages"):
                        st.warning(f"Pages {info['suspicious_instruction_pages']} contain instruction-like text; it is "
                                   "treated as untrusted data and never followed.")
                except DocumentError as exc:
                    st.error(f"{f.name}: {exc}")
    docs = fs.documents()
    if not docs:
        st.info("No documents in this session yet. To include document insights in a portfolio run, upload here and "
                "tick *Enable Financial Document Analysis (RAG)* on the Portfolio Builder.")
        return
    st.subheader("Documents in this session")
    st.dataframe(pd.DataFrame(docs), hide_index=True, width="stretch")

    st.subheader("Extracted financial information")
    if st.button("Extract revenue, profit, debt, cash flow and risk insights"):
        st.session_state["rag_insights"] = fs.extract_insights()
    for row in st.session_state.get("rag_insights", []):
        with st.expander(f"{row['Topic']} — pages {row['Pages']}"):
            st.write(row["Evidence"])
            if row["Figures_Mentioned"]:
                st.caption(f"Figures mentioned (verbatim): {row['Figures_Mentioned']}")

    st.subheader("Ask a question")
    q = st.selectbox("Suggested questions", [""] + SUGGESTED)
    question = st.text_input("Your question", value=q, max_chars=500)
    keep = st.checkbox("Also include this question in the next portfolio analysis report")
    if st.button("Ask", type="primary") and question.strip():
        ans = fs.ask(question)
        st.markdown(ans["answer"])
        if ans.get("note"):
            st.caption(ans["note"])
        with st.expander("Retrieved sources (page-level citations)"):
            st.dataframe(pd.DataFrame(ans["citations"]), hide_index=True, width="stretch")
        if keep and question not in st.session_state["rag_questions"]:
            st.session_state["rag_questions"].append(question)

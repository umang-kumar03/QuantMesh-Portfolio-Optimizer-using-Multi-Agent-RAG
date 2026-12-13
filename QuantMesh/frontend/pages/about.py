from __future__ import annotations

import streamlit as st

from quantmesh.config import get_settings
from quantmesh.features.engineering import FEATURE_DESCRIPTIONS
from quantmesh.ml.registry import model_status


def render() -> None:
    st.title("About QuantMesh")
    s = get_settings()
    st.markdown("""
**Objective.** Help an investor decide how to split a budget across chosen NSE stocks using data, validated machine
learning, risk models and mathematical optimisation — and be honest about uncertainty.

**Business problem.** Which stocks look attractive, how risky are they, how are they correlated, how much should go
into each, which strategy suits my risk tolerance, and how would it have done historically?

**Architecture.** Streamlit UI and FastAPI backend share one Python service layer (`quantmesh.services`). A LangGraph
workflow coordinates five agents. Data lives in SQLite (`Stock_Prices`, `Market_Index_Prices`, analysis tables).

**Technology.** Python, Pandas, NumPy, SQLite/SQL, SQLAlchemy, scikit-learn, XGBoost, LightGBM, SciPy, arch, yfinance,
Plotly, Matplotlib, Streamlit, FastAPI, Pydantic, LangGraph, Sentence Transformers, FAISS, PyMuPDF, ReportLab, Pytest.
""")
    st.subheader("Data and training universe")
    st.markdown(f"Yahoo Finance via yfinance (`auto_adjust=False`), 30 companies in 6 sectors, Nifty 50 (`^NSEI`) "
                f"benchmark, {s.raw['data']['start_date']} → {s.raw['data']['end_date']} (exclusive). Unseen holdouts: "
                f"{', '.join(s.unseen_stocks)}.")
    ms = model_status()
    st.markdown(f"**Current model artifact:** {ms.get('model_name', 'not trained')} "
                f"({ms.get('data_mode', '-')} data). Project statistics are only shown where verified.")
    st.subheader("Methodology")
    st.markdown("""
- **ML:** target = forward 20-trading-day return; chronological train / validation / seen test / unseen test with
  target-date purging; 5 models (Linear, Ridge, Random Forest, XGBoost, LightGBM) + 2 baselines (zero, historical mean);
  purged expanding-window CV tuning; selection on validation RMSE; frozen evaluation; deployment eligibility vs baselines.
- **Risk:** historical, EWMA (λ = 0.94), GARCH(1,1) with fallback, correlation, Ledoit-Wolf covariance, beta, historical
  VaR/CVaR (95/99%), maximum drawdown.
- **Optimisation:** SciPy SLSQP, long-only, fully invested, per-stock cap; Equal Weight, Minimum Variance, Mean-Variance
  (λ from the slider), Maximum Sharpe, Risk Parity; all in 20-day units.
- **Backtesting:** walk-forward, 20-day rebalancing, next-session execution, costs and slippage, Nifty 50 benchmark.
- **Agents:** LangGraph state graph with a rule-based supervisor and deterministic tool nodes.
- **RAG:** PyMuPDF → page-scoped chunks → embeddings → FAISS → cited answers (LLM optional).
""")
    with st.expander("Feature definitions"):
        for k, v in FEATURE_DESCRIPTIONS.items():
            st.markdown(f"- **{k}:** {v}")
    st.subheader("Limitations")
    st.markdown("""
- 20-day return forecasts are noisy; low or negative R² is expected and the app falls back to statistics when the model
  does not beat baselines.
- Unseen-stock generalisation is evaluated on only six companies.
- Backtests suffer survivorship bias and depend on cost assumptions; Nifty 50 is a price index.
- Yahoo Finance data can contain gaps or revisions; Streamlit Community Cloud storage is ephemeral.
""")
    st.warning("Educational project. Not investment advice, not a live trading service, and no guarantee of returns.")
    st.divider()
    st.markdown("**Developer:** Umang Kumar · M.Sc. Mathematics · Indian Institute of Technology Delhi")

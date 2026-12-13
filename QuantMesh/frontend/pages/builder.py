"""Portfolio Builder — the main user interface."""
from __future__ import annotations

import streamlit as st

from frontend.formatting import inr
from frontend.navigation import goto
from frontend.state import demo_banner, forecast_method
from quantmesh.config import get_settings
from quantmesh.data.collector import validate_ticker
from quantmesh.ml.registry import model_status
from quantmesh.optimization.optimizer import check_feasibility
from quantmesh.optimization.risk_profile import risk_profile
from quantmesh.services.analysis import run_analysis
from quantmesh.services.steps import AnalysisRequest, RequestValidationError
from quantmesh.utils.symbols import InvalidTickerError, normalize_symbol

PERIODS = {"1 Year": 1, "3 Years": 3, "5 Years": 5}


def _label(symbol: str) -> str:
    meta = get_settings().universe().get(symbol)
    base = symbol.replace(".NS", "")
    return f"{base} — {meta['name']}" if meta else f"{base} (custom)"


def _add_stock() -> None:
    raw = st.session_state.get("custom_symbol", "")
    try:
        sym = normalize_symbol(raw)
    except InvalidTickerError as exc:
        st.session_state["add_msg"] = ("error", str(exc))
        return
    ok, msg, sym = validate_ticker(sym)
    if not ok:
        st.session_state["add_msg"] = ("error", msg)
        return
    if sym not in st.session_state["custom_stocks"] and sym not in get_settings().universe():
        st.session_state["custom_stocks"].append(sym)
    if sym not in st.session_state["stock_select"]:
        st.session_state["stock_select"] = st.session_state["stock_select"] + [sym]
    st.session_state["add_msg"] = ("success", f"Added {sym}. {msg}")
    st.session_state["custom_symbol"] = ""


def render() -> None:
    demo_banner()
    s = get_settings()
    st.title("Portfolio Builder")
    st.caption(f"Forecast method · {forecast_method(model_status())}")

    amount = st.number_input("Investment Amount (₹)", min_value=1000, max_value=10_000_000_000,
                             value=int(s.raw["app"]["default_investment"]), step=10000, format="%d")
    st.caption(f"= {inr(amount)}")

    options = list(s.universe()) + [c for c in st.session_state["custom_stocks"] if c not in s.universe()]
    st.session_state.setdefault("stock_select", list(s.raw["app"]["default_stocks"]))
    selected = st.multiselect("Select Stocks", options, key="stock_select", format_func=_label,
                              max_selections=int(s.raw["app"]["max_stocks"]))
    c1, c2 = st.columns([4, 1])
    with c1:
        st.text_input("Search or enter NSE stock symbol", key="custom_symbol", placeholder="e.g. TITAN or ASIANPAINT.NS",
                      label_visibility="collapsed")
    with c2:
        st.button("Add Stock", on_click=_add_stock, width="stretch")
    if "add_msg" in st.session_state:
        kind, msg = st.session_state.pop("add_msg")
        (st.success if kind == "success" else st.error)(msg)

    period_label = st.selectbox("Historical Data Period", list(PERIODS), index=2)
    st.divider()

    # ---- Risk tolerance slider (mandatory) -------------------------------------------------------
    risk = st.slider("Risk Tolerance", min_value=0, max_value=100,
                     value=int(s.raw["app"]["default_risk_tolerance"]), step=1, format="%d%%")
    st.markdown('<div class="qm-scale"><span>Conservative</span><span>Moderate</span><span>Aggressive</span></div>',
                unsafe_allow_html=True)
    prof = risk_profile(risk)
    a, b, c = st.columns(3)
    a.metric("Risk Tolerance", f"{risk}%")
    b.metric("Current Risk Profile", prof.name)
    c.metric("Risk aversion λ", f"{prof.risk_aversion:.2f}")
    st.info(f"**{prof.name}:** {prof.priority}  \nMean-variance objective used: maximise w'μ − {prof.risk_aversion:.2f}·w'Σw "
            "(20-day units). The strategy-recommendation weights also shift with this score.")
    st.caption("The risk tolerance percentage is a user preference score, not the probability of losing money. "
               "Profile thresholds (0–30, 31–70, 71–100) are application design choices, not standard classifications.")
    st.divider()

    # ---- Max allocation slider (mandatory) -------------------------------------------------------
    cap = st.slider("Maximum Allocation per Stock (%)", min_value=10, max_value=100,
                    value=int(s.raw["app"]["default_max_allocation"]), step=5, format="%d%%")
    st.markdown(f"Maximum investment in one company: **{inr(amount * cap / 100)}**")
    feasible, msg = check_feasibility(len(selected), cap) if selected else (False, "Select at least two stocks.")
    if not feasible:
        st.warning(msg)
    st.divider()

    st.markdown("**Prediction Horizon:** 20 Trading Days (fixed — the model is trained on this target)  \n"
                "**ML Model Selection:** Automatic  \n**Risk Estimation:** Automatic (GARCH → EWMA → historical)  \n"
                "**Portfolio Strategies:** Compare All")
    st.divider()
    rag_on = st.checkbox("Enable Financial Document Analysis (RAG)", value=False)
    if rag_on:
        st.caption("Upload PDFs and ask questions on the **Financial RAG** page; documents indexed in this session are "
                   "analysed during the run. RAG never changes portfolio weights.")
    bt_on = st.checkbox("Enable Historical Backtesting", value=True)
    st.divider()

    st.subheader("Investment Summary")
    summary = {
        "Investment Amount": inr(amount), "Selected Stocks": str(len(selected)), "Historical Period": period_label,
        "Risk Tolerance": f"{risk}%", "Risk Profile": prof.name, "Maximum Allocation": f"{cap}%",
        "Forecast Horizon": "20 Trading Days", "Financial RAG": "Enabled" if rag_on else "Disabled",
        "Backtesting": "Enabled" if bt_on else "Disabled",
    }
    st.table({"Setting": list(summary), "Value": list(summary.values())})

    can_run = feasible and len(selected) >= 2
    if st.button("Run Portfolio Analysis", type="primary", width="stretch", disabled=not can_run):
        req = AnalysisRequest(investment_amount=float(amount), stocks=list(selected), period_years=PERIODS[period_label],
                              risk_tolerance=int(risk), max_allocation=float(cap), enable_rag=rag_on,
                              enable_backtest=bt_on, session_id=st.session_state["session_id"],
                              rag_questions=list(st.session_state.get("rag_questions", [])))
        with st.status("Running the QuantMesh agent workflow…", expanded=True) as status:
            st.write("Supervisor → Data Intelligence → Quantitative Analysis → "
                     + ("Financial RAG → " if rag_on else "") + "Portfolio Strategy")
            try:
                result = run_analysis(req)
            except RequestValidationError as exc:
                status.update(label="Invalid input", state="error")
                st.error(str(exc))
                return
            st.session_state["result"] = result
            if result["status"] == "completed":
                status.update(label="Analysis complete", state="complete")
            else:
                status.update(label="Analysis failed", state="error")
        if result["status"] == "completed":
            p = result["portfolio"]
            st.success(f"Recommended strategy: **{p['recommended']}**. {p['explanation']}")
            for w in (result["data"]["warnings"] + result["quant"]["warnings"] + p["warnings"]):
                st.warning(w)
            st.button("View Portfolio Results", type="primary", on_click=goto, args=("Portfolio Results",))
        else:
            st.error(result["error"])
            st.caption("See the AI Agents page for the execution log.")

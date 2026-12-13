from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend import charts
from frontend.components import cards
from frontend.navigation import goto
from frontend.state import demo_banner, metrics_file
from quantmesh.config import get_settings
from quantmesh.database import db
from quantmesh.ml.registry import model_status


def render() -> None:
    demo_banner()
    st.title("QuantMesh")
    st.markdown("##### AI-Powered Portfolio Optimization and Financial Decision Intelligence")
    cards([("Historical Companies", "30"), ("Study Period", "5 Years"), ("ML Models", "5"),
           ("Investment Strategies", "5")])
    st.caption("These cards describe the configured project scope. Actual data and model availability are shown below.")

    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("What QuantMesh does")
        st.markdown(
            "An investor has a budget and a list of stocks but does not know how much to put in each. QuantMesh "
            "collects market data, cleans it, engineers 20 financial features, forecasts 20-day returns with a "
            "validated ML model (or a documented statistical fallback), measures risk, optimises five portfolio "
            "strategies under your constraints, backtests them, and recommends one according to your risk tolerance. "
            "Optional FinSight reads annual reports and answers questions with page citations.")
        st.markdown("**Workflow:** Data → SQL → Cleaning → Features → Forecast → Risk → Optimisation → "
                    "Backtest → Recommendation → Report")
    with right:
        st.subheader("System status")
        s = get_settings()
        ms = model_status()
        db.initialize_database()
        counts = db.query_df("SELECT COUNT(DISTINCT Stock) AS stocks, COUNT(*) AS rows, MAX(Date) AS latest, "
                             "GROUP_CONCAT(DISTINCT Source) AS sources FROM Stock_Prices")
        r = counts.iloc[0]
        st.markdown(f"**Data source:** {'SYNTHETIC DEMO' if s.is_demo else 'Yahoo Finance (yfinance)'}")
        st.markdown(f"**Local data:** {int(r['stocks'] or 0)} stocks, {int(r['rows'] or 0):,} price rows, "
                    f"latest {r['latest'] or '—'}")
        if ms["trained"]:
            el = ms["eligibility"]
            st.success(f"Model: {ms['model_name']} ({ms['model_version']}), trained on **{ms['data_mode']}** data. "
                       f"Eligible — seen: {'yes' if el['seen'] else 'no'}, unseen: {'yes' if el['unseen'] else 'no'}.")
        else:
            st.warning("Model not trained yet. Forecasts use the documented statistical fallback until "
                       "`scripts/train_models.py` is run on real data.")

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Nifty 50 trend")
        mk = db.load_index_prices(s.benchmark)
        if len(mk):
            st.plotly_chart(charts.line(mk.set_index("Date")[["Close"]].rename(columns={"Close": "Nifty 50"}),
                                        None, "Index level", 320), width="stretch")
        else:
            st.info("No benchmark data downloaded yet.")
    with c2:
        st.subheader("Model comparison (validation RMSE)")
        comp = metrics_file("Model_Comparison.csv")
        if comp is not None:
            tuned = pd.concat([comp[comp["Stage"] == "tuned"], comp[comp["Key"].isin(["zero_return", "historical_mean"])]])
            st.plotly_chart(charts.bar(tuned["Model"], tuned["Val_RMSE"], None, "RMSE", height=320),
                            width="stretch")
        else:
            st.info("No model metrics yet — they appear after training. No placeholder numbers are shown.")
    st.button("Start Portfolio Analysis", type="primary", on_click=goto, args=("Portfolio Builder",))

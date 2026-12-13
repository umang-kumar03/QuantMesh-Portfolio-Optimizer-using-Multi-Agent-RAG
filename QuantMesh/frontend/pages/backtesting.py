from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend import charts
from frontend.formatting import inr, num, pct
from frontend.state import demo_banner, need_result
from quantmesh.risk.metrics import drawdown_series


def render() -> None:
    demo_banner()
    st.title("Backtesting")
    r = need_result("backtesting")
    if r is None:
        return
    bt = r["portfolio"].get("backtest")
    if bt is None:
        st.info("Backtesting was disabled or could not run for this analysis. " + " ".join(r["portfolio"]["warnings"]))
        return
    a = bt["assumptions"]
    st.markdown(f"**Backtest period:** {bt['period'][0]} → {bt['period'][1]} · rebalance every {a['rebalance_every_days']} "
                f"trading days · costs {a['transaction_cost_bps']} bps + slippage {a['slippage_bps']} bps · "
                f"execution: {a['execution']}")
    vals = bt["values"]
    picks = st.multiselect("Strategies", list(vals.columns), default=list(vals.columns))
    if not picks:
        return
    st.plotly_chart(charts.line(vals[picks], "Portfolio value (₹)", "₹", 420), width="stretch")
    st.plotly_chart(charts.line(vals[picks].apply(drawdown_series), "Drawdown", "", 320).update_yaxes(tickformat=".0%"),
                    width="stretch")
    window = st.radio("Metrics window", ["full", "selection", "evaluation"], horizontal=True,
                      help="selection = decision dates before the cutoff (used in the recommendation score); "
                           "evaluation = on/after the cutoff (not used for selection).")
    m = bt["metrics"][(bt["metrics"]["Window"] == window) & bt["metrics"]["Strategy"].isin(picks)]
    if m.empty:
        st.info(f"No data in the '{window}' window for this period.")
    else:
        st.dataframe(pd.DataFrame({
            "Strategy": m["Strategy"], "Start": m["Start"].astype(str), "End": m["End"].astype(str),
            "Total return": m["Total_Return"].map(pct), "CAGR": m["CAGR"].map(pct),
            "Ann. volatility": m["Annual_Volatility"].map(pct), "Sharpe": m["Sharpe"].map(lambda v: num(v, 2)),
            "Sortino": m["Sortino"].map(lambda v: num(v, 2)), "Max drawdown": m["Max_Drawdown"].map(pct),
            "VaR95 1D": m["VaR_95"].map(pct), "CVaR95 1D": m["CVaR_95"].map(pct),
            "Costs": m["Transaction_Costs"].map(lambda v: inr(v) if pd.notna(v) else "-"),
            "Avg turnover": m["Avg_Turnover_Per_Rebalance"].map(pct), "Final value": m["Final_Value"].map(inr),
            "vs Nifty": m.get("Excess_Return_vs_Nifty", pd.Series(index=m.index, dtype=float)).map(pct)}),
            width="stretch", hide_index=True)
        st.plotly_chart(charts.scatter(m, "Annual_Volatility", "CAGR", "Strategy", "Risk-return of strategies",
                                       "Annualised volatility", "CAGR"), width="stretch")
    w = bt["weights"]
    if len(w):
        s = st.selectbox("Allocation history for", [x for x in picks if x in w["Strategy"].unique()] or w["Strategy"].unique())
        hist = w[w["Strategy"] == s].pivot(index="Date", columns="Stock", values="Weight")
        st.plotly_chart(charts.line(hist, f"Historical target weights — {s}", "weight").update_yaxes(tickformat=".0%"),
                        width="stretch")
    with st.expander("Rebalance log (expected-return source per decision date)"):
        st.dataframe(bt["rebalances"], width="stretch", hide_index=True)
    st.markdown("**Assumptions and limitations**")
    st.markdown(
        f"- Expected returns: {a['expected_returns']} (model cutoff: {a['model_cutoff'] or 'no eligible model'}).\n"
        f"- Risk model inside the backtest: {a['risk_model']}.\n"
        "- Fractional shares; no taxes, dividends are reflected through adjusted prices.\n"
        f"- {a['survivorship_bias']}\n"
        "- Nifty 50 is a price index (dividends excluded), which slightly understates the benchmark.\n"
        "- Past performance does not predict future results; no strategy is guaranteed to beat Nifty 50.")

from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend import charts
from frontend.components import cards
from frontend.formatting import inr, num, pct
from frontend.state import demo_banner, need_result
from quantmesh.reports.exports import build_pdf_report, csv_exports


@st.cache_data(show_spinner=False, max_entries=3)
def _pdf(analysis_id: str, _result: dict) -> bytes:
    return build_pdf_report(_result)


def render() -> None:
    demo_banner()
    st.title("Portfolio Results")
    r = need_result("portfolio results")
    if r is None:
        return
    p, req = r["portfolio"], r["request"]
    methods = r["quant"]["predictions"]["Method"].unique()
    st.info("**Forecast method** · " + " · ".join(methods))
    rec = p["recommended"]
    feasible = [k for k, v in p["strategies"].items() if v["success"]]
    strat = st.selectbox("Strategy to inspect", feasible, index=feasible.index(rec),
                         format_func=lambda x: f"{x} (recommended)" if x == rec else x)
    stt = p["strategies"][strat]["stats"]
    st.markdown(f"### {'Recommended: ' if strat == rec else ''}{strat}")
    if strat == rec:
        st.info(p["explanation"])
    cards([("Investment", inr(req["investment_amount"])), ("Expected 20-day return", pct(stt["Expected_Return_20D"])),
           ("Est. 20-day volatility", pct(stt["Volatility_20D"])), ("Sharpe (20-day)", num(stt["Sharpe_20D"], 2))])
    st.write("")
    cards([("VaR 95% (1D)", pct(stt.get("VaR_95_1D"))), ("CVaR 95% (1D)", pct(stt.get("CVaR_95_1D"))),
           ("Risk tolerance", f"{req['risk_tolerance']}% · {p['profile']['name']}"),
           ("Max allocation", f"{req['max_allocation']:.0f}%")])
    st.write("")
    a = p["allocations"][strat]
    c1, c2 = st.columns([1, 1.4])
    c1.plotly_chart(charts.donut(a["Stock"], a["Target_Weight"], "Target allocation"), width="stretch")
    with c2:
        st.markdown("**Stock-wise allocation**")
        st.dataframe(pd.DataFrame({
            "Stock": a["Stock"].str.replace(".NS", ""), "Weight": a["Target_Weight"].map(pct),
            "Investment Amount": a["Target_Amount"].map(inr), "Ref. price (unadj.)": a["Reference_Price"].map(lambda v: f"₹{v:,.2f}"),
            "Price date": a["Price_Date"].astype(str),
            "Estimated Shares": a["Shares"], "Executed amount": a["Invested_Amount"].map(inr),
            "Executed weight": a["Executed_Weight"].map(pct)}), width="stretch", hide_index=True)
        st.markdown(f"**Remaining cash after whole-share rounding:** {inr(p['remaining_cash'][strat], 2)}")
        st.caption("Target weights come from the optimiser; executable allocations round down to whole shares at the "
                   "latest available unadjusted close, then top up greedily without breaching the cap.")
    st.subheader("All five strategies")
    c = p["comparison"]
    show = pd.DataFrame({
        "Strategy": c["Strategy"], "Feasible": c["Feasible"],
        "Exp. return 20D": c.get("Expected_Return_20D").map(pct), "Volatility 20D": c.get("Volatility_20D").map(pct),
        "Sharpe 20D": c.get("Sharpe_20D").map(lambda v: num(v, 2)), "VaR95 1D": c.get("VaR_95_1D").map(pct),
        "CVaR95 1D": c.get("CVaR_95_1D").map(pct), "CVaR95 20D": c.get("CVaR_95_20D").map(pct),
        "Max weight": c.get("Max_Weight").map(pct), "Effective N": c.get("Effective_N").map(lambda v: num(v, 1)),
        "Backtest Sharpe (selection)": c.get("Backtest_Sharpe_Selection", pd.Series(index=c.index, dtype=float)).map(lambda v: num(v, 2)),
        "Score": c.get("Score").map(lambda v: num(v, 3))})
    st.dataframe(show, width="stretch", hide_index=True)
    with st.expander("How the recommendation score works"):
        st.markdown("Each metric is min-max scaled across feasible strategies (higher = better after orientation) and "
                    "combined with weights that depend on your risk tolerance:")
        st.dataframe(pd.DataFrame({"Component": list(p["score_weights"]), "Weight": [f"{v:.0%}" for v in p["score_weights"].values()]}),
                     hide_index=True)
        st.caption("Backtest Sharpe uses only decision dates before the selection cutoff, so later backtest results "
                   "remain out-of-sample evidence. No LLM is involved in choosing weights or strategies.")
    wt = pd.DataFrame({k: v["weights"] for k, v in p["strategies"].items() if v["success"]}).T
    st.plotly_chart(charts.heatmap(wt, "Weights by strategy", ".0%", diverging=False).update_yaxes(
        ticktext=list(wt.index), tickvals=list(range(len(wt)))), width="stretch")

    st.subheader("Downloads")
    cols = st.columns(4)
    with cols[0]:
        st.download_button("PDF report", _pdf(r["analysis_id"], r), f"QuantMesh_Report_{r['analysis_id']}.pdf",
                           "application/pdf", type="primary")
    for i, (name, data) in enumerate(csv_exports(r).items()):
        with cols[(i + 1) % 4]:
            st.download_button(name, data, name, "text/csv")
    st.caption("Forecasts are estimates, not guaranteed returns. Educational decision support only.")

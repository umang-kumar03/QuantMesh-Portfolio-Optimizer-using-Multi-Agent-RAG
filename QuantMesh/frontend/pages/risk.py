from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from frontend import charts
from frontend.formatting import num, pct
from frontend.state import demo_banner, need_result


def render() -> None:
    demo_banner()
    st.title("Risk Analysis")
    r = need_result("risk analysis")
    if r is None:
        return
    q, p = r["quant"], r["portfolio"]
    rt = q["risk_table"]
    t1, t2, t3 = st.tabs(["Historical risk", "Forecast risk", "Your risk preference"])
    with t1:
        st.markdown("Measured on realised daily returns over the last 252 trading days (drawdown: full window).")
        st.dataframe(pd.DataFrame({
            "Stock": rt["Stock"], "Hist. vol (ann.)": rt["Hist_Vol_Annual"].map(pct), "Beta vs Nifty": rt["Beta"].map(num),
            "VaR 95% (1D)": rt["VaR_95"].map(pct), "VaR 99% (1D)": rt["VaR_99"].map(pct),
            "CVaR 95% (1D)": rt["CVaR_95"].map(pct), "CVaR 99% (1D)": rt["CVaR_99"].map(pct),
            "Max drawdown": rt["Max_Drawdown"].map(pct)}), width="stretch", hide_index=True)
        st.caption("Sign convention: VaR and CVaR are positive loss fractions. VaR 95% = 2.1% means the worst 5% of days "
                   "lost at least 2.1%; CVaR 95% is the average loss on those days.")
        c1, c2 = st.columns(2)
        c1.plotly_chart(charts.bar(rt["Stock"], rt["Beta"], "Beta vs Nifty 50"), width="stretch")
        c2.plotly_chart(charts.bar(rt["Stock"], -rt["Max_Drawdown"], "Maximum drawdown (loss)", "loss"), width="stretch")
    with t2:
        st.markdown("Forward-looking volatility used in optimisation: GARCH(1,1) 20-day forecast when it converges and is "
                    "stationary, otherwise EWMA (λ = 0.94), otherwise historical.")
        st.dataframe(pd.DataFrame({
            "Stock": rt["Stock"], "EWMA vol (ann.)": rt["EWMA_Vol_Annual"].map(pct),
            "GARCH vol (ann.)": rt["GARCH_Vol_Annual"].map(pct), "Used in optimisation": rt["Forecast_Vol_Annual"].map(pct),
            "Method": rt["Vol_Method"]}), width="stretch", hide_index=True)
        comp = rt.melt(id_vars="Stock", value_vars=["Hist_Vol_Annual", "EWMA_Vol_Annual", "GARCH_Vol_Annual"])
        st.plotly_chart(charts.grouped_bar(comp.pivot(index="Stock", columns="variable", values="value").reset_index(),
                                           "Stock", ["Hist_Vol_Annual", "EWMA_Vol_Annual", "GARCH_Vol_Annual"],
                                           "Annualised volatility estimates"), width="stretch")
        info = q["cov_info"]
        st.markdown(f"**Covariance:** {info['construction']} · shrinkage method `{info['method']}` "
                    f"(intensity {info['shrinkage']:.3f}) · PSD before repair: {info['psd_before_repair']} · "
                    f"condition number {info['condition_number']:.1f}")
        c1, c2 = st.columns(2)
        c1.plotly_chart(charts.heatmap(q["correlation"], "Correlation (shrunk)"), width="stretch")
        c2.plotly_chart(charts.heatmap(q["sigma_20d"] * 1e4, "20-day covariance (×10⁻⁴)", ".1f", diverging=False),
                        width="stretch")
        rec = p["recommended"]
        stt = p["strategies"][rec]["stats"]
        st.subheader(f"Portfolio risk — {rec}")
        a, b, c, d = st.columns(4)
        a.metric("20-day volatility", pct(stt["Volatility_20D"]))
        b.metric("Annualised volatility", pct(stt["Volatility_Annualized"]))
        c.metric("VaR 95% (1D)", pct(stt.get("VaR_95_1D")))
        d.metric("CVaR 95% (1D)", pct(stt.get("CVaR_95_1D")))
        rc = pd.Series(stt["Risk_Contributions"])
        st.plotly_chart(charts.bar(rc.index, rc.values, "Risk contribution by stock (share of portfolio variance)"),
                        width="stretch")
    with t3:
        prof = p["profile"]
        a, b, c = st.columns(3)
        a.metric("Risk tolerance", f"{prof['score']}%")
        b.metric("Profile", prof["name"])
        c.metric("Risk aversion λ", f"{prof['risk_aversion']:.2f}")
        st.markdown(prof["priority"])
        s_grid = np.arange(0, 101, 5)
        from quantmesh.optimization.risk_profile import risk_aversion
        st.plotly_chart(charts.line(pd.DataFrame({"λ(s)": [risk_aversion(x) for x in s_grid]}, index=s_grid),
                                    "Risk aversion mapping λ(s) = λmax·(λmin/λmax)^(s/100)", "λ"),
                        width="stretch")
        st.caption("User risk preference is a choice, not a measurement of market risk; it changes the optimiser's "
                   "trade-off and the recommendation weights.")

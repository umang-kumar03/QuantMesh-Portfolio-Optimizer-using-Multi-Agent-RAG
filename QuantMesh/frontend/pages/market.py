from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from frontend import charts
from frontend.state import demo_banner, need_result


def render() -> None:
    demo_banner()
    st.title("Market Analysis")
    r = need_result("market analysis")
    if r is None:
        return
    d = r["data"]
    cl = d["cleaned"]
    stocks = d["stocks"]
    chosen = st.multiselect("Filter stocks", stocks, default=stocks, format_func=lambda x: x.replace(".NS", ""))
    if not chosen:
        st.info("Select at least one stock.")
        return
    prices = cl.pivot(index="Date", columns="Stock", values="Adj_Close")[chosen].sort_index()
    rets = prices.pct_change(fill_method=None)
    mk = d["market"].set_index("Date")["Close"].sort_index()

    c1, c2 = st.columns(2)
    c1.plotly_chart(charts.line(prices, "Adjusted close prices", "₹"), width="stretch")
    norm = prices / prices.bfill().iloc[0] * 100
    norm["Nifty 50"] = (mk / mk.loc[mk.index >= prices.index[0]].iloc[0] * 100).reindex(norm.index)
    c2.plotly_chart(charts.line(norm, "Normalised performance vs Nifty 50 (start = 100)"), width="stretch")

    c3, c4 = st.columns(2)
    c3.plotly_chart(charts.line(mk.to_frame("Nifty 50"), "Nifty 50 index"), width="stretch")
    c4.plotly_chart(charts.histogram({s: rets[s].dropna() for s in chosen}, "Daily return distribution", "Daily return"),
                    width="stretch")

    ann_ret = (1 + rets.mean()) ** 252 - 1
    ann_vol = rets.std() * np.sqrt(252)
    rr = pd.DataFrame({"Stock": ann_ret.index, "Return": ann_ret.values, "Volatility": ann_vol.values})
    c5, c6 = st.columns(2)
    c5.plotly_chart(charts.scatter(rr, "Volatility", "Return", "Stock", "Risk-return (annualised, full window)",
                                   "Volatility", "Return"), width="stretch")
    c6.plotly_chart(charts.heatmap(rets.corr(), "Correlation of daily returns"), width="stretch")

    sector = cl[cl["Stock"].isin(chosen)].copy()
    sector["Ret"] = sector.groupby("Stock")["Adj_Close"].pct_change()
    sec = sector.groupby("Sector")["Ret"].agg(lambda x: (1 + x.mean()) ** 252 - 1).reset_index()
    c7, c8 = st.columns(2)
    c7.plotly_chart(charts.bar(sec["Sector"], sec["Ret"], "Sector comparison (annualised mean return)", signed=True),
                    width="stretch")
    vol = cl.pivot(index="Date", columns="Stock", values="Volume")[chosen].rolling(20).mean()
    c8.plotly_chart(charts.line(vol, "Trading volume (20-day average)", "Shares"), width="stretch")
    st.caption("Descriptive statistics over the selected window. They are not used as model training features.")

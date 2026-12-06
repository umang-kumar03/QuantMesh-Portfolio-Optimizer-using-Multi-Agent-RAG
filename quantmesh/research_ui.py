"""Authenticated research dashboard extending the existing QuantMesh workspace."""
import os
from functools import partial
from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from quantmesh.data import read_csv
from quantmesh.document_research import document_passages, retrieve_passages
from quantmesh.experiments import bootstrap_mean, evaluate, pca, risk_contributions, simulated_portfolios
from quantmesh.exports import download as render_download
from quantmesh.http import ServiceError
from quantmesh.llm import LLMConfig, generate_grounded
from quantmesh.optimization import STRATEGIES, allocate, estimates, frontier
from quantmesh.reports import safe_csv
from quantmesh.yahoo import YahooClient

download = partial(render_download, session_only=True)

PAGES = ("Overview", "Market Data", "Optimization", "Efficient Frontier", "Risk Analytics",
         "Backtesting", "Multi-Agent Research", "Reports", "Methodology")


def _wealth_chart(run):
    width, height = 920, 400
    chart = Image.new("RGB", (width, height), "#0f172a")
    drawing = ImageDraw.Draw(chart)
    values = run.equity
    minimum, maximum = float(values.min().min()), float(values.max().max())
    extent = max(maximum - minimum, 1e-8)
    left, top, right, bottom = 75, 50, width - 40, height - 55
    drawing.text((left, 18), "Holdout wealth (initial value = 1)", fill="white", font_size=22)
    for fraction in (0., .25, .5, .75, 1.):
        y = bottom - (bottom - top) * fraction
        drawing.line((left, y, right, y), fill="#475569")
        drawing.text((10, y - 8), f"{minimum + fraction * extent:.3f}", fill="white", font_size=14)
    for index, (name, color) in enumerate(zip(values, ("#2dd4bf", "#a5b4fc", "#fbbf24"))):
        points = [(left + number * (right - left) / (len(values) - 1),
                   bottom - (value - minimum) / extent * (bottom - top))
                  for number, value in enumerate(values[name])]
        drawing.line(points, fill=color, width=3)
        drawing.text((left + index * 145, height - 26), name, fill=color, font_size=15)
    output = BytesIO()
    chart.save(output, "PNG")
    return output.getvalue()


def _report(strategy, allocation, run, chart):
    output = BytesIO()
    document = canvas.Canvas(output)
    document.setTitle("QuantMesh research report")
    document.drawString(55, 790, f"QuantMesh | {strategy}")
    document.drawString(55, 766, f"Holdout: {run.returns.index[0].date()} to {run.returns.index[-1].date()}")
    document.drawString(55, 742, "Historical educational research. No investment advice or trade execution.")
    for index, (metric, value) in enumerate(run.metrics["Optimized"].items()):
        document.drawString(55, 710 - index * 23, f"{metric}: {value:.5g}" if pd.notna(value) else f"{metric}: unavailable")
    document.showPage()
    document.drawString(55, 790, "Initial target allocation and holdout wealth")
    for index, (asset, weight) in enumerate(allocation.weights.items()):
        document.drawString(55, 760 - 14 * index, f"{asset[:48]}: {weight:.2%}")
    document.drawImage(ImageReader(BytesIO(chart)), 55, 45, width=485, height=210)
    document.save()
    return output.getvalue()


def _documents(training, allocation, run, cost, shrinkage, *, upload_only):
    st.subheader("Research agent")
    if "research_document_passages" in st.session_state and st.button("Clear document research"):
        st.session_state.pop("research_document_passages", None)
        st.session_state.pop("research_document_result", None)
        st.session_state["research_upload_version"] = st.session_state.get("research_upload_version", 0) + 1
    upload_key = f"research-document-upload-{st.session_state.get('research_upload_version', 0)}"
    uploaded = st.file_uploader("Research PDF or text", type=["pdf", "txt"], key=upload_key)
    if uploaded:
        try:
            st.session_state["research_document_passages"] = document_passages(
                uploaded.name, uploaded.getvalue())
        except ValueError as exc:
            st.session_state.pop("research_document_passages", None)
            st.session_state.pop("research_document_result", None)
            st.error(str(exc))
    if "research_document_passages" in st.session_state:
        st.text(f"Indexed document: {st.session_state['research_document_passages'][0].source}")
    with st.form("research-document-question"):
        entry = st.text_input("Question about the methodology", max_chars=1000)
        if st.form_submit_button("Search sources"):
            st.session_state.pop("research_document_result", None)
            if entry.strip():
                passages = st.session_state.get("research_document_passages", [])
                st.session_state["research_document_result"] = (entry.strip(), retrieve_passages(entry, passages))
    if "research_document_result" in st.session_state:
        question, results = st.session_state["research_document_result"]
        if not results:
            st.info("No relevant passage found in the available sources.")
        for item, score in results:
            page = f", page {item.page}" if item.page else ""
            st.text(f"{item.source}{page} · cosine {score:.2f}")
            st.text(item.text)
        if results and not upload_only:
            consent = st.checkbox("Send the question and selected excerpts to the configured AI provider")
            if st.button("Generate cited interpretation", disabled=not consent):
                sources = {f"D{number}": {"title": f"{entry.source} (page {entry.page})"
                                          if entry.page else entry.source, "text": entry.text}
                           for number, (entry, _) in enumerate(results, 1)}
                config = LLMConfig(os.environ.get("QUANTMESH_LLM_PROVIDER", "openai"),
                                   os.environ.get("QUANTMESH_LLM_MODEL", ""),
                                   os.environ.get("QUANTMESH_LLM_API_KEY", ""))
                generated = generate_grounded(
                    question, sources, config,
                    os.environ.get("QUANTMESH_CACHE_DB", ".quantmesh/market.sqlite3"))
                st.caption(generated["warning"])
                for claim in generated["claims"]:
                    st.text(sources[claim["source_id"]]["title"])
                    st.text(f"Excerpt: {claim['quote']}")
                    st.text(f"Interpretation: {claim['explanation']}")
    st.subheader("Risk agent")
    st.dataframe(risk_contributions(training, allocation.weights, shrinkage))
    st.subheader("Optimization agent")
    st.write(f"{allocation.solver} · {allocation.status}")
    st.dataframe(allocation.weights)
    st.subheader("Execution agent")
    st.caption("Simulation only. No orders are sent.")
    trade_costs = run.trades[["Turnover"]].assign(**{"Estimated cost fraction": run.trades["Turnover"] * cost / 10000})
    st.dataframe(trade_costs)
    download(st.container(), "Download simulated rebalances", safe_csv(run.trades), "rebalances.csv", "text/csv")


def render(*, upload_only=False):
    page = st.sidebar.radio("Research pages", PAGES)
    st.header(page)
    st.caption("Educational research only. Historical results do not predict future outcomes.")
    if page == "Methodology":
        st.write("252 trading sessions per year. Fit allocations using training returns only. "
                 "Estimate out-of-sample performance on subsequent daily returns.")
        st.latex(r"mathbb{E}[r_p]=w^	opmu,qquad sigma_p=sqrt{w^	opSigma w}")
        st.write("Long-only weights sum to one. Costs apply to initial funding and each "
                 "subsequent rebalance based on half the absolute weight change.")
        st.write("Document retrieval uses local TF-IDF vectors and FAISS cosine search. "
                 "Reported passages are extracts from named sources.")
        st.write("Developed by Umang Kumar · MSc Mathematics, IIT Delhi.")
        return
    source = "Upload CSV" if upload_only else st.sidebar.radio("Research data", ("Upload CSV", "Yahoo Finance"))
    try:
        if source == "Upload CSV":
            uploaded = st.sidebar.file_uploader("Daily adjusted price CSV", type=["csv"])
            if not uploaded:
                st.info("Upload Date followed by adjusted price columns.")
                return
            prices = read_csv(uploaded.getvalue())
        else:
            with st.sidebar.form("research-yahoo"):
                symbols = st.text_input("Tickers", "SPY,QQQ,GLD")
                dates = st.date_input("Trading date range", (pd.Timestamp("2021-01-01"), pd.Timestamp("2024-12-31")))
                submitted = st.form_submit_button("Load history")
            if submitted and len(dates) == 2:
                st.session_state.pop("research_market", None)
                client = YahooClient(os.environ.get("QUANTMESH_CACHE_DB", ".quantmesh/market.sqlite3"))
                st.session_state["research_market"] = client.load(symbols.split(","), *dates, fallback=False)
            if "research_market" not in st.session_state:
                st.info("Load a Yahoo Finance dataset to continue.")
                return
            prices = st.session_state["research_market"].prices
        assets = st.sidebar.multiselect("Assets", list(prices), default=list(prices))
        if len(assets) < 2:
            st.info("Select at least two assets.")
            return
        prices = prices[assets]
        if page == "Backtesting":
            dates = st.date_input("Backtest date range", (prices.index[0], prices.index[-1]),
                                  min_value=prices.index[0], max_value=prices.index[-1])
            if len(dates) != 2:
                return
            prices = prices.loc[str(dates[0]):str(dates[1])]
        returns = prices.pct_change(fill_method=None).iloc[1:]
        training = returns.iloc[:int(.7 * len(returns))]
        strategy = st.sidebar.selectbox("Allocation strategy", STRATEGIES, index=1)
        cap_minimum = 1 / len(assets)
        cap = st.sidebar.slider("Weight cap", cap_minimum, 1., max(.6, cap_minimum), .01,
                                key=f"research-cap-{len(assets)}")
        shrinkage = st.sidebar.slider("Diagonal shrinkage", 0., 1., .1)
        cost = st.sidebar.number_input("Transaction cost (bps)", 0, 100, 10)
        capital = st.sidebar.number_input("Initial capital ($)", 100, 100000000, 100000)
        aversion = st.sidebar.number_input("Risk aversion", .01, 100., 3.)
        constrained = st.sidebar.checkbox("Set minimum expected return")
        target = st.sidebar.number_input("Minimum expected annual return (%)", -100., 100., 0.) / 100 if constrained else None
        options = dict(cap=cap, shrinkage=shrinkage, risk_aversion=aversion, target=target)
        if page == "Market Data":
            st.plotly_chart(px.line(prices / prices.iloc[0], labels={"value": "Indexed price"}))
            st.dataframe(returns.describe())
            st.plotly_chart(px.imshow(returns.corr(), zmin=-1, zmax=1))
            return
        if page == "Efficient Frontier":
            curve = frontier(training, cap=cap, shrinkage=shrinkage)
            frame = pd.DataFrame([(point.annual_volatility, point.annual_return) for point in curve],
                                 columns=["Annual volatility", "Expected annual return"])
            chart = px.line(frame, x="Annual volatility", y="Expected annual return", markers=True)
            for name in ("Minimum variance", "Maximum Sharpe", "Equal weight"):
                try:
                    point = allocate(training, name, cap=cap, shrinkage=shrinkage)
                except (ValueError, ServiceError) as exc:
                    st.info(f"{name}: {exc}")
                    continue
                chart.add_scatter(x=[point.annual_volatility], y=[point.annual_return], mode="markers", name=name)
            means, cov = estimates(training, shrinkage)
            chart.add_scatter(x=cov.diagonal() ** .5, y=means, text=assets, mode="markers+text", name="Assets")
            st.plotly_chart(chart)
            selected = st.selectbox("Inspect frontier allocation", range(1, len(curve) + 1))
            st.dataframe(curve[selected - 1].weights)
            return
        if page == "Optimization" and st.checkbox("Allow short positions"):
            options["leverage"] = st.slider("Maximum gross leverage", 1., 3., 1.5, .05)
        allocation = allocate(training, strategy, **options)
        if page == "Optimization":
            st.write(f"{allocation.solver} · {allocation.status}")
            st.dataframe(allocation.weights.to_frame().assign(**{"Allocation ($)": capital * allocation.weights}))
            download(st.container(), "Download weights", safe_csv(allocation.weights.to_frame()), "weights.csv", "text/csv")
            return
        frequency = st.selectbox("Rebalance frequency", ["None", "Monthly", "Quarterly"]) if page == "Backtesting" else "None"
        turnover_limit = None
        if frequency != "None" and st.checkbox("Limit one-way turnover"):
            turnover_limit = st.slider("Maximum turnover", 0., 1., .5)
        run = evaluate(prices, strategy, frequency=frequency, cost_bps=cost,
                       turnover_limit=turnover_limit, **options)
        if page in {"Overview", "Backtesting"}:
            st.plotly_chart(px.line(run.equity * capital, labels={"value": "Portfolio value ($)"}))
            st.dataframe(run.metrics)
        if page == "Backtesting":
            drawdowns = run.equity / run.equity.cummax() - 1
            st.plotly_chart(px.line(drawdowns, labels={"value": "Drawdown"}))
            st.dataframe(run.trades)
        if page == "Risk Analytics":
            st.dataframe(run.metrics)
            st.dataframe(risk_contributions(training, allocation.weights, shrinkage))
            alert = st.slider("Flag drawdown below (%)", 5, 75, 20)
            if run.metrics.loc["Max drawdown", "Optimized"] < -alert / 100:
                st.warning("Historical drawdown exceeded the selected alert threshold.")
            st.write(f"Weight concentration (HHI): {(allocation.weights**2).sum():.3f}")
            daily = run.returns["Optimized"]
            rolling = daily.rolling(21)
            volatility = rolling.std() * 252 ** .5
            sharpe = (rolling.mean() * 252 - .03) / volatility.where(volatility > 1e-12)
            st.line_chart(pd.DataFrame({"21-session annualized volatility": volatility}))
            st.line_chart(pd.DataFrame({"21-session annualized Sharpe": sharpe}))
            shock = st.slider("Selected asset shock (%)", -50, 50, -10) / 100
            asset = st.selectbox("Shocked asset", assets)
            st.write(f"Static portfolio scenario: {shock * allocation.weights[asset]:.2%}")
            stress_dates = st.date_input("Historical stress interval",
                                         (daily.index[0], daily.index[-1]),
                                         min_value=daily.index[0], max_value=daily.index[-1])
            if len(stress_dates) == 2:
                stress = run.returns.loc[str(stress_dates[0]):str(stress_dates[1])]
                if not stress.empty:
                    st.dataframe(((1 + stress).prod() - 1).rename("Stress interval return"))
            st.bar_chart(pca(training))
            st.plotly_chart(px.scatter(simulated_portfolios(training, shrinkage=shrinkage),
                                     x="Volatility", y="Expected return"))
            interval = bootstrap_mean(daily, block=min(20, len(daily)))
            st.write(f"Moving-block bootstrap annualized arithmetic return: {interval[0]:.2%} to {interval[1]:.2%}")
        if page == "Multi-Agent Research":
            st.caption("Research retrieval is extractive. Risk, allocation and execution use deterministic calculations.")
            _documents(training, allocation, run, cost, shrinkage, upload_only=upload_only)
        if page == "Reports":
            st.dataframe(run.metrics)
            chart = _wealth_chart(run)
            download(st.container(), "Download wealth chart", chart, "wealth.png", "image/png")
            download(st.container(), "Download weights", safe_csv(allocation.weights.to_frame()), "weights.csv", "text/csv")
            download(st.container(), "Download metrics", safe_csv(run.metrics), "risk-metrics.csv", "text/csv")
            download(st.container(), "Download portfolio PDF", _report(strategy, allocation, run, chart), "research.pdf", "application/pdf")
    except (ValueError, ServiceError) as exc:
        st.error(str(exc))

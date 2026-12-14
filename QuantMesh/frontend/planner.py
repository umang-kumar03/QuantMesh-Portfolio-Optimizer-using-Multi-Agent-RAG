"""Single-page, session-local Streamlit portfolio planner."""

import re
from dataclasses import asdict
from html import escape
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
import streamlit as st

from frontend.formatting import inr, short
from quantmesh.config import get_settings
from quantmesh.data.uploads import UNADJUSTED, aligned_upload, period_label
from quantmesh.optimization.risk_profile import risk_profile
from quantmesh.services.steps import AnalysisRequest, validate_request
from quantmesh.utils.symbols import normalize_symbol

NAMES = {"RELIANCE.NS": "Reliance", "TCS.NS": "TCS", "INFY.NS": "Infosys", "HDFCBANK.NS": "HDFC Bank", "ITC.NS": "ITC"}
COLORS = [
    "#137833",
    "#37b432",
    "#96cf29",
    "#203d79",
    "#307ad4",
    "#10a694",
    "#8d60cb",
    "#f4ad30",
    "#bd4765",
    "#506770",
    "#4e9086",
    "#745138",
    "#5391a4",
    "#9b4083",
    "#415626",
    "#c3ccda",
]


def label(t):
    return NAMES.get(t, short(t))


def amount(text):
    text = text.strip().removeprefix("₹").strip()
    if not re.fullmatch(r"(?:\d+|\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?", text):
        raise ValueError("Enter a positive investment amount in rupees.")
    return float(text.replace(",", ""))


def format_amount():
    try:
        value = amount(st.session_state.amount)
        if value <= 1e10:
            st.session_state.amount = inr(value, 2 if value % 1 else 0)[1:]
    except ValueError:
        pass


def clear_uploads(group):
    # A new native widget resets the browser file list and server-side value together.
    st.session_state[group] += 1


def upload_files(group, title, extensions):
    generation = st.session_state.setdefault(group, 0)
    files = st.file_uploader(title, type=extensions, accept_multiple_files=True, key=f"{group}_{generation}")
    if len(files) > 1:
        st.button("Clear All", key=f"clear_{group}", type="tertiary", on_click=clear_uploads, args=(group,))
    return files


def historical_period(column, stocks, files):
    title = "Historical Data Period"
    state = st.session_state
    if not files:
        state.pop("upload_span", None)
        options = [1, 2, 3, 5]
        years = column.selectbox(
            title,
            options,
            index=options.index(state.get("yahoo_years", 5)),
            key="manual_period",
            format_func=lambda y: f"{y} Year" + ("s" if y > 1 else ""),
        )
        state.yahoo_years = years
        return years

    # Keep only date metadata between reruns. File IDs change even for same-name replacements.
    identity = (tuple(stocks), tuple(f.file_id for f in files))
    if state.get("upload_span", {}).get("id") != identity:
        preview = []
        try:
            raw, market, omitted = aligned_upload([(f.name, f.getvalue()) for f in files], stocks, preview)
            first, last = raw.Date.min(), raw.Date.max()
            source = (
                "Nifty 50 from upload"
                if not market.empty
                else "Nifty 50 fetched separately from Yahoo Finance on calculation"
            )
            caption = f"{first:%d %b %Y} – {last:%d %b %Y} · {raw.Date.nunique()} shared dates · {source}"
            if omitted:
                caption += f" · {omitted} unshared dates excluded"
            state.upload_span = {
                "id": identity,
                "label": period_label(first, last),
                "caption": caption,
                "last": last,
                "unadjusted": "Adj_Close" not in raw,
            }
        except ValueError as exc:
            state.upload_span = {"id": identity, "error": str(exc)}
        except Exception:  # noqa: BLE001 - malformed Excel archives can raise library-specific errors
            state.upload_span = {"id": identity, "error": "Cannot read market files. Check CSV or XLSX format."}
        state.upload_span["preview"] = preview
    span = state.upload_span
    if "error" in span:
        column.selectbox(title, ["Check uploaded data"], disabled=True)
        st.error(span["error"])
        return None
    column.selectbox(title, [span["label"] + " (Auto-detected)"], disabled=True)
    column.caption(span["caption"])
    return state.get("yahoo_years", 5)  # Only the automatic data branch uses this preset.


def builder():
    with st.container(key="builder", border=True, gap="small"):
        st.html('<div class="buildtitle"><span>☷</span> Portfolio Builder</div>')
        a, b, c = st.columns([1, 1.13, 1], gap="large")
        a.text_input("Investment Amount (₹)", "10,00,000", key="amount", on_change=format_amount, max_chars=22)
        stocks = b.multiselect(
            "Select Stocks (up to 15)",
            list(get_settings().universe()),
            default=AnalysisRequest().stocks,
            format_func=label,
            max_selections=15,
            accept_new_options=True,
            placeholder="Search or enter an NSE ticker",
        )
        period_column = c
        a, b, c = st.columns([1, 1.13, 1], gap="large")
        risk = a.slider(
            "Risk Tolerance",
            0,
            100,
            50,
            format="%d%%",
            help="Higher tolerance reduces risk aversion. This is a preference, not a loss probability.",
        )
        a.html(f'<div class="scale">Conservative <b>{risk_profile(risk).name}</b> Aggressive</div>')
        cap = b.slider(
            "Maximum Stock Allocation", 10, 100, 30, format="%d%%", help="The stock caps must add up to at least 100%."
        )
        with c:
            pdfs = upload_files("reports_upload", "Upload Financial Report (Optional)", ["pdf"])
        reports = []
        if pdfs and stocks:
            for file in pdfs:
                st.text(file.name)
                cols = st.columns(4)
                key = file.file_id
                ticker = cols[0].selectbox("Company", stocks, index=None, key="stock" + key, format_func=label)
                date = cols[1].date_input("Period ending", None, key="date" + key)
                kind = cols[2].selectbox("Period", ["Year", "Quarter"], key="kind" + key)
                scope = cols[3].selectbox("Statements", ["Consolidated", "Standalone"], key="scope" + key)
                reports.append((ticker, date, kind, scope, file.name, file))
        period_box = period_column.container()
        with st.expander(
            "Market dataset · Automatic (Yahoo Finance) or upload CSV / Excel", key="market_section", on_change="rerun"
        ):
            st.caption(
                "Leave empty for automatic prices. Upload real historical data only. Include Date, Open, High, Low, Close and Volume. Use Stock, Symbol, Ticker or an exact ticker filename. Include Adj Close when available. Ambiguous dates use day first. Optional ^NSEI rows supply benchmark OHLC. Otherwise Yahoo supplies Nifty 50."
            )
            files = upload_files("market_upload", "Market files", ["csv", "xlsx"])
            years = historical_period(period_box, stocks, files)
            if files:
                span = st.session_state.upload_span
                if span["preview"]:
                    st.dataframe(pd.DataFrame(span["preview"]), hide_index=True, height="content")
                for item in span["preview"]:
                    if "Ignored" in item["Status"]:
                        st.caption(item["File"] + " · " + item["Status"])
        if files and years is not None:
            last = span["last"]
            stale = (pd.Timestamp.today() - last).days > 10
            basis = "Unadjusted" if span["unadjusted"] else "Adjusted"
            note = f"{basis} prices · Last shared trading date {last:%d %b %Y}"
            if stale:
                st.warning(note + " · Outdated data (over 10 days old). Historical analysis only.")
            else:
                st.caption(note)
            if span["unadjusted"]:
                st.warning(UNADJUSTED)
        click = st.columns([1, 1.25, 1])[1].button(
            "Calculate Portfolio", disabled=years is None, type="primary", icon=":material/calculate:", width="stretch"
        )
    signature = (
        st.session_state.amount,
        tuple(stocks),
        years,
        risk,
        cap,
        tuple(f.file_id for f in files + pdfs),
        tuple(r[:4] for r in reports),
    )
    changed = st.session_state.get("signature") != signature
    if (changed or click) and st.session_state.pop("analysis", None) is not None:
        st.session_state.outdated = True
    if not click and st.session_state.get("outdated"):
        st.info("Previous results are outdated. Select Calculate Portfolio to update them.")
    if click:
        try:
            req = AnalysisRequest(amount(st.session_state.amount), stocks, years, risk, cap, bool(pdfs))
            validate_request(req)
            if any(not t or not d for t, d, *_ in reports):
                raise ValueError("Associate each report with a company and period end.")
            if sum(f.size for f in files + pdfs) > 60_000_000:
                raise ValueError("Keep combined uploads under 60 MB.")
            inputs = {
                "files": [(f.name, f.getvalue()) for f in files],
                "reports": [(normalize_symbol(t), d, k, s, n, f.getvalue()) for t, d, k, s, n, f in reports],
            }
        except ValueError as exc:
            st.error("Input validation · " + str(exc))
            return
        with st.spinner("Checking prices, estimating risk and testing strategies…"):
            from quantmesh.agents.workflow import run_workflow

            result = run_workflow(req, uuid4().hex[:12], inputs)
            if result.get("fatal_error"):
                st.error(result["fatal_error"])
                return
            result.pop("inputs", None)
            result.update(request=asdict(req), data_mode="uploaded" if files else "live")
            st.session_state.update(analysis=result, signature=signature, outdated=False)
    return st.session_state.get("analysis")


def row(name, w, cost, ret, vol, color):
    level = "Low" if vol < 0.2 else "Moderate" if vol < 0.3 else "High"
    return f'<tr><td><i style="background:{color}"></i>{escape(name)}</td><td>{w:.2%}</td><td>{inr(round(cost, 2), 2)}</td><td class="estimate">{ret:.2%}</td><td>{vol:.1%}</td><td><span class="{level}">{level}</span></td></tr>'


def allocation(r):
    p, q, req = r["portfolio"], r["quant"], r["request"]
    name = p["recommended"]
    table = p["allocations"][name].set_index("Stock")
    w = table.Executed_Weight
    mu = q["predictions"].set_index("Stock").Expected_Return_20D.loc[w.index]
    sigma = q["sigma_20d"].loc[w.index, w.index]
    ret = w @ mu
    vol = np.sqrt(w @ sigma @ w * 252 / 20)
    budget = req["investment_amount"]
    cash = max(0, p["remaining_cash"][name])
    history = (
        period_label(r["data"]["cleaned"].Date.min(), r["data"]["cleaned"].Date.max())
        if r["data_mode"] == "uploaded"
        else f"{req['period_years']}Y"
    )
    st.html(
        f"""<div class="success"><strong>✓ &nbsp; Portfolio Recommendation</strong><span>{len(w)} stocks · {history} history · {p["profile"]["name"]} ({req["risk_tolerance"]}%)</span></div>"""
    )
    rows = legend = arcs = ""
    acc = 0
    for i, t in enumerate(list(w.index) + (["Cash"] if cash > 0.0001 else [])):
        color = COLORS[i] if t != "Cash" else COLORS[-1]
        weight = w.get(t, cash / budget)
        rows += row(
            label(t),
            weight,
            weight * budget,
            mu.get(t, 0),
            np.sqrt(sigma.loc[t, t] * 252 / 20) if t != "Cash" else 0,
            color,
        )
        legend += f'<div><i style="background:{color}"></i>{escape(label(t))} · {weight:.2%}</div>'
        arcs += f"{color} {acc:.6%} {acc + weight:.6%},"
        acc += weight
    rows += row("Portfolio", 1, budget, ret, vol, "transparent")
    left, right = st.columns([0.9, 1.65])
    left.html(
        f'<div class="chart"><div class="pie" style="background:conic-gradient({arcs[:-1]})"><div>{inr(budget, 2 if budget % 1 else 0)}<small>Budget</small></div></div><div class="legend">{legend}</div></div>'
    )
    right.html(
        f'<div class="scroll"><table class="weights"><thead><tr><th>Stock</th><th>Allocation</th><th>Amount (₹)</th><th>Estimated return<br>20 trading days</th><th>Volatility<br>annualized</th><th>Risk level</th></tr></thead><tbody>{rows}</tbody></table></div>'
    )
    mode = "Market + financial reports" if name.startswith("Fundamental") else "Market only"
    market = r["data"]["market"].sort_values("Date")
    if r["data_mode"] != "uploaded":
        market = market[market.Date >= pd.Timestamp(r["data"]["end"]) - pd.DateOffset(years=req["period_years"])]
    realized = market.Close.iloc[-1] / market.Close.iloc[0] - 1
    st.html(f"""<div class="summary"><strong>Market Analysis Summary</strong><div><b>{escape(name)}</b> · {mode}<br>
    Estimated 20-day return {ret:.2%} · Annualized volatility {vol:.1%} · Largest stock weight {w.max():.2%}<br>
    Nifty 50 realized price return {realized:.2%} ({market.Date.iloc[0].date()} to {market.Date.iloc[-1].date()}).</div></div>""")
    st.caption(
        f"{', '.join(r['data']['data_sources'])} · Nifty 50 from {market.Source.iloc[0]} · {len(market)} aligned dates · Prices through {r['data']['latest_date']} · "
        + ", ".join(q["predictions"].Method.unique())
        + ". No trained ML model beat zero return on validation RMSE."
    )
    for warning in r["data"]["warnings"] + p["warnings"]:
        if warning != UNADJUSTED and not warning.startswith("Outdated prices"):
            st.warning(warning)


def details(r):
    p, q, rag = r["portfolio"], r["quant"], r.get("rag")
    if rag:
        st.subheader("Financial Analysis Summary")
        st.caption(
            f"{sum(x['Health'] is not None for x in rag.get('scores', {}).values())} of {len(r['request']['stocks'])} companies scored. Unscored target weights stay fixed."
        )
        for warning in rag.get("warnings", []):
            st.warning(warning)
        if rag.get("scores"):
            features = pd.DataFrame.from_dict(rag["scores"], orient="index")
            features.insert(0, "Company", [get_settings().universe()[x]["name"] for x in features.index])
            st.dataframe(features)
        st.write(rag.get("decision", rag.get("error", "Market weights retained.")))
        st.caption(
            "Current decision only. Health is an experimental mean of available 0–100 components. Growth and margins are fractions, amounts are INR. Missing values are unavailable. Targets below precede share rounding."
        )
        if rag.get("comparison"):
            st.dataframe(pd.DataFrame(rag["comparison"]).round(4), hide_index=True)
        with st.expander("Financial Report Evidence"):
            for risk in rag.get("risks", []):
                st.text(risk)
            if rag.get("evidence"):
                st.dataframe(pd.DataFrame(rag["evidence"]), hide_index=True)
            st.caption(
                "Reliability = component coverage × min(1, current fields / 6). Only comparable scored issuers may move. Verify sources independently."
            )
    with st.expander("Whole shares and residual cash"):
        st.dataframe(p["allocations"][p["recommended"]], hide_index=True)
        st.write("Cash remaining", inr(round(p["remaining_cash"][p["recommended"]], 2), 2))
        st.caption("Amounts use unadjusted closing prices. Cash earns zero. Display percentages are rounded.")
    with st.expander("Detailed Risk Analysis"):
        st.caption(
            "Annualized volatility below 20% is low, 20% to below 30% moderate, otherwise high. These illustrative bands are independent of risk preference. Risk statistics use fractions."
        )
        for key in ("risk_table", "correlation", "sigma_20d"):
            st.write({"risk_table": "Stock risk", "correlation": "Correlation", "sigma_20d": "20-day covariance"}[key])
            st.dataframe(q[key])
    with st.expander("Strategy Comparison"):
        st.write(p["explanation"])
        st.caption(
            "Classical scores determine the starting portfolio. Any report adjustment follows selection. Return, volatility and weight columns use fractions."
        )
        st.dataframe(p["comparison"], hide_index=True)
    with st.expander("Historical Backtesting and Benchmark Comparison"):
        st.caption(
            "Market-only strategies. Next-session execution with costs. No point-in-time report history, so the fundamental adjustment has no historical validation."
        )
        if p["backtest"] is not None:
            bt = p["backtest"]
            st.line_chart(bt["values"])
            st.dataframe(bt["metrics"], hide_index=True)
        else:
            st.warning("Historical results unavailable.")
    from quantmesh.reports.exports import DISCLAIMER, build_pdf_report

    a, b = st.columns(2)
    export = p["allocations"][p["recommended"]].copy()
    export.loc[len(export), ["Stock", "Executed_Weight", "Invested_Amount"]] = [
        "Cash",
        p["remaining_cash"][p["recommended"]] / r["request"]["investment_amount"],
        p["remaining_cash"][p["recommended"]],
    ]
    a.download_button("Allocation CSV", export.to_csv(index=False), "allocation.csv", "text/csv", on_click="ignore")
    b.download_button(
        "Complete analysis PDF", lambda: build_pdf_report(r), "quantmesh.pdf", "application/pdf", on_click="ignore"
    )
    st.caption(DISCLAIMER)


def main():
    st.html(Path(__file__).with_name("planner.html"))
    r = builder()
    if r:
        with st.container(key="recommend", border=True):
            allocation(r)
            details(r)

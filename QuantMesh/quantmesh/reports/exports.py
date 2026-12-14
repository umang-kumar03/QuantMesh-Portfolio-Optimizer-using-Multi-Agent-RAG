"""CSV exports and the downloadable PDF report (ReportLab + Matplotlib charts)."""
from __future__ import annotations

import io
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,  # noqa: E402
                                TableStyle)

NAVY = colors.HexColor("#16243B")
BLUE = colors.HexColor("#3269B5")
GREY = colors.HexColor("#F5F7FA")
BORDER = colors.HexColor("#E2E8F0")

DISCLAIMER = ("Educational decision-support output. Forecasts and backtests are estimates based on historical data "
              "and statistical models; they are not guarantees of future returns and not investment advice.")


def csv_exports(result: dict) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    q, p = result.get("quant") or {}, result.get("portfolio") or {}
    if q:
        out["stock_predictions.csv"] = q["predictions"].to_csv(index=False).encode()
        out["risk_analysis.csv"] = q["risk_table"].to_csv(index=False).encode()
    if p:
        rec = p["recommended"]
        out["portfolio_allocation.csv"] = p["allocations"][rec].to_csv(index=False).encode()
        out["strategy_comparison.csv"] = p["comparison"].to_csv(index=False).encode()
        if p.get("backtest") is not None:
            out["backtest_results.csv"] = p["backtest"]["metrics"].to_csv(index=False).encode()
            out["backtest_equity_curves.csv"] = p["backtest"]["values"].to_csv().encode()
    return out


def _fmt(v, kind: str = "num") -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "-"
    if kind == "pct":
        return f"{v * 100:.2f}%"
    if kind == "inr":
        return f"Rs {v:,.0f}"
    if kind == "int":
        return f"{int(v):,}"
    return f"{v:.4f}" if isinstance(v, float) else str(v)


def _table(df: pd.DataFrame, col_widths=None) -> Table:
    data = [list(df.columns)] + df.astype(str).values.tolist()
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GREY]), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def _fig_to_image(fig, width_cm: float = 16) -> Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth, img.drawHeight = width_cm * cm, width_cm * cm * ratio
    return img


def build_pdf_report(result: dict) -> bytes:
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=NAVY, fontSize=18)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=NAVY, fontSize=12.5, spaceBefore=10)
    body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=colors.HexColor("#555555"))
    req, d, q, p = result["request"], result.get("data") or {}, result.get("quant") or {}, result.get("portfolio") or {}
    story = [Paragraph("QuantMesh Portfolio Analysis Report", h1),
             Paragraph(f"Analysis ID {result['analysis_id']} &middot; generated {datetime.now():%Y-%m-%d %H:%M} &middot; "
                       f"data mode: <b>{result['data_mode']}</b>", small)]
    if result["data_mode"] not in ("live","uploaded"):
        story.append(Paragraph("<b>SYNTHETIC DEMO DATA — figures below are not real market results.</b>", body))
    story.append(Spacer(1, 6))

    story.append(Paragraph("1. Investment configuration", h2))
    history = (f"{d['start']} to {d['latest_date']} (auto-detected)"
               if result["data_mode"] == "uploaded" else f"{req['period_years']} years")
    cfg = pd.DataFrame([
        ["Investment amount", _fmt(req["investment_amount"], "inr")], ["Selected stocks", Paragraph(", ".join(req["stocks"]).replace("&","&amp;"),small)],
        ["Historical period", history], ["Risk tolerance", f"{req['risk_tolerance']}%"],
        ["Risk profile", p.get("profile", {}).get("name", "-")],
        ["Risk aversion (lambda)", _fmt(p.get("profile", {}).get("risk_aversion"))],
        ["Max allocation per stock", f"{req['max_allocation']}%"], ["Forecast horizon", "20 trading days"],
        ["Financial RAG", "Enabled" if req["enable_rag"] else "Disabled"],
        ["Backtesting", "Enabled" if req["enable_backtest"] else "Disabled"]], columns=["Setting", "Value"])
    story.append(_table(cfg, [5 * cm, 11 * cm]))

    if result["data_mode"] == "uploaded":
        from xml.sax.saxutils import escape
        for warning in d["warnings"]:
            story.append(Paragraph(escape(warning), body))
    if d:
        story.append(Paragraph("2-3. Companies and data quality", h2))
        qd = d["quality"]
        story.append(Paragraph(
            f"Data window {d['start']} to {d['end']} (exclusive), latest market date {d['latest_date']}. "
            f"Raw rows {qd['raw_records']:,}; cleaned {qd['cleaned_records']:,}; duplicates {qd['duplicate_records']}; "
            f"invalid {qd['invalid_records']}; flagged extreme returns {qd['flagged_extreme_returns']}. "
            f"Benchmark matched {d['benchmark_match']['matched_rows']:,} of {d['benchmark_match']['total_rows']:,} rows.", body))
        if d["excluded"]:
            story.append(Paragraph(f"Excluded: {', '.join(d['excluded'])}", body))
    if q:
        story.append(Paragraph("4-5. Expected 20-day returns and model information", h2))
        pr = q["predictions"]
        story.append(_table(pd.DataFrame({"Stock": pr["Stock"], "Expected 20D": pr["Expected_Return_20D"].map(lambda v: _fmt(v, "pct")),
                                          "Method": pr["Method"], "Status": pr["Seen_Status"]})))
        ai = q.get("artifact_info")
        story.append(Paragraph("Model: " + (f"{ai['model_name']} {ai['model_version']} (status {ai['status']}, trained on {ai['data_mode']} data)"
                                            if ai else "no trained model artifact; documented statistical fallback used."), small))
        story.append(Paragraph("6. Risk analysis", h2))
        rt = q["risk_table"]
        story.append(_table(pd.DataFrame({
            "Stock": rt["Stock"], "Hist vol": rt["Hist_Vol_Annual"].map(lambda v: _fmt(v, "pct")),
            "EWMA vol": rt["EWMA_Vol_Annual"].map(lambda v: _fmt(v, "pct")),
            "GARCH vol": rt["GARCH_Vol_Annual"].map(lambda v: _fmt(v, "pct")), "Beta": rt["Beta"].map(lambda v: f"{v:.2f}"),
            "VaR95 1D": rt["VaR_95"].map(lambda v: _fmt(v, "pct")), "CVaR95 1D": rt["CVaR_95"].map(lambda v: _fmt(v, "pct")),
            "Max DD": rt["Max_Drawdown"].map(lambda v: _fmt(v, "pct"))})))
        story.append(Paragraph("VaR/CVaR are positive loss fractions of one-day historical returns.", small))
    if p:
        story.append(PageBreak())
        story.append(Paragraph("7. Strategy comparison", h2))
        c = p["comparison"]
        story.append(_table(pd.DataFrame({
            "Strategy": c["Strategy"], "Feasible": c["Feasible"],
            "Exp. 20D": c.get("Expected_Return_20D", pd.Series()).map(lambda v: _fmt(v, "pct")),
            "Vol 20D": c.get("Volatility_20D", pd.Series()).map(lambda v: _fmt(v, "pct")),
            "Sharpe 20D": c.get("Sharpe_20D", pd.Series()).map(lambda v: _fmt(v)),
            "CVaR95 20D": c.get("CVaR_95_20D", pd.Series()).map(lambda v: _fmt(v, "pct")),
            "Score": c.get("Score", pd.Series()).map(lambda v: _fmt(v))})))
        story.append(Paragraph("8. Recommended strategy: " + p["recommended"], h2))
        story.append(Paragraph(p["explanation"], body))
        story.append(Paragraph("9-10. Stock-wise allocation and estimated shares", h2))
        a = p["allocations"][p["recommended"]]
        story.append(_table(pd.DataFrame({
            "Stock": a["Stock"], "Weight": a["Target_Weight"].map(lambda v: _fmt(v, "pct")),
            "Amount": a["Target_Amount"].map(lambda v: _fmt(v, "inr")), "Ref. price": a["Reference_Price"].map(lambda v: f"{v:,.2f}"),
            "Shares": a["Shares"].map(lambda v: _fmt(v, "int")), "Invested": a["Invested_Amount"].map(lambda v: _fmt(v, "inr"))})))
        story.append(Paragraph(f"Remaining cash after whole-share rounding: {_fmt(p['remaining_cash'][p['recommended']], 'inr')}. "
                               "Reference prices are the latest available unadjusted closes.", small))
        fig, ax = plt.subplots(figsize=(4.5, 3.2))
        ax.pie(a["Target_Weight"], labels=a["Stock"].str.replace(".NS", ""), autopct="%1.0f%%",
               wedgeprops={"width": 0.45}, colors=plt.cm.Blues(range(80, 255, max(1, 175 // max(len(a), 1)))))
        ax.set_title(f"{p['recommended']} allocation", fontsize=9)
        story.append(_fig_to_image(fig, 9))
        bt = p.get("backtest")
        if bt is not None:
            story.append(PageBreak())
            story.append(Paragraph("11. Historical backtest", h2))
            fig, ax = plt.subplots(figsize=(7.5, 3.2))
            for col in bt["values"].columns:
                ax.plot(bt["values"].index, bt["values"][col], lw=1.6 if col == p["recommended"] else 0.9, label=col)
            ax.legend(fontsize=6.5, ncol=3)
            ax.set_ylabel("Portfolio value (Rs)")
            ax.grid(alpha=0.3)
            story.append(_fig_to_image(fig, 16))
            m = bt["metrics"][bt["metrics"]["Window"] == "full"]
            story.append(_table(pd.DataFrame({
                "Strategy": m["Strategy"], "Total": m["Total_Return"].map(lambda v: _fmt(v, "pct")),
                "CAGR": m["CAGR"].map(lambda v: _fmt(v, "pct")), "Vol": m["Annual_Volatility"].map(lambda v: _fmt(v, "pct")),
                "Sharpe": m["Sharpe"].map(lambda v: f"{v:.2f}"), "Sortino": m["Sortino"].map(lambda v: f"{v:.2f}"),
                "Max DD": m["Max_Drawdown"].map(lambda v: _fmt(v, "pct")),
                "Costs": m["Transaction_Costs"].map(lambda v: _fmt(v, "inr")),
                "Final": m["Final_Value"].map(lambda v: _fmt(v, "inr"))})))
            story.append(Paragraph(f"Backtest period {bt['period'][0]} to {bt['period'][1]}; rebalancing every "
                                   f"{bt['assumptions']['rebalance_every_days']} trading days; costs "
                                   f"{bt['assumptions']['transaction_cost_bps']} bps + slippage {bt['assumptions']['slippage_bps']} bps; "
                                   "execution at next session open. Survivorship bias applies.", small))
    rag = result.get("rag")
    from xml.sax.saxutils import escape
    if d:
        story.append(Paragraph("Market data: "+escape(", ".join(d["data_sources"]))+" / Nifty 50: "+escape(str(d["market"].Source.iloc[0])),body))
    if rag and req["enable_rag"]:
        story.append(PageBreak())
        story.append(Paragraph("Financial evidence and target comparison",h2))
        story.append(Paragraph("Heuristic only. Current decision, no historical fundamental test. "+escape(rag.get("decision",rag.get("error",""))),body))
        if rag.get("comparison"):
            story.append(_table(pd.DataFrame(rag["comparison"]).round(3)))
        for ticker,fields in rag.get("scores",{}).items():
            story.append(Paragraph(escape(ticker+" / "+" | ".join(f"{k} = {v}" for k,v in fields.items())),body))
        for note in rag.get("warnings",[])+rag.get("risks",[]):
            story.append(Paragraph(escape(note),small))
        for r in rag.get("evidence",[]):
            story.append(Paragraph(escape(f"{r['Stock']} {r['Document']} p.{r['Page']} {r['Date']} {r['Scope']} {r['Field']} = {r['Value']} / {r['Evidence']}"),small))
    if rag and rag.get("insights"):
        story.append(Paragraph("12. Financial document insights (FinSight)", h2))
        for row in rag["insights"]:
            story.append(Paragraph(f"<b>{row['Topic']}</b> (pages {row['Pages']}): {row['Evidence'][:700]}", small))
    story.append(Paragraph("13. Methodology and limitations", h2))
    story.append(Paragraph(
        "Expected returns: frozen ML model when deployment-eligible, otherwise shrunk historical mean. Risk: GARCH(1,1) "
        "forecast volatility with EWMA/historical fallback and Ledoit-Wolf correlation, scaled to 20 trading days. "
        "Optimisation: SciPy SLSQP, long-only, fully invested, per-stock cap. Recommendation: deterministic weighted "
        "scoring that depends on the risk-tolerance score. " + DISCLAIMER, body))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.4 * cm,
                      bottomMargin=1.4 * cm, title="QuantMesh Report").build(story)
    return buf.getvalue()

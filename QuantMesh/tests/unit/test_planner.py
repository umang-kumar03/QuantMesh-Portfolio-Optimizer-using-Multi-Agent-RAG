"""Real Yahoo market snapshot. Invented statement rows ONLY for isolated software unit tests."""

from io import BytesIO

import pandas as pd
import pytest

from quantmesh.agents.workflow import run_workflow
from quantmesh.data.uploads import parse
from quantmesh.optimization.fundamental import overlay
from quantmesh.rag.statements import analyse, score
from quantmesh.services.steps import AnalysisRequest
from tests.conftest import make_pdf


def market_files(panel):
    stocks, bench = panel
    df = pd.concat([stocks, bench.assign(Stock="^NSEI")], ignore_index=True)
    return df.rename(columns={"Stock": "ticker", "Adj_Close": "Adjusted Close"}), list(stocks.Stock.unique())


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_market(panel, fmt):
    df, tickers = market_files(panel)
    buf = BytesIO()
    if fmt == "xlsx":
        df.to_excel(buf, index=False)
    else:
        df.to_csv(buf, index=False)
    files = [("market." + fmt, buf.getvalue())]
    raw, market = parse(files, tickers)
    assert len(raw) == 1600 and len(market) == 400
    result = run_workflow(AnalysisRequest(250000, tickers, 1, 30, 35), "upload", {"files": files})
    assert not result.get("fatal_error"), result.get("fatal_error")
    p = result["portfolio"]
    a = p["allocations"][p["recommended"]]
    assert a.Executed_Weight.max() <= 0.35 and a.Invested_Amount.sum() + p["remaining_cash"][
        p["recommended"]
    ] == pytest.approx(250000)
    assert p["backtest"] is not None


def test_invalid_upload(panel):
    df, tickers = market_files(panel)
    for broken in (df.drop(columns="Volume"), df.assign(Low=-1), pd.concat([df, df])):
        with pytest.raises(ValueError):
            parse([("test.csv", broken.to_csv(index=False).encode())], tickers)


def test_statement_unit_fixtures(panel):
    from quantmesh.config import get_settings

    prices = panel[0]
    reports = []
    for stock, profit, debt in [("INFY.NS", 2, 300), ("TCS.NS", 30, 10)]:
        name = get_settings().universe()[stock]["name"]
        text = f"""{name}
Consolidated year ended 31 March 2023
INR in crores
Total equity 100
Total debt {debt}
Net profit {profit}
Revenue 100
Operating cash flow {profit}
Operating profit {profit}
Interest expense 5
EBIT {profit}"""
        reports.append((stock, "2023-03-31", "Year", "Consolidated", "unit.pdf", make_pdf([text])))
    reports.append(("ITC.NS", "2023-03-31", "Quarter", "Standalone", "bad.pdf", b"bad"))
    r = analyse(reports, prices)
    assert len(r["warnings"]) == 1, r
    assert r["scores"]["INFY.NS"]["Debt"] == 3e9
    assert r["evidence"][0]["Page"] == 1
    base = pd.Series(1 / 3, index=["INFY.NS", "TCS.NS", "ITC.NS"])
    cov = prices.pivot(index="Date", columns="Stock", values="Adj_Close").pct_change().cov() * 20
    target, _, _ = overlay(base, base * 0, cov, r["scores"], 0.37, 3)
    assert target.iloc[0] < base.iloc[0] and target.iloc[2] == base.iloc[2]
    assert target.sum() == pytest.approx(1) and target.max() <= 0.37
    r["scores"]["TCS.NS"]["Scope"] = "Standalone"
    assert overlay(base, base * 0, cov, r["scores"], 0.37, 3)[0].equals(base)
    assert score("ITC.NS", {"Profit": 1}, {}, True, None)["Health"] is None
    assert "Cash" not in score("HDFCBANK.NS", {"OCF": 10, "Revenue": 20}, {}, True, None)


@pytest.mark.parametrize("scale,factor", [("lakhs", 1e5), ("million", 1e6), ("billion", 1e9), ("rupees", 1)])
def test_dated_columns(scale, factor):
    from quantmesh.rag.statements import read_rows

    text = f"Standalone quarter ended 2023-03-31 2022-03-31 INR in {scale}\nNet profit (15) 20"
    rows = list(read_rows(text, pd.Timestamp("2023-03-31"), "Quarter", "Standalone"))
    assert [x[2] for x in rows] == [-15 * factor, 20 * factor]
    assert not list(read_rows(text, pd.Timestamp("2023-03-31"), "Year", "Standalone"))


def test_split_year_header_and_note():
    from quantmesh.rag.statements import read_rows

    text = "Consolidated statement of profit and loss\nINR crore\nParticulars Note Year ended March 31,\n2025 2024\nRevenue from operations 2.18 162,990 153,670"
    rows = list(read_rows(text, pd.Timestamp("2025-03-31"), "Year", "Consolidated"))
    assert [x[2] for x in rows] == [162990e7, 153670e7]


def test_overlay_result_and_report(panel):
    """Isolated software fixture for score integration, separate from market research."""
    from dataclasses import asdict

    from quantmesh.optimization.fundamental import adjust
    from quantmesh.reports.exports import build_pdf_report

    df, tickers = market_files(panel)
    req = AnalysisRequest(510000, tickers, 1, 71, 50)
    result = run_workflow(req, "unit", {"files": [("market.csv", df.to_csv(index=False).encode())]})
    p, q = result["portfolio"], result["quant"]
    base = p["recommended"]
    a = p["allocations"][base].set_index("Stock")
    evidence = {
        "scores": {
            k: {"Health": h, "Reliability": 0.9, "Date": "2023-03-31", "Period": "Year", "Scope": "Standalone"}
            for k, h in zip(a.Target_Weight.sort_values(ascending=False).index, [5, 65, 75, 95])
        }
    }
    bt = p["backtest"]["metrics"].copy()
    adjust(
        p,
        evidence,
        req,
        q["predictions"].set_index("Stock").Expected_Return_20D,
        q["sigma_20d"],
        a.Reference_Price,
        pd.to_datetime(a.Price_Date),
        q["hist_returns"],
    )
    assert p["recommended"].startswith("Fundamental-aware")
    assert len(evidence["comparison"]) == 4 and len(p["comparison"]) == 6
    pd.testing.assert_frame_equal(bt, p["backtest"]["metrics"])
    req.enable_rag = True
    result.update(request=asdict(req), rag=evidence, data_mode="uploaded")
    assert build_pdf_report(result).startswith(b"%PDF")


def test_full_common_upload_window(panel, monkeypatch):
    from quantmesh.data.uploads import aligned_upload, period_label
    from quantmesh.services import steps

    stocks, market = panel
    names = list(stocks.Stock.unique())
    dates = market.Date
    assert period_label(pd.Timestamp("2020-01-01"), pd.Timestamp("2024-12-31")) == "5 Years"
    pieces = []
    for idx, name in enumerate(names):
        data = stocks[stocks.Stock == name].sort_values("Date").iloc[idx : 400 - idx]
        if idx == 1:
            data = data[data.Date != dates.iloc[100]]
        pieces.append((name + ".csv", data.to_csv(index=False).encode()))
    expected = dates.iloc[3:-3].drop(index=dates.index[100])
    aligned, bench, omitted = aligned_upload(pieces, names)
    assert omitted == 7 and bench.empty
    subset, _, _ = aligned_upload(pieces, names[:2])
    assert set(subset.Stock) == set(names[:2]) and subset.Date.nunique() == 397
    assert set(aligned.Date) == set(expected)
    calls = []

    def fetch(symbol, start, end, is_index):
        from types import SimpleNamespace

        calls.append((symbol, start, end, is_index))
        return SimpleNamespace(status="cached")

    monkeypatch.setattr(steps, "collect_symbol", fetch)
    monkeypatch.setattr(steps.db, "load_index_prices", lambda *args: market.assign(Source="yahoo"))
    for years in (1, 5):
        result = steps.data_step(AnalysisRequest(stocks=names, period_years=years), inputs={"files": pieces})
        assert set(result["features"].Date) == set(expected) == set(result["market"].Date)
        assert result["start"] == str(expected.min().date())
        assert result["latest_date"] == str(expected.max().date())
    assert (
        calls == [("^NSEI", str(expected.min().date()), str((expected.max() + pd.Timedelta(days=1)).date()), True)] * 2
    )
    with pytest.raises(ValueError, match="shared trading dates"):
        aligned_upload(
            pieces + [("index.csv", market.head(10).assign(Stock="^NSEI").to_csv(index=False).encode())], names
        )
    with pytest.raises(ValueError, match="selected stocks"):
        aligned_upload(pieces[:-1], names)

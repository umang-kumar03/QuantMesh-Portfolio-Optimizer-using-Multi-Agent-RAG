"""CSV ingestion regressions based on verified historical observations."""

import pytest

from quantmesh.agents.workflow import run_workflow
from quantmesh.data.uploads import aligned_upload
from quantmesh.services.steps import AnalysisRequest


def csv(frame, name):
    return name, frame.to_csv(index=False).encode()


def test_filename_and_dates(panel):
    stocks, bench = panel
    selected = list(stocks.Stock.unique())[:2]
    files = []
    for ticker, frame in stocks.groupby("Stock"):
        rows = frame.drop(columns="Stock").rename(columns={"Adj_Close": " Adj Close ", "Open": " oPEN "})
        rows.Date = rows.Date.dt.strftime("%d-%m-%Y")
        files.append(csv(rows, ticker[:-3] + ".csv"))
    preview = []
    raw, _, _ = aligned_upload(files, selected, preview)
    assert set(raw.Stock) == set(selected) and raw.Date.min() == bench.Date.min()
    assert sum("Ignored" in x["Status"] for x in preview) == 2
    assert sum("filename ticker" in x["Status"] for x in preview) == 2
    broken = rows.drop(columns="Volume")
    with pytest.raises(ValueError) as err:
        aligned_upload([csv(broken, "unknown series.csv")], selected)
    assert all(t in str(err.value) for t in ["unknown series.csv", "400", "Detected columns", "Stock", "Volume"])


def test_unadjusted_history(panel):
    stocks, bench = panel
    selected = list(stocks.Stock.unique())
    prices = stocks.drop(columns="Adj_Close").rename(columns={"Stock": " Symbol "})
    files = [csv(prices, "equities.csv"), csv(bench.assign(Symbol="^NSEI"), "index.csv")]
    result = run_workflow(AnalysisRequest(stocks=selected), "unadjusted", {"files": files})
    assert not result.get("fatal_error"), result.get("fatal_error")
    assert "Adj_Close" not in result["data"]["features"]
    assert result["quant"]["artifact_info"] is None
    assert result["portfolio"]["backtest"]["assumptions"]["execution"] == "next session raw open"
    assert any("Unadjusted" in msg for msg in result["data"]["warnings"])
    partial = stocks.copy()
    partial.loc[partial.index[0], "Adj_Close"] = float("nan")
    with pytest.raises(ValueError, match="incomplete adjusted"):
        aligned_upload([csv(partial, "incomplete.csv")], selected)


def test_combined_aliases(panel):
    stocks, bench = panel
    selected = list(stocks.Stock.unique())
    data = stocks.rename(columns={"Stock": " TICKER ", "Adj_Close": " Adjusted   close "})
    data.Date = data.Date.dt.strftime("%m/%d/%Y")
    raw, _, _ = aligned_upload([csv(data, "combined.csv")], selected)
    assert raw.Date.min() == bench.Date.min()
    assert raw.Adj_Close.notna().all()

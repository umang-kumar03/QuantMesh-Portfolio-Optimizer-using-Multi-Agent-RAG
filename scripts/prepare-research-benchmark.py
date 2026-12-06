"""Prepare the eight-ETF Yahoo benchmark or a pinned historical stock comparison."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path

import pandas as pd

from quantmesh.data import validate_prices
from quantmesh.http import ServiceError
from quantmesh.yahoo import download_history, extract_adjusted

ETF = ["SPY", "QQQ", "IWM", "EFA", "EEM", "GLD", "TLT", "VNQ"]
STOCKS = ["GOOG", "AAPL", "AMZN", "AMD", "WMT", "XOM", "PFE", "JPM"]
STOCK_SHA = "1f3bc5da6d4b589a34704be69a1a8cd382f643dbedbefbc73319c3b21d9d9c71"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stock-snapshot", type=Path)
    args = parser.parse_args()
    if args.stock_snapshot:
        raw = args.stock_snapshot.read_bytes()
        if hashlib.sha256(raw).hexdigest() != STOCK_SHA:
            parser.error("Unexpected historical stock snapshot checksum.")
        source = pd.read_csv(BytesIO(raw), index_col="date", parse_dates=True)
        prices = source.loc["2008":"2017", STOCKS]
    else:
        start, end = pd.Timestamp("2015-01-01").date(), pd.Timestamp("2024-12-31").date()
        try:
            raw = download_history(tickers=ETF, start=start, end="2025-01-01", auto_adjust=False,
                                   back_adjust=False, keepna=True, repair=False, threads=False,
                                   progress=False)
            prices, _ = extract_adjusted(raw, ETF, start, end)
        except ServiceError as exc:
            parser.error(str(exc))
    prices = validate_prices(prices)
    if len(prices) < 756:
        parser.error("Benchmark needs at least 756 aligned daily observations.")
    with args.output.open("x") as output:
        prices.to_csv(output, index_label="Date")


if __name__ == "__main__":
    main()

"""Session-local, strict market import. Never upsert user rows into the shared cache."""

import re
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd

from quantmesh.utils.symbols import normalize_symbol

FIELDS = ["Stock", "Date", "Open", "High", "Low", "Close", "Adj_Close", "Volume"]
MAP = {re.sub("[^a-z]", "", c.lower()): c for c in FIELDS}
MAP.update(
    symbol="Stock",
    ticker="Stock",
    tradingsymbol="Stock",
    timestamp="Date",
    adjustedclose="Adj_Close",
    tradedate="Date",
    vol="Volume",
    index="Stock",
)


def parse(files, stocks):
    frames = []
    if sum(len(data) for _, data in files) > 30_000_000:
        raise ValueError("Market files exceed 30 MB.")
    for name, data in files:
        buf = BytesIO(data)
        if name.lower().endswith(".xlsx"):
            with ZipFile(buf) as book:
                if sum(i.file_size for i in book.infolist()) > 50_000_000:
                    raise ValueError("Workbook expands beyond 50 MB.")
            df = pd.read_excel(buf, engine="openpyxl", nrows=50001)
        elif name.lower().endswith(".csv"):
            df = pd.read_csv(buf, nrows=50001)
        else:
            raise ValueError("Use CSV or XLSX.")
        df = df.rename(columns=lambda c: MAP.get(re.sub("[^a-z]", "", str(c).lower()), c))
        if (
            df.empty
            or len(df) > 50000
            or df.columns.duplicated().any()
            or not {"Stock", "Date", "Open", "High", "Low", "Close"} <= set(df)
        ):
            raise ValueError("Check column names and row count (1–50,000 per file).")
        frames.append(df.reindex(columns=FIELDS))
    df = pd.concat(frames, ignore_index=True)
    if df.Stock.isna().any() or pd.api.types.is_numeric_dtype(df.Date):
        raise ValueError("Supply stock symbols and calendar dates.")
    df.Stock = df.Stock.map(
        lambda x: "^NSEI" if str(x).upper() in ("^NSEI", "NIFTY50", "NIFTY 50") else normalize_symbol(str(x))
    )
    df.Date = pd.to_datetime(df.Date, format="ISO8601").dt.normalize()
    if df.Date.isna().any() or (df.Date > pd.Timestamp.today()).any() or df.duplicated(["Stock", "Date"]).any():
        raise ValueError("Missing, future or duplicate stock dates.")
    for col in FIELDS[2:]:
        df[col] = pd.to_numeric(df[col], errors="raise")
    bench = df.Stock == "^NSEI"
    if not set(stocks).issubset(set(df.loc[~bench, "Stock"])):
        raise ValueError("Include all selected stocks and optionally ^NSEI.")
    if (
        not np.isfinite(df[FIELDS[2:6]]).all().all()
        or (df.Low <= 0).any()
        or (df.Low > df[["Open", "Close"]].min(axis=1)).any()
        or (df.High < df[["Open", "Close"]].max(axis=1)).any()
        or not np.isfinite(df.loc[~bench, ["Adj_Close", "Volume"]]).all().all()
        or (df.Adj_Close <= 0).any()
        or (df.Volume < 0).any()
        or (df.Volume.dropna() % 1 != 0).any()
    ):
        raise ValueError("Invalid OHLC, adjusted close or volume. Equities require all six fields.")
    df["Source"] = "Uploaded"
    df["Sector"] = "User supplied"
    df = df.sort_values("Date")
    return df[df.Stock.isin(stocks)].copy(), df[df.Stock == "^NSEI"].copy()


def aligned_upload(files, stocks):
    """Intersect observed dates across selected equities and any supplied benchmark."""
    from quantmesh.config import get_settings
    from quantmesh.features.engineering import MIN_HISTORY_FOR_FEATURES

    symbols = {normalize_symbol(t) for t in stocks}
    if len(symbols) < 2 or any(not t.endswith(".NS") for t in symbols):
        raise ValueError("Select at least two NSE stocks for the uploaded history.")
    raw, market = parse(files, symbols)
    counts = raw.groupby("Date").Stock.nunique()
    common = counts.index[counts == len(symbols)]
    if not market.empty:
        common = common.intersection(market.Date)
        market = market[market.Date.isin(common)].copy()
    minimum = max(int(get_settings().raw["data"]["min_history_rows"]), MIN_HISTORY_FOR_FEATURES)
    if len(common) < minimum:
        raise ValueError(f"Only {len(common)} shared trading dates. At least {minimum} are required.")
    return raw[raw.Date.isin(common)].copy(), market, len(counts) - len(common)


def period_label(first, last):
    """Calendar span inclusive of the final observation, independent of the Yahoo presets."""
    from dateutil.relativedelta import relativedelta

    span = relativedelta((last + pd.Timedelta(days=1)).date(), first.date())
    parts = [(span.years, "Year"), (span.months, "Month"), (span.days, "Day")]
    return " ".join(f"{n} {unit}{'s' if n != 1 else ''}" for n, unit in parts if n)

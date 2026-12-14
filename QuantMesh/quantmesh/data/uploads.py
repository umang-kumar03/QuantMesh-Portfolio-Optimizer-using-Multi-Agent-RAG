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


UNADJUSTED = "Unadjusted-price analysis uses the supplied Close and Open. Dividends are excluded. Splits, bonuses and other corporate actions may distort returns, risk and backtests. Adjusted-price ML models are disabled."


def _symbol(value):
    text = str(value).strip().upper()
    if text in ("^NSEI", "NIFTY50", "NIFTY 50"):
        return "^NSEI"
    if not text or any(c.isspace() for c in text):
        raise ValueError(f"Invalid ticker {text!r}")
    return normalize_symbol(text)


def _dates(values):
    if pd.api.types.is_datetime64_any_dtype(values):
        if values.isna().any() or (values > pd.Timestamp.today()).any():
            raise ValueError("Missing or future Excel dates.")
        return values.dt.normalize()
    text = values.astype("string").str.strip()
    # Parse year-first separately so day-first handling cannot reverse ISO months.
    iso = text.str.match(r"^\d{4}[-/.]|^\d{8}$", na=False)
    result = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")
    result.loc[iso] = pd.to_datetime(text[iso], format="mixed", errors="coerce")
    rest = text[~iso]
    if not rest.empty:
        if rest.str.fullmatch(r"\d+").any():
            raise ValueError("Expected calendar dates, not numeric timestamps.")
        pairs = rest.str.extract(r"^(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}$").astype(float)
        american = (pairs[1] > 12).any()
        if american and (pairs[0] > 12).any():
            raise ValueError("Conflicting day/month orders. Use YYYY-MM-DD.")
        result.loc[~iso] = pd.to_datetime(rest, format="mixed", dayfirst=not american, errors="coerce")
    if result.isna().any() or (result > pd.Timestamp.today()).any():
        raise ValueError("Missing, invalid or future dates. Use YYYY-MM-DD.")
    return result.dt.normalize()


def _read(name, data):
    buf = BytesIO(data)
    if name.lower().endswith(".xlsx"):
        with ZipFile(buf) as book:
            if sum(i.file_size for i in book.infolist()) > 50_000_000:
                raise ValueError("Workbook expands beyond 50 MB.")
        return pd.read_excel(buf, engine="openpyxl")
    if name.lower().endswith(".csv"):
        return pd.read_csv(buf, encoding="utf-8-sig", skipinitialspace=True)
    raise ValueError("Use CSV or XLSX.")


def parse(files, stocks, preview=None):
    from pathlib import Path

    from quantmesh.config import get_settings

    if sum(len(data) for _, data in files) > 30_000_000:
        raise ValueError("Market files exceed 30 MB.")
    selected = set(stocks)
    companies = get_settings().universe()
    known = set(companies) | selected | {"^NSEI"}
    frames = []
    errors = []
    seen = {}
    bases = set()
    for name, content in files:
        info = {"File": name, "Stock": "—", "Rows": None, "First": "—", "Last": "—", "Status": "Invalid"}
        if preview is not None:
            preview.append(info)
        columns = "unavailable"
        missing = "unknown"
        try:
            df = _read(name, content)
            info["Rows"] = len(df)
            columns = ", ".join(map(str, df.columns))
            df = df.rename(columns=lambda c: MAP.get(re.sub("[^a-z]", "", str(c).lower()), str(c).strip()))
            # Capture schema diagnostics even if symbol parsing fails.
            missing = ", ".join(sorted({"Stock", "Date", "Open", "High", "Low", "Close", "Volume"} - set(df))) or "none"
            inferred = False
            if "Stock" not in df:
                stem = Path(name).stem
                try:
                    ticker = _symbol(stem)
                except ValueError:
                    ticker = None
                if ticker in known:
                    df["Stock"] = ticker
                    inferred = True
            required = {"Stock", "Date", "Open", "High", "Low", "Close"}
            if "Stock" in df and not df.columns.duplicated().any():
                if df.Stock.isna().any():
                    raise ValueError("Missing ticker values.")
                df["Stock"] = df.Stock.map(_symbol)
                tickers = set(df.Stock)
                info["Stock"] = ", ".join(sorted(tickers))
                info["Company"] = ", ".join(
                    companies.get(t, {}).get("name", "Nifty 50" if t == "^NSEI" else t) for t in sorted(tickers)
                )
                ignored = tickers - selected - {"^NSEI"}
                if ignored:
                    info["Status"] = "Ignored unselected " + ", ".join(sorted(ignored))
                    df = df[~df.Stock.isin(ignored)].copy()
                    if df.empty:
                        continue
                if (df.Stock != "^NSEI").any():
                    required.add("Volume")
            else:
                ignored = set()
                required.add("Volume")
            missing = ", ".join(sorted(required - set(df))) or "none"
            if missing != "none" or df.columns.duplicated().any() or df.empty or info["Rows"] > 50000:
                raise ValueError(
                    "Use unique headers, 1–50,000 rows and a ticker column or exact selected ticker filename."
                )
            df["Date"] = _dates(df.Date)
            info.update(First=str(df.Date.min().date()), Last=str(df.Date.max().date()))
            has_adj = "Adj_Close" in df
            df = df.reindex(columns=FIELDS)
            equity = df.Stock != "^NSEI"
            for col in FIELDS[2:]:
                df[col] = pd.to_numeric(df[col].astype("string").str.strip(), errors="raise").astype(float)
            if (
                not np.isfinite(df[FIELDS[2:6]]).all().all()
                or (df.Low <= 0).any()
                or (df.Low > df[["Open", "Close"]].min(axis=1)).any()
                or (df.High < df[["Open", "Close"]].max(axis=1)).any()
            ):
                raise ValueError("Invalid OHLC prices or range.")
            v = df.loc[equity, "Volume"]
            if not np.isfinite(v).all() or (v < 0).any() or (v % 1 != 0).any():
                raise ValueError("Volume must contain nonnegative whole numbers.")
            if equity.any():
                adjusted = df.loc[equity, "Adj_Close"]
                if has_adj and (not np.isfinite(adjusted).all() or (adjusted <= 0).any()):
                    raise ValueError(
                        "Invalid or incomplete adjusted close. Supply valid prices or omit the whole column for unadjusted analysis."
                    )
                bases.add(has_adj)
                if len(bases) > 1:
                    raise ValueError("Mixed adjusted and unadjusted files. Use one price basis across selected stocks.")
            for key in zip(df.Stock, df.Date):
                if key in seen:
                    raise ValueError(f"Duplicate {key[0]} on {key[1].date()} also in {seen[key]}.")
                seen[key] = name
            status = "Valid" + (" · filename ticker" if inferred else "")
            if ignored:
                status += " · " + info["Status"]
            info["Status"] = status
            frames.append(df)
        except Exception as exc:  # noqa: BLE001 - include parser and workbook diagnostics for each file
            info["Status"] = "Invalid"
            errors.append(
                f"{name} — {exc} Rows: {info['Rows'] if info['Rows'] is not None else 'unreadable'}. Detected columns: {columns}. Missing required columns: {missing}."
            )
    if errors:
        raise ValueError("\n\n".join(errors))
    absent = selected - {t for frame in frames for t in frame.Stock.unique()}
    if absent:
        raise ValueError(
            "Missing selected stocks: " + ", ".join(sorted(absent)) + ". Upload their files or change the selection."
        )
    df = pd.concat(frames, ignore_index=True).sort_values("Date")
    df["Source"] = "Uploaded"
    df["Sector"] = "User supplied"
    raw = df[df.Stock != "^NSEI"].copy()
    if bases == {False}:
        raw = raw.drop(columns="Adj_Close")
        raw["Price_Basis"] = "Unadjusted"
    return raw, df[df.Stock == "^NSEI"].copy()


def aligned_upload(files, stocks, preview=None):
    """Intersect observed dates across selected equities and any supplied benchmark."""
    from quantmesh.config import get_settings
    from quantmesh.features.engineering import MIN_HISTORY_FOR_FEATURES

    symbols = {normalize_symbol(t) for t in stocks}
    if len(symbols) < 2 or any(not t.endswith(".NS") for t in symbols):
        raise ValueError("Select at least two NSE stocks for the uploaded history.")
    raw, market = parse(files, symbols, preview)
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

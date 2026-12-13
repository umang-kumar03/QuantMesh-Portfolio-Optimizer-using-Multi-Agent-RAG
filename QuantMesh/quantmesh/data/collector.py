"""Market data collection (Yahoo Finance via yfinance) with validation, retries, caching and metadata.

yfinance is called with ``auto_adjust=False`` so the raw ``Close`` and the dividend/split adjusted
``Adj Close`` are both kept and never confused. Returns are computed from Adj_Close; whole-share
allocation uses the latest unadjusted Close as the reference price.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from quantmesh.config import get_settings
from quantmesh.data import synthetic
from quantmesh.database import db
from quantmesh.utils.logging import get_logger
from quantmesh.utils.symbols import InvalidTickerError, file_stem, normalize_symbol

log = get_logger(__name__)

STOCK_COLUMNS = ["Date", "Open", "High", "Low", "Close", "Adj_Close", "Volume", "Stock", "Sector"]


class DataUnavailableError(RuntimeError):
    """Real market data could not be obtained. Never silently replaced by synthetic data."""


@dataclass
class DownloadResult:
    stock: str
    status: str            # downloaded | cached | updated | failed | empty
    rows: int = 0
    first_date: str | None = None
    last_date: str | None = None
    source: str = "yahoo"
    message: str = ""


# --------------------------------------------------------------------------------------------
# Low-level download
# --------------------------------------------------------------------------------------------
def _flatten(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    return df


class _NoData(Exception):
    """Yahoo answered but has no rows (unknown/delisted ticker or empty range) — not retried."""


def _yahoo_download(symbol: str, start: str, end: str, timeout: int) -> pd.DataFrame:
    import yfinance as yf  # imported lazily so offline tests do not need network setup

    try:
        raw = yf.Ticker(symbol).history(start=start, end=end, interval="1d", auto_adjust=False, actions=False,
                                        raise_errors=True, timeout=timeout)
    except Exception as exc:
        name, msg = type(exc).__name__, str(exc)
        if any(k in name + msg for k in ("PricesMissing", "Delisted", "delisted", "No data", "no price data",
                                         "TzMissing", "Not Found", "404")):
            raise _NoData(msg) from exc
        raise  # network / rate-limit errors are retried by the caller
    raw = _flatten(raw)
    if raw is None or raw.empty:
        return pd.DataFrame()
    if "Adj Close" not in raw.columns:
        # Some yfinance versions omit Adj Close from Ticker.history; yf.download(auto_adjust=False) provides it.
        raw = _flatten(yf.download(symbol, start=start, end=end, interval="1d", auto_adjust=False, actions=False,
                                   progress=False, threads=False, timeout=timeout))
        if raw is None or raw.empty:
            return pd.DataFrame()
    raw = raw.reset_index()
    raw = raw.rename(columns={"Adj Close": "Adj_Close", "index": "Date", "Datetime": "Date"})
    raw["Date"] = pd.to_datetime(raw["Date"])
    if getattr(raw["Date"].dt, "tz", None) is not None:
        raw["Date"] = raw["Date"].dt.tz_localize(None)   # keep the exchange-local calendar date
    raw["Date"] = raw["Date"].dt.normalize()
    return raw


def download_with_retries(symbol: str, start: str, end: str, is_index: bool = False) -> pd.DataFrame:
    """Download one symbol with bounded retries and exponential backoff. Raises DataUnavailableError."""
    s = get_settings()
    cfg = s.raw["data"]
    if s.is_demo:
        if is_index:
            return synthetic.synthetic_market(start, end)
        sector = s.universe().get(symbol, {}).get("sector", "Custom")
        return synthetic.synthetic_stock(symbol, sector, start, end)

    last_err: Exception | None = None
    network_err: Exception | None = None
    for attempt in range(1, int(cfg["download_retries"]) + 1):
        try:
            df = _yahoo_download(symbol, start, end, int(cfg["request_timeout_seconds"]))
            if df.empty:
                raise DataUnavailableError(f"Yahoo Finance returned no rows for {symbol} between {start} and {end}.")
            df["Source"] = "yahoo"
            return df
        except (DataUnavailableError, _NoData) as exc:
            last_err = exc
            break  # empty response is not transient
        except Exception as exc:  # network / parsing errors are retried
            last_err = network_err = exc
            log.warning("Download attempt %d for %s failed: %s", attempt, symbol, str(exc)[:160])
            time.sleep(float(cfg["retry_backoff_seconds"]) * attempt)
    if network_err is not None:
        raise DataUnavailableError(f"Could not reach Yahoo Finance for {symbol} after retries "
                                   f"(network error: {str(network_err)[:140]}).")
    raise DataUnavailableError(f"Could not download {symbol}: {last_err}")


def standardize_stock_frame(df: pd.DataFrame, symbol: str, sector: str) -> pd.DataFrame:
    out = df.copy()
    if "Adj_Close" not in out.columns:
        raise DataUnavailableError(f"{symbol}: adjusted close column missing; refusing to guess adjustments.")
    out["Stock"] = symbol
    out["Sector"] = sector
    out["Date"] = pd.to_datetime(out["Date"]).dt.normalize()
    keep = STOCK_COLUMNS + (["Source"] if "Source" in out.columns else [])
    return out[keep].sort_values("Date").reset_index(drop=True)


def validate_date_range(df: pd.DataFrame, start: str, end: str, symbol: str) -> list[str]:
    warnings = []
    if df.empty:
        return [f"{symbol}: dataset is empty."]
    first, last = df["Date"].min(), df["Date"].max()
    if first > pd.Timestamp(start) + pd.Timedelta(days=10):
        warnings.append(f"{symbol}: data starts {first.date()}, later than requested {start} (listing date or gap).")
    if last < pd.Timestamp(end) - pd.Timedelta(days=10):
        warnings.append(f"{symbol}: data ends {last.date()}, earlier than requested end {end}.")
    if (df["Date"] >= pd.Timestamp(end)).any() or (df["Date"] < pd.Timestamp(start)).any():
        warnings.append(f"{symbol}: rows outside requested range were returned and removed.")
    return warnings


# --------------------------------------------------------------------------------------------
# Ticker validation
# --------------------------------------------------------------------------------------------
def validate_ticker(symbol: str) -> tuple[bool, str, str | None]:
    """Return (is_valid, message, normalised_symbol). Checks format, then availability of recent data."""
    try:
        norm = normalize_symbol(symbol)
    except InvalidTickerError as exc:
        return False, str(exc), None
    s = get_settings()
    if s.is_demo:
        return True, "Format valid (SYNTHETIC DEMO mode: availability not checked against a real exchange).", norm
    end = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    start = end - pd.Timedelta(days=21)
    try:
        df = download_with_retries(norm, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
        return True, f"{norm} is available ({len(df)} recent rows).", norm
    except DataUnavailableError as exc:
        return False, str(exc), norm


# --------------------------------------------------------------------------------------------
# Collection with caching / incremental updates into SQLite (+ CSV snapshots)
# --------------------------------------------------------------------------------------------
def _write_metadata(res: DownloadResult, start: str, end: str, db_path) -> None:
    db.execute(
        """INSERT INTO Download_Metadata (Stock, Source, Requested_Start, Requested_End, First_Date, Last_Date,
           Row_Count, Status, Message, Downloaded_At) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (res.stock, res.source, start, end, res.first_date, res.last_date, res.rows, res.status, res.message,
         db.now_utc()), db_path)


def _coverage(stock: str, db_path, index: bool) -> tuple[str | None, str | None]:
    if index:
        df = db.query_df("SELECT MIN(Date) a, MAX(Date) b FROM Market_Index_Prices WHERE Index_Symbol=?", [stock], db_path)
    else:
        df = db.query_df("SELECT MIN(Date) a, MAX(Date) b FROM Stock_Prices WHERE Stock=?", [stock], db_path)
    return df.iloc[0]["a"], df.iloc[0]["b"]


def collect_symbol(symbol: str, start: str, end: str, sector: str | None = None, is_index: bool = False,
                   db_path=None, csv_dir: Path | None = None, incremental: bool = True) -> DownloadResult:
    s = get_settings()
    sector = sector or s.universe().get(symbol, {}).get("sector", "Custom")
    source = synthetic.SYNTHETIC_SOURCE if s.is_demo else "yahoo"
    db.initialize_database(db_path)   # idempotent; makes collect_symbol safe to call standalone
    first, last = _coverage(symbol, db_path, is_index)
    dl_start, status = start, "downloaded"
    if incremental and first and last:
        covers_start = pd.Timestamp(first) <= pd.Timestamp(start) + pd.Timedelta(days=7)
        covers_end = pd.Timestamp(last) >= pd.Timestamp(end) - pd.Timedelta(days=4)
        if covers_start and covers_end:
            res = DownloadResult(symbol, "cached", 0, first, last, source, "Served from local SQLite cache.")
            if csv_dir is not None and not (csv_dir / f"{file_stem(symbol)}.csv").exists():
                csv_dir.mkdir(parents=True, exist_ok=True)
                if is_index:
                    snap = db.load_index_prices(symbol, start, end, db_path)[["Date", "Open", "High", "Low", "Close"]]
                else:
                    snap = db.load_stock_prices([symbol], start, end, db_path)[STOCK_COLUMNS]
                snap.to_csv(csv_dir / f"{file_stem(symbol)}.csv", index=False)
                res.message += " CSV snapshot written from cache."
            return res
        if covers_start:
            # Re-download a short overlap: adjusted prices of recent days can be revised.
            dl_start = (pd.Timestamp(last) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
            status = "updated"
    try:
        raw = download_with_retries(symbol, dl_start, end, is_index=is_index)
    except DataUnavailableError as exc:
        res = DownloadResult(symbol, "failed", 0, source=source, message=str(exc))
        _write_metadata(res, start, end, db_path)
        return res
    raw = raw[(raw["Date"] >= pd.Timestamp(dl_start)) & (raw["Date"] < pd.Timestamp(end))]
    if raw.empty:
        res = DownloadResult(symbol, "empty", 0, source=source, message="No rows in requested range.")
        _write_metadata(res, start, end, db_path)
        return res
    if is_index:
        n = db.upsert_index_prices(raw, symbol, source, db_path)
        out = raw[["Date", "Open", "High", "Low", "Close"]]
    else:
        out = standardize_stock_frame(raw, symbol, sector)
        n = db.upsert_stock_prices(out, source, db_path)
        db.register_custom_stock(symbol, sector=sector, db_path=db_path)
    if csv_dir is not None:
        csv_dir.mkdir(parents=True, exist_ok=True)
        path = csv_dir / f"{file_stem(symbol)}.csv"
        if status == "updated" and path.exists():
            old = pd.read_csv(path, parse_dates=["Date"])
            out = pd.concat([old[old["Date"] < out["Date"].min()], out]).drop_duplicates("Date", keep="last")
        out.to_csv(path, index=False)
    res = DownloadResult(symbol, status, n, str(raw["Date"].min().date()), str(raw["Date"].max().date()), source,
                         "; ".join(validate_date_range(raw, dl_start, end, symbol)))
    _write_metadata(res, start, end, db_path)
    return res


def collect_universe(stocks: list[str], start: str, end: str, db_path=None, csv_dir: Path | None = None,
                     include_benchmark: bool = True, incremental: bool = True) -> list[DownloadResult]:
    """Download several stocks in parallel (bounded) plus the benchmark. Returns per-symbol results."""
    s = get_settings()
    db.initialize_database(db_path)
    workers = int(s.raw["data"]["max_parallel_downloads"])
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda t: collect_symbol(t, start, end, db_path=db_path, csv_dir=csv_dir,
                                                         incremental=incremental), stocks))
    if include_benchmark:
        results.append(collect_symbol(s.benchmark, start, end, is_index=True, db_path=db_path, csv_dir=csv_dir,
                                      incremental=incremental))
    for r in results:
        log.info("%-15s %-10s rows=%-6s %s", r.stock, r.status, r.rows, r.message[:120])
    return results


def results_frame(results: list[DownloadResult]) -> pd.DataFrame:
    return pd.DataFrame([asdict(r) for r in results])

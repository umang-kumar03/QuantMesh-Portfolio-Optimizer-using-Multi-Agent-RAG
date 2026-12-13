"""Bind live development inputs to one complete Yahoo download and its processed output."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from quantmesh.config import get_settings
from quantmesh.utils.symbols import file_stem


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_path() -> Path:
    return get_settings().path("raw_dir") / "live_snapshot.json"


def record_snapshot(results, start, end):
    s = get_settings()
    symbols = set(s.universe())
    if s.data_mode != "live" or len(symbols) != 30 or s.benchmark != "^NSEI":
        raise ValueError("Expected 30 live NSE companies and the Nifty 50")
    if len(results) != 31 or {r.stock for r in results} != symbols | {s.benchmark}:
        raise ValueError("Incomplete universe")
    files = {}
    for r in results:
        if r.source != "yahoo" or r.status != "downloaded" or not r.rows:
            raise ValueError(f"Fresh Yahoo data required for {r.stock}")
        path = snapshot_path().parent / f"{file_stem(r.stock)}.csv"
        frame = pd.read_csv(path, parse_dates=["Date"])
        days = frame.Date
        prices = ["Open", "High", "Low", "Close"]
        if r.stock != s.benchmark:
            prices.append("Adj_Close")
            if not frame.Stock.eq(r.stock).all() or not np.isfinite(frame.Volume).all() or (frame.Volume < 0).any():
                raise ValueError(f"Invalid stock or volume for {r.stock}")
        if (
            len(frame) != r.rows
            or days.isna().any()
            or not days.is_unique
            or not days.is_monotonic_increasing
            or not pd.Timestamp(start) <= days.min() <= pd.Timestamp(start) + pd.Timedelta(days=7)
            or not pd.Timestamp(end) - pd.Timedelta(days=4) <= days.max() < pd.Timestamp(end)
            or not np.isfinite(frame[prices]).all().all()
            or (frame[prices] <= 0).any().any()
        ):
            raise ValueError(f"Invalid dates, row count or prices for {r.stock}")
        files[r.stock] = {
            "rows": len(frame),
            "first": str(days.min().date()),
            "last": str(days.max().date()),
            "sha256": digest(path),
        }
    snapshot_path().write_text(json.dumps({"provider": "yahoo", "start": start, "end": end, "files": files}, indent=2))


def verify_snapshot():
    s = get_settings()
    path = snapshot_path()
    if not path.is_file():
        raise FileNotFoundError("No complete live snapshot. Run scripts/download_market_data.py first.")
    meta = json.loads(path.read_text())
    cfg = s.raw["data"]
    symbols = set(s.universe()) | {s.benchmark}
    if (
        s.data_mode != "live"
        or meta["provider"] != "yahoo"
        or len(symbols) != 31
        or set(meta["files"]) != symbols
        or meta["start"] != cfg["start_date"]
        or meta["end"] != cfg["end_date"]
    ):
        raise ValueError("Run the complete live download for the configured universe and dates")
    for symbol, info in meta["files"].items():
        if digest(path.parent / f"{file_stem(symbol)}.csv") != info["sha256"]:
            raise ValueError(f"Snapshot changed for {symbol}")
    return digest(path)

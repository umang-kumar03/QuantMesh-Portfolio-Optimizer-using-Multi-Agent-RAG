"""Automatic data cleaning and data-quality reporting.

Rules (documented in docs/DATA_PIPELINE.md):
* Raw data is never modified in place; cleaning works on a copy.
* Removed: exact duplicate (Stock, Date) keys (last copy kept), rows with missing/non-positive prices,
  negative volume, zero volume on non-benchmark dates, or impossible OHLC (High < Low, or High/Low inconsistent with Open/Close beyond 0.5%).
* Flagged only (kept): extreme daily returns, adjustment-factor jumps (corporate actions),
  rows without a matching benchmark date (benchmark columns stay NaN; never forward-filled).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantmesh.data.basis import price_field

PRICE_COLS = ["Open", "High", "Low", "Close", "Adj_Close"]
NUMERIC_COLS = PRICE_COLS + ["Volume"]
OHLC_TOLERANCE = 0.005


def clean_stock_data(df: pd.DataFrame, extreme_threshold: float = 0.20) -> tuple[pd.DataFrame, dict]:
    raw_n = int(len(df))
    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.normalize()
    price = price_field(out)
    prices = PRICE_COLS if price == "Adj_Close" else PRICE_COLS[:-1]
    for c in prices + ["Volume"] + [c for c in ["Nifty_Open", "Nifty_High", "Nifty_Low", "Nifty_Close"] if c in out]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    missing = {c: int(out[c].isna().sum()) for c in out.columns if out[c].isna().any()}
    bad_date = out["Date"].isna()

    out = out.sort_values(["Stock", "Date"]).reset_index(drop=True)
    dup_mask = out.duplicated(["Stock", "Date"], keep="last")
    duplicates = int(dup_mask.sum())
    out = out[~dup_mask & out["Date"].notna()]

    price_missing = out[prices].isna().any(axis=1)
    non_positive = (out[prices] <= 0).any(axis=1)
    neg_volume = out["Volume"] < 0
    hi_lo = out["High"] < out["Low"]
    hi_bad = out["High"] < out[["Open", "Close"]].max(axis=1) * (1 - OHLC_TOLERANCE)
    lo_bad = out["Low"] > out[["Open", "Close"]].min(axis=1) * (1 + OHLC_TOLERANCE)
    # Exclude zero-volume quotes on dates absent from the benchmark calendar.
    closed = out["Volume"].eq(0) & out["Nifty_Close"].isna() if "Nifty_Close" in out else pd.Series(False, index=out.index)
    invalid = closed | price_missing | non_positive | neg_volume | hi_lo | hi_bad | lo_bad
    invalid_breakdown = {
        "zero_volume_without_benchmark": int(closed.sum()),
        "missing_price": int(price_missing.sum()), "non_positive_price": int(non_positive.sum()),
        "negative_volume": int(neg_volume.sum()), "high_below_low": int(hi_lo.sum()),
        "ohlc_inconsistent": int((hi_bad | lo_bad).sum()),
    }
    invalid_rows = out[invalid].copy()
    out = out[~invalid].copy()

    # Flags (kept)
    ret = out.groupby("Stock")[price].pct_change()
    out["Extreme_Return_Flag"] = (ret.abs() > extreme_threshold).astype(int)
    factor = out[price] / out["Close"]
    factor_jump = factor.groupby(out["Stock"]).pct_change().abs() > 0.02
    benchmark_missing = int(out["Nifty_Close"].isna().sum()) if "Nifty_Close" in out else None

    report = {
        "raw_records": raw_n,
        "missing_values": missing,
        "invalid_dates": int(bad_date.sum()),
        "duplicate_records": duplicates,
        "invalid_records": int(invalid.sum()),
        "invalid_breakdown": invalid_breakdown,
        "flagged_extreme_returns": int(out["Extreme_Return_Flag"].sum()),
        "flagged_corporate_action_days": int(factor_jump.sum()),
        "rows_missing_benchmark": benchmark_missing,
        "removed_records": raw_n - int(len(out)),
        "cleaned_records": int(len(out)),
        "final_usable_records": int(len(out)),
        "stocks": int(out["Stock"].nunique()),
    }
    report["_invalid_sample"] = invalid_rows.head(20)
    return out.reset_index(drop=True), report


def quality_report_frame(report: dict) -> pd.DataFrame:
    rows = []
    for k, v in report.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict):
            for kk, vv in v.items():
                rows.append({"Metric": f"{k}.{kk}", "Value": vv})
        else:
            rows.append({"Metric": k, "Value": v})
    return pd.DataFrame(rows)


def per_stock_counts(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("Stock")
    return pd.DataFrame({"Records": g.size(), "First_Date": g["Date"].min(), "Last_Date": g["Date"].max()}).reset_index()


def sufficient_history(df: pd.DataFrame, min_rows: int) -> dict[str, bool]:
    counts = df.groupby("Stock").size()
    return {s: bool(n >= min_rows) for s, n in counts.items()}


def finite_or_nan(x: pd.Series) -> pd.Series:
    return x.replace([np.inf, -np.inf], np.nan)

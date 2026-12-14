"""Financial feature engineering — the single feature pipeline used everywhere.

``generate_features(stock_data, market_data)`` is used for training, validation, testing, seen and
unseen inference, application analysis and backtesting. Every feature at date t uses only
information available at the close of t (no centred windows, no negative shifts).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantmesh.data.basis import price_field

FEATURE_COLUMNS: list[str] = [
    "Return_1D", "Return_5D", "Return_10D", "Return_20D",
    "Lag_Return_1", "Lag_Return_2", "Lag_Return_3",
    "SMA_Ratio_10", "SMA_Ratio_20", "SMA_Ratio_50",
    "Volatility_10D", "Volatility_20D", "RSI_14", "MACD_Ratio", "MACD_Signal_Ratio",
    "Volume_Ratio_20", "Intraday_Range", "Market_Return", "Relative_Return", "Rolling_Beta_60",
]

FEATURE_DESCRIPTIONS: dict[str, str] = {
    "Return_1D": "Adj_Close(t) / Adj_Close(t-1) - 1",
    "Return_5D": "Adj_Close(t) / Adj_Close(t-5) - 1",
    "Return_10D": "Adj_Close(t) / Adj_Close(t-10) - 1",
    "Return_20D": "Adj_Close(t) / Adj_Close(t-20) - 1",
    "Lag_Return_1": "Return_1D(t-1): previous daily return",
    "Lag_Return_2": "Return_1D(t-2)",
    "Lag_Return_3": "Return_1D(t-3)",
    "SMA_Ratio_10": "Adj_Close / SMA10(Adj_Close) - 1",
    "SMA_Ratio_20": "Adj_Close / SMA20(Adj_Close) - 1",
    "SMA_Ratio_50": "Adj_Close / SMA50(Adj_Close) - 1",
    "Volatility_10D": "Std. dev. of daily returns over 10 days (daily units, not annualised)",
    "Volatility_20D": "Std. dev. of daily returns over 20 days (daily units)",
    "RSI_14": "Wilder's 14-day Relative Strength Index on Adj_Close (0-100)",
    "MACD_Ratio": "(EMA12 - EMA26) / Adj_Close",
    "MACD_Signal_Ratio": "EMA9(EMA12 - EMA26) / Adj_Close",
    "Volume_Ratio_20": "Volume / 20-day average volume",
    "Intraday_Range": "(High - Low) / Open, unadjusted same-day prices",
    "Market_Return": "Nifty 50 Close(t) / Close(t-1) - 1, computed once per market date",
    "Relative_Return": "Return_1D - Market_Return",
    "Rolling_Beta_60": "Cov(r_stock, r_market) / Var(r_market) over 60 days",
}

MIN_HISTORY_FOR_FEATURES = 61  # SMA50 and 60-day beta need this many observations


def market_returns(market_data: pd.DataFrame) -> pd.DataFrame:
    m = market_data[["Date", "Close"]].dropna().copy()
    m["Date"] = pd.to_datetime(m["Date"]).dt.normalize()
    m = m.drop_duplicates("Date").sort_values("Date")
    m["Market_Return"] = m["Close"].pct_change()
    return m[["Date", "Market_Return"]]


def _rsi(price: pd.Series, window: int = 14) -> pd.Series:
    delta = price.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    return rsi.where(avg_loss != 0, 100.0).where(avg_gain.notna())


def _per_stock(g: pd.DataFrame) -> pd.DataFrame:
    g = g.sort_values("Date").copy()
    p = g[price_field(g)]
    r = p.pct_change()
    g["Return_1D"] = r
    for k in (5, 10, 20):
        g[f"Return_{k}D"] = p / p.shift(k) - 1
    for k in (1, 2, 3):
        g[f"Lag_Return_{k}"] = r.shift(k)
    for w in (10, 20, 50):
        g[f"SMA_Ratio_{w}"] = p / p.rolling(w, min_periods=w).mean() - 1
    g["Volatility_10D"] = r.rolling(10, min_periods=10).std()
    g["Volatility_20D"] = r.rolling(20, min_periods=20).std()
    g["RSI_14"] = _rsi(p, 14)
    ema12 = p.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = p.ewm(span=26, adjust=False, min_periods=26).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False, min_periods=9).mean()
    g["MACD_Ratio"] = macd / p
    g["MACD_Signal_Ratio"] = signal / p
    avg_vol = g["Volume"].rolling(20, min_periods=20).mean()
    g["Volume_Ratio_20"] = g["Volume"] / avg_vol.replace(0, np.nan)
    g["Intraday_Range"] = (g["High"] - g["Low"]) / g["Open"]
    g["Relative_Return"] = r - g["Market_Return"]
    cov = r.rolling(60, min_periods=60).cov(g["Market_Return"])
    var = g["Market_Return"].rolling(60, min_periods=60).var()
    g["Rolling_Beta_60"] = cov / var.replace(0, np.nan)
    return g


def generate_features(stock_data: pd.DataFrame, market_data: pd.DataFrame) -> pd.DataFrame:
    """Compute the 20 features for every stock in ``stock_data``.

    stock_data: Date, Stock, Open, High, Low, Close, Adj_Close, Volume (Sector optional).
    market_data: Date, Close for the benchmark (Nifty 50).
    Rows lacking enough history keep NaN features; callers decide whether to drop them.
    """
    required = {"Date", "Stock", "Open", "High", "Low", price_field(stock_data), "Volume"}
    missing = required - set(stock_data.columns)
    if missing:
        raise ValueError(f"stock_data is missing columns: {sorted(missing)}")
    s = stock_data.drop(columns=[c for c in ["Market_Return"] if c in stock_data.columns]).copy()
    s["Date"] = pd.to_datetime(s["Date"]).dt.normalize()
    s = s.merge(market_returns(market_data), on="Date", how="left")  # no forward fill
    parts = [_per_stock(g) for _, g in s.groupby("Stock", sort=True)]
    out = pd.concat(parts, ignore_index=True) if parts else s.assign(**{c: np.nan for c in FEATURE_COLUMNS})
    out[FEATURE_COLUMNS] = out[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan)
    return out.sort_values(["Stock", "Date"]).reset_index(drop=True)


def complete_feature_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df.dropna(subset=FEATURE_COLUMNS)


def latest_feature_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Most recent row per stock with a complete feature vector (used for live inference)."""
    comp = complete_feature_rows(df)
    return comp.sort_values("Date").groupby("Stock").tail(1).reset_index(drop=True)


def check_feature_compatibility(df: pd.DataFrame, expected: list[str]) -> tuple[bool, list[str]]:
    missing = [c for c in expected if c not in df.columns]
    return (len(missing) == 0, missing)

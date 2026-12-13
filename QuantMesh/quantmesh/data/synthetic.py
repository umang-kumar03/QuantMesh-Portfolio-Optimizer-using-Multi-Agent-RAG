"""SYNTHETIC market data for explicitly labelled tests and offline demonstrations ONLY.

This generator is never used as a silent replacement for unavailable real data. It is selected only
when the data mode is explicitly set to ``synthetic_demo`` (or inside tests). Every row it produces
carries Source = 'SYNTHETIC_DEMO'.

Model: a one-factor market model with sector factors and GARCH-like volatility clustering.
r_i,t = beta_i * m_t + gamma_i * s_sector,t + e_i,t. Returns contain no deliberately planted
predictability, so any ML "skill" on synthetic data should be near zero.
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

SYNTHETIC_SOURCE = "SYNTHETIC_DEMO"


def _seed(name: str, base: int = 42) -> int:
    return (int(hashlib.sha256(name.encode()).hexdigest()[:8], 16) + base) % (2**32)


SYNTH_ORIGIN = "2018-01-01"   # every series is generated from this fixed origin and then sliced,
SYNTH_HORIZON = "2030-12-31"  # so repeated or incremental requests return identical values


def trading_calendar(start: str, end: str) -> pd.DatetimeIndex:
    return pd.bdate_range(start=start, end=pd.Timestamp(end) - pd.Timedelta(days=1))


def _full_calendar() -> pd.DatetimeIndex:
    return trading_calendar(SYNTH_ORIGIN, SYNTH_HORIZON)


def _slice(df: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    m = (df["Date"] >= pd.Timestamp(start)) & (df["Date"] < pd.Timestamp(end))
    return df[m].reset_index(drop=True)


def _market_returns(dates: pd.DatetimeIndex, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(dates)
    r = np.empty(n)
    var = 0.0001
    omega, alpha, beta = 0.000002, 0.08, 0.90
    prev = 0.0
    for t in range(n):
        var = omega + alpha * prev**2 + beta * var
        prev = rng.standard_t(6) * np.sqrt(var * 4 / 6)
        r[t] = 0.0004 + prev
    return r


def _sector_returns(dates: pd.DatetimeIndex, sector: str) -> np.ndarray:
    rng = np.random.default_rng(_seed("sector:" + sector))
    return rng.normal(0.0, 0.006, len(dates))


def synthetic_market(start: str, end: str) -> pd.DataFrame:
    dates = _full_calendar()
    r = _market_returns(dates)
    close = 17000 * np.cumprod(1 + r)
    rng = np.random.default_rng(11)
    open_ = close / (1 + r) * (1 + rng.normal(0, 0.002, len(r)))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, len(r))))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, len(r))))
    return _slice(pd.DataFrame({"Date": dates, "Open": open_, "High": high, "Low": low, "Close": close,
                                "Source": SYNTHETIC_SOURCE}), start, end)


def synthetic_stock(symbol: str, sector: str, start: str, end: str) -> pd.DataFrame:
    dates = _full_calendar()
    m = _market_returns(dates)
    s = _sector_returns(dates, sector)
    rng = np.random.default_rng(_seed(symbol))
    beta = rng.uniform(0.6, 1.3)
    gamma = rng.uniform(0.5, 1.2)
    idio_vol = rng.uniform(0.008, 0.018)
    drift = rng.normal(0.0002, 0.0003)
    eps = rng.standard_t(5, len(dates)) * idio_vol * np.sqrt(3 / 5)
    r = drift + beta * (m - 0.0004) + gamma * s + eps
    r = np.clip(r, -0.25, 0.25)
    adj = rng.uniform(200, 4000) * np.cumprod(1 + r)
    # A single dividend-like adjustment so Close and Adj_Close differ (adjusted history is lower before ex-date).
    ex_idx = int(np.searchsorted(dates, pd.Timestamp("2024-06-03")))
    factor = np.where(np.arange(len(dates)) < ex_idx, 0.99, 1.0)
    close = adj / factor
    open_ = close / (1 + r) * (1 + rng.normal(0, 0.003, len(r)))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, len(r))))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, len(r))))
    volume = np.round(rng.lognormal(14, 0.5, len(r)))
    return _slice(pd.DataFrame({"Date": dates, "Open": open_, "High": high, "Low": low, "Close": close,
                                "Adj_Close": adj, "Volume": volume, "Stock": symbol, "Sector": sector,
                                "Source": SYNTHETIC_SOURCE}), start, end)

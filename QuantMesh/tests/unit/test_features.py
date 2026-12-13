import pandas as pd
import pytest

from quantmesh.features.engineering import FEATURE_COLUMNS, generate_features, latest_feature_rows
from quantmesh.features.targets import create_targets
from tests.conftest import make_panel


def test_exactly_twenty_features():
    assert len(FEATURE_COLUMNS) == 20 and len(set(FEATURE_COLUMNS)) == 20


def test_feature_formulas(panel):
    panel_, market = panel
    f = generate_features(panel_, market)
    g = f[f["Stock"] == "TCS.NS"].reset_index(drop=True)
    p = g["Adj_Close"]
    i = 100
    assert g.loc[i, "Return_5D"] == pytest.approx(p[i] / p[i - 5] - 1)
    assert g.loc[i, "Lag_Return_2"] == pytest.approx(p[i - 2] / p[i - 3] - 1)
    assert g.loc[i, "SMA_Ratio_20"] == pytest.approx(p[i] / p[i - 19:i + 1].mean() - 1)
    assert g.loc[i, "Volatility_10D"] == pytest.approx(p.pct_change()[i - 9:i + 1].std())
    assert g.loc[i, "Intraday_Range"] == pytest.approx((g.loc[i, "High"] - g.loc[i, "Low"]) / g.loc[i, "Open"])
    mret = market.set_index("Date")["Close"].pct_change()
    assert g.loc[i, "Market_Return"] == pytest.approx(mret.loc[g.loc[i, "Date"]])
    assert g.loc[i, "Relative_Return"] == pytest.approx(g.loc[i, "Return_1D"] - g.loc[i, "Market_Return"])
    ema12 = p.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = p.ewm(span=26, adjust=False, min_periods=26).mean()
    assert g.loc[i, "MACD_Ratio"] == pytest.approx((ema12[i] - ema26[i]) / p[i])
    assert f["RSI_14"].dropna().between(0, 100).all()


def test_rolling_beta_recovers_known_beta():
    stock, market = make_panel(("TCS.NS",), n=200)
    recent = stock.Adj_Close.pct_change().tail(60)
    index = market.Close.pct_change().tail(60)
    expected = recent.cov(index) / index.var()
    f = generate_features(stock, market)
    assert f["Rolling_Beta_60"].iloc[-1] == pytest.approx(expected, rel=1e-6)


def test_groupwise_no_cross_stock_contamination(panel):
    panel_, market = panel
    both = generate_features(panel_, market)
    alone = generate_features(panel_[panel_["Stock"] == "INFY.NS"], market)
    a = both[both["Stock"] == "INFY.NS"].reset_index(drop=True)[FEATURE_COLUMNS]
    pd.testing.assert_frame_equal(a, alone.reset_index(drop=True)[FEATURE_COLUMNS])


def test_no_future_leakage_and_train_inference_consistency(panel):
    """Features at date t must not change when data after t is altered or removed."""
    panel_, market = panel
    cut = panel_["Date"].sort_values().unique()[300]
    full = generate_features(panel_, market)
    trunc = generate_features(panel_[panel_["Date"] <= cut], market[market["Date"] <= cut])
    altered = panel_.copy()
    altered.loc[altered["Date"] > cut, ["Adj_Close", "Close", "Open", "High", "Low"]] *= 3
    alt = generate_features(altered, market)
    for other in (trunc, alt):
        x = full[full["Date"] <= cut].reset_index(drop=True)[FEATURE_COLUMNS]
        y = other[other["Date"] <= cut].reset_index(drop=True)[FEATURE_COLUMNS]
        pd.testing.assert_frame_equal(x, y)


def test_insufficient_history_yields_no_complete_rows(panel):
    panel_, market = panel
    short = panel_.groupby("Stock").head(40)
    f = generate_features(short, market)
    assert latest_feature_rows(f).empty


def test_target_creation(panel):
    panel_, market = panel
    t = create_targets(generate_features(panel_, market), 20)
    g = t[t["Stock"] == "ITC.NS"].reset_index(drop=True)
    assert g.loc[10, "Target_Return_20D"] == pytest.approx(g.loc[30, "Adj_Close"] / g.loc[10, "Adj_Close"] - 1)
    assert g.loc[10, "Target_Date"] == g.loc[30, "Date"]
    assert g["Target_Return_20D"].tail(20).isna().all() and g["Target_Return_20D"].iloc[-21:-20].notna().all()
    assert "Target_Return_20D" not in FEATURE_COLUMNS

import pandas as pd
import pytest

from quantmesh.data.quality import clean_stock_data
from quantmesh.database import db
from quantmesh.database.sql_pipeline import (
    build_master_table,
    build_union_sql,
    integrate_frames,
    integrate_market,
    load_staging_tables,
)
from quantmesh.utils.symbols import InvalidTickerError, file_stem, normalize_symbol
from tests.conftest import make_panel


def test_ticker_normalisation_and_validation():
    assert normalize_symbol(" reliance ") == "RELIANCE.NS"
    assert normalize_symbol("M&M.NS") == "M&M.NS"
    assert normalize_symbol("bajaj-auto") == "BAJAJ-AUTO.NS"
    for bad in ["", "^NSEI", "DROP TABLE;", "A" * 30]:
        with pytest.raises(InvalidTickerError):
            normalize_symbol(bad)
    assert file_stem("M&M.NS") == "M_AND_M" and file_stem("^NSEI") == "NIFTY50"


def test_validate_ticker_live_and_format():
    from quantmesh.data.collector import validate_ticker
    ok, _, sym = validate_ticker("titan")
    assert ok and sym == "TITAN.NS"
    assert validate_ticker("^NSEI")[0] is False


def test_cleaning_duplicates_invalid_and_flags():
    p, _ = make_panel(("TCS.NS",), n=50)
    dirty = pd.concat([p, p.iloc[[5]]], ignore_index=True)                 # duplicate key
    dirty.loc[10, "Close"] = -1                                            # invalid price
    dirty.loc[11, "Volume"] = -5                                           # negative volume
    dirty.loc[12, ["High", "Low"]] = [1.0, 2.0]                            # High < Low
    dirty.loc[13, "Adj_Close"] = None                                      # missing
    dirty.loc[30:, "Adj_Close"] *= 1.5                                     # genuine-looking jump at row 30
    cleaned, rep = clean_stock_data(dirty, extreme_threshold=0.2)
    assert rep["duplicate_records"] == 1
    assert rep["invalid_records"] == 4
    assert rep["flagged_extreme_returns"] >= 1                             # flagged...
    assert len(cleaned) == 50 - 4                                          # ...but not removed
    assert rep["missing_values"]["Adj_Close"] == 1
    assert cleaned.duplicated(["Stock", "Date"]).sum() == 0
    assert len(dirty) == 51                                                # raw input preserved


def test_database_upsert_is_idempotent_and_parameterised():
    db.initialize_database()
    p, m = make_panel(("DABUR.NS",), n=30)
    assert db.upsert_stock_prices(p, "TEST") == 30
    db.upsert_stock_prices(p, "TEST")
    n = db.query_df("SELECT COUNT(*) n FROM Stock_Prices WHERE Stock = ?", ["DABUR.NS"]).iloc[0]["n"]
    assert n == 30
    # parameterised query treats injection text as a literal value
    assert db.query_df("SELECT * FROM Stock_Prices WHERE Stock = ?", ["x' OR '1'='1"]).empty
    p2 = p.copy()
    p2["Close"] = p2["Close"] * 2
    db.upsert_stock_prices(p2, "TEST")
    got = db.load_stock_prices(["DABUR.NS"])
    assert len(got) == 30 and got["Close"].iloc[0] == pytest.approx(p2["Close"].iloc[0])


def test_sql_union_all_and_left_join_report():
    db.initialize_database()
    panel, market = make_panel(("TCS.NS", "INFY.NS"), n=40)
    frames = {s: g for s, g in panel.groupby("Stock")}
    tables = load_staging_tables(frames)
    assert "UNION ALL" in build_union_sql(tables)
    assert build_master_table(tables) == 80
    db.execute("DELETE FROM Market_Index_Prices WHERE Index_Symbol='^NSEI'")
    db.upsert_index_prices(market.iloc[:-3], "^NSEI", "TEST")              # 3 benchmark dates missing
    integrated, rep = integrate_market()
    assert rep["total_rows"] == 80 and rep["unmatched_rows"] == 6
    assert integrated["Nifty_Close"].isna().sum() == 6                     # not forward-filled


def test_in_memory_integration_matches_and_dates_aligned():
    panel, market = make_panel(("TCS.NS",), n=20)
    out, rep = integrate_frames(panel, market.drop(index=[3]))
    assert rep["unmatched_rows"] == 1
    assert out.loc[out["Date"] == market["Date"].iloc[3], "Nifty_Close"].isna().all()


def test_live_download_retries_network_errors_and_never_substitutes(monkeypatch):
    """Live mode: network errors are retried then reported; no synthetic data is ever returned."""
    from quantmesh.config import get_settings
    from quantmesh.data import collector

    s = get_settings()
    monkeypatch.setitem(s.raw["data"], "mode", "live")
    monkeypatch.setitem(s.raw["data"], "retry_backoff_seconds", 0)
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise ConnectionError("CONNECT tunnel failed")
    monkeypatch.setattr(collector, "_yahoo_download", boom)
    with pytest.raises(collector.DataUnavailableError, match="network error"):
        collector.download_with_retries("TCS.NS", "2024-01-01", "2024-02-01")
    assert calls["n"] == s.raw["data"]["download_retries"]

    calls["n"] = 0

    def empty(*a, **k):
        calls["n"] += 1
        return pd.DataFrame()
    monkeypatch.setattr(collector, "_yahoo_download", empty)
    with pytest.raises(collector.DataUnavailableError, match="no rows"):
        collector.download_with_retries("ZZZZ.NS", "2024-01-01", "2024-02-01")
    assert calls["n"] == 1                                                 # empty data is not retried
    res = collector.collect_symbol("ZZZZ.NS", "2024-01-01", "2024-02-01")
    assert res.status == "failed" and res.rows == 0                        # reported, not substituted

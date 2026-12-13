"""Educational SQL workflow: per-stock staging tables -> UNION ALL -> Master_Stock_Data -> LEFT JOIN Nifty."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from quantmesh.database.db import connect, query_df, run_sql_file
from quantmesh.utils.symbols import file_stem


def staging_table_name(stock: str) -> str:
    return f"raw_{file_stem(stock)}"


def load_staging_tables(frames: dict[str, pd.DataFrame], db_path: str | Path | None = None) -> list[str]:
    """Create one raw staging table per stock (raw_TCS, raw_INFY, ...). Preserves raw data as downloaded."""
    names = []
    with connect(db_path) as conn:
        for stock, df in frames.items():
            name = staging_table_name(stock)
            out = df[["Date", "Stock", "Sector", "Open", "High", "Low", "Close", "Adj_Close", "Volume"]].copy()
            out["Date"] = pd.to_datetime(out["Date"]).dt.strftime("%Y-%m-%d")
            out.to_sql(name, conn, if_exists="replace", index=False)
            names.append(name)
    return names


def build_union_sql(tables: list[str]) -> str:
    cols = "Date, Stock, Sector, Open, High, Low, Close, Adj_Close, Volume"
    selects = [f'SELECT {cols} FROM "{t}"' for t in tables]
    return f"INSERT INTO Master_Stock_Data ({cols})\n" + "\nUNION ALL\n".join(selects) + ";"


def build_master_table(tables: list[str], db_path: str | Path | None = None) -> int:
    if not tables:
        raise ValueError("No staging tables to combine.")
    with connect(db_path) as conn:
        conn.execute("DELETE FROM Master_Stock_Data")
        conn.execute(build_union_sql(tables))
    return int(query_df("SELECT COUNT(*) AS n FROM Master_Stock_Data", db_path=db_path).iloc[0]["n"])


def load_index_staging(nifty: pd.DataFrame, db_path: str | Path | None = None) -> None:
    from quantmesh.database.db import upsert_index_prices
    upsert_index_prices(nifty, "^NSEI", source=str(nifty.get("Source", pd.Series(["yahoo"])).iloc[0]), db_path=db_path)


def integrate_market(db_path: str | Path | None = None) -> tuple[pd.DataFrame, dict]:
    """Create the Integrated_Stock_Data view (LEFT JOIN with Nifty50) and return it with a match report."""
    run_sql_file("03_market_integration.sql", db_path)
    df = query_df("SELECT * FROM Integrated_Stock_Data ORDER BY Stock, Date", db_path=db_path)
    df["Date"] = pd.to_datetime(df["Date"])
    unmatched = df[df["Nifty_Close"].isna()]
    report = {
        "total_rows": int(len(df)),
        "matched_rows": int(df["Nifty_Close"].notna().sum()),
        "unmatched_rows": int(len(unmatched)),
        "unmatched_dates": sorted(unmatched["Date"].dt.strftime("%Y-%m-%d").unique().tolist())[:50],
    }
    return df, report


def integrate_frames(stock_df: pd.DataFrame, market_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Same LEFT JOIN executed in-memory with pandas (used by the live application path)."""
    s = stock_df.copy()
    m = market_df[["Date", "Open", "High", "Low", "Close"]].rename(
        columns={"Open": "Nifty_Open", "High": "Nifty_High", "Low": "Nifty_Low", "Close": "Nifty_Close"})
    s["Date"] = pd.to_datetime(s["Date"]).dt.normalize()
    m["Date"] = pd.to_datetime(m["Date"]).dt.normalize()
    out = s.merge(m, on="Date", how="left")
    unmatched = out[out["Nifty_Close"].isna()]
    report = {
        "total_rows": int(len(out)),
        "matched_rows": int(out["Nifty_Close"].notna().sum()),
        "unmatched_rows": int(len(unmatched)),
        "unmatched_dates": sorted(unmatched["Date"].dt.strftime("%Y-%m-%d").unique().tolist())[:50],
    }
    return out.sort_values(["Stock", "Date"]).reset_index(drop=True), report

"""SQLite access layer: schema initialisation, parameterised queries and idempotent upserts."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from quantmesh.config import PROJECT_ROOT, get_settings

SQL_DIR = PROJECT_ROOT / "sql"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    path = Path(db_path) if db_path else get_settings().database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(resolve_db_path(db_path), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def get_engine(db_path: str | Path | None = None) -> Engine:
    return create_engine(f"sqlite:///{resolve_db_path(db_path)}")


def run_sql_file(name: str, db_path: str | Path | None = None) -> None:
    script = (SQL_DIR / name).read_text(encoding="utf-8")
    with connect(db_path) as conn:
        conn.executescript(script)


def initialize_database(db_path: str | Path | None = None) -> Path:
    """Create every table, view and index. Idempotent."""
    path = resolve_db_path(db_path)
    run_sql_file("01_schema.sql", path)
    run_sql_file("06_indexes.sql", path)
    _seed_stock_master(path)
    return path


def _seed_stock_master(db_path: Path) -> None:
    s = get_settings()
    unseen = set(s.unseen_stocks)
    rows = [(t, meta["name"], meta["sector"], 1, int(t in unseen)) for t, meta in s.universe().items()]
    with connect(db_path) as conn:
        conn.executemany(
            """INSERT INTO Stock_Master (Stock, Company_Name, Sector, In_Universe, Is_Unseen_Holdout)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(Stock) DO UPDATE SET Company_Name=excluded.Company_Name, Sector=excluded.Sector,
               In_Universe=excluded.In_Universe, Is_Unseen_Holdout=excluded.Is_Unseen_Holdout""",
            rows,
        )


def register_custom_stock(stock: str, name: str | None = None, sector: str = "Custom",
                          db_path: str | Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """INSERT INTO Stock_Master (Stock, Company_Name, Sector, In_Universe, Is_Unseen_Holdout)
               VALUES (?, ?, ?, 0, 0) ON CONFLICT(Stock) DO NOTHING""",
            (stock, name or stock, sector),
        )


def query_df(sql: str, params: Iterable | dict | None = None, db_path: str | Path | None = None) -> pd.DataFrame:
    with connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def execute(sql: str, params: Iterable | dict = (), db_path: str | Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.execute(sql, params)


def upsert_stock_prices(df: pd.DataFrame, source: str, db_path: str | Path | None = None) -> int:
    """Idempotent upsert on the composite key (Stock, Date)."""
    if df.empty:
        return 0
    ts = now_utc()
    cols = ["Stock", "Date", "Open", "High", "Low", "Close", "Adj_Close", "Volume"]
    data = df[cols].copy()
    data["Date"] = pd.to_datetime(data["Date"]).dt.strftime("%Y-%m-%d")
    rows = [tuple(None if pd.isna(v) else v for v in r) + (source, ts) for r in data.itertuples(index=False)]
    with connect(db_path) as conn:
        conn.executemany(
            """INSERT INTO Stock_Prices (Stock, Date, Open, High, Low, Close, Adj_Close, Volume, Source, Downloaded_At)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(Stock, Date) DO UPDATE SET Open=excluded.Open, High=excluded.High, Low=excluded.Low,
               Close=excluded.Close, Adj_Close=excluded.Adj_Close, Volume=excluded.Volume,
               Source=excluded.Source, Downloaded_At=excluded.Downloaded_At""",
            rows,
        )
    return len(rows)


def upsert_index_prices(df: pd.DataFrame, symbol: str, source: str, db_path: str | Path | None = None) -> int:
    if df.empty:
        return 0
    ts = now_utc()
    data = df[["Date", "Open", "High", "Low", "Close"]].copy()
    data["Date"] = pd.to_datetime(data["Date"]).dt.strftime("%Y-%m-%d")
    rows = [(symbol,) + tuple(None if pd.isna(v) else v for v in r) + (source, ts) for r in data.itertuples(index=False)]
    with connect(db_path) as conn:
        conn.executemany(
            """INSERT INTO Market_Index_Prices (Index_Symbol, Date, Open, High, Low, Close, Source, Downloaded_At)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(Index_Symbol, Date) DO UPDATE SET Open=excluded.Open, High=excluded.High,
               Low=excluded.Low, Close=excluded.Close, Source=excluded.Source, Downloaded_At=excluded.Downloaded_At""",
            rows,
        )
    return len(rows)


def load_stock_prices(stocks: list[str], start: str | None = None, end: str | None = None,
                      db_path: str | Path | None = None) -> pd.DataFrame:
    placeholders = ",".join("?" for _ in stocks)
    sql = f"""SELECT p.Date, p.Stock, COALESCE(m.Sector, 'Custom') AS Sector, p.Open, p.High, p.Low, p.Close,
                     p.Adj_Close, p.Volume, p.Source
              FROM Stock_Prices p LEFT JOIN Stock_Master m ON m.Stock = p.Stock
              WHERE p.Stock IN ({placeholders})"""
    params: list = list(stocks)
    if start:
        sql += " AND p.Date >= ?"
        params.append(start)
    if end:
        sql += " AND p.Date < ?"
        params.append(end)
    sql += " ORDER BY p.Stock, p.Date"
    df = query_df(sql, params, db_path)
    df["Date"] = pd.to_datetime(df["Date"])
    return df


def load_index_prices(symbol: str, start: str | None = None, end: str | None = None,
                      db_path: str | Path | None = None) -> pd.DataFrame:
    sql = "SELECT Date, Open, High, Low, Close, Source FROM Market_Index_Prices WHERE Index_Symbol = ?"
    params: list = [symbol]
    if start:
        sql += " AND Date >= ?"
        params.append(start)
    if end:
        sql += " AND Date < ?"
        params.append(end)
    df = query_df(sql + " ORDER BY Date", params, db_path)
    df["Date"] = pd.to_datetime(df["Date"])
    return df


def latest_date(stock: str, db_path: str | Path | None = None, index: bool = False) -> str | None:
    if index:
        df = query_df("SELECT MAX(Date) AS d FROM Market_Index_Prices WHERE Index_Symbol = ?", [stock], db_path)
    else:
        df = query_df("SELECT MAX(Date) AS d FROM Stock_Prices WHERE Stock = ?", [stock], db_path)
    return None if df.empty else df.iloc[0]["d"]


def append_df(df: pd.DataFrame, table: str, db_path: str | Path | None = None, replace: bool = False) -> None:
    """Write a dataframe into an existing table (replace=True clears it first, keeping the schema)."""
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
    with connect(db_path) as conn:
        if replace:
            conn.execute(f'DELETE FROM "{table}"')
        out.to_sql(table, conn, if_exists="append", index=False)

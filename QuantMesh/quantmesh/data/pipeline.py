"""Development-dataset pipeline: CSV snapshots -> SQL staging -> UNION ALL -> LEFT JOIN Nifty ->
cleaning -> features -> targets -> ML-ready dataset. Reproducible because it reads the frozen
CSV snapshots in data/raw rather than re-downloading.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from quantmesh.config import get_settings
from quantmesh.data.provenance import digest, verify_snapshot
from quantmesh.data.quality import clean_stock_data, quality_report_frame
from quantmesh.database import db
from quantmesh.database.sql_pipeline import build_master_table, integrate_market, load_staging_tables
from quantmesh.features.engineering import FEATURE_COLUMNS, generate_features
from quantmesh.features.targets import create_targets
from quantmesh.utils.logging import get_logger
from quantmesh.utils.symbols import file_stem

log = get_logger(__name__)


def raw_dir() -> Path:
    s = get_settings()
    d = s.path("raw_dir")
    return d / "demo_synthetic" if s.is_demo else d


def processed_dir() -> Path:
    s = get_settings()
    d = s.path("processed_dir")
    return d / "demo_synthetic" if s.is_demo else d


def splits_dir() -> Path:
    s = get_settings()
    d = s.path("splits_dir")
    return d / "demo_synthetic" if s.is_demo else d


def load_raw_snapshots(stocks: list[str] | None = None) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, list[str]]:
    s = get_settings()
    stocks = stocks or list(s.universe())
    frames, missing = {}, []
    for t in stocks:
        p = raw_dir() / f"{file_stem(t)}.csv"
        if not p.exists():
            missing.append(t)
            continue
        df = pd.read_csv(p, parse_dates=["Date"])
        df["Stock"] = t
        df["Sector"] = s.universe().get(t, {}).get("sector", "Custom")
        frames[t] = df
    nifty_path = raw_dir() / "NIFTY50.csv"
    if not nifty_path.exists():
        raise FileNotFoundError(f"{nifty_path} not found. Run scripts/download_market_data.py first.")
    nifty = pd.read_csv(nifty_path, parse_dates=["Date"])
    return frames, nifty, missing


def prepare_development_dataset(save: bool = True) -> dict:
    """Run the full development data pipeline. Returns a dict with datasets and reports."""
    s = get_settings()
    db_path = s.database_path
    db.initialize_database(db_path)
    if not s.is_demo:
        snapshot = verify_snapshot()
    frames, nifty, missing = load_raw_snapshots()
    if not frames:
        raise FileNotFoundError("No raw CSV snapshots found. Run scripts/download_market_data.py first.")
    if missing:
        log.warning("Missing raw files (documented, not substituted): %s", missing)

    start, end = s.raw["data"]["start_date"], s.raw["data"]["end_date"]
    for t in frames:
        frames[t] = frames[t][(frames[t]["Date"] >= start) & (frames[t]["Date"] < end)]
    nifty = nifty[(nifty["Date"] >= start) & (nifty["Date"] < end)]

    tables = load_staging_tables(frames, db_path)
    db.execute("DELETE FROM Market_Index_Prices WHERE Index_Symbol = '^NSEI'", db_path=db_path)
    db.upsert_index_prices(nifty, "^NSEI", "SYNTHETIC_DEMO" if s.is_demo else "yahoo", db_path)
    master_rows = build_master_table(tables, db_path)
    integrated, match_report = integrate_market(db_path)

    cleaned, quality = clean_stock_data(integrated, float(s.raw["data"]["extreme_return_threshold"]))
    db.append_df(cleaned, "Cleaned_Stock_Data", db_path, replace=True)

    market = nifty[["Date", "Close"]]
    feats = generate_features(cleaned, market)
    db.append_df(feats[["Date", "Stock", "Sector", "Adj_Close"] + FEATURE_COLUMNS], "Engineered_Features",
                 db_path, replace=True)

    horizon = s.horizon
    with_targets = create_targets(feats, horizon)
    ml_ready = with_targets.dropna(subset=FEATURE_COLUMNS).reset_index(drop=True)
    cols = ["Date", "Stock", "Sector", "Adj_Close"] + FEATURE_COLUMNS + \
           [f"Future_Price_{horizon}D", "Target_Date", f"Target_Return_{horizon}D"]
    ml_ready = ml_ready[cols]
    db.append_df(ml_ready, "ML_Ready_Data", db_path, replace=True)

    quality["master_rows_after_union"] = master_rows
    quality["benchmark_match"] = {k: v for k, v in match_report.items() if k != "unmatched_dates"}
    quality["feature_rows_complete"] = len(ml_ready)
    quality["rows_with_known_target"] = int(ml_ready[f"Target_Return_{horizon}D"].notna().sum())
    quality["missing_raw_files"] = len(missing)

    if save:
        out = processed_dir()
        out.mkdir(parents=True, exist_ok=True)
        cleaned.to_csv(out / "QuantMesh_Cleaned_Dataset.csv", index=False)
        feats.to_csv(out / "QuantMesh_Features.csv", index=False)
        ml_ready.to_csv(out / "QuantMesh_ML_Ready_Dataset.csv", index=False)
        quality_report_frame(quality).to_csv(out / "Data_Quality_Report.csv", index=False)
        pd.DataFrame({"Unmatched_Date": match_report["unmatched_dates"]}).to_csv(
            out / "Unmatched_Benchmark_Dates.csv", index=False)
        if not s.is_demo:
            if set(ml_ready.Stock) != set(s.universe()) or snapshot != verify_snapshot():
                raise ValueError("Incomplete or changed live dataset")
            (out / "live_inputs.json").write_text(json.dumps({
                "snapshot": snapshot, "dataset": digest(out / "QuantMesh_ML_Ready_Dataset.csv")
            }))
    return {"cleaned": cleaned, "features": feats, "ml_ready": ml_ready, "quality": quality,
            "match_report": match_report, "missing_raw": missing}

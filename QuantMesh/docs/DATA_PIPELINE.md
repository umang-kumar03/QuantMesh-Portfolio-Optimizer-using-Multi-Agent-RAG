# Data Pipeline

## Development dataset (reproducible)
1. `scripts/download_market_data.py` — yfinance with `auto_adjust=False`, bounded retries (3, linear backoff), 30 s
   timeout, empty-dataset detection, date-range validation, `Download_Metadata` rows, CSV snapshots in `data/raw/`,
   full development refresh and SHA-256 checksums. Interactive requests use the incremental cache.
   Zero-volume quotes without a corresponding Nifty session are excluded before feature engineering.
   Unavailable tickers are reported and **not substituted**.
2. `scripts/prepare_dataset.py`
   * CSV → one staging table per stock (`raw_TCS`, …) → `Master_Stock_Data` via **UNION ALL**.
   * `Integrated_Stock_Data` view: **LEFT JOIN** with `Nifty50` on `DATE(s.Date) = DATE(n.Date)`; matched/unmatched
     counts and unmatched dates are saved (`Unmatched_Benchmark_Dates.csv`). No forward filling.
   * Cleaning (`clean_stock_data`): type conversion, sorting, duplicate removal (last copy kept), invalid-record removal
     (missing/non-positive prices, negative volume, impossible OHLC), extreme-return flagging (kept), adjustment-factor
     jump counting (possible corporate actions). Report saved as `Data_Quality_Report.csv`.
   * Features → targets (group-wise forward shift on the full chronological data) → drop incomplete feature rows →
     `QuantMesh_ML_Ready_Dataset.csv` and the `ML_Ready_Data` table.
   * Chronological splits with leakage assertions (`data/splits/`).

Because the development pipeline reads frozen CSV snapshots, re-running it gives identical datasets.

## Live application path
`services/steps.data_step`: validates tickers → `collect_symbol` into `Stock_Prices` (cache first) → loads the requested
window (period + 200 calendar days warm-up) → in-memory LEFT JOIN with Nifty → same cleaning → same features →
history sufficiency check (≥ 120 rows; stocks below are excluded with a warning).

## Quality report fields
raw_records, missing_values (per column), invalid_dates, duplicate_records, invalid_records (+ breakdown),
flagged_extreme_returns, flagged_corporate_action_days, rows_missing_benchmark, removed_records, cleaned_records,
final_usable_records.

"""Download the 30-company development universe and Nifty 50 from Yahoo Finance.

Writes per-company CSV snapshots to data/raw/ (frozen development dataset) and upserts into SQLite.
Unavailable tickers are reported, never substituted.
"""
import argparse

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--start", default=None, help="Override start date (YYYY-MM-DD)")
parser.add_argument("--end", default=None, help="Override end date, exclusive (YYYY-MM-DD)")
parser.add_argument("--full-refresh", action="store_true", help="Ignore the local cache")
parser.add_argument("--synthetic-demo", action="store_true",
                    help="Generate clearly labelled SYNTHETIC data instead (offline demonstration only)")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

from quantmesh.config import get_settings
from quantmesh.data.collector import collect_universe, results_frame
from quantmesh.data.pipeline import raw_dir

s = get_settings()
start = args.start or s.raw["data"]["start_date"]
end = args.end or s.raw["data"]["end_date"]
stocks = list(s.universe())
print(f"Downloading {len(stocks)} stocks + {s.benchmark} from {start} to {end} (exclusive) "
      f"[mode={s.data_mode}]")
if not s.is_demo:
    from quantmesh.data.provenance import record_snapshot, snapshot_path
    snapshot_path().unlink(missing_ok=True)
results = collect_universe(stocks, start, end, csv_dir=raw_dir(), incremental=s.is_demo and not args.full_refresh)
frame = results_frame(results)
out = raw_dir() / "download_report.csv"
frame.to_csv(out, index=False)
print(frame[["stock", "status", "rows", "first_date", "last_date", "message"]].to_string(index=False))
failed = frame[frame["status"].isin(["failed", "empty"])]
total = int(frame.loc[frame["stock"] != s.benchmark, "rows"].sum())
print(f"\nStock rows written this run: {total}. Failed/empty: {len(failed)}. Report: {out}")
if len(failed):
    print("The following symbols were NOT downloaded and were NOT substituted:")
    print(failed[["stock", "message"]].to_string(index=False))
    raise SystemExit(1)
if not s.is_demo:
    record_snapshot(results, start, end)

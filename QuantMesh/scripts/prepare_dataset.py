"""Build the development dataset: SQL staging + UNION ALL + Nifty LEFT JOIN + cleaning + features +
targets + chronological splits with leakage assertions."""
import argparse
import json

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--synthetic-demo", action="store_true")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

from quantmesh.data.pipeline import prepare_development_dataset, processed_dir  # noqa: E402
from quantmesh.ml.training import build_and_save_splits  # noqa: E402

res = prepare_development_dataset()
q = {k: v for k, v in res["quality"].items() if not k.startswith("_")}
print("Data quality report:")
print(json.dumps(q, indent=2, default=str))
splits, checks, summary = build_and_save_splits(res["ml_ready"])
print("\nChronological splits:")
print(summary.to_string(index=False))
print("\nLeakage checks passed:")
for c in checks:
    print(" -", c)
print(f"\nSaved to {processed_dir()}")

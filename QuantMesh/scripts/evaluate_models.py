"""Print the saved model's registry entry and evaluation files (no retraining, no test-set tuning)."""
import argparse

from _bootstrap import apply_mode

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--synthetic-demo", action="store_true")
args = parser.parse_args()
apply_mode(args.synthetic_demo)

import json  # noqa: E402

import pandas as pd  # noqa: E402

from quantmesh.config import get_settings  # noqa: E402
from quantmesh.ml.registry import model_status  # noqa: E402

s = get_settings()
status = model_status()
print(json.dumps({k: v for k, v in status.items() if k != "test_metrics"}, indent=2, default=str))
if not status["trained"]:
    raise SystemExit(1)
for name in ["Model_Comparison.csv", "Final_Test_Results.csv", "Model_Eligibility.csv", "Company_Wise_Performance.csv"]:
    p = s.metrics_dir / name
    if p.exists():
        print(f"\n== {name} ==")
        print(pd.read_csv(p).head(40).to_string(index=False))

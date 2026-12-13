"""Score all stored training-only candidates after selection, without changing selection."""
import _bootstrap  # noqa: F401
import joblib
import pandas as pd

from quantmesh.config import get_settings
from quantmesh.data.provenance import verify_snapshot
from quantmesh.ml.metrics import regression_metrics
from quantmesh.ml.models import MODEL_NAMES
from quantmesh.ml.registry import load_artifact
from quantmesh.ml.splits import make_splits
from quantmesh.ml.training import load_ml_ready, split_config

s = get_settings()
snapshot = verify_snapshot()
cfg = split_config()
final = load_artifact()
assert final["snapshot_sha256"] == snapshot
splits = make_splits(load_ml_ready(), cfg)
rows = []
for name in MODEL_NAMES:
    art = joblib.load(s.models_dir / "candidates" / f"{name}.pkl")
    assert art["snapshot_sha256"] == snapshot and art["data_mode"] == "live"
    for label in ["validation", "test_seen", "test_unseen"]:
        df = splits[label]
        pred = art["model"].predict(df[art["feature_columns"]].to_numpy())
        metrics = regression_metrics(df[cfg.target].to_numpy(), pred, df)
        rows.append({"Model": name, "Dataset": label, **metrics})
report = pd.DataFrame(rows)
print(report.to_string(index=False))
report.to_csv(s.metrics_dir / "Candidate_Audit.csv", index=False)

"""Reproduce the archived plots from frozen estimators. No fitting or model selection."""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quantmesh.config import get_settings  # noqa: E402
from quantmesh.data.provenance import digest, verify_snapshot  # noqa: E402
from quantmesh.ml.models import DISPLAY_NAMES, MODEL_NAMES  # noqa: E402
from quantmesh.ml.registry import load_artifact  # noqa: E402
from quantmesh.ml.splits import make_splits  # noqa: E402
from quantmesh.ml.training import load_ml_ready, split_config  # noqa: E402


def main():
    settings = get_settings()
    snapshot = verify_snapshot()
    if snapshot != digest(ROOT / "artifacts/audit/live_snapshot.json"):
        raise ValueError("The original verified Yahoo snapshot is required.")
    final = load_artifact()
    if final["snapshot_sha256"] != snapshot or final["model_key"] != "zero_return":
        raise ValueError("Final baseline does not match the archived experiment.")
    cfg = split_config()
    splits = make_splits(load_ml_ready(), cfg)
    def read(name):
        return pd.read_csv(settings.metrics_dir / name)

    audit = read("Candidate_Audit.csv")
    baselines = read("Final_Test_Results.csv")
    original = read("All_Test_Predictions.csv")
    frames = []
    for label in ("test_seen", "test_unseen"):
        data = splits[label]
        frame = data[["Date", "Stock", "Target_Date"]].copy().reset_index(drop=True)
        frame["Dataset"] = label
        frame["Actual"] = data[cfg.target].to_numpy()
        saved = original.loc[original.Dataset == label].reset_index(drop=True)
        for col in ("Date", "Stock", "Target_Date"):
            np.testing.assert_array_equal(frame[col].astype(str), saved[col])
        np.testing.assert_allclose(frame.Actual, saved.Actual)
        frame[DISPLAY_NAMES["zero_return"]] = saved.Prediction
        frame[DISPLAY_NAMES["historical_mean"]] = final["pooled_training_mean"]
        for key in MODEL_NAMES:
            art = joblib.load(settings.models_dir / "candidates" / f"{key}.pkl")
            if art["snapshot_sha256"] != snapshot or art["data_mode"] != "live" or art["model_name"] != key:
                raise ValueError(f"Unexpected model provenance for {key}")
            frame[DISPLAY_NAMES[key]] = art["model"].predict(data[art["feature_columns"]].to_numpy())
        for key, name in DISPLAY_NAMES.items():
            source, model = (audit, key) if key in MODEL_NAMES else (baselines, name)
            rmse = source.loc[(source.Dataset == label) & (source.Model == model), "RMSE"].item()
            np.testing.assert_allclose(np.sqrt(((frame.Actual - frame[name]) ** 2).mean()), rmse, rtol=1e-6)
        frames.append(frame)
    pd.concat(frames).to_csv(ROOT / "research" / f"predictions-{final['model_version']}.csv.gz", index=False,
                             compression={"method": "gzip", "mtime": 0})


if __name__ == "__main__":
    main()

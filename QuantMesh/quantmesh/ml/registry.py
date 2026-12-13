"""Model artifact persistence and registry. Never fabricates an artifact: if training has not run,
``load_artifact`` returns None and the application reports "model not trained"."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import joblib

from quantmesh.config import get_settings
from quantmesh.database import db


def save_artifact(artifact: dict, path: Path | None = None) -> Path:
    s = get_settings()
    path = path or s.model_artifact_path
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, path)
    from quantmesh.services.serialize import to_jsonable
    meta = to_jsonable({k: v for k, v in artifact.items() if k != "model"})
    (path.with_suffix(".json")).write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    db.execute(
        """INSERT OR REPLACE INTO Model_Registry (Model_Version, Model_Name, Artifact_Path, Trained_At, Data_Mode,
           Feature_Columns, Horizon, Eligible_Seen, Eligible_Unseen, Status, Metadata)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (artifact["model_version"], artifact["model_name"], str(path), artifact["training_timestamp"],
         artifact["data_mode"], json.dumps(artifact["feature_columns"]), artifact["prediction_horizon"],
         int(artifact["eligibility"]["seen"]), int(artifact["eligibility"]["unseen"]), artifact["status"],
         json.dumps(meta, default=str)[:100000]))
    load_artifact.cache_clear()
    return path


@lru_cache(maxsize=4)
def _read_model(path: Path, modified_ns: int):
    return joblib.load(path)


def load_artifact(path_str: str | None = None) -> dict | None:
    path = Path(path_str) if path_str else get_settings().model_artifact_path
    if not path.exists():
        return None
    art = _read_model(path, path.stat().st_mtime_ns)
    if not isinstance(art, dict) or "model" not in art or "feature_columns" not in art:
        return None
    s = get_settings()
    if art.get("data_mode") != s.data_mode or (not s.is_demo and not art.get("snapshot_sha256")):
        return None
    return art


load_artifact.cache_clear = _read_model.cache_clear


def model_status() -> dict:
    s = get_settings()
    art = load_artifact(str(s.model_artifact_path))
    if art is None:
        return {"trained": False, "path": str(s.model_artifact_path), "data_mode": s.data_mode,
                "message": "No trained model artifact found. Run scripts/train_models.py "
                           "(after download_market_data.py and prepare_dataset.py). "
                           "The application uses the documented statistical fallback until then."}
    return {"trained": True, "path": str(s.model_artifact_path), "model_name": art["model_name"],
            "model_version": art["model_version"], "trained_at": art["training_timestamp"],
            "data_mode": art["data_mode"], "eligibility": art["eligibility"], "status": art["status"],
            "selection_reason": art.get("selection_reason"), "training_date_range": art.get("training_date_range"),
            "validation_metrics": art.get("validation_metrics"), "test_metrics": art.get("test_metrics")}

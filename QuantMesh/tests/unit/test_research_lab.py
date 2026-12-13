"""Read-only regression checks on the released study. Never fit on the holdouts."""
import json

import numpy as np
import pandas as pd

from frontend.navigation import SECTIONS
from frontend.state import forecast_method
from quantmesh.config import PROJECT_ROOT
from quantmesh.ml.models import DISPLAY_NAMES, MODEL_NAMES


def test_published_lab_navigation_and_fallback():
    assert len(set(SECTIONS)) == len(SECTIONS) == 11
    assert SECTIONS[4] == "ML Research Lab"
    model = json.loads((PROJECT_ROOT / "artifacts/models/quantmesh_final_model.json").read_text())
    assert model["model_key"] == "zero_return"
    assert "shrunk historical mean" in forecast_method(model)
    comparison = pd.read_csv(PROJECT_ROOT / "artifacts/metrics/Model_Comparison.csv")
    scores = comparison.loc[comparison.Stage == "tuned", "Val_RMSE"]
    assert len(scores) == 5
    assert scores.min() > comparison.loc[comparison.Key == "zero_return", "Val_RMSE"].item()


def test_frozen_plot_series_match_archive():
    metrics = PROJECT_ROOT / "artifacts/metrics"
    results = pd.read_csv(metrics / "Candidate_Audit.csv")
    baselines = pd.read_csv(metrics / "Final_Test_Results.csv")
    predictions = pd.read_csv(PROJECT_ROOT / "research/predictions-v20261213201327.csv.gz")
    assert set(predictions.Dataset) == {"test_seen", "test_unseen"}
    assert not predictions.duplicated(["Date", "Stock"]).any()
    for dataset, frame in predictions.groupby("Dataset"):
        for key, name in DISPLAY_NAMES.items():
            table, label = (results, key) if key in MODEL_NAMES else (baselines, name)
            row = table.loc[(table.Dataset == dataset) & (table.Model == label)]
            assert len(frame) == row.N_Obs.item()
            np.testing.assert_allclose(np.sqrt(np.mean((frame.Actual - frame[name]).to_numpy() ** 2)),
                                       row.RMSE.item(), rtol=1e-6)

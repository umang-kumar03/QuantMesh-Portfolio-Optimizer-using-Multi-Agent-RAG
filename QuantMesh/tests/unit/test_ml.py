import numpy as np
import pandas as pd
import pytest

from quantmesh.data.provenance import verify_snapshot
from quantmesh.features.engineering import FEATURE_COLUMNS, generate_features
from quantmesh.features.targets import create_targets
from quantmesh.ml.inference import FALLBACK_METHOD, estimate_expected_returns
from quantmesh.ml.metrics import rank_ic, regression_metrics
from quantmesh.ml.models import BASELINE_NAMES, MODEL_NAMES, build_model
from quantmesh.ml.registry import load_artifact, save_artifact
from quantmesh.ml.splits import SplitConfig, assert_no_leakage, make_splits, purged_expanding_folds
from tests.conftest import make_panel


@pytest.fixture(scope="module")
def ml_frame():
    panel, market = make_panel(("TCS.NS", "INFY.NS", "ITC.NS", "WIPRO.NS"), n=700, start="2022-01-03")
    return create_targets(generate_features(panel, market), 20).dropna(subset=FEATURE_COLUMNS + ["Target_Return_20D"])


@pytest.fixture(scope="module")
def cfg():
    return SplitConfig("2023-06-01", "2024-01-01", "2024-09-01", ["WIPRO.NS"])


def test_chronological_splits_purge_and_isolation(ml_frame, cfg):
    sp = make_splits(ml_frame, cfg)
    checks = assert_no_leakage(sp, cfg)
    assert len(checks) == 5
    assert sp["train"]["Target_Date"].max() < pd.Timestamp(cfg.train_end)
    assert sp["validation"]["Target_Date"].max() < pd.Timestamp(cfg.validation_end)
    assert set(sp["test_unseen"]["Stock"]) == {"WIPRO.NS"}
    assert "WIPRO.NS" not in set(sp["train"]["Stock"]) | set(sp["validation"]["Stock"]) | set(sp["test_seen"]["Stock"])


def test_leakage_assertion_catches_violations(ml_frame, cfg):
    sp = make_splits(ml_frame, cfg)
    bad = dict(sp)
    bad["train"] = pd.concat([sp["train"], sp["test_unseen"].head(3)])
    with pytest.raises(AssertionError):
        assert_no_leakage(bad, cfg)
    bad = dict(sp)
    b = sp["train"].copy()
    b.loc[b.index[-1], "Target_Date"] = pd.Timestamp(cfg.validation_end)
    bad["train"] = b
    with pytest.raises(AssertionError):
        assert_no_leakage(bad, cfg)
    bad = dict(sp)
    b = sp["validation"].copy()
    b.loc[b.index[0], "RSI_14"] = np.inf
    bad["validation"] = b
    with pytest.raises(AssertionError):
        assert_no_leakage(bad, cfg)


def test_purged_folds_respect_boundaries(ml_frame, cfg):
    train = make_splits(ml_frame, cfg)["train"]
    folds = purged_expanding_folds(train, 3)
    assert len(folds) == 3
    prev = 0
    for tr, va in folds:
        assert train.iloc[tr]["Target_Date"].max() < train.iloc[va]["Date"].min()
        assert len(tr) > prev
        prev = len(tr)


def test_all_models_and_baselines_train_and_predict(ml_frame, cfg):
    sp = make_splits(ml_frame, cfg)
    X, y = sp["train"][FEATURE_COLUMNS].to_numpy(), sp["train"]["Target_Return_20D"].to_numpy()
    for name in MODEL_NAMES + BASELINE_NAMES:
        params = {"n_estimators": 20} if name in ("random_forest", "xgboost", "lightgbm") else {}
        m = build_model(name, params).fit(X, y)
        pred = m.predict(sp["validation"][FEATURE_COLUMNS].to_numpy())
        assert pred.shape == (len(sp["validation"]),) and np.isfinite(pred).all()


def test_historical_mean_baseline_uses_training_targets_only(ml_frame, cfg):
    sp = make_splits(ml_frame, cfg)
    m = build_model("historical_mean").fit(sp["train"][FEATURE_COLUMNS], sp["train"]["Target_Return_20D"])
    assert m.predict(sp["validation"][FEATURE_COLUMNS])[0] == pytest.approx(sp["train"]["Target_Return_20D"].mean())
    assert build_model("zero_return").fit(None).predict(np.zeros((3, 20))).tolist() == [0, 0, 0]


def test_metrics_and_rank_ic_handle_constant_cross_sections():
    df = pd.DataFrame({"Date": ["d1"] * 4 + ["d2"] * 4 + ["d3"] * 2, "Prediction": [1, 2, 3, 4, 5, 5, 5, 5, 1, 2],
                       "Actual": [1, 2, 3, 4, 4, 3, 2, 1, 1, 2]})
    ic, days, skipped = rank_ic(df)
    assert ic == pytest.approx(1.0) and days == 1 and skipped == 2
    m = regression_metrics([0.1, -0.1, 0.2], [0.05, -0.2, -0.1])
    assert m["Directional_Accuracy"] == pytest.approx(2 / 3)
    assert m["RMSE"] >= m["MAE"]


def _artifact(model, eligible_seen=True, eligible_unseen=False, features=None):
    return {"model": model, "model_key": "ridge", "model_name": "Ridge Regression", "model_version": "vTEST",
            "data_mode": "live", "snapshot_sha256": verify_snapshot(), "feature_columns": features or list(FEATURE_COLUMNS),
            "target_column": "Target_Return_20D", "prediction_horizon": 20, "training_stocks": [],
            "unseen_stocks": [], "training_date_range": ["2022-01-01", "2024-01-01"],
            "training_target_cutoff": "2024-01-01", "training_timestamp": "now", "params": {},
            "selection_reason": "test", "validation_metrics": {}, "test_metrics": {},
            "eligibility": {"seen": eligible_seen, "unseen": eligible_unseen, "seen_reason": "t", "unseen_reason": "t"},
            "status": "eligible", "pooled_training_mean": 0.01}


def test_inference_uses_model_only_when_eligible_and_compatible(ml_frame):
    panel, market = make_panel(("TCS.NS", "WIPRO.NS", "TITAN.NS"), n=300)
    feats = generate_features(panel, market)
    model = build_model("ridge").fit(ml_frame[FEATURE_COLUMNS], ml_frame["Target_Return_20D"])
    out = estimate_expected_returns(feats, _artifact(model)).set_index("Stock")
    assert out.loc["TCS.NS", "Method"].startswith("ML")                     # seen + eligible
    assert out.loc["WIPRO.NS", "Method"] == FALLBACK_METHOD                 # unseen holdout, not eligible
    assert out.loc["TITAN.NS", "Seen_Status"] == "custom (outside universe)"
    out2 = estimate_expected_returns(feats, _artifact(model, features=FEATURE_COLUMNS + ["MISSING"])).set_index("Stock")
    assert (out2["Method"] == FALLBACK_METHOD).all()                        # feature incompatibility
    none = estimate_expected_returns(feats, None, use_artifact=False)
    assert (none["Method"] == FALLBACK_METHOD).all() and none["Warning"].str.contains("No trained model").all()


def test_artifact_save_and_load(tmp_path, ml_frame):
    model = build_model("ridge").fit(ml_frame[FEATURE_COLUMNS], ml_frame["Target_Return_20D"])
    path = save_artifact(_artifact(model), tmp_path / "m.pkl")
    art = load_artifact(str(path))
    assert art["feature_columns"] == FEATURE_COLUMNS
    assert np.allclose(art["model"].predict(ml_frame[FEATURE_COLUMNS].head(5)),
                       model.predict(ml_frame[FEATURE_COLUMNS].head(5)))
    assert load_artifact(str(tmp_path / "missing.pkl")) is None

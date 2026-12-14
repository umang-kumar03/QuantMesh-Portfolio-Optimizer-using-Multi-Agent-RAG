"""Expected-return estimation for user-selected stocks with documented statistical fallback.

Decision per stock:
* trained artifact exists, feature-compatible, and eligible for the stock's category
  (seen -> seen-test eligibility; unseen holdout / custom -> unseen-test eligibility) -> model prediction
* otherwise -> shrunk historical mean (statistical fallback) with an explicit warning.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantmesh.config import get_settings
from quantmesh.data.basis import price_field
from quantmesh.features.engineering import FEATURE_COLUMNS, check_feature_compatibility, latest_feature_rows
from quantmesh.ml.registry import load_artifact

FALLBACK_METHOD = "Statistical fallback (shrunk historical mean)"


def stock_category(stock: str) -> str:
    s = get_settings()
    if stock in s.unseen_stocks:
        return "unseen holdout"
    if stock in s.development_stocks:
        return "seen (training universe)"
    return "custom (outside universe)"


def historical_mean_estimate(prices: pd.Series, horizon: int, trailing: int, pooled_mean: float | None,
                             shrinkage: float) -> float:
    r = prices.pct_change().dropna().tail(trailing)
    if r.empty:
        return float(pooled_mean or 0.0)
    own = float((1 + r.mean()) ** horizon - 1)
    if pooled_mean is None:
        return own
    return float((1 - shrinkage) * own + shrinkage * pooled_mean)


def estimate_expected_returns(features: pd.DataFrame, artifact: dict | None = None,
                              use_artifact: bool = True) -> pd.DataFrame:
    """features: output of generate_features for the selected stocks (full history up to the analysis date)."""
    s = get_settings()
    fb = s.models["fallback"]
    horizon = s.horizon
    if use_artifact and artifact is None:
        artifact = load_artifact(str(s.model_artifact_path))
    price = price_field(features)
    if price == "Close":
        artifact = None
    latest = latest_feature_rows(features)
    stocks = sorted(features["Stock"].unique())

    # Pooled mean for shrinkage: training-period mean from the artifact, else cross-sectional mean of own estimates.
    pooled = artifact.get("pooled_training_mean") if artifact else None
    own = {st: historical_mean_estimate(features.loc[features["Stock"] == st, price], horizon,
                                        int(fb["trailing_days"]), None, 0.0) for st in stocks}
    if pooled is None:
        pooled = float(np.mean(list(own.values()))) if own else 0.0

    compatible, missing = (False, FEATURE_COLUMNS)
    if artifact is not None:
        compatible, missing = check_feature_compatibility(features, artifact["feature_columns"])
        if artifact.get("prediction_horizon") != horizon:
            compatible = False

    rows = []
    for st in stocks:
        cat = stock_category(st)
        row = latest[latest["Stock"] == st]
        warnings = []
        fb_value = historical_mean_estimate(features.loc[features["Stock"] == st, price], horizon,
                                            int(fb["trailing_days"]), pooled, float(fb["shrinkage_to_pooled_mean"]))
        method, value, as_of = FALLBACK_METHOD, fb_value, None
        if row.empty:
            warnings.append("Insufficient history for a complete feature vector; statistical fallback used.")
        else:
            as_of = row["Date"].iloc[0]
            if artifact is None:
                warnings.append("No trained model artifact available; statistical fallback used.")
            elif not compatible:
                warnings.append(f"Model feature/horizon incompatibility ({missing}); statistical fallback used.")
            else:
                eligible = artifact["eligibility"]["seen"] if cat.startswith("seen") else artifact["eligibility"]["unseen"]
                if eligible:
                    X = row[artifact["feature_columns"]].to_numpy(dtype=float)
                    value = float(artifact["model"].predict(X)[0])
                    method = f"ML: {artifact['model_name']} ({artifact['model_version']})"
                    if not cat.startswith("seen"):
                        warnings.append("Stock was not in model training; prediction relies on cross-stock "
                                        "generalisation evaluated on only six holdout companies.")
                else:
                    reason = artifact["eligibility"].get("seen_reason" if cat.startswith("seen") else "unseen_reason")
                    warnings.append(f"Model not deployment-eligible for {cat} stocks ({reason}); statistical fallback used.")
            if as_of is not None and (features.loc[features["Stock"] == st, "Date"].max() - as_of).days > 7:
                warnings.append("Latest complete feature row is more than a week older than the latest price.")
        rows.append({"Stock": st, "As_Of_Date": as_of, "Expected_Return_20D": value, "Method": method,
                     "Model_Version": artifact["model_version"] if artifact and method.startswith("ML") else None,
                     "Seen_Status": cat, "Fallback_Estimate": fb_value, "Warning": " ".join(warnings)})
    return pd.DataFrame(rows)


def predict_panel(features: pd.DataFrame, artifact: dict) -> pd.Series:
    """Vectorised predictions for every complete feature row (used by the backtester)."""
    comp = features.dropna(subset=artifact["feature_columns"])
    preds = artifact["model"].predict(comp[artifact["feature_columns"]].to_numpy(dtype=float))
    return pd.Series(preds, index=comp.index)

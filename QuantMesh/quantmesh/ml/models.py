"""Model factory: five regression models and two statistical baselines."""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

MODEL_NAMES = ["linear_regression", "ridge", "random_forest", "xgboost", "lightgbm"]
BASELINE_NAMES = ["zero_return", "historical_mean"]
DISPLAY_NAMES = {
    "linear_regression": "Linear Regression", "ridge": "Ridge Regression", "random_forest": "Random Forest",
    "xgboost": "XGBoost", "lightgbm": "LightGBM", "zero_return": "Zero Return Baseline",
    "historical_mean": "Historical Mean Baseline",
}


class ZeroReturnBaseline(BaseEstimator, RegressorMixin):
    """Predicts a zero forward return for every observation."""

    def fit(self, X, y=None):
        self.fitted_ = True
        return self

    def predict(self, X):
        return np.zeros(len(X))


class HistoricalMeanBaseline(BaseEstimator, RegressorMixin):
    """Predicts the mean forward return of the training targets it was fitted on (training data only)."""

    def fit(self, X, y):
        self.mean_ = float(np.mean(y))
        return self

    def predict(self, X):
        return np.full(len(X), self.mean_)


def build_model(name: str, params: dict | None = None, random_state: int = 42):
    params = dict(params or {})
    if name == "linear_regression":
        return Pipeline([("scaler", StandardScaler()), ("model", LinearRegression())])
    if name == "ridge":
        return Pipeline([("scaler", StandardScaler()), ("model", Ridge(**params))])
    if name == "random_forest":
        from sklearn.ensemble import RandomForestRegressor

        return RandomForestRegressor(random_state=random_state, n_jobs=-1, **params)
    if name == "xgboost":
        from xgboost import XGBRegressor

        return XGBRegressor(objective="reg:squarederror", tree_method="hist", random_state=random_state,
                            n_jobs=-1, verbosity=0, **params)
    if name == "lightgbm":
        from lightgbm import LGBMRegressor

        return LGBMRegressor(random_state=random_state, n_jobs=-1, verbose=-1, **params)
    if name == "zero_return":
        return ZeroReturnBaseline()
    if name == "historical_mean":
        return HistoricalMeanBaseline()
    raise ValueError(f"Unknown model '{name}'")


def set_params(model, name: str, params: dict):
    """Apply tuned params (pipelines take 'model__' prefixes)."""
    if name in ("ridge",):
        model.set_params(**{f"model__{k}": v for k, v in params.items()})
    elif params:
        model.set_params(**params)
    return model


def feature_importance(model, name: str, feature_names: list[str]) -> dict[str, float] | None:
    try:
        if name in ("linear_regression", "ridge"):
            coefs = np.abs(model.named_steps["model"].coef_)  # standardised inputs -> comparable
            vals = coefs / coefs.sum() if coefs.sum() > 0 else coefs
        elif hasattr(model, "feature_importances_"):
            imp = np.asarray(model.feature_importances_, dtype=float)
            vals = imp / imp.sum() if imp.sum() > 0 else imp
        else:
            return None
        return {f: float(v) for f, v in zip(feature_names, vals)}
    except Exception:
        return None

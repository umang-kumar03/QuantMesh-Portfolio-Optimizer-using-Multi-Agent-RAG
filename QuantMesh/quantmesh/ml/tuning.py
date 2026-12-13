"""Reproducible randomized hyperparameter search with purged expanding-window chronological CV."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.model_selection import ParameterSampler

from quantmesh.ml.models import build_model
from quantmesh.ml.splits import purged_expanding_folds


def cv_rmse(name: str, params: dict, df: pd.DataFrame, features: list[str], target: str,
            folds: list[tuple[np.ndarray, np.ndarray]], random_state: int = 42) -> tuple[float, list[float]]:
    scores = []
    X, y = df[features].to_numpy(), df[target].to_numpy()
    for tr, va in folds:
        m = build_model(name, params, random_state)
        m.fit(X[tr], y[tr])
        pred = m.predict(X[va])
        scores.append(float(np.sqrt(np.mean((y[va] - pred) ** 2))))
    return float(np.mean(scores)), scores


def randomized_search(name: str, space: dict, initial: dict, df: pd.DataFrame, features: list[str],
                      target: str, n_iter: int = 8, n_folds: int = 3, random_state: int = 42) -> dict:
    """Evaluate the initial configuration plus ``n_iter`` sampled ones; objective = negative mean CV RMSE."""
    folds = purged_expanding_folds(df, n_folds)
    if not folds:
        raise ValueError("Not enough chronological data to build CV folds.")
    candidates = [dict(initial)]
    for p in ParameterSampler(space, n_iter=n_iter, random_state=random_state):
        merged = {**initial, **{k: (v.item() if hasattr(v, "item") else v) for k, v in p.items()}}
        if merged not in candidates:
            candidates.append(merged)
    trials = []
    t0 = time.perf_counter()
    for params in candidates:
        t1 = time.perf_counter()
        mean, per_fold = cv_rmse(name, params, df, features, target, folds, random_state)
        trials.append({"params": params, "cv_rmse": mean, "neg_rmse": -mean, "fold_rmse": per_fold,
                       "seconds": time.perf_counter() - t1})
    best = min(trials, key=lambda t: t["cv_rmse"])
    return {
        "model": name, "initial_params": initial, "best_params": best["params"], "best_cv_rmse": best["cv_rmse"],
        "initial_cv_rmse": trials[0]["cv_rmse"], "trials": trials, "n_folds": len(folds),
        "fold_sizes": [(len(a), len(b)) for a, b in folds], "seconds": time.perf_counter() - t0,
    }

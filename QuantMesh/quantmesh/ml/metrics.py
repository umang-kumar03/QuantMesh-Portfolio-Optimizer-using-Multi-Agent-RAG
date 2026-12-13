"""Regression and ranking metrics for forward-return prediction."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def rank_ic(df: pd.DataFrame, pred_col: str = "Prediction", target_col: str = "Actual",
            min_stocks: int = 3) -> tuple[float, int, int]:
    """Mean daily cross-sectional Spearman correlation.

    Cross-sections are skipped (and counted) when they have fewer than ``min_stocks`` stocks or when
    predictions or targets are constant (Spearman undefined). Returns (mean_ic, valid_days, skipped_days).
    """
    ics, skipped = [], 0
    for _, g in df.groupby("Date"):
        if len(g) < min_stocks or g[pred_col].nunique() < 2 or g[target_col].nunique() < 2:
            skipped += 1
            continue
        ic = spearmanr(g[pred_col], g[target_col]).statistic
        if np.isfinite(ic):
            ics.append(ic)
        else:
            skipped += 1
    return (float(np.mean(ics)) if ics else float("nan"), len(ics), skipped)


def regression_metrics(y_true, y_pred, frame: pd.DataFrame | None = None) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    out = {
        "MAE": float(mean_absolute_error(y_true, y_pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "R2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else float("nan"),
        # Zero predictions carry no direction; they count as incorrect unless the target is also zero.
        "Directional_Accuracy": float(np.mean(np.sign(y_true) == np.sign(y_pred))),
        "N_Obs": int(len(y_true)),
    }
    if frame is not None:
        f = pd.DataFrame({"Date": frame["Date"].values, "Prediction": y_pred, "Actual": y_true})
        ic, days, skipped = rank_ic(f)
        out.update({"Rank_IC": ic, "Rank_IC_Days": days, "Rank_IC_Skipped_Days": skipped})
    return out

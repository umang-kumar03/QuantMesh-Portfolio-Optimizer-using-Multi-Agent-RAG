"""Forward-return target creation (group-wise, chronological)."""
from __future__ import annotations

import pandas as pd


def create_targets(features: pd.DataFrame, horizon: int = 20) -> pd.DataFrame:
    """Add Future_Price_20D, Target_Date and Target_Return_20D using per-stock forward shifts.

    Must be applied to the complete chronological dataset *before* dropping incomplete feature rows,
    so that t+20 refers to the 20th following trading observation of the same stock.
    The final ``horizon`` rows per stock get NaN targets (kept for live inference, excluded from training).
    """
    out = features.sort_values(["Stock", "Date"]).copy()
    g = out.groupby("Stock", sort=False)
    out[f"Future_Price_{horizon}D"] = g["Adj_Close"].shift(-horizon)
    out["Target_Date"] = g["Date"].shift(-horizon)
    out[f"Target_Return_{horizon}D"] = out[f"Future_Price_{horizon}D"] / out["Adj_Close"] - 1
    return out.reset_index(drop=True)


def target_columns(horizon: int = 20) -> list[str]:
    return [f"Future_Price_{horizon}D", "Target_Date", f"Target_Return_{horizon}D"]

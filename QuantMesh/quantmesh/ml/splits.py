"""Chronological, stock-aware dataset splitting with leakage assertions."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from quantmesh.features.engineering import FEATURE_COLUMNS


@dataclass
class SplitConfig:
    train_end: str
    validation_end: str
    test_end: str
    unseen_stocks: list[str]
    target: str = "Target_Return_20D"


def make_splits(df: pd.DataFrame, cfg: SplitConfig) -> dict[str, pd.DataFrame]:
    d = df.dropna(subset=[cfg.target, "Target_Date"]).copy()
    d["Date"] = pd.to_datetime(d["Date"])
    d["Target_Date"] = pd.to_datetime(d["Target_Date"])
    te, ve, xe = map(pd.Timestamp, (cfg.train_end, cfg.validation_end, cfg.test_end))
    unseen = d["Stock"].isin(cfg.unseen_stocks)
    dev = ~unseen
    splits = {
        "train": d[dev & (d["Date"] < te) & (d["Target_Date"] < te)],
        "validation": d[dev & (d["Date"] >= te) & (d["Date"] < ve) & (d["Target_Date"] < ve)],
        "test_seen": d[dev & (d["Date"] >= ve) & (d["Date"] < xe) & (d["Target_Date"] < xe)],
        "test_unseen": d[unseen & (d["Date"] >= ve) & (d["Date"] < xe) & (d["Target_Date"] < xe)],
    }
    return {k: v.reset_index(drop=True) for k, v in splits.items()}


def assert_no_leakage(splits: dict[str, pd.DataFrame], cfg: SplitConfig) -> list[str]:
    """Raise AssertionError on any leakage; return the list of checks passed."""
    checks = []
    unseen = set(cfg.unseen_stocks)
    for name in ("train", "validation", "test_seen"):
        assert not set(splits[name]["Stock"]) & unseen, f"Unseen stock found in {name}"
    checks.append("No unseen companies in development splits")
    assert set(splits["test_unseen"]["Stock"]) <= unseen, "Development stock found in unseen test"
    checks.append("Unseen test contains only holdout companies")
    order = ["train", "validation", "test_seen"]
    for a, b in zip(order, order[1:]):
        if len(splits[a]) and len(splits[b]):
            assert splits[a]["Date"].max() < splits[b]["Date"].min(), f"Date overlap {a}/{b}"
            assert splits[a]["Target_Date"].max() < splits[b]["Date"].min(), f"Target leakage {a}->{b}"
    checks.append("No chronological overlap and no target-date crossing between splits")
    bounds = {"train": cfg.train_end, "validation": cfg.validation_end, "test_seen": cfg.test_end,
              "test_unseen": cfg.test_end}
    for name, end in bounds.items():
        if len(splits[name]):
            assert splits[name]["Target_Date"].max() < pd.Timestamp(end), f"Target beyond boundary in {name}"
    checks.append("All target dates before their split boundary")
    for name, df in splits.items():
        missing = [c for c in FEATURE_COLUMNS if c not in df.columns]
        assert not missing, f"Missing features in {name}: {missing}"
        if len(df):
            vals = df[FEATURE_COLUMNS].to_numpy(dtype=float)
            assert np.isfinite(vals).all(), f"Non-finite feature values in {name}"
        assert cfg.target not in FEATURE_COLUMNS
    checks.append("All 20 features present, finite, and target not among inputs")
    return checks


def split_summary(splits: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for name, df in splits.items():
        rows.append({"Split": name, "Rows": len(df), "Companies": df["Stock"].nunique() if len(df) else 0,
                     "First_Date": df["Date"].min().date() if len(df) else None,
                     "Last_Date": df["Date"].max().date() if len(df) else None,
                     "Last_Target_Date": df["Target_Date"].max().date() if len(df) else None})
    return pd.DataFrame(rows)


def purged_expanding_folds(df: pd.DataFrame, n_folds: int = 3) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window folds on unique dates. The date range is cut into n_folds+1 blocks; fold k trains
    on blocks[0..k-1] and validates on block k. Training rows whose Target_Date reaches the validation block
    are purged, and validation rows whose Target_Date leaves the block are dropped."""
    dates = np.sort(df["Date"].unique())
    blocks = np.array_split(dates, n_folds + 1)
    folds = []
    for k in range(1, n_folds + 1):
        v_start, v_end = blocks[k][0], blocks[k][-1]
        train_idx = np.where((df["Date"] < v_start) & (df["Target_Date"] < v_start))[0]
        val_idx = np.where((df["Date"] >= v_start) & (df["Date"] <= v_end) & (df["Target_Date"] <= v_end))[0]
        if len(train_idx) and len(val_idx):
            folds.append((train_idx, val_idx))
    return folds

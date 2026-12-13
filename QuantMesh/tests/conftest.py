"""Isolated tests using a verified Yahoo snapshot and live data for custom symbols."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["QUANTMESH_DATA_MODE"] = "live"
for k in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"):
    os.environ.pop(k, None)
os.environ["EMBEDDING_MODEL"] = "__offline_test_no_model__"  # forces the labelled lexical embedding fallback


@pytest.fixture(scope="session", autouse=True)
def isolated_paths(tmp_path_factory):
    from quantmesh.config import get_settings, reset_settings_cache
    from quantmesh.ml.registry import load_artifact

    reset_settings_cache()
    load_artifact.cache_clear()
    base = tmp_path_factory.mktemp("qm")
    s = get_settings()
    for key in ("database", "demo_database"):
        s.raw["paths"][key] = str(base / f"{key}.db")
    for key in ("raw_dir", "processed_dir", "splits_dir", "documents_dir", "models_dir", "demo_models_dir",
                "metrics_dir", "reports_dir", "vector_store_dir"):
        s.raw["paths"][key] = str(base / key)
    s.models["tuning"]["n_iter"] = 1
    from quantmesh.data.provenance import verify_snapshot
    shutil.copytree(ROOT / "data/raw", base / "raw_dir", ignore=shutil.ignore_patterns("demo_synthetic"))
    verify_snapshot()
    yield base


# ---------------------------------------------------------------------------------------- fixtures
def make_panel(stocks=("TCS.NS", "INFY.NS", "ITC.NS", "RELIANCE.NS"), n=400, seed=0, start="2022-01-03"):
    from quantmesh.data.pipeline import load_raw_snapshots
    frames, market, missing = load_raw_snapshots(list(stocks))
    if "TITAN.NS" in missing:
        from quantmesh.data.collector import download_with_retries, standardize_stock_frame
        raw = download_with_retries("TITAN.NS", start, "2026-12-01")
        frames["TITAN.NS"] = standardize_stock_frame(raw, "TITAN.NS", "Custom")
        missing.remove("TITAN.NS")
    assert not missing
    market = market[market.Date >= start].head(n).reset_index(drop=True)
    assert len(market) == n
    panel = pd.concat([frame.loc[frame.Date.isin(market.Date)] for frame in frames.values()], ignore_index=True)
    assert len(panel) == n * len(stocks)
    return panel, market


@pytest.fixture
def panel():
    return make_panel()


def make_pdf(pages: list[str]) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data

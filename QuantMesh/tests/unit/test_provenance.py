"""Isolated guard tests only. No model training or financial calculations."""

import joblib
import pytest

from quantmesh.config import get_settings
from quantmesh.data.collector import DownloadResult
from quantmesh.data.provenance import record_snapshot, verify_snapshot
from quantmesh.ml.registry import load_artifact
from quantmesh.utils.symbols import file_stem


@pytest.fixture
def live(monkeypatch, tmp_path):
    s = get_settings()
    monkeypatch.setitem(s.raw["data"], "mode", "live")
    monkeypatch.setitem(s.raw["paths"], "raw_dir", str(tmp_path))
    return s


def test_incomplete_download(live):
    with pytest.raises(ValueError, match="Incomplete"):
        record_snapshot([], "2021-12-01", "2026-12-01")


def test_snapshot_integrity(live, tmp_path, monkeypatch):
    start, end = "2021-12-01", "2021-12-02"
    monkeypatch.setitem(live.raw["data"], "end_date", end)
    results = []
    for symbol in [*live.universe(), live.benchmark]:
        path = tmp_path / f"{file_stem(symbol)}.csv"
        from quantmesh.config import PROJECT_ROOT
        source = PROJECT_ROOT / "data/raw" / path.name
        path.write_text("\n".join(source.read_text().splitlines()[:2]) + "\n")
        results.append(DownloadResult(symbol, "downloaded", 1))
    results[-1].source = "SYNTHETIC_DEMO"
    with pytest.raises(ValueError, match="Fresh Yahoo"):
        record_snapshot(results, start, end)
    results[-1].source = "yahoo"
    record_snapshot(results, start, end)
    assert verify_snapshot()
    path.write_text("changed")
    with pytest.raises(ValueError, match="Snapshot changed"):
        verify_snapshot()


@pytest.mark.parametrize("mode", ["synthetic_demo", "live"])
def test_no_demo_or_unverified_model(live, tmp_path, mode):
    path = tmp_path / "model.pkl"
    joblib.dump({"model": None, "feature_columns": [], "data_mode": mode}, path)
    assert load_artifact(str(path)) is None

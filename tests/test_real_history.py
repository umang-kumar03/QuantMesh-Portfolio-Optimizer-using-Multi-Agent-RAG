"""Opt-in acceptance test for the historical upload documented in docs/real-data-validation.md."""
import base64
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from quantmesh.analytics import research
from quantmesh.data import read_csv
from quantmesh.storage import list_runs

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def historical_upload():
    path = os.environ.get("QUANTMESH_REAL_DATA_CSV")
    if not path:
        pytest.skip("Set QUANTMESH_REAL_DATA_CSV to the prepared GAFA historical CSV")
    return Path(path).read_bytes()


def plot_values(encoded):
    if isinstance(encoded, dict):
        return np.frombuffer(base64.b64decode(encoded["bdata"]), dtype=encoded["dtype"])
    return np.asarray(encoded)


@pytest.mark.parametrize("objective", ["Minimum variance", "Maximum Sharpe"])
def test_real_history_upload_to_journal(objective, historical_upload, tmp_path, monkeypatch):
    db = str(tmp_path / "research.sqlite3")
    monkeypatch.setenv("QUANTMESH_DB", db)
    monkeypatch.setattr("streamlit.file_uploader",
                        lambda *_args, **_kwargs: SimpleNamespace(getvalue=lambda: historical_upload))
    downloads = {}

    def capture_download(_target, _label, payload, filename, _mime):
        downloads[filename] = payload

    monkeypatch.setattr("quantmesh.exports.download", capture_download)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.sidebar.radio[0].set_value("Upload CSV")
    app.sidebar.selectbox[0].select(objective).run()
    assert not app.exception and not app.error
    assert len(app.metric) == 4 and len(app.tabs) == 5
    for label in ("Allocation agent", "Risk agent", "Validation agent", "Evidence synthesis agent"):
        assert any(item.value == f"**{label}**" for item in app.markdown)
    assert any(item.value.startswith("[M3] Holdout evaluation:") for item in app.markdown)

    prices = read_csv(historical_upload)
    assert (len(prices), list(prices)) == (251, ["AAPL", "AMZN", "FB", "GOOG"])
    assert prices.index[[0, -1]].strftime("%Y-%m-%d").tolist() == ["2018-01-02", "2018-12-31"]
    pd.testing.assert_frame_equal(read_csv(downloads["prices.csv"]), prices)
    report = json.loads(downloads["quantmesh-report.json"])
    assert report["data_source"] == "Upload CSV"
    assert report["parameters"]["objective"] == objective
    weights = pd.read_csv(io.BytesIO(downloads["weights.csv"]), index_col=0)["Weight"]
    assert list(weights.index) == list(prices)
    np.testing.assert_allclose(weights, [report["weights"][ticker] for ticker in prices])
    assert weights.sum() == pytest.approx(1)
    assert weights.min() >= -1e-6 and weights.max() <= .60 + 1e-6

    split = int((len(prices) - 1) * .70)
    assert report["training_end"] == prices.index[split].date().isoformat()
    assert report["test_start"] == prices.index[split + 1].date().isoformat()
    altered = prices.copy()
    altered.iloc[split + 1:] *= np.linspace(1, 2, len(prices) - split - 1)[:, None]
    np.testing.assert_allclose(research(altered, objective, max_weight=.60).weights, weights)

    # Independently evaluate a fixed-weight purchase and subsequent buy-and-hold drift.
    holdout = prices.iloc[split + 1:] / prices.iloc[split]
    wealth = np.r_[1., holdout.to_numpy() @ weights.to_numpy() * .999]
    returns = wealth[1:] / wealth[:-1] - 1
    volatility = returns.std(ddof=1) * np.sqrt(252)
    drawdown = wealth / np.maximum.accumulate(wealth) - 1
    actual = report["metrics"]["Optimized"]
    assert actual["CAGR"] == pytest.approx(wealth[-1] ** (252 / len(returns)) - 1)
    assert actual["Volatility"] == pytest.approx(volatility)
    assert actual["Sharpe"] == pytest.approx((returns.mean() * 252 - .03) / volatility)
    assert actual["Max drawdown"] == pytest.approx(drawdown.min())
    _, _, correlation_chart, drawdown_chart = [
        json.loads(chart.proto.spec)["data"] for chart in app.get("plotly_chart")
    ]
    correlation = prices.pct_change().iloc[1:].corr().to_numpy()
    np.testing.assert_allclose(plot_values(correlation_chart[0]["z"]).reshape(correlation.shape),
                               correlation)
    optimized = next(trace for trace in drawdown_chart if trace["name"] == "Optimized")
    np.testing.assert_allclose(plot_values(optimized["y"]), drawdown, atol=1e-12)

    app.button(key="save-research").click().run()
    assert not app.exception and not app.error and app.success
    assert list_runs(db)[0]["payload"] == report
    reopened = AppTest.from_file(APP, default_timeout=30).run()
    assert any("Portfolio experiment" in item.label for item in reopened.expander)

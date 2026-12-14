"""End-to-end scenario from the project brief, executed on the verified live data."""
import pandas as pd
import pytest

from quantmesh.config import get_settings
from quantmesh.data import collector
from quantmesh.data.pipeline import prepare_development_dataset
from quantmesh.ml.registry import load_artifact, model_status
from quantmesh.services.analysis import run_analysis
from quantmesh.services.steps import AnalysisRequest

SAMPLE = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ITC.NS"]


def test_missing_trained_model_uses_fallback():
    assert model_status()["trained"] is False
    r = run_analysis(AnalysisRequest(stocks=SAMPLE, enable_backtest=False))
    assert r["status"] == "completed"
    assert r["quant"]["predictions"]["Method"].str.startswith("Statistical fallback").all()


@pytest.fixture(scope="module")
def trained():
    res = prepare_development_dataset()
    assert res["quality"]["stocks"] == 30
    from quantmesh.ml.training import train_all
    return train_all(quick=True)


def test_training_pipeline_produces_honest_artifact(trained):
    s = get_settings()
    assert len(trained["checks"]) == 5
    assert set(trained["split_summary"]["Split"]) == {"train", "validation", "test_seen", "test_unseen"}
    art = load_artifact(str(s.model_artifact_path))
    assert art["data_mode"] == "live"
    assert not set(art["training_stocks"]) & set(s.unseen_stocks)
    for f in ["Model_Comparison.csv", "Final_Test_Results.csv", "Company_Wise_Performance.csv",
              "All_Test_Predictions.csv", "Model_Eligibility.csv"]:
        assert (s.metrics_dir / f).exists()
    comp = pd.read_csv(s.metrics_dir / "Model_Comparison.csv")
    assert {"Linear Regression", "Ridge Regression", "Random Forest", "XGBoost", "LightGBM",
            "Zero Return Baseline", "Historical Mean Baseline"} <= set(comp["Model"])


def test_real_scenario_and_risk_tolerance_sweep(trained):
    lambdas, results = {}, {}
    for tol in (27, 50, 85):
        r = run_analysis(AnalysisRequest(investment_amount=1_000_000, stocks=SAMPLE, period_years=5,
                                         risk_tolerance=tol, max_allocation=30, enable_backtest=True))
        assert r["status"] == "completed", r["error"]
        lambdas[tol] = r["portfolio"]["profile"]["risk_aversion"]
        results[tol] = r
        alloc = r["portfolio"]["allocations"][r["portfolio"]["recommended"]]
        assert (alloc["Target_Weight"] <= 0.30 + 1e-6).all()
        assert alloc["Invested_Amount"].sum() + r["portfolio"]["remaining_cash"][r["portfolio"]["recommended"]] \
            == pytest.approx(1_000_000)
        assert r["portfolio"]["backtest"] is not None
    assert lambdas[27] > lambdas[50] > lambdas[85]
    assert [results[t]["portfolio"]["profile"]["name"] for t in (27, 50, 85)] == ["Conservative", "Moderate", "Aggressive"]


def test_unseen_and_custom_companies(trained):
    r = run_analysis(AnalysisRequest(stocks=["WIPRO.NS", "TITAN.NS", "TCS.NS", "ITC.NS"], max_allocation=40,
                                     enable_backtest=False))
    assert r["status"] == "completed"
    st = r["quant"]["predictions"].set_index("Stock")["Seen_Status"]
    assert st["WIPRO.NS"] == "unseen holdout" and st["TITAN.NS"] == "custom (outside universe)"


def test_insufficient_history_excluded(monkeypatch, trained):
    real = collector._yahoo_download

    def short(symbol, start, end, timeout):
        df = real(symbol, start, end, timeout)
        return df.tail(40) if symbol == "SBILIFE.NS" else df
    monkeypatch.setattr(collector, "_yahoo_download", short)
    r = run_analysis(AnalysisRequest(stocks=["SBILIFE.NS", "TCS.NS", "ITC.NS", "INFY.NS"], max_allocation=40,
                                     enable_backtest=False))
    assert r["status"] == "completed"
    assert "SBILIFE.NS" in r["data"]["excluded"]
    assert any("SBILIFE.NS" in w for w in r["data"]["warnings"])


def test_infeasible_allocation_rejected():
    r = run_analysis(AnalysisRequest(stocks=SAMPLE, max_allocation=15))
    assert r["status"] == "failed" and "impossible" in r["error"]


def test_report_generation(trained):
    from quantmesh.reports.exports import build_pdf_report, csv_exports
    r = run_analysis(AnalysisRequest(stocks=SAMPLE))
    assert build_pdf_report(r)[:4] == b"%PDF"
    assert {"stock_predictions.csv", "portfolio_allocation.csv", "strategy_comparison.csv", "risk_analysis.csv",
            "backtest_results.csv"} <= set(csv_exports(r))


def test_streamlit_app_starts():
    from streamlit.testing.v1 import AppTest

    from quantmesh.config import PROJECT_ROOT
    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=120).run()
    assert not at.exception
    assert not at.sidebar.radio and len(at.slider) == 2
    assert at.button[0].label == "Calculate Portfolio"

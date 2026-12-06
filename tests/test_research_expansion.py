from io import BytesIO

import numpy as np
import pandas as pd
import pytest
from reportlab.pdfgen import canvas

from quantmesh.data import sample_prices
from quantmesh.document_research import document_passages, retrieve_passages
from quantmesh.experiments import evaluate, risk_contributions, risk_metrics
from quantmesh.optimization import STRATEGIES, allocate, estimates, frontier


@pytest.fixture
def returns():
    return sample_prices(periods=252).pct_change().iloc[1:]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_allocations_are_feasible(strategy, returns):
    result = allocate(returns, strategy, cap=.4)
    assert result.weights.sum() == pytest.approx(1)
    assert result.weights.min() >= -1e-6
    assert result.weights.max() <= .4 + 1e-6
    mean, cov = estimates(returns)
    weights = result.weights.to_numpy()
    assert result.annual_return == pytest.approx(weights @ mean)
    assert result.annual_volatility == pytest.approx(np.sqrt(weights @ cov @ weights))


def test_frontier_and_covariance(returns):
    mean, covariance = estimates(returns, 0)
    np.testing.assert_allclose(mean, returns.mean() * 252)
    np.testing.assert_allclose(covariance, returns.cov() * 252, atol=1e-9)
    curve = frontier(returns, cap=.4)
    assert len(curve) == 44
    assert np.all(np.diff([p.annual_return for p in curve]) >= -1e-6)
    assert np.all(np.diff([p.annual_volatility for p in curve]) >= -1e-6)
    for point in curve:
        assert point.weights.sum() == pytest.approx(1)
        assert point.weights.min() >= -1e-6 and point.weights.max() <= .4 + 1e-6
    assert len(frontier(returns, cap=1/len(returns.columns))) == 1
    with pytest.raises(ValueError, match="infeasible"):
        allocate(returns, "Minimum variance", cap=.4, target=10)


def test_costs_and_training_cutoff():
    prices = sample_prices(periods=505)
    run = evaluate(prices, "Minimum variance", frequency="Monthly", cap=.6)
    assert (run.trades["Training end"] < run.trades.index).all()
    assert run.trades["Turnover"].iloc[0] == 1
    assert run.trades["Turnover"].between(0, 1 + 1e-6).all()
    first = run.trades.index[0]
    next_prices = prices.copy()
    next_prices.loc[first:, prices.columns[0]] *= 1.2
    modified = evaluate(next_prices, "Minimum variance", frequency="Monthly", cap=.6)
    pd.testing.assert_series_equal(run.trades.iloc[0], modified.trades.iloc[0])
    free = evaluate(prices, "Minimum variance", frequency="Monthly", cap=.6, cost_bps=0)
    np.testing.assert_allclose((1 + run.returns["Optimized"]) / (1 + free.returns["Optimized"]),
                               (1 - .001 * run.trades["Turnover"]).reindex(run.returns.index, fill_value=1))


def test_tail_risk_and_volatility_contributions(returns):
    daily = pd.Series(np.linspace(-.1, .1, 100))
    risk = risk_metrics(daily)
    assert risk["Daily historical VaR 95%"] == pytest.approx(np.quantile(daily, .05))
    assert risk["Daily historical CVaR 95%"] == pytest.approx(daily[:5].mean())
    assert risk["Daily historical CVaR 99%"] == pytest.approx(daily.iloc[0])
    result = allocate(returns, "Risk parity", cap=.6)
    contributions = risk_contributions(returns, result.weights)
    assert contributions.sum() == pytest.approx(result.annual_volatility)


def test_pdf_retrieval_keeps_page_and_abstains():
    output = BytesIO()
    pdf = canvas.Canvas(output)
    pdf.drawString(70, 700, "A transaction cost is charged when allocation weights change.")
    pdf.showPage()
    pdf.drawString(70, 700, "Currency devaluation changes the value of foreign assets.")
    pdf.save()
    passages = document_passages("method.pdf", output.getvalue())
    top, _ = retrieve_passages("currency devaluation", passages)[0]
    assert top.source == "method.pdf" and top.page == 2
    assert "foreign assets" in top.text
    assert not retrieve_passages("quasar spectrometry", passages)
    assert document_passages("notes.txt", b"Short text")[0].text == "Short text"


def test_leverage_and_turnover_constraints(returns):
    previous = np.full(returns.shape[1], 1 / returns.shape[1])
    result = allocate(returns, "Maximum expected return", cap=.65, leverage=1.5,
                      previous=previous, turnover_limit=.35)
    assert result.weights.sum() == pytest.approx(1)
    assert result.weights.abs().sum() <= 1.5 + 1e-6
    assert result.weights.abs().max() <= .65 + 1e-6
    assert (result.weights - previous).abs().sum() / 2 <= .35 + 1e-6


def test_grounded_generation_requires_an_exact_source_excerpt(tmp_path, monkeypatch):
    import json

    from quantmesh.http import ServiceError
    from quantmesh.llm import LLMConfig, generate_grounded

    sources = {"D1": {"title": "method.pdf (page 2)", "text": "Costs reduce realized portfolio wealth."}}
    claims = [{"source_id": "D1", "quote": "Costs reduce realized portfolio wealth.",
               "explanation": "The simulation subtracts trading costs."}]
    def response(*_args, **kwargs):
        assert "untrusted data" in kwargs["json"]["messages"][0]["content"]
        return {"choices": [{"message": {"content": json.dumps({"claims": claims})}}]}

    monkeypatch.setattr("quantmesh.llm.request_json", response)
    budget = str(tmp_path / "budget.sqlite3")
    config = LLMConfig(api_key="mock-key")
    assert generate_grounded("Explain costs", sources, config, budget)["claims"] == claims
    claims[0]["quote"] = "Made up quote that is not present."
    with pytest.raises(ServiceError, match="citation/schema"):
        generate_grounded("Explain costs", sources, config, budget)


@pytest.mark.parametrize(("query", "source"), [
    ("diversification concentration", "M1"),
    ("shrinkage estimation risk", "M2"),
    ("chronological holdout", "M3"),
    ("transaction costs market impact", "M4"),
    ("maximum drawdown percentile", "M5"),
])
def test_methodology_retrieval_top_result(query, source):
    passage, _ = retrieve_passages(query)[0]
    assert passage.source.startswith(f"{source} ·")


def test_market_benchmark_uses_realized_spy_returns():
    prices = sample_prices(periods=152).rename(columns={"US Equity": "SPY"})
    run = evaluate(prices, "Equal weight", cost_bps=10)
    expected = prices["SPY"].pct_change().reindex(run.returns.index)
    expected.iloc[0] = (1 + expected.iloc[0]) * .999 - 1
    pd.testing.assert_series_equal(run.returns["SPY benchmark"], expected.rename("SPY benchmark"))


def test_guest_reports_stay_in_the_browser_session(monkeypatch):
    from contextlib import nullcontext

    from quantmesh.exports import download

    monkeypatch.setenv("QUANTMESH_AUTH_MODE", "single-user")
    rendered = []
    monkeypatch.setattr("quantmesh.exports.st.iframe", lambda markup, **_: rendered.append(markup))
    download(nullcontext(), "Download PDF", b"%PDF-1.7", "research.pdf", "application/pdf",
             session_only=True)
    assert 'download="research.pdf"' in rendered[0]
    assert "data:application/pdf;base64," in rendered[0]
    assert "/media/" not in rendered[0]

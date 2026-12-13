import numpy as np
import pandas as pd
import pytest

from quantmesh.optimization.allocation import whole_share_allocation
from quantmesh.optimization.optimizer import (
    STRATEGIES,
    InfeasiblePortfolioError,
    check_feasibility,
    optimize_strategy,
    risk_contributions,
)
from quantmesh.optimization.recommend import component_weights, recommend_strategy
from quantmesh.optimization.risk_profile import risk_aversion, risk_profile



@pytest.fixture
def mu_sigma():
    from tests.conftest import make_panel
    panel, _ = make_panel(("TCS.NS", "INFY.NS", "RELIANCE.NS", "ITC.NS", "HDFCBANK.NS"), n=1000)
    prices = panel.pivot(index="Date", columns="Stock", values="Adj_Close")
    daily = prices.pct_change().dropna()
    return (1 + daily.mean()) ** 20 - 1, daily.cov() * 20


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_constraints_hold_for_every_strategy(strategy, mu_sigma):
    mu, sigma = mu_sigma
    res = optimize_strategy(strategy, mu, sigma, 30, 5.0, 0.004)
    assert res.success
    w = res.weights
    assert w.sum() == pytest.approx(1, abs=1e-6)
    assert (w >= -1e-9).all() and (w <= 0.30 + 1e-6).all()


def test_infeasible_cap_detected_and_raises(mu_sigma):
    mu, sigma = mu_sigma
    ok, msg = check_feasibility(2, 30)
    assert not ok and "impossible" in msg
    with pytest.raises(InfeasiblePortfolioError):
        optimize_strategy("Minimum Variance", mu.iloc[:2], sigma.iloc[:2, :2], 30, 5, 0.0)
    assert check_feasibility(4, 25)[0] and not check_feasibility(3, 30)[0]


def test_slider_mapping_monotonic_and_profiles():
    lams = [risk_aversion(s) for s in range(0, 101)]
    assert all(a > b for a, b in zip(lams, lams[1:]))
    assert lams[0] == pytest.approx(50) and lams[-1] == pytest.approx(0.5)
    assert risk_profile(27).name == "Conservative" and risk_profile(50).name == "Moderate"
    assert risk_profile(85).name == "Aggressive" and risk_profile(30).name == "Conservative"
    assert risk_profile(31).name == "Moderate" and risk_profile(71).name == "Aggressive"
    with pytest.raises(ValueError):
        risk_profile(101)


def test_risk_tolerance_changes_mean_variance_portfolio(mu_sigma):
    mu, sigma = mu_sigma
    w = {s: optimize_strategy("Mean-Variance", mu, sigma, 60, risk_aversion(s), 0.004).weights for s in (27, 50, 85)}
    exp = {s: float(w[s] @ mu) for s in w}
    vol = {s: float(np.sqrt(w[s] @ sigma @ w[s])) for s in w}
    assert exp[27] < exp[50] < exp[85]
    assert vol[27] < vol[50] < vol[85]


def test_min_variance_and_risk_parity_properties(mu_sigma):
    mu, sigma = mu_sigma
    mv = optimize_strategy("Minimum Variance", mu, sigma, 100, 5, 0).weights
    for w in (np.full(5, 0.2), np.array([0.1, 0.1, 0.3, 0.4, 0.1])):
        assert mv @ sigma @ mv <= w @ sigma.to_numpy() @ w + 1e-12
    rp = optimize_strategy("Risk Parity", mu, sigma, 100, 5, 0)
    rc = risk_contributions(rp.weights.to_numpy(), sigma.to_numpy())
    assert np.allclose(rc, 0.2, atol=0.01)


def test_solver_failure_is_reported_not_silently_returned(mu_sigma):
    mu, sigma = mu_sigma
    bad = sigma.copy()
    bad.iloc[0, 0] = np.nan
    res = optimize_strategy("Minimum Variance", mu, bad, 30, 5, 0)
    assert not res.success and res.weights is None


def test_whole_share_allocation_and_cash():
    w = pd.Series([0.5, 0.3, 0.2], index=["X", "Y", "Z"])
    prices = pd.Series([333.0, 1250.0, 99.5], index=["X", "Y", "Z"])
    tbl, cash = whole_share_allocation(w, prices, 100_000, 50)
    assert (tbl["Shares"] >= 0).all() and tbl["Shares"].dtype.kind == "i"
    assert tbl["Invested_Amount"].sum() + cash == pytest.approx(100_000)
    assert cash >= 0 and (tbl["Invested_Amount"] <= 50_000 + 1e-6).all()
    with pytest.raises(ValueError):
        whole_share_allocation(w, prices, 0)


def test_recommendation_is_deterministic_and_depends_on_tolerance():
    comp = pd.DataFrame({
        "Strategy": ["Low", "High"], "Feasible": [True, True],
        "Expected_Return_20D": [0.004, 0.020], "Volatility_20D": [0.03, 0.08], "CVaR_95_20D": [0.04, 0.12],
        "Sharpe_20D": [0.05, 0.20], "HHI": [0.2, 0.3], "Backtest_Sharpe_Selection": [0.5, 0.6]})
    low = recommend_strategy(comp, 5, ml_reliable=True)
    high = recommend_strategy(comp, 95, ml_reliable=True)
    assert low["strategy"] == "Low" and high["strategy"] == "High"
    assert recommend_strategy(comp, 5, True)["strategy"] == low["strategy"]
    w_rel, w_fb = component_weights(80, True), component_weights(80, False)
    assert w_fb["expected_return"] < w_rel["expected_return"] and sum(w_fb.values()) == pytest.approx(1)
    comp.loc[0, "Feasible"] = False
    assert recommend_strategy(comp, 5, True)["strategy"] == "High"

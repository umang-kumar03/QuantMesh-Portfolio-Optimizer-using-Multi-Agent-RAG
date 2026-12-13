import numpy as np
import pandas as pd
import pytest

from quantmesh.risk.metrics import (
    beta_to_market,
    covariance_matrix,
    ewma_volatility,
    garch_volatility,
    historical_var_cvar,
    historical_volatility,
    is_psd,
    max_drawdown,
    nearest_psd,
)


def returns(n):
    from tests.conftest import make_panel
    _, market = make_panel(("TCS.NS",), n=n + 1)
    return market.Close.pct_change().dropna().reset_index(drop=True)


def test_historical_volatility_annualisation():
    r = returns(1000)
    hv = historical_volatility(r)
    assert hv["daily"] == pytest.approx(r.std())
    assert hv["annual"] == pytest.approx(r.std() * np.sqrt(252))


def test_ewma_recursion():
    r = returns(60)
    var = np.var(r[:20], ddof=1)
    for v in r[20:]:
        var = 0.94 * var + 0.06 * v * v
    assert ewma_volatility(r, 0.94)["daily"] == pytest.approx(np.sqrt(var))


def test_garch_fallback_and_fit():
    short = garch_volatility(returns(50))
    assert short["ok"] is False and "observations" in short["reason"]
    g = garch_volatility(returns(1100))
    if g["ok"]:
        assert 0 < g["persistence"] < 1 and g["daily"] > 0
    else:
        assert "reason" in g


def test_var_cvar_sign_convention():
    r = np.linspace(-0.05, 0.05, 101)
    var, cvar = historical_var_cvar(r, 0.95)
    assert var > 0 and cvar >= var
    assert var == pytest.approx(-np.quantile(r, 0.05))


def test_beta_and_drawdown():
    m = returns(300)
    assert beta_to_market(0.5 * m + 0.0, m) == pytest.approx(0.5)
    assert max_drawdown(pd.Series([100, 120, 60, 90])) == pytest.approx(-0.5)


def test_covariance_psd_and_shrinkage():
    from tests.conftest import make_panel
    panel, _ = make_panel(("TCS.NS", "INFY.NS", "ITC.NS", "RELIANCE.NS", "SBIN.NS"), n=301)
    r = panel.pivot(index="Date", columns="Stock", values="Adj_Close").pct_change().dropna()
    cov, info = covariance_matrix(r)
    assert info["method"] == "ledoit_wolf" and 0 <= info["shrinkage"] <= 1
    assert is_psd(cov.to_numpy()) and np.allclose(cov, cov.T)
    bad = np.array([[1, 2], [2, 1.0]])
    assert not is_psd(bad) and is_psd(nearest_psd(bad))

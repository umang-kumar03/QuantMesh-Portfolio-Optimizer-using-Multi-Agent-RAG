import numpy as np
import pandas as pd
import pytest

from quantmesh.backtesting.engine import run_backtest
from quantmesh.config import get_settings
from quantmesh.features.engineering import FEATURE_COLUMNS


def _cfg(**over):
    c = dict(get_settings().backtesting)
    c.update({"lookback_days": 120, "min_lookback_days": 100, "selection_cutoff": "2023-01-02"})
    c.update(over)
    return c


def _run(panel, market, cfg=None, artifact=None, strategies=("Equal Weight", "Minimum Variance")):
    s = get_settings()
    return run_backtest(panel, market, 40, 5.0, cfg or _cfg(), s.optimization, s.risk, artifact,
                        strategies=list(strategies))


def test_next_session_execution_and_rebalance_frequency(panel):
    p, m = panel
    bt = _run(p, m)
    rb = bt["rebalances"]
    dates = pd.Index(sorted(p["Date"].unique()))
    for r in rb.itertuples():
        di = dates.get_loc(pd.Timestamp(r.Decision_Date))
        assert pd.Timestamp(r.Execution_Date) == dates[di + 1]          # executes on the next session only
    dec = pd.Index(sorted(rb["Decision_Date"].unique()))
    gaps = np.diff([dates.get_loc(pd.Timestamp(d)) for d in dec])
    assert set(gaps) == {20}


def test_no_look_ahead(panel):
    """Changing prices after date X must not change portfolio values up to X."""
    p, m = panel
    base = _run(p, m)["values"]
    x = base.index[len(base) // 2]
    q = p.copy()
    mask = q["Date"] > x
    q.loc[mask, ["Open", "High", "Low", "Close", "Adj_Close"]] *= np.linspace(0.5, 2, mask.sum())[:, None]
    alt = _run(q, m)["values"]
    pd.testing.assert_frame_equal(base.loc[:x], alt.loc[:x])


def test_transaction_costs_are_charged(panel):
    p, m = panel
    free = _run(p, m, _cfg(transaction_cost_bps=0, slippage_bps=0))
    costly = _run(p, m, _cfg(transaction_cost_bps=50, slippage_bps=50))
    f = free["metrics"].query("Window == 'full'").set_index("Strategy")
    c = costly["metrics"].query("Window == 'full'").set_index("Strategy")
    assert f.loc["Equal Weight", "Transaction_Costs"] == 0
    first = costly["rebalances"].iloc[0]
    assert first["Cost"] == pytest.approx(0.01 * get_settings().backtesting["initial_capital"], rel=1e-6)
    assert c.loc["Equal Weight", "Final_Value"] < f.loc["Equal Weight", "Final_Value"]


def test_portfolio_value_accounting(panel):
    p, m = panel
    bt = _run(p, m, _cfg(transaction_cost_bps=0, slippage_bps=0), strategies=("Equal Weight",))
    v = bt["values"]["Equal Weight"]
    assert v.iloc[0] == pytest.approx(get_settings().backtesting["initial_capital"], rel=0.05)
    assert (v > 0).all() and "Nifty 50" in bt["values"]


def test_model_cutoff_enforced(panel):
    class Const:
        def predict(self, X):
            return np.full(len(X), 0.05)
    p, m = panel
    cutoff = pd.Timestamp(sorted(p["Date"].unique())[300])
    art = {"model": Const(), "model_key": "ridge", "feature_columns": FEATURE_COLUMNS, "pooled_training_mean": 0.0,
           "eligibility": {"seen": True, "unseen": True}, "training_target_cutoff": str(cutoff.date())}
    rb = _run(p, m, artifact=art)["rebalances"]
    rb["Decision_Date"] = pd.to_datetime(rb["Decision_Date"])
    assert (rb.loc[rb["Decision_Date"] < cutoff, "Mu_Source"] == "fallback").all()
    assert (rb.loc[rb["Decision_Date"] >= cutoff, "Mu_Source"] == "ml").all()


def test_execution_costs_and_model_availability(panel):
    p, m = panel
    # An evaluation ending after this panel must never influence these decisions.
    art = {"model_key": "ridge", "eligibility": {"seen": False, "unseen": False},
           "training_target_cutoff": "2025-12-01", "eligibility_known_from": "2026-12-01",
           "pooled_training_mean": 0.25}
    strategies = ("Mean-Variance",)
    result = _run(p, m, artifact=art, strategies=strategies)
    reference = _run(p, m, strategies=strategies)
    pd.testing.assert_frame_equal(result["values"], reference["values"])
    metrics = result["metrics"].query("Strategy == 'Mean-Variance'").set_index("Window")
    full = metrics.loc["full"]
    assert full.Total_Return == pytest.approx(full.Final_Value / _cfg()["initial_capital"] - 1)
    assert full.Transaction_Costs == pytest.approx(metrics.loc[["selection", "evaluation"], "Transaction_Costs"].sum())
    assert full.Rebalances == metrics.loc[["selection", "evaluation"], "Rebalances"].sum()

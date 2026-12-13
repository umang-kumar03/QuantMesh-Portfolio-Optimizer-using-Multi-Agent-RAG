# Backtesting Methodology (`quantmesh/backtesting/engine.py`)

* **Timing:** at the close of decision day t (every 20 trading days after a ≥120-day warm-up), estimates use data up to
  t only; orders fill at the **adjusted open of t+1**. Portfolio is marked to market at each close.
* **Estimates at t:** trailing 252-day window; EWMA vols + Ledoit-Wolf correlation → Σ₂₀ (GARCH skipped for speed).
  μ: frozen ML predictions only if the model is deployment-eligible **and** t ≥ its training target cutoff
  and the eligibility evaluation is complete (2026-12-01). Otherwise use the shrunk historical mean from the trailing window. The source per rebalance is logged.
* **Costs:** (transaction_cost_bps + slippage_bps) × traded notional, default 10 + 5 bps; fractional shares; cash tracked.
* **Benchmarks:** Nifty 50 buy-and-hold from the first execution open; Equal Weight is one of the strategies.
* **Metrics:** total return, CAGR, annualised volatility, Sharpe and Sortino (vs configurable risk-free rate), maximum
  drawdown, daily VaR/CVaR95, total costs, average turnover per rebalance (½Σ|Δw|), final value, excess return vs Nifty.
* **Windows:** `full`, `selection` (< 2025-12-01, used by the recommender) and `evaluation` (≥ 2025-12-01, never used
  for selection).

## Verified properties (tests/unit/test_backtest.py)
Next-session execution, exact 20-day rebalance spacing, no look-ahead (changing future prices leaves earlier values
identical), cost charging, value accounting, model-cutoff enforcement.

## Limitations
Survivorship bias (today's list of stocks), Nifty 50 is a price index (dividends excluded), no taxes, no market impact
beyond slippage, fractional shares, the ML eligibility flag itself is decided on the test period.

The fallback pool uses the trailing cross-sectional mean available at each decision. The reported return includes the first execution and its costs. Evaluation starts from the prior close. Costs and turnover are grouped by execution date.

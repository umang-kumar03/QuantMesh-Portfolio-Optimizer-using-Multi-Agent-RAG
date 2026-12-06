# QuantMesh research expansion

## Abstract

QuantMesh compares constrained portfolio construction methods, tests them on
chronological holdouts, and combines deterministic risk and allocation
calculations with local source retrieval. This report documents a reproducible
eight-stock comparison and distinguishes it from the intended eight-ETF benchmark.

## Data and experiments

The requested benchmark is SPY, QQQ, IWM, EFA, EEM, GLD, TLT and VNQ from
2015-01-01 through 2024-12-31. The preparation script requests Yahoo Finance
`Adj Close`, retains aligned sessions and rejects missing prices. The Cloud
proxy returned HTTP 403 during Yahoo access. No ETF benchmark performance is
reported.

The comparison uses PyPortfolioOpt's [pinned historical stock-price fixture](https://raw.githubusercontent.com/robertmartin8/PyPortfolioOpt/a6638d2e06dae6f444fd022cfd4b3c528902a85b/tests/resources/stock_prices.csv).
It contains 2,518 complete common dates from 2008-01-02 to 2017-12-29 for
GOOG, AAPL, AMZN, AMD, WMT, XOM, PFE and JPM. The script uses the prices as
published and verifies the source SHA-256 before parsing. The fixture header
does not specify the corporate-action convention. The comparison should be
treated as a price-series experiment with unverified adjustment policy.
The repository's [MIT license](https://github.com/robertmartin8/PyPortfolioOpt/blob/a6638d2e06dae6f444fd022cfd4b3c528902a85b/LICENSE)
does not independently establish redistribution rights for the underlying quotes.
The project omits the input price file from Git. The earlier GAFA exercise is
a distinct data source and experiment. [GAFA provenance](real-data-validation.md)

```sh
curl -fL 'https://raw.githubusercontent.com/robertmartin8/PyPortfolioOpt/a6638d2e06dae6f444fd022cfd4b3c528902a85b/tests/resources/stock_prices.csv' -o /tmp/qm-source.csv
python scripts/prepare-research-benchmark.py /tmp/qm-stocks.csv --stock-snapshot /tmp/qm-source.csv
python scripts/run-research-comparison.py /tmp/qm-stocks.csv
```

Run the preparation script without `--stock-snapshot` to request the ETF data
when the Yahoo endpoints are available. Both modes require at least 756
aligned observations. Assets without complete data trigger validation errors.

## Financial and mathematical methodology

Simple daily asset return is `P[t] / P[t-1] - 1`. The arithmetic estimate
of annual expected return is 252 times the daily sample mean. Annual
covariance is 252 times the daily sample covariance. Diagonal shrinkage
uses `(1 - lambda) S + lambda diag(S)` plus a small diagonal ridge.
Portfolio expected return is `w' mu`. Variance is `w' Sigma w`.
Correlation divides covariance by the two standard deviations.

The fully invested baseline has weights `1/n`. Minimum variance solves a
quadratic program. Mean-variance minimizes `gamma * variance / 2 - w' mu`.
Maximum expected return minimizes the negative linear return. A minimum
target return adds a linear inequality. Optional short allocations enforce
an absolute per-asset cap and an L1 gross leverage limit. The backtester
models long-only trading.

For quadratic variance with budget and linear inequalities, the Lagrangian is
`w' Sigma w + nu (1'w - 1) + lambda'(Aw - b)`. At a regular convex optimum,
stationarity requires `2 Sigma w + nu 1 + A' lambda = 0`, the primal
constraints hold, multipliers on inequalities are nonnegative, and
`lambda_i (Aw - b)_i = 0`. Positive semidefinite covariance makes the
quadratic objective convex.

For positive attainable excess return with `a = mu - rf`, set
`y = w / (a'w)`. Minimize `y' Sigma y` with `a'y = 1` and transformed
homogeneous bounds, then recover `w = y / sum(y)`. This avoids a ratio
objective in CVXPY. With no attainable positive excess return, the supported
default long-only case explicitly uses the existing SLSQP local solve.
Other cases report that the convex formulation does not apply.

Risk parity minimizes `x' Sigma x / 2 - sum(log(x_i))/n` and normalizes.
Without active bounds, stationarity gives equal contributions. Binding
bounds can prevent exact parity. Marginal volatility is `Sigma w / sigma`;
each asset contributes its weight times that marginal quantity.

For daily loss `L = -r'w`, minimum CVaR minimizes
`eta + mean(max(L - eta, 0)) / (1 - alpha)`. Reported historical VaR and
CVaR use signed return units, so negative figures represent losses and
higher values indicate a less severe measured loss. CVaR reporting averages
the worst empirical tail mass with fractional weighting at its cutoff.
Parametric VaR uses a normal quantile. It is sensitive to the distribution
assumption.

Annual volatility uses sample standard deviation multiplied by sqrt(252).
Sharpe uses annualized arithmetic excess return divided by volatility.
Sortino uses a daily compounded hurdle and downside deviation over all
observations. Calmar divides CAGR by absolute maximum drawdown. Beta uses
SPY when present, or the portfolio's equal-weight benchmark otherwise.
Concentration uses sum of squared weights. Drawdown uses wealth divided
by its running maximum minus one. Rolling charts use 21 sessions.
Undefined metrics are left unavailable.

The upper efficient frontier uses 44 target returns between the minimum
variance and maximum return endpoints. A degenerate feasible set may
produce only one point. Weights, targets, solver status and finite outputs
are checked before use. CLARABEL solves the convex formulations.

## Backtesting and results

Initial portfolio fitting uses 70% of chronological returns. The untouched
holdout runs from 2014-12-31 through 2017-12-29. The comparison uses a 35%
asset cap, 3% annual risk-free rate, 10% diagonal shrinkage and 10 bps
trading cost. Walk-forward refits use the most recent 252 observations at
monthly or quarterly boundaries. The newest training return always precedes
the first evaluated return for each trade.

The first allocation assigns turnover of 100% from cash. Subsequent
turnover is half the sum of absolute target-minus-drifted weights. Costs
reduce investable wealth before the next modeled return. Equal-weight
buy-and-hold pays the same initial cost. When SPY is present, the app also
plots its buy-and-hold performance with the same initial cost. The model approximates trading at
the boundary close, with no trading slippage, taxes, market impact or
borrowing charges. Date and price observations are retrospective.

| Portfolio | CAGR | Annual volatility | Sharpe | Drawdown | Daily 95% CVaR |
| --- | ---: | ---: | ---: | ---: | ---: |
| Equal-weight buy and hold | 27.51% | 20.01% | 1.165 | -16.98% | -2.83% |
| Minimum variance | 9.43% | 12.74% | 0.535 | -15.94% | -1.66% |
| Maximum Sharpe | 22.03% | 15.99% | 1.138 | -15.10% | -2.21% |
| Mean-variance | 25.48% | 17.22% | 1.230 | -16.91% | -2.38% |
| Risk parity | 22.19% | 16.69% | 1.105 | -13.35% | -2.31% |
| Minimum CVaR | 9.42% | 12.70% | 0.536 | -15.97% | -1.67% |
| Maximum expected return | 34.30% | 19.61% | 1.449 | -23.52% | -2.75% |
| Minimum variance, monthly | 9.25% | 12.83% | 0.520 | -16.80% | -1.72% |
| Minimum variance, quarterly | 9.93% | 12.79% | 0.570 | -16.51% | -1.72% |

Minimum variance realized about 36.3% lower annualized volatility than the
equal-weight benchmark, with lower CAGR and Sharpe in this holdout.
The strategy fitted to maximize training Sharpe did not deliver the highest
holdout Sharpe. Monthly and quarterly minimum-variance refits made 37 and
13 allocations, with aggregate one-way turnover of 3.02 and 2.07 including
initial deployment. These are sample-specific comparisons.

The statistical notebook reports PCA on training covariance structure,
compares covariance shrinkage, plots fixed-seed Dirichlet portfolio draws,
and computes a moving-block bootstrap percentile interval. The portfolio
simulation is an in-sample risk-return illustration. It is not a simulation
of future returns. Bootstrap intervals are sensitive to window, dependence,
selection and regime changes. The stock basket is selected retrospectively,
has survivorship exposure, omits transaction microstructure, and does not
stand in for the eight-ETF allocation.

## Research workflow and architecture

```mermaid
flowchart LR
  Upload[Aligned CSV or Yahoo data] --> Train[Chronological training]
  Train --> Optimizer[Optimization stage: CVXPY]
  Optimizer --> Backtest[Execution stage: simulated rebalances]
  Backtest --> Risk[Risk stage: deterministic metrics]
  Docs[PDF or text and methodology corpus] --> Research[Research stage: TF-IDF and FAISS]
  Risk --> UI[Research dashboard and exports]
  Research --> UI
  Backtest --> UI
```

The research stage chunks uploaded text with overlap, uses normalized local
TF-IDF vectors and FAISS inner products, and reports actual excerpts with
source and PDF page. It abstains below a similarity threshold. The risk,
optimization and execution stages are deterministic modules wired together
by the Streamlit workflow. These stages do not act autonomously. No trading
orders are created. The extractive document workflow works offline. The private app can also
send explicitly consented excerpts to Groq or OpenAI and validates returned
source IDs and exact quotes. Quote validation does not establish that the
model’s interpretation follows from its source.

The original production entrypoint and journal remain available. A separate
`public_app.py` entrypoint provides an upload-only guest workflow without
persistent accounts, provider calls or a research journal. It does not need
Neon or API keys.

## Selected literature

- Markowitz, H. (1952). Portfolio Selection. [Journal of Finance](https://doi.org/10.1111/j.1540-6261.1952.tb01525.x).
- Sharpe, W. F. (1966). Mutual Fund Performance. [Journal of Business](https://doi.org/10.1086/294846).
- Ledoit, O. and Wolf, M. (2004). A Well-Conditioned Estimator for Large-Dimensional Covariance Matrices. [Journal of Multivariate Analysis](https://doi.org/10.1016/S0047-259X(03)00096-4).
- Rockafellar, R. T. and Uryasev, S. (2000). Optimization of Conditional Value-at-Risk. [Journal of Risk](https://doi.org/10.21314/JOR.2000.038).
- Lewis et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. [NeurIPS](https://arxiv.org/abs/2005.11401).
- Boyd, S. and Vandenberghe, L. (2004). [Convex Optimization](https://web.stanford.edu/~boyd/cvxbook/).

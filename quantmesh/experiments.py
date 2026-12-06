"""Out-of-sample portfolio experiments and risk measures."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import norm

from quantmesh.analytics import TRADING_DAYS, performance
from quantmesh.data import validate_prices
from quantmesh.optimization import allocate, estimates


def risk_metrics(returns, risk_free=.03, benchmark=None):
    metrics = performance(returns, risk_free)
    values = returns.to_numpy()
    hurdle = (1 + risk_free) ** (1 / TRADING_DAYS) - 1
    downside = np.sqrt(np.mean(np.minimum(values - hurdle, 0) ** 2) * TRADING_DAYS)
    metrics["Annualized arithmetic return"] = float(values.mean() * TRADING_DAYS)
    metrics["Sortino"] = ((values.mean() - hurdle) * TRADING_DAYS / downside
                          if downside > 1e-12 else np.nan)
    metrics["Calmar"] = (metrics["CAGR"] / -metrics["Max drawdown"]
                         if metrics["Max drawdown"] < 0 else np.nan)
    ordered = np.sort(values)
    for level in (95, 99):
        tail = (100 - level) / 100
        mass = tail * len(values)
        count = int(mass)
        tail_sum = ordered[:count].sum() + (mass - count) * ordered[count]
        metrics[f"Daily historical VaR {level}%"] = float(np.quantile(values, tail))
        metrics[f"Daily historical CVaR {level}%"] = float(tail_sum / mass)
        metrics[f"Daily normal VaR {level}%"] = float(
            values.mean() + norm.ppf(tail) * values.std(ddof=1))
    if benchmark is not None:
        aligned = pd.concat([returns, benchmark], axis=1).dropna()
        variance = aligned.iloc[:, 1].var()
        metrics["Beta"] = (aligned.cov().iloc[0, 1] / variance
                           if np.isfinite(variance) and variance > 0 else np.nan)
    return metrics


def risk_contributions(returns, weights, shrinkage=.1):
    _, covariance = estimates(returns, shrinkage)
    w = weights.reindex(returns.columns).to_numpy()
    if not np.isfinite(w).all():
        raise ValueError("Supply one finite weight for every asset.")
    marginal = covariance @ w
    volatility = np.sqrt(w @ marginal)
    if volatility <= 0:
        raise ValueError("Risk contributions require positive portfolio volatility.")
    return pd.Series(w * marginal / volatility, index=returns.columns, name="Volatility contribution")


@dataclass(frozen=True)
class Backtest:
    returns: pd.DataFrame
    equity: pd.DataFrame
    trades: pd.DataFrame
    metrics: pd.DataFrame


def evaluate(prices, strategy, *, train_fraction=.7, window=252, frequency="None",
             cost_bps=10, turnover_limit=None, **allocation_options):
    prices = validate_prices(prices)
    if (not .5 <= train_fraction <= .85 or window < 30 or not 0 <= cost_bps <= 100
            or frequency not in {"None", "Monthly", "Quarterly"}):
        raise ValueError("Invalid split, window, rebalance frequency or cost.")
    returns = prices.pct_change(fill_method=None).iloc[1:]
    split = int(len(returns) * train_fraction)
    if split < 30 or len(returns) - split < 10:
        raise ValueError("Insufficient returns for a chronological holdout.")
    if allocation_options.get("leverage", 1) != 1:
        raise ValueError("Walk-forward simulation supports long-only allocations.")
    if turnover_limit is not None and not 0 <= turnover_limit <= 1:
        raise ValueError("Maximum turnover must be between zero and one.")
    period = None if frequency == "None" else ("M" if frequency == "Monthly" else "Q")
    daily = []
    trades = []
    equal_positions = np.full(len(prices.columns), 1. / len(prices.columns))
    positions = np.zeros(len(prices.columns))
    for index in range(split, len(returns)):
        date = returns.index[index]
        previous = returns.index[index - 1]
        cost = 0.
        if index == split or (period and date.to_period(period) != previous.to_period(period)):
            start = 0 if frequency == "None" else max(0, index - window)
            training = returns.iloc[start:index]
            trade_options = ({} if index == split or turnover_limit is None else
                             {"previous": positions, "turnover_limit": turnover_limit})
            weights = allocate(training, strategy, **allocation_options, **trade_options).weights
            turnover = 1. if index == split else abs(weights.to_numpy() - positions).sum() / 2
            cost = turnover * cost_bps / 10000
            positions = weights.to_numpy()
            trades.append({"Date": date, "Training end": previous, "Turnover": turnover,
                           **{f"Weight {name}": weight for name, weight in weights.items()}})
        gross = 1 + returns.iloc[index].to_numpy()
        end = positions * gross
        benchmark_end = equal_positions * gross
        factor, benchmark_factor = end.sum(), benchmark_end.sum()
        daily.append([factor * (1 - cost) - 1,
                      benchmark_factor * (1 - cost_bps / 10000 if index == split else 1) - 1])
        positions = end / factor
        equal_positions = benchmark_end / benchmark_factor
    realized = pd.DataFrame(daily, index=returns.index[split:],
                            columns=["Optimized", "Equal weight"])
    if "SPY" in returns:
        market_returns = returns.loc[realized.index, "SPY"].copy()
        market_returns.iloc[0] = (1 + market_returns.iloc[0]) * (1 - cost_bps / 10000) - 1
        realized["SPY benchmark"] = market_returns
    equity = pd.concat([pd.DataFrame(1., index=returns.index[split - 1:split],
                                    columns=realized.columns), (1 + realized).cumprod()])
    market = returns["SPY"] if "SPY" in returns else realized["Equal weight"]
    rf = allocation_options.get("risk_free", .03)
    metrics = pd.DataFrame({name: risk_metrics(realized[name], rf, market)
                            for name in realized})
    return Backtest(realized, equity, pd.DataFrame(trades).set_index("Date"), metrics)


def pca(returns):
    centered = returns.to_numpy() - returns.to_numpy().mean(axis=0)
    _, singular, _ = np.linalg.svd(centered, full_matrices=False)
    variance = singular ** 2
    if variance.sum() == 0:
        raise ValueError("PCA requires nonconstant observations.")
    return pd.Series(variance / variance.sum(), index=range(1, len(variance) + 1),
                     name="Explained variance")


def bootstrap_mean(returns, *, block=20, draws=500, seed=42):
    """Percentile interval for arithmetic annualized return, conditional on the sample."""
    values = returns.to_numpy(dtype=float)
    if not 2 <= block <= len(values) or not 100 <= draws <= 5000 or not np.isfinite(values).all():
        raise ValueError("Invalid moving-block bootstrap input.")
    rng = np.random.default_rng(seed)
    blocks = (len(values) + block - 1) // block
    starts = rng.integers(0, len(values) - block + 1, size=(draws, blocks))
    indices = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :len(values)]
    return np.quantile(values[indices].mean(axis=1) * TRADING_DAYS, [.025, .975])


def simulated_portfolios(returns, *, count=500, seed=42, shrinkage=.1):
    """Draw random fully invested long-only allocations without a weight cap."""
    mean, covariance = estimates(returns, shrinkage)
    if not 1 <= count <= 10000:
        raise ValueError("Choose between one and 10,000 simulated allocations.")
    weights = np.random.default_rng(seed).dirichlet(np.ones(len(mean)), size=count)
    return pd.DataFrame({"Volatility": np.sqrt(np.einsum("ij,jk,ik->i", weights, covariance, weights)),
                         "Expected return": weights @ mean})

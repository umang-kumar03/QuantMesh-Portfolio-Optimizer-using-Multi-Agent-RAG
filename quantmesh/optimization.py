"""Convex long-only portfolio allocation and the upper efficient frontier."""
from dataclasses import dataclass

import cvxpy as cp
import numpy as np
import pandas as pd

from quantmesh.analytics import TRADING_DAYS, optimize

STRATEGIES = (
    "Equal weight", "Minimum variance", "Maximum Sharpe", "Mean-variance",
    "Risk parity", "Minimum CVaR", "Maximum expected return",
)


@dataclass(frozen=True)
class Allocation:
    weights: pd.Series
    annual_return: float
    annual_volatility: float
    solver: str
    status: str


def estimates(returns, shrinkage=.1):
    values = returns.to_numpy(dtype=float)
    if (len(values) < 30 or not 2 <= values.shape[1] <= 30 or returns.columns.has_duplicates
            or not np.isfinite(values).all() or (values <= -1).any()):
        raise ValueError("Use at least 30 valid daily returns for 2–30 unique assets.")
    if not 0 <= shrinkage <= 1:
        raise ValueError("Covariance shrinkage must lie between zero and one.")
    with np.errstate(over="ignore", invalid="ignore"):
        mean = values.mean(axis=0) * TRADING_DAYS
        raw = np.cov(values, rowvar=False) * TRADING_DAYS
        cov = (1 - shrinkage) * raw + shrinkage * np.diag(raw.diagonal())
    if not np.isfinite(mean).all() or not np.isfinite(cov).all():
        raise ValueError("Return estimates exceed the supported numerical range.")
    return mean, cov + np.eye(len(mean)) * 1e-10


def _solve(problem):
    try:
        problem.solve(solver=cp.CLARABEL)
    except cp.SolverError:
        raise ValueError("CLARABEL could not solve the allocation.") from None
    if problem.status not in {cp.OPTIMAL, cp.OPTIMAL_INACCURATE}:
        raise ValueError(f"Allocation solver status: {problem.status}. Review the constraints.")


def allocate(returns, strategy, *, cap=1., risk_free=.03, risk_aversion=3.,
             target=None, shrinkage=.1, alpha=.95, leverage=1.,
             previous=None, turnover_limit=None):
    mean, cov = estimates(returns, shrinkage)
    n = len(mean)
    if (strategy not in STRATEGIES or not 1 / n <= cap <= 1 or not 0 <= risk_free <= .25
            or not np.isfinite(risk_aversion) or risk_aversion <= 0 or not 0 < alpha < 1
            or (target is not None and not np.isfinite(target))):
        raise ValueError("Invalid strategy, weight cap, return target or risk parameter.")
    if not 1 <= leverage <= 3:
        raise ValueError("Gross leverage must lie between one and three.")
    if strategy == "Risk parity" and leverage > 1:
        raise ValueError("This risk parity model requires long-only weights.")
    if turnover_limit is not None:
        previous = np.asarray(previous, dtype=float)
        if (not 0 <= turnover_limit <= 1 or previous.shape != (n,)
                or not np.isfinite(previous).all() or abs(previous.sum() - 1) > 1e-6):
            raise ValueError("Turnover constraints need fully invested pre-trade weights and a limit in [0, 1].")
    solver, status = "Analytical", "feasible"
    max_return_weights = np.clip(1 - np.arange(n) * cap, 0, cap)
    max_return = np.sort(mean)[::-1] @ max_return_weights
    if strategy == "Equal weight":
        weights = np.full(n, 1 / n)
    elif strategy == "Maximum Sharpe" and max_return <= risk_free and leverage == 1:
        if target is not None or shrinkage != .1 or turnover_limit is not None:
            raise ValueError("No positive excess-return portfolio for this Sharpe formulation.")
        weights = optimize(returns, strategy, cap, risk_free).to_numpy()
        solver, status = "SLSQP", "local optimum"
    else:
        variable = cp.Variable(n, nonneg=leverage == 1)
        variance = cp.quad_form(variable, cp.psd_wrap(cov))
        total = cp.sum(variable)
        homogeneous = strategy in {"Maximum Sharpe", "Risk parity"}
        scale = total if homogeneous else 1
        bounds = [variable <= cap * scale]
        if not homogeneous:
            bounds.append(total == 1)
        if leverage > 1:
            bounds.extend([variable >= -cap * scale, cp.norm1(variable) <= leverage * scale])
        if target is not None:
            bounds.append(mean @ variable >= target * scale)
        if turnover_limit is not None:
            bounds.append(cp.norm1(variable - previous * scale) <= 2 * turnover_limit * scale)
        if strategy == "Maximum Sharpe":
            bounds.append((mean - risk_free) @ variable == 1)
            loss = variance
        elif strategy == "Risk parity":
            loss = variance / 2 - cp.sum(cp.log(variable)) / n
        elif strategy == "Mean-variance":
            loss = risk_aversion * variance / 2 - mean @ variable
        elif strategy == "Maximum expected return":
            loss = -mean @ variable
        elif strategy == "Minimum CVaR":
            threshold = cp.Variable()
            losses = -returns.to_numpy(dtype=float) @ variable
            loss = threshold + cp.sum(cp.pos(losses - threshold)) / ((1 - alpha) * len(returns))
        else:
            loss = variance
        problem = cp.Problem(cp.Minimize(loss), bounds)
        _solve(problem)
        weights = np.asarray(variable.value).reshape(-1)
        if strategy in {"Maximum Sharpe", "Risk parity"}:
            weights = weights / weights.sum()
        solver, status = "CLARABEL", problem.status
    expected = float(mean @ weights)
    if (not np.isfinite(weights).all() or abs(weights.sum() - 1) > 1e-6
            or weights.max() > cap + 1e-6
            or np.abs(weights).sum() > leverage + 1e-6 or weights.min() < (-cap if leverage > 1 else 0) - 1e-6
            or (target is not None and expected < target - 1e-6)
            or (turnover_limit is not None and np.abs(weights - previous).sum() / 2 > turnover_limit + 1e-6)):
        raise ValueError("Allocation did not satisfy the portfolio constraints.")
    return Allocation(pd.Series(weights, index=returns.columns, name="Weight"),
                      expected, float(np.sqrt(weights @ cov @ weights)), solver, status)


def frontier(returns, *, cap=1., shrinkage=.1, points=44):
    if not 2 <= points <= 200:
        raise ValueError("Choose between 2 and 200 frontier points.")
    low = allocate(returns, "Minimum variance", cap=cap, shrinkage=shrinkage)
    high = allocate(returns, "Maximum expected return", cap=cap, shrinkage=shrinkage)
    if high.annual_return - low.annual_return <= 1e-7:
        return [low]
    return [allocate(returns, "Minimum variance", cap=cap, shrinkage=shrinkage, target=target)
            for target in np.linspace(low.annual_return, high.annual_return, points)]

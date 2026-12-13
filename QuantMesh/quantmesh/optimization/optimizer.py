"""Long-only, fully invested portfolio optimisation with SciPy (SLSQP).

All strategies use the same horizon: mu = expected 20-trading-day returns, Sigma = 20-day covariance,
rf = 20-day risk-free return converted from the annual rate.

Strategies
1. Equal Weight      w_i = 1/n
2. Minimum Variance  min w' S w
3. Mean-Variance     max w' mu - lambda w' S w
4. Maximum Sharpe    max (w' mu - rf) / sqrt(w' S w)
5. Risk Parity       min sum_i (RC_i - 1/n)^2,  RC_i = w_i (S w)_i / (w' S w)
Constraints: sum w = 1, 0 <= w_i <= cap (no shorting, no leverage). Infeasible inputs raise, and a
solution that violates the constraints is rejected rather than silently returned.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from quantmesh.config import get_settings

STRATEGIES = ["Equal Weight", "Minimum Variance", "Mean-Variance", "Maximum Sharpe", "Risk Parity"]


class InfeasiblePortfolioError(ValueError):
    pass


@dataclass
class OptimizationResult:
    strategy: str
    weights: pd.Series | None
    success: bool
    message: str
    details: dict = field(default_factory=dict)


def horizon_risk_free(annual_rate: float, horizon: int = 20, trading_days: int = 252) -> float:
    return (1 + annual_rate) ** (horizon / trading_days) - 1


def check_feasibility(n_stocks: int, max_allocation_pct: float) -> tuple[bool, str]:
    cap = max_allocation_pct / 100.0
    if n_stocks < 1:
        return False, "Select at least one stock."
    if not 0 < cap <= 1:
        return False, "Maximum allocation must be between 0% and 100%."
    if n_stocks * cap < 1 - 1e-12:
        need = int(np.ceil(1 / cap))
        return False, (f"{n_stocks} stock(s) x {max_allocation_pct:.0f}% maximum = {n_stocks * max_allocation_pct:.0f}% < 100%. "
                       f"A fully invested portfolio is impossible: raise the maximum allocation to at least "
                       f"{int(np.ceil(100 / n_stocks))}% or select at least {need} stocks.")
    return True, "Feasible."


def risk_contributions(w: np.ndarray, sigma: np.ndarray) -> np.ndarray:
    total = float(w @ sigma @ w)
    if total <= 0:
        return np.full(len(w), np.nan)
    return w * (sigma @ w) / total


def _validate(w: np.ndarray, cap: float, tol: float) -> tuple[bool, str]:
    if not np.all(np.isfinite(w)):
        return False, "non-finite weights"
    if abs(w.sum() - 1) > tol:
        return False, f"weights sum to {w.sum():.6f}"
    if w.min() < -tol:
        return False, f"negative weight {w.min():.6f}"
    if w.max() > cap + tol:
        return False, f"weight {w.max():.6f} exceeds cap {cap:.4f}"
    return True, "ok"


def _clean(w: np.ndarray, cap: float) -> np.ndarray:
    w = np.clip(w, 0, cap)
    return w / w.sum()


def _starts(n: int, cap: float, k: int, rng: np.random.Generator) -> list[np.ndarray]:
    starts = [np.full(n, 1 / n)]
    for _ in range(k):
        x = rng.dirichlet(np.ones(n))
        for _ in range(50):  # project into the capped simplex
            x = np.clip(x, 0, cap)
            x = x + (1 - x.sum()) / n
        if x.min() >= 0 and x.max() <= cap + 1e-9:
            starts.append(x / x.sum())
    return starts


def _solve(objective, n: int, cap: float, cfg: dict, seed: int = 0) -> tuple[np.ndarray | None, str, dict]:
    rng = np.random.default_rng(seed)
    bounds = [(0.0, cap)] * n
    cons = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0, "jac": lambda w: np.ones_like(w)}]
    best, best_val, msgs = None, np.inf, []
    for x0 in _starts(n, cap, int(cfg["n_random_starts"]), rng):
        res = minimize(objective, x0, method=cfg["method"], bounds=bounds, constraints=cons,
                       options={"maxiter": int(cfg["max_iter"]), "ftol": float(cfg["tolerance"])})
        msgs.append(res.message)
        ok, _ = _validate(res.x, cap, float(cfg["constraint_tolerance"]))
        if res.success and ok and res.fun < best_val:
            best, best_val = res.x, res.fun
    info = {"starts": len(msgs), "converged": best is not None}
    if best is None:
        return None, f"Solver did not converge to a feasible solution ({msgs[-1] if msgs else 'no attempts'}).", info
    return _clean(best, cap), "Converged.", info


def optimize_strategy(strategy: str, mu: pd.Series, sigma: pd.DataFrame, max_allocation_pct: float,
                      risk_aversion: float, rf_h: float) -> OptimizationResult:
    cfg = get_settings().optimization["solver"]
    stocks = list(mu.index)
    n = len(stocks)
    ok, msg = check_feasibility(n, max_allocation_pct)
    if not ok:
        raise InfeasiblePortfolioError(msg)
    cap = max_allocation_pct / 100.0
    m = mu.loc[stocks].to_numpy(dtype=float)
    S = sigma.loc[stocks, stocks].to_numpy(dtype=float)
    details: dict = {}

    if strategy == "Equal Weight":
        w = np.full(n, 1 / n)
        valid, why = _validate(w, cap, float(cfg["constraint_tolerance"]))
        if not valid:
            return OptimizationResult(strategy, None, False, f"Equal weight violates constraints: {why}")
        return OptimizationResult(strategy, pd.Series(w, index=stocks), True, "Analytical (1/n).", details)

    if strategy == "Minimum Variance":
        obj = lambda w: float(w @ S @ w)  # noqa: E731
    elif strategy == "Mean-Variance":
        details["risk_aversion"] = risk_aversion
        obj = lambda w: float(-(w @ m) + risk_aversion * (w @ S @ w))  # noqa: E731
    elif strategy == "Maximum Sharpe":
        details["risk_free_horizon"] = rf_h
        details["all_returns_below_rf"] = bool((m <= rf_h).all())

        def obj(w):
            v = float(w @ S @ w)
            return -(float(w @ m) - rf_h) / np.sqrt(max(v, 1e-16))
    elif strategy == "Risk Parity":
        target = 1.0 / n

        def obj(w):
            rc = risk_contributions(w, S)
            return float(np.sum((rc - target) ** 2)) * 1e4
    else:
        raise ValueError(f"Unknown strategy {strategy}")

    w, message, info = _solve(obj, n, cap, cfg)
    details.update(info)
    if w is None:
        return OptimizationResult(strategy, None, False, message, details)
    if strategy == "Risk Parity":
        rc = risk_contributions(w, S)
        details["risk_contributions"] = dict(zip(stocks, rc))
        details["max_rc_deviation"] = float(np.max(np.abs(rc - 1 / n)))
    return OptimizationResult(strategy, pd.Series(w, index=stocks), True, message, details)


def portfolio_stats(w: pd.Series, mu: pd.Series, sigma: pd.DataFrame, rf_h: float,
                    hist_returns: pd.DataFrame | None = None, horizon: int = 20) -> dict:
    from quantmesh.risk.metrics import historical_var_cvar

    idx = list(w.index)
    wv = w.to_numpy()
    S = sigma.loc[idx, idx].to_numpy()
    er = float(wv @ mu.loc[idx].to_numpy())
    vol = float(np.sqrt(max(wv @ S @ wv, 0)))
    out = {
        "Expected_Return_20D": er, "Volatility_20D": vol,
        "Sharpe_20D": (er - rf_h) / vol if vol > 0 else float("nan"),
        "Expected_Return_Annualized": (1 + er) ** (252 / horizon) - 1,
        "Volatility_Annualized": vol * np.sqrt(252 / horizon),
        "HHI": float(np.sum(wv ** 2)), "Effective_N": float(1 / np.sum(wv ** 2)),
        "Max_Weight": float(wv.max()),
    }
    out["Sharpe_Annualized"] = out["Sharpe_20D"] * np.sqrt(252 / horizon) if np.isfinite(out["Sharpe_20D"]) else np.nan
    rc = risk_contributions(wv, S)
    out["Risk_Contributions"] = dict(zip(idx, rc))
    if hist_returns is not None and len(hist_returns):
        pr = hist_returns[idx].to_numpy() @ wv
        out["VaR_95_1D"], out["CVaR_95_1D"] = historical_var_cvar(pr, 0.95)
        out["VaR_99_1D"], out["CVaR_99_1D"] = historical_var_cvar(pr, 0.99)
        growth = pd.Series(np.cumprod(1 + pr))
        r20 = (growth / growth.shift(horizon) - 1).dropna()
        out["VaR_95_20D"], out["CVaR_95_20D"] = historical_var_cvar(r20, 0.95) if len(r20) > 20 else (np.nan, np.nan)
    return out


def optimize_all(mu: pd.Series, sigma: pd.DataFrame, max_allocation_pct: float, risk_aversion: float,
                 rf_h: float, hist_returns: pd.DataFrame | None = None) -> dict[str, dict]:
    results = {}
    for strat in STRATEGIES:
        try:
            r = optimize_strategy(strat, mu, sigma, max_allocation_pct, risk_aversion, rf_h)
        except InfeasiblePortfolioError:
            raise
        entry = {"strategy": strat, "success": r.success, "message": r.message, "details": r.details,
                 "weights": r.weights}
        if r.success:
            entry["stats"] = portfolio_stats(r.weights, mu, sigma, rf_h, hist_returns)
        results[strat] = entry
    return results

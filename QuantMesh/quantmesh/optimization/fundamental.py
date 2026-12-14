"""Convex downside overlay on the existing market recommendation."""

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from quantmesh.optimization.allocation import whole_share_allocation


def overlay(base, mu, sigma, scores, cap, aversion):
    eligible = {k: v for k, v in scores.items() if k in base.index and v["Health"] is not None}
    cohorts = {(v["Date"], v["Period"], v["Scope"]) for v in eligible.values()}
    if len(eligible) < 2 or len(cohorts) != 1:
        return base, "Need at least two scored issuers with the same period and scope.", {}
    penalty = {k: v["Reliability"] * max(0, 60 - v["Health"]) / 100 for k, v in eligible.items()}
    if len(set(penalty.values())) == 1:
        return base, "Comparable issuers have equal downside penalties.", penalty
    x = base.to_numpy()
    m = mu.loc[base.index].to_numpy()
    cov = sigma.loc[base.index, base.index].to_numpy()
    c = np.array([penalty.get(k, 0) for k in base.index])

    def loss(w):
        d = w - x
        return 0.5 * d @ d + 0.5 * aversion * d @ cov @ d + 0.2 * c @ w

    bounds = [(max(0, a - 0.05), min(cap, a + 0.05)) if k in penalty else (a, a) for k, a in base.items()]
    sol = minimize(
        loss,
        x,
        method="SLSQP",
        bounds=bounds,
        options={"ftol": 1e-12},
        constraints=[
            {"type": "eq", "fun": lambda w: w.sum() - 1},
            {"type": "ineq", "fun": lambda w: m @ (w - x) + 0.0025},
        ],
    )
    w = sol.x
    if not (
        sol.success
        and np.isfinite(w).all()
        and abs(w.sum() - 1) < 1e-7
        and min(w) >= 0
        and max(w) <= cap + 1e-8
        and m @ (w - x) >= -0.00250001
        and loss(w) < loss(x) - 1e-10
    ):
        return base, "No verified improvement within the allocation and return limits.", penalty
    return (
        pd.Series(w, index=base.index),
        "Reduced evidence-weighted financial downside within tracking limits.",
        penalty,
    )


def adjust(result, evidence, req, mu, sigma, prices, dates, history):
    original = result["recommended"]
    base = result["strategies"][original]["weights"]
    try:
        target, reason, penalties = overlay(
            base, mu, sigma, evidence["scores"], req.max_allocation / 100, result["profile"]["risk_aversion"]
        )
    except (ValueError, ArithmeticError, RuntimeError):
        target, reason, penalties = base, "Adjustment failed validation. Market weights retained.", {}
    evidence["decision"] = reason
    evidence["comparison"] = [
        {
            "Stock": k,
            "Market (%)": 100 * a,
            "Aware (%)": 100 * target[k],
            "Change (pp)": 100 * (target[k] - a),
            "Reason": f"Downside penalty {penalties[k]:.3f}" if k in penalties else "No comparable coverage • fixed",
        }
        for k, a in base.items()
    ]
    if target.equals(base):
        return
    name = "Fundamental-aware " + original
    table, cash = whole_share_allocation(target, prices, req.investment_amount, req.max_allocation)
    table["Price_Date"] = table.Stock.map(dates).dt.date
    from quantmesh.optimization.optimizer import portfolio_stats

    stats = portfolio_stats(target, mu, sigma, result["risk_free_20d"], history)
    result["strategies"][name] = {"success": True, "weights": target, "stats": stats}
    result["comparison"] = pd.concat(
        [result["comparison"], pd.DataFrame([dict(Strategy=name, Feasible=True, **stats)])], ignore_index=True
    )
    result["allocations"][name] = table
    result["remaining_cash"][name] = cash
    result["recommended"] = name
    result["explanation"] += " " + reason

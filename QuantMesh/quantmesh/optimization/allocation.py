"""Convert target weights into rupee amounts and executable whole-share quantities."""
from __future__ import annotations

import numpy as np
import pandas as pd


def whole_share_allocation(weights: pd.Series, prices: pd.Series, investment: float,
                           max_allocation_pct: float | None = None) -> tuple[pd.DataFrame, float]:
    """Floor each target amount to whole shares, then greedily buy one more share of the most
    under-allocated stock while cash allows and the cap is not breached. Returns (table, remaining_cash)."""
    if investment <= 0:
        raise ValueError("Investment amount must be positive.")
    idx = list(weights.index)
    p = prices.loc[idx].astype(float)
    if (p <= 0).any() or p.isna().any():
        raise ValueError("Reference prices must be positive.")
    target_amt = weights * investment
    shares = np.floor(target_amt / p).astype(int)
    cap_amt = investment * (max_allocation_pct / 100.0) if max_allocation_pct else np.inf
    cash = investment - float((shares * p).sum())
    for _ in range(10000):
        gap = target_amt - shares * p
        order = gap.sort_values(ascending=False).index
        bought = False
        for st in order:
            if gap[st] <= 0:
                break
            if p[st] <= cash + 1e-9 and (shares[st] + 1) * p[st] <= cap_amt + 1e-6 and \
                    (shares[st] + 1) * p[st] - target_amt[st] <= p[st] / 2:
                shares[st] += 1
                cash -= p[st]
                bought = True
                break
        if not bought:
            break
    invested = shares * p
    table = pd.DataFrame({
        "Stock": idx,
        "Target_Weight": weights.values,
        "Target_Amount": target_amt.values,
        "Reference_Price": p.values,
        "Shares": shares.values,
        "Invested_Amount": invested.values,
        "Executed_Weight": (invested / investment).values,
    })
    return table, float(cash)

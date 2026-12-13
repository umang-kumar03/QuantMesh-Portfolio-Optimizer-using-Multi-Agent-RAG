"""Deterministic, transparent strategy recommendation.

Each feasible strategy gets component scores in [0, 1] via min-max scaling across strategies:
expected return (higher better), volatility (lower better), tail risk = 20-day CVaR95 (lower better),
Sharpe (higher better), diversification = 1 - HHI (higher better), backtest Sharpe from the
*selection window only* (decision dates before the configured cutoff; higher better).

Weights depend on the risk-tolerance score t = s/100:   weight_k = a_k + b_k * t   (config/optimization.yaml)
If expected returns come from the statistical fallback (ML not eligible), the expected-return weight is
multiplied by 0.5 and the removed weight moves to volatility. Weights are renormalised to sum to 1.
No hard-coded mapping from profile to strategy; no LLM involvement.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantmesh.config import get_settings

COMPONENTS = {
    "expected_return": ("Expected_Return_20D", True),
    "volatility": ("Volatility_20D", False),
    "tail_risk": ("CVaR_95_20D", False),
    "sharpe": ("Sharpe_20D", True),
    "diversification": ("HHI", False),
    "backtest": ("Backtest_Sharpe_Selection", True),
}


def component_weights(risk_tolerance: int, ml_reliable: bool) -> dict[str, float]:
    cfg = get_settings().optimization["recommendation"]
    t = risk_tolerance / 100.0
    w = {k: max(a + b * t, 0.0) for k, (a, b) in cfg["base_weights"].items()}
    if not ml_reliable:
        mult = float(cfg["fallback_return_weight_multiplier"])
        moved = w["expected_return"] * (1 - mult)
        w["expected_return"] *= mult
        w["volatility"] += moved
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}


def _scale(x: pd.Series, higher_better: bool) -> pd.Series:
    x = x.astype(float)
    if x.notna().sum() == 0:
        return pd.Series(np.nan, index=x.index)
    lo, hi = x.min(), x.max()
    s = pd.Series(0.5, index=x.index) if np.isclose(hi, lo) else (x - lo) / (hi - lo)
    s = s if higher_better else 1 - s
    return s.where(x.notna())


def recommend_strategy(comparison: pd.DataFrame, risk_tolerance: int, ml_reliable: bool) -> dict:
    """comparison: one row per feasible strategy with the metric columns listed in COMPONENTS."""
    feas = comparison[comparison["Feasible"]].copy()
    if feas.empty:
        return {"strategy": None, "explanation": "No strategy produced a feasible portfolio.", "scores": comparison}
    weights = component_weights(risk_tolerance, ml_reliable)
    used = {}
    for comp, (col, hib) in COMPONENTS.items():
        if col in feas and feas[col].notna().any():
            feas[f"S_{comp}"] = _scale(feas[col], hib)
            used[comp] = weights[comp]
    norm = sum(used.values())
    used = {k: v / norm for k, v in used.items()}
    feas["Score"] = sum(feas[f"S_{c}"].fillna(0.5) * w for c, w in used.items())
    feas = feas.sort_values(["Score", "Volatility_20D"], ascending=[False, True])
    best = feas.iloc[0]
    contrib = {c: float(best[f"S_{c}"] if pd.notna(best[f"S_{c}"]) else 0.5) * w for c, w in used.items()}
    top = sorted(contrib.items(), key=lambda kv: kv[1], reverse=True)[:3]
    labels = {"expected_return": "expected return", "volatility": "low estimated volatility",
              "tail_risk": "low tail risk (CVaR)", "sharpe": "risk-adjusted return (Sharpe)",
              "diversification": "diversification", "backtest": "historical backtest Sharpe (selection window)"}
    runner = feas.iloc[1]["Strategy"] if len(feas) > 1 else None
    explanation = (
        f"{best['Strategy']} scored highest ({best['Score']:.3f}"
        + (f" vs {feas.iloc[1]['Score']:.3f} for {runner}" if runner else "") + "). "
        f"At a risk tolerance of {risk_tolerance}%, the scoring weights emphasise "
        + ", ".join(f"{labels[c]} ({used[c]:.0%})" for c, _ in sorted(used.items(), key=lambda kv: -kv[1])[:3])
        + ". Its strongest contributions came from " + ", ".join(labels[c] for c, _ in top) + "."
        + ("" if ml_reliable else " ML forecasts were not used (no eligible trained model), so the fallback expected returns were down-weighted.")
    )
    scores = comparison.merge(feas[["Strategy", "Score"] + [f"S_{c}" for c in used]], on="Strategy", how="left")
    return {"strategy": best["Strategy"], "explanation": explanation, "weights_used": used, "scores": scores}

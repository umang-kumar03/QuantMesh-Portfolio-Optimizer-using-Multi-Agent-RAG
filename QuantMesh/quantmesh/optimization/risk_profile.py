"""Risk-tolerance slider -> risk profile label and continuous risk-aversion parameter.

The score s in [0, 100] is a user preference score, NOT a probability of losing money.
The Conservative/Moderate/Aggressive thresholds are application design choices, not standard
financial classifications.

lambda(s) = lambda_max * (lambda_min / lambda_max) ** (s / 100)  -- continuous, strictly decreasing.
"""
from __future__ import annotations

from dataclasses import dataclass

from quantmesh.config import get_settings


@dataclass
class RiskProfile:
    score: int
    name: str
    priority: str
    risk_aversion: float


def risk_aversion(score: float, lambda_min: float | None = None, lambda_max: float | None = None) -> float:
    cfg = get_settings().optimization["risk_tolerance"]
    lmin = float(lambda_min if lambda_min is not None else cfg["lambda_min"])
    lmax = float(lambda_max if lambda_max is not None else cfg["lambda_max"])
    if not 0 <= score <= 100:
        raise ValueError("Risk tolerance must be between 0 and 100.")
    if not 0 < lmin < lmax:
        raise ValueError("Require 0 < lambda_min < lambda_max.")
    return lmax * (lmin / lmax) ** (score / 100.0)


def risk_profile(score: int) -> RiskProfile:
    score = int(score)
    cfg = get_settings().optimization["risk_tolerance"]
    for p in cfg["profiles"]:
        if p["min"] <= score <= p["max"]:
            return RiskProfile(score, p["name"], p["priority"], risk_aversion(score))
    raise ValueError("Risk tolerance must be an integer between 0 and 100.")

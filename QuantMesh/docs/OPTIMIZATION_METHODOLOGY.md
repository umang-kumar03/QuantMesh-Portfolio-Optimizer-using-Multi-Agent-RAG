# Optimisation Methodology (`quantmesh/optimization/`)

Variables: weights w ∈ ℝⁿ. Constraints for every strategy: Σwᵢ = 1, 0 ≤ wᵢ ≤ c (c = max allocation / 100), no
leverage, no shorting. Feasibility requires n · c ≥ 1; otherwise the app refuses to optimise and explains how to fix it.

| Strategy | Problem |
|---|---|
| Equal Weight | wᵢ = 1/n (valid whenever the problem is feasible) |
| Minimum Variance | min wᵀΣw |
| Mean-Variance | max wᵀμ − λ wᵀΣw |
| Maximum Sharpe | max (wᵀμ − r_f)/√(wᵀΣw) |
| Risk Parity | min Σᵢ (RCᵢ − 1/n)², RCᵢ = wᵢ(Σw)ᵢ / wᵀΣw (actual RCs reported) |

Solver: SciPy SLSQP, analytical constraint Jacobian, equal-weight start + 5 seeded Dirichlet starts projected into the
capped simplex, `ftol = 1e-10`. A solution is accepted only if the solver reports success **and** it satisfies the
constraints within 1e-6; otherwise the strategy is reported as failed (no silent constraint violation).

## Risk-tolerance slider
λ(s) = λ_max · (λ_min/λ_max)^(s/100), s ∈ [0,100], λ_min = 0.5, λ_max = 50 (units: 20-day returns and variances).
At s = 27 → λ ≈ 14.4, s = 50 → λ = 5.0, s = 85 → λ ≈ 1.0. Profiles: 0–30 Conservative, 31–70 Moderate, 71–100
Aggressive (application design choices). Calibrate the range with notebook 12 on real development data.

## Recommendation (`recommend.py`)
Per feasible strategy: expected return, volatility, 20-day CVaR95, Sharpe, HHI (concentration) and backtest Sharpe
from the **selection window** (decision dates before 2025-12-01). Each metric is min-max scaled across strategies and
oriented so higher is better. Component weights `a + b·t` (t = s/100):

| Component | a | b |
|---|---|---|
| Expected return | 0.10 | +0.35 |
| Volatility (low) | 0.35 | −0.25 |
| Tail risk (low CVaR) | 0.20 | −0.10 |
| Sharpe | 0.15 | 0 |
| Diversification (low HHI) | 0.10 | 0 |
| Backtest Sharpe (selection window) | 0.10 | 0 |

If ML forecasts were not used, the expected-return weight is halved and moved to volatility. Weights renormalise to 1.
The highest score wins (ties → lower volatility). No LLM is involved, nothing is hard-coded per profile.

## Whole shares
Target amount = w · investment; shares = ⌊amount / latest unadjusted close⌋; then greedily buy one more share of the
most under-allocated stock while cash allows, the cap holds and overshoot ≤ half a share. Remaining cash is reported.

# Risk Methodology (`quantmesh/risk/metrics.py`)

| # | Technique | Implementation |
|---|---|---|
| 1 | Historical volatility | sample std of daily returns over 252 days; ×√252 annualised |
| 2 | EWMA | σ²ₜ = λσ²ₜ₋₁ + (1−λ)r²ₜ₋₁, λ = 0.94 (configurable), seeded with the first 20 observations |
| 3 | GARCH(1,1) | `arch`, constant mean, returns ×100; accepted only if `convergence_flag == 0` and α+β < 0.999; 20-day variance forecast; otherwise fallback to EWMA (reason logged), then historical |
| 4 | Correlation | from the shrunk covariance |
| 5 | Covariance | Ledoit-Wolf shrinkage on aligned daily returns; PSD check via eigenvalues, nearest-PSD repair if needed; condition number reported |
| 6 | Beta | Cov(rᵢ, r_Nifty)/Var(r_Nifty), 252 days |
| 7 | VaR | historical, 95 % and 99 %, one day |
| 8 | CVaR | mean loss beyond VaR (Expected Shortfall) |
| + | Max drawdown | min(P/cummax(P) − 1) |

**Sign convention:** VaR and CVaR are positive loss fractions (VaR95 = 2 % ⇒ 5 % of days lost ≥ 2 %).

## Horizon consistency
Optimisation uses Σ₂₀ = 20 · D R D, with R the shrunk correlation and D the forecast daily volatility (GARCH → EWMA →
historical). Expected returns are 20-day returns; the risk-free rate is converted with (1 + r_annual)^(20/252) − 1.
Annualised figures shown in the UI are conversions for readability only.

## Three kinds of "risk" shown separately
* Historical risk — what happened (vol, VaR, drawdown).
* Forecast risk — what the models expect (GARCH/EWMA, Σ₂₀, portfolio volatility).
* User risk preference — the slider score; a preference, not a measurement or a probability of loss.

# Model Card — QuantMesh 20-day return model

| Field | Value |
|---|---|
| Task | Regression of forward 20-trading-day return of NSE large caps |
| Inputs | 20 engineered features (see DATA_DICTIONARY.md) |
| Candidates | Linear, Ridge, Random Forest, XGBoost, LightGBM; Zero and Historical-Mean baselines |
| Training data | 24 development stocks, 2021-12-01 → 2025-12-01 (refit on train+validation) |
| Holdouts | 6 unseen companies (one per sector) + the Dec-2025 → Nov-2026 test window |
| Artifact | `artifacts/models/quantmesh_final_model.pkl` (+ `.json` metadata) |
| Selection | Lowest validation RMSE |

## Real-data evaluation

The 24 development companies supplied 15,864 training and 5,472 validation observations.
The holdouts contain 5,400 seen-company and 1,350 unseen-company observations.
Prices came from Yahoo Finance for 1 December 2021 through 30 November 2026.
Three purged, expanding folds were used for Ridge, Random Forest, XGBoost and LightGBM.
Ordinary least squares has no configured tuning parameters.

RMSE is expressed in decimal 20-session returns. The five candidates below were frozen
after fitting on training rows. Their holdout scores were computed after selection and
did not determine the winner.

| Candidate | Validation | Seen | Unseen |
|---|---:|---:|---:|
| linear_regression | 0.060234 | 0.079702 | 0.077949 |
| ridge | 0.060165 | 0.079646 | 0.077969 |
| random_forest | 0.059881 | 0.079256 | 0.076822 |
| xgboost | 0.059993 | 0.079282 | 0.076656 |
| lightgbm | 0.060078 | 0.079397 | 0.076601 |

The zero-return baseline won with validation RMSE 0.05866 and was refit on the eligible
training and validation rows. Its seen and unseen RMSE were 0.07696 and 0.07511. A
constant forecast has no rank correlation. Neither group qualified for ML deployment.
Live estimates use the historical fallback. The saved final artifact records the baseline,
and the five fitted estimators are under `artifacts/models/candidates/`.

## ML Research Lab and portfolio use

The archived lab and repository preserve frozen results for run `v20261213201327`. It compares five trained models and both baselines. The versioned chart series reproduce each archived test RMSE. Scatter plots sample up to 3,000 points per cohort for display. All observations enter the metrics. No tuning occurs in the UI. The public planner uses one page. Report penalties affect portfolio targets only. They do not modify predictions or the archived results.

The current live forecast uses 50% of each stock’s trailing 252-session mean daily return compounded over 20 sessions and 50% of the pooled 20-session training mean. The historical-mean benchmark uses the pooled value alone. The zero-return benchmark always predicts zero. The walk-forward fallback computes its pool from trailing data available on the decision date.

The [future research protocol](../research/README.md) requires a later untouched evaluation period, separate validation and explicit review before any replacement. Historical results stay frozen.

## Intended use
Educational decision support: a noisy prior for expected returns feeding a constrained optimiser.

## Not for
Trading signals, guaranteed returns, stocks with < 120 trading days of history, other horizons than 20 days.

## Known limitations
Low signal-to-noise; regime dependence; survivorship bias in the universe; unseen-stock evaluation on six companies only;
features are price/volume-only (no fundamentals).

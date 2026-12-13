# ML Methodology

**Task:** regress the forward 20-trading-day return `Target_Return_20D` on 20 features.

## Splits (configurable in `config/settings.yaml`)
| Split | Dates | Stocks | Extra condition |
|---|---|---|---|
| Train | < 2024-12-01 | 24 development | Target_Date < 2024-12-01 |
| Validation | 2024-12-01 … < 2025-12-01 | 24 development | Target_Date < 2025-12-01 |
| Seen test | 2025-12-01 … < 2026-12-01 | 24 development | Target_Date < 2026-12-01 |
| Unseen test | 2025-12-01 … < 2026-12-01 | WIPRO, AXISBANK, NESTLEIND, EICHERMOT, POWERGRID, CIPLA | Target_Date < 2026-12-01 |

Assertions (`ml/splits.assert_no_leakage`): no unseen stock in development splits; unseen test only holdouts; no date
overlap; previous split's last Target_Date < next split's first Date; all target dates inside boundaries; all 20
features present and finite; target not an input.

## Models
Linear Regression and Ridge (StandardScaler pipelines), Random Forest, XGBoost, LightGBM; baselines: zero return and
training-mean return. Initial parameters in `config/models.yaml`.

## Tuning
Randomised search (`ParameterSampler`, seed 42, `n_iter = 8` + the initial config) over the search spaces in
`config/models.yaml`, scored by mean RMSE (= negative-RMSE objective) on **3 purged expanding-window folds** inside the
training period: dates are cut into 4 blocks; fold k trains on blocks < k and validates on block k; training rows with
Target_Date ≥ fold start are purged; validation rows whose Target_Date leaves the block are dropped.

## Selection and evaluation
1. Each tuned model + both baselines are scored on the external validation set.
2. Lowest validation RMSE wins (baselines can win; directional accuracy, Rank IC, generalisation gap and train time are
   reported alongside).
3. Refit on train + validation rows with Target_Date < 2025-12-01, freeze.
4. Evaluate once on seen and unseen tests against baselines refit on the same data.
5. **Deployment eligibility** per test set: RMSE ≤ best baseline RMSE × (1 + tolerance) **and** mean Rank IC ≥ 0
   (tolerance 0 by default). If not eligible, the app uses the statistical fallback for that stock category.
   Any further model development after seeing test results needs a fresh holdout.

## Metrics
MAE, RMSE, R², directional accuracy (sign match; zero predictions count as wrong), Rank IC = mean daily
cross-sectional Spearman correlation — cross-sections with < 3 stocks or constant predictions/targets are skipped and
counted (`Rank_IC_Skipped_Days`), training and inference time, generalisation gap (val RMSE − train RMSE).

## Statistical fallback
Shrunk historical mean: `0.5 × ((1 + mean daily return over last 252 days)^20 − 1) + 0.5 × pooled training mean`.

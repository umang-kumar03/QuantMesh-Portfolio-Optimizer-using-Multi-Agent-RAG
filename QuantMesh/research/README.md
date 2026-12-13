# ML Research Lab

This directory supports offline research. The portfolio app needs no experiments, training job or external LLM. Its 20-session forecast blends each stock’s trailing historical estimate with a pooled mean. The zero-return benchmark won the archived validation comparison but does not set portfolio forecasts to zero.

## Read the frozen study

Version `v20261213201327` covers 30 companies. The training and validation samples excluded six companies. The [model card](../docs/MODEL_CARD.md) records each error and the [audit](../artifacts/audit/SHA256SUMS) identifies the release files. All five ML candidates lost to the zero-return baseline on validation RMSE.

The versioned compressed CSV supplies the seven chart choices. It contains the 6,750 archived test observations with dates, company, actual 20-session return and forecast series. It contains no raw quote history. The app reads it without fitting or loading five estimators. A missing chart export leaves the original selected-model charts available.

With the exact original raw and processed snapshots, run `python research/export_predictions.py` from QuantMesh to reproduce the chart file. The exporter checks snapshot identity, stock and date alignment, actual returns and all 14 group RMSE values. It reads the existing estimators and never selects, fits or tunes one. A later provider download may contain revisions.

## Protect the original results

Treat every date through 30 November 2026 as closed for selection and evaluation of future work. The reported results are descriptive evidence only. Leave the original notebooks, SQL snapshots, dated predictions, models, reports and metrics intact. Do not repoint the app at experimental files.

Before observing new outcomes, record a run ID, universe, data availability rules, split dates, costs, metrics and acceptance tests. Save future outputs under a unique local `research/runs/<run-id>/` with hashes, code revision, dependency versions, seeds and a data dictionary. Use a separate database and isolated output paths. The original training scripts reproduce the old design and write to release paths by default. Never run them in the published checkout to conduct new experiments.

## Experiment sequence

| Question | Experiment and control |
|---|---|
| Do additional financial features help? | Add turnover, overnight gaps, downside volatility, drawdown and sector-relative momentum in blocks. Compare each block with the original 20 features. |
| Does market regime matter? | Estimate trend and volatility regimes from trailing Nifty data. Learn thresholds inside each training fold and compare with an unconditional model. |
| Do fundamentals add information? | Use profitability, leverage, earnings revisions and cash flow. Join by first public filing timestamp, preserve vintages and lag late announcements. |
| Which features generalize? | Fit missing-value handling, correlation pruning, regularization and stability selection inside each fold. Track selection frequency and sector sensitivity. |
| Which target is useful? | Compare 5-, 20- and 60-session excess returns, volatility-scaled returns and downside events. Recalculate purges per horizon and use a separate primary metric per task. |
| Can stocks be ranked? | Rank returns within each session, report daily Spearman IC, sector-neutral spreads and net turnover. Compare with simple momentum ranks. |
| Does performance persist? | Walk forward with expanding and fixed windows. Fit only on targets known before each decision. Report each fold and regime, including failures. |
| Can an ensemble improve stability? | Compare equal weights with a regularized stack fitted only on out-of-fold predictions. Compare both with the best single candidate. |

## Fresh holdouts and promotion

1. Use genuine, point-in-time market data. Define a fresh selection window beginning after the study and any data already inspected for this release. Reserve a later, untouched final window. Collect at least 252 usable decision sessions per window plus the forward horizon. Wait for outcomes to mature. Reserve a new unseen-company cohort before feature selection and exclude it from every fit.
2. Tune inside purged training folds. Remove rows whose target dates reach a subsequent fold. Select once on fresh validation, freeze the specification, refit on eligible earlier rows and evaluate once on the later window. Retire that window after review. Changes require another untouched window.
3. For a replacement 20-session return model, require lower validation RMSE than zero, historical mean and the deployed fallback. On both seen and unseen final groups require lower RMSE than all three controls and positive mean daily rank IC. Use paired date blocks of at least 20 sessions to account for overlapping labels. Require the 95% interval for the RMSE difference versus the fallback to lie below zero.
4. Require point-in-time leakage checks, feature and horizon compatibility, next-session execution, and a cost-adjusted portfolio comparison with identical constraints. Require no lower net Sharpe or worse maximum drawdown than the fallback on the fresh evaluation. Other prediction targets remain research-only until separately approved for a compatible use.
5. Record the decision and independent review in a release change. Only after every check passes may a reviewed version replace the core artifact. Retain a rollback copy and the statistical fallback. Missing evidence or a failed check keeps the current forecast active.

These are proposed thresholds for future promotion. They do not revise the original study or delay deployment of the current statistical application.

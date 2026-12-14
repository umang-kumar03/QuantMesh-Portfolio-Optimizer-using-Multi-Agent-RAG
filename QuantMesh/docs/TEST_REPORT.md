# QuantMesh single-page verification · 14 December 2026

## NSE import verification · 14 December 2026

Source [Ram9219 history at da4ed35](https://github.com/Ram9219/NIFTY-50-Stock-Market-Data-2000---2022-/tree/da4ed35f2474b2f9fafd85ccc15877b178f6ce69). To reproduce, select the default five stocks and upload RELIANCE.csv, TCS.csv, INFY.csv, HDFCBANK.csv and ITC.csv together. Leave the benchmark to Yahoo. [Dataset preview](screenshots/nse-import.png).

The files each supplied 2,463 observations from 10 October 2012 through 7 October 2022. All had adjusted close and lacked a ticker column. On this run, 13 equity dates had no corresponding Yahoo Nifty 50 price. The inner intersection left 2,450 dates per company and 2,390 complete feature rows each. With default inputs, Minimum Variance was selected. The backtest ran from 10 April 2013 through 7 October 2022. The downloaded allocation including cash reconciled to ₹10,00,000. These results describe an archived period.

A separate local check concatenated the same observations, added Symbol from the filenames, formatted dates as DD/MM/YYYY and omitted Adj Close. The workflow used unadjusted prices, no ML artifact and next-session raw opens. PDF generation succeeded. No test files or market snapshots are published here.

The full suite passed all 90 tests in 126.35 seconds on Python 3.12.14. All 29 archival checksums matched.

## Previous single-page run

Python 3.12.14, live mode, no LLM credentials. All 85 tests passed in 137.72 seconds with `python -m pytest -o addopts='' -v tests`. All 29 published audit hashes matched. The ten new planner checks cover real Yahoo CSV/XLSX integration, rejected data, PDF evidence, scaling, fiscal headers, partial coverage, incompatible scopes, deterministic scoring, target adjustment, unchanged historical metrics and PDF export. Constructed financial rows and scores are confined to isolated software tests. The training smoke test uses temporary storage. Published models and closed holdouts were preserved.

Streamlit AppTest exercised seven slider pairs including the 30/31 and 70/71 boundaries and infeasible caps. Chromium at 1536 and 390 px exercised the local root entry point with live Yahoo prices through 11 December. The default ₹10,00,000 example selected Risk Parity. Whole-share weights produced a 0.22% estimated 20-session return, 15.7% annualized volatility and ₹687.50 residual cash. CSV invested amounts including cash summed to ₹10,00,000 and weights to 1. The downloaded PDF opened with four pages. The local Streamlit process used about 347 MiB RSS after this single calculation, a point measurement without concurrent uploads. [Desktop](screenshots/desktop.png) · [Mobile](screenshots/mobile.png)

A separate extraction check on [Infosys FY2025](https://www.infosys.com/investors/reports-filings/annual-report/annual/documents/infosys-ar-25.pdf) found consolidated revenue ₹162,990 crore and profit ₹26,750 crore on PDF page 276 and operating cash flow ₹35,694 crore on page 283. This check used historical prices through June 2025 for period alignment. It did not supply trading signals to the backtest. No live investment performance is claimed for the experimental overlay. See [methods and limitations](PLANNER.md).

## Archived multi-page verification follows

# QuantMesh verification on 13 December 2026 UTC

Python 3.12 on Linux. Yahoo Finance requests succeeded after the environment switched to unrestricted networking. All investment results below use Yahoo Finance prices.

## Development pipeline

- Downloaded 1,235 daily observations for each of 30 NSE stocks and 1,234 Nifty 50 observations for 1 December 2021 through 30 November 2026. All symbols returned data.
- The SQLite UNION ALL had 37,050 stock rows. The left join exposed 30 unmatched rows on 15 January 2026. Each had zero volume. Cleaning excluded these rows while preserving the original input. There were no duplicate stock-date pairs or missing adjusted stock prices.
- 37,020 rows remained with matching benchmarks. The 20 features were complete on 35,220 rows. Of these, 34,620 had known forward returns.
- All five split checks passed. Training and validation excluded the six unseen companies. The three-fold tuning run evaluated 33 parameter configurations including initial settings. Linear regression has no tuning grid.
- All five trained candidates were reloaded and scored using their stored feature order. The [model card](MODEL_CARD.md) reports the resulting errors and the baseline selection.

## Application and portfolio

Streamlit AppTest rendered all 11 pages after a successful live analysis. Slider pairs (risk, maximum allocation) were (0, 10), (30, 15), (31, 20), (70, 25), (71, 100), (100, 35) and (50, 30), in percent. For five stocks the two infeasible caps disabled execution. Profile changes occurred at 31 and 71. The optional live report used no document uploads or external LLM.

The default INR 1,000,000 analysis used Reliance, TCS, Infosys, HDFC Bank and ITC. It selected Risk Parity with a 30% allocation cap and INR 13.80 in unspent cash. The 5-year setting requests extra warm-up history. The actual period after warm-up was 23 November 2021 through 11 December 2026. All 315 strategy rebalances used the statistical fallback and executed after their decision dates.

| Strategy | Cumulative return | Max drawdown |
|---|---:|---:|
| Equal Weight | 21.34% | −34.78% |
| Minimum Variance | 33.71% | −35.96% |
| Mean-Variance | 17.86% | −39.27% |
| Maximum Sharpe | 23.62% | −36.88% |
| Risk Parity | 26.35% | −35.42% |
| Nifty 50 price index | 50.00% | −16.47% |

None beat the index. The benchmark uses index prices, while equity returns use adjusted prices. Selection combines several criteria and does not maximize realized return. Risk Parity returned −15.62% in the evaluation window beginning 1 December 2025, versus −1.07% for the index. These historical results use today's stock universe and carry survivorship bias.

## ML Research Lab release checks

Two clean exports of the staged Git files were tested on Linux with Python 3.12.14. Neither included a local database, raw market cache, private uploads, secrets or an LLM key.

- From the repository root, `streamlit run QuantMesh/app.py --server.headless true --server.address 0.0.0.0 --server.port 8601` returned a healthy status and served the HTML shell. Streamlit AppTest then executed the actual pages, both sliders, real portfolio analysis and report exports. SQLite initialized from scratch, contained 6,855 Yahoo equity records for five selected stocks and passed its integrity check. This interactive window includes warm-up and recent sessions, separate from the frozen development sample.
- All 11 sections rendered. Switching through the five trained candidates and two baselines in ML Research Lab kept the same portfolio analysis ID. Both seen and unseen RMSE values matched the archived metrics for each of the seven series. Portfolio forecasts used the shrunk historical mean. Peak process RSS during this AppTest run was 374 MiB.
- A second environment installed only the runtime requirements from the local package cache. All 107 packages passed `uv pip check`. A fresh launch created SQLite, opened the lab and validated and added TITAN.NS through the custom stock input. Peak process RSS was 354 MiB after Home, 395 MiB after the lab and 424 MiB after stock selection. XGBoost and LightGBM were absent from the startup imports.
- All 29 published artifact checksums and 31 raw data checksums matched. The release changed no original notebooks, model binaries, metrics or historical datasets. Tests used separate temporary directories. Training in the smoke test fits only the development splits, with no promotion or tuning against test scores.
- Measurements cover individual local processes. Concurrent sessions and large uploads can increase memory. The deployment browser failed before the Community Cloud dashboard loaded. No public URL was verified. Use the [deployment steps](DEPLOYMENT.md) for the hosted check.

## Automated checks

`python -m pytest -o addopts="" -v tests` passed all 75 checks in 273.45 seconds on Python 3.12.14. The run covered 60 unit, 7 integration and 8 end-to-end cases. Streamlit and API startup checks ran locally. Community Cloud deployment remains unverified.

## Reproduction

Follow the verification section of the [README](../README.md). The full suite uses the downloaded snapshot in temporary storage and requires internet for additional symbols and recent prices. Isolated software tests also check mathematical identities, invalid inputs and error handling. No test artifact supplies application results.

From the QuantMesh directory, run `sha256sum -c artifacts/audit/SHA256SUMS` to check the published run. A new run can change hashes because vendors revise adjusted prices, live data moves, and timing fields vary. The raw provider snapshots and SQLite files stay local. [PDF report](../artifacts/reports/live/QuantMesh.pdf) · [Candidate scores](../artifacts/metrics/Candidate_Audit.csv) · [Backtest](../artifacts/reports/live/backtest_results.csv)

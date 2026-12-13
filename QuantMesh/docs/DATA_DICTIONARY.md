# Data Dictionary

## Raw stock data (`data/raw/<STOCK>.csv`, `Stock_Prices`)
| Column | Type | Description |
|---|---|---|
| Date | date | Trading date (ISO yyyy-mm-dd) |
| Stock | text | Yahoo ticker, e.g. `TCS.NS` |
| Sector | text | One of IT, Banking, FMCG, Automobile, Energy, Pharma, Custom |
| Open, High, Low, Close | real | **Unadjusted** prices (₹) |
| Adj_Close | real | Dividend/split-adjusted close (yfinance `auto_adjust=False`) — used for all returns |
| Volume | real | Shares traded |
| Source | text | `yahoo` or `SYNTHETIC_DEMO` |
| Downloaded_At | text | UTC timestamp of the upsert |

## Benchmark (`Market_Index_Prices`, view `Nifty50`)
`Index_Symbol` (`^NSEI`), `Date`, `Open`, `High`, `Low`, `Close`, `Source`, `Downloaded_At`.

## Integrated / cleaned (`Integrated_Stock_Data` view, `Cleaned_Stock_Data`)
Raw columns + `Nifty_Open`, `Nifty_High`, `Nifty_Low`, `Nifty_Close` (NULL when the date has no benchmark record) +
`Extreme_Return_Flag` (1 if |daily return| > 20 %, kept).

## Features (`Engineered_Features`, `ML_Ready_Data`)
| Feature | Definition |
|---|---|
| Return_1D / 5D / 10D / 20D | Adj_Close(t)/Adj_Close(t−k) − 1 |
| Lag_Return_1/2/3 | Return_1D shifted by 1/2/3 observations |
| SMA_Ratio_10/20/50 | Adj_Close / SMA_w − 1 |
| Volatility_10D / 20D | Rolling std of daily returns (daily units) |
| RSI_14 | Wilder RSI on Adj_Close |
| MACD_Ratio | (EMA12 − EMA26) / Adj_Close |
| MACD_Signal_Ratio | EMA9(MACD) / Adj_Close |
| Volume_Ratio_20 | Volume / 20-day mean volume |
| Intraday_Range | (High − Low) / Open |
| Market_Return | Nifty 50 daily return (computed once per date) |
| Relative_Return | Return_1D − Market_Return |
| Rolling_Beta_60 | 60-day Cov(r_i, r_m)/Var(r_m) |

## Targets
| Column | Definition |
|---|---|
| Future_Price_20D | Adj_Close 20 trading observations later (same stock) |
| Target_Date | Date of that observation |
| Target_Return_20D | Future_Price_20D / Adj_Close − 1 |

## Analysis tables
`Stock_Return_Predictions`, `Risk_Analysis`, `Portfolio_Analysis`, `Portfolio_Allocations`, `Backtest_Results`,
`Agent_Execution_Logs`, `Analysis_History`, `Financial_Documents`, `Model_Experiments`, `Model_Registry`,
`Model_Test_Results`, `Company_Wise_Performance`, `Download_Metadata`, `Data_Quality_Report` — see `sql/01_schema.sql`.

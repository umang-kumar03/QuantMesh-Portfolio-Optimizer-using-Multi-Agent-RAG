# Single-page portfolio planner

Start with ₹1,000 to ₹1,000 crore and two to fifteen NSE stocks. Enter custom Yahoo NSE tickers directly. A feasible cap requires stock count × cap ≥ 100%. For automatic Yahoo downloads the historical selection is 1, 2, 3 or 5 years, with up to 200 additional calendar days for warm-up. The separate forecast horizon is 20 trading sessions. Risk preference changes the strategy scoring and continuous risk aversion. Conservative ends at 30 and aggressive starts at 71.

## Data and execution

Calculate Portfolio invokes the LangGraph supervisor, data, quantitative, optional financial and portfolio nodes directly. Automatic Yahoo prices use SQLite with incremental collection and a four-calendar-day end tolerance. See the displayed observation date. A failed ticker stops the public run. The in-memory left join matches Nifty 50 by trading date before cleaning, feature construction and risk estimation. Read [data processing](DATA_PIPELINE.md), [model card](MODEL_CARD.md) and [risk and allocation](OPTIMIZATION_METHODOLOGY.md) for the underlying methods.

Upload daily CSV files or the first sheet of XLSX workbooks, individually or combined. Use Stock, Symbol or Ticker, or name each single-stock file exactly for a selected NSE symbol (for example RELIANCE.csv). A present identifier column takes precedence. Known unselected files and rows are listed as ignored. Arbitrary filenames with no identifier cannot establish stock identity. The preview shows file-level row counts, symbols, trading dates and validation status. The last shared observation triggers a historical-only warning after ten calendar days.

Supply Date, Open, High, Low, Close and whole-share Volume. Headers ignore casing, spaces and underscores. ISO dates, Excel dates, day-first dates and unambiguous month-first files are accepted. Ambiguous dates default to day first. Supply Adj Close or Adjusted Close for adjusted analysis. Without that column across all selected equities, unadjusted mode uses Close directly for returns and Open directly for next-session executions. No adjusted prices are synthesized. The statistical forecast is used without an adjusted-price model or its training pool. Dividends are excluded and splits, bonuses and other corporate actions can materially distort backtests, volatility and allocations. Partial adjusted columns and mixed price bases fail validation.

Optional ^NSEI rows require date and OHLC. Otherwise Yahoo supplies only the benchmark at calculation time. The period field shows the shared stock dates, intersected with an uploaded benchmark when present. Analysis keeps only dates present for every stock and the benchmark, reports exclusions and requires at least 120 shared dates. It never fills absent equity rows. Removing all market files restores the previous Yahoo period.

Validation checks format and consistency. It cannot certify authenticity, price adjustments or exchange membership of user files. Uploads bypass the shared database and saved analysis history. Only use public reports and data cleared for hosting. Limits include 20 MB per file, 30 MB of market files together, 60 MB combined, 50,000 rows per file and 50 MB uncompressed per workbook.

The model eligibility checks remain active. When an uploaded window predates artifact availability, the fallback pool uses simultaneous trailing estimates. The strategy selector compares five classical portfolios with selection-window performance when available. The [historical engine](BACKTESTING_METHODOLOGY.md) rebalances at next-session adjusted opens and models fees and slippage. Historical curves use fractional weights. Current whole shares use the latest unadjusted closes before trading costs. Actual amounts plus idle cash reconcile to the budget before display rounding. Portfolio estimated return is wᵀμ and annualized volatility is √(252 wᵀΣ₂₀ w / 20) for executed equity weights with zero-return cash. Annualized volatility below 20%, from 20% to below 30%, and from 30% upward is labelled low, moderate and high respectively. These are descriptive design choices.

## Cited evidence

For each text PDF choose the stock, fiscal period end, Year or Quarter, and scope. The Financial RAG node uses FinSight validation, page chunks, keyword retrieval and injection filtering. Sorted PyMuPDF text reconstructs aligned numeric rows, including paired annual headers and separate note columns. Issuer text, scope, date headers and INR markers must match. Use the PDF page number in the evidence table. Crore, lakh, million and billion multiply by 10⁷, 10⁵, 10⁶ and 10⁹. Rupees use 1. Parentheses indicate negative values. EPS requires explicit rupees and capital adequacy and gross NPA require percentages. Missing or ambiguous rows remain unavailable. Conflicting current values exclude the period. Risk excerpts are review prompts only.

A matching name on a page does not authenticate a filing. Check citations, currency and reporting basis before use. Scans, abbreviated names, complex layouts, multi-scope pages and mixed currencies may fail. Unknown sectors and custom tickers are market-only. Statements older than 460 days relative to the latest price are evidence only. The latest processed matched period per issuer is used. Supply one scope and frequency per issuer for consistent interpretation. Quarter and annual accounts must never be mixed. Growth compares the same scope and period one year earlier with a positive prior base. FCF uses operating cash flow less absolute capex when explicit FCF is absent. ROE and ROCE use annual profit and EBIT divided by closing equity and capital employed respectively. P/E uses positive annual basic EPS and the last unadjusted close within five days up to period end. This retrospective valuation is unsafe as a historical trading signal because publication dates are unavailable.

## Experimental health score

For each available indicator, clip (x − zero)/(full − zero) to [0,1] and multiply by 100. Average available indicators within each component and available components equally. Missing inputs receive no points or weights in the average. Require three components including solvency, cash or stability. A weak flag means below 30 points. Nonpositive equity, earnings, cash flows and growth are separately flagged. Nonpositive non-bank equity forces zero solvency.

| Component | Non-bank indicator, zero → full | Bank rule |
|---|---|---|
| Growth | Revenue and profit YoY each −15% → 15% | Same |
| Profitability | Operating profit / revenue 0 → 25% | ROE 0 → 20% |
| Solvency | Total debt / equity 2 → 0 | Capital adequacy 9% → 18% |
| Cash | Operating cash flow / revenue −10% → 20% | Omitted |
| Efficiency | ROE and ROCE each 0 → 20% | Omitted |
| Stability | EBIT / interest expense 1 → 6 | Gross NPA 8% → 1% |
| Valuation | P/E 40 → 10 | Same |

Completeness is available components divided by applicable components. Reliability r is completeness × min(1, count of distinct accepted current fields / 6). This measures evidence breadth. It cannot quantify extraction accuracy. The thresholds are experimental and uncalibrated. Differences in business models and missing components can affect comparability.

## Fundamental-aware variant

Let b be the selected market target, d = w − b, λ the existing risk aversion and pᵢ = rᵢ max(0, 60 − healthᵢ)/100. Use SLSQP to minimize

    0.5 dᵀd + 0.5 λ dᵀΣ₂₀ d + 0.2 pᵀw

subject to sum(w) = 1, 0 ≤ wᵢ ≤ cap, |dᵢ| ≤ 0.05 and μ₂₀ᵀd ≥ −0.0025. Unscored targets are fixed at b. Their whole shares may differ due to residual-cash rounding. The quadratic terms limit drift and tracking risk. The linear term penalizes exposure to documented weakness without modifying return forecasts. The return constraint limits estimated 20-day sacrifice to 25 basis points. All coefficients are policy choices. Require two scored companies with common date, frequency and scope. Equal penalties, insufficient evidence or no feasible verified improvement preserve b. Comparison is before rounding. The adjustment runs after the market backtest. It is current decision support only, with no historical evidence of outperformance. Future testing needs point-in-time filings, actual release timestamps and fresh holdouts.

Educational research only. Review data, concentration, trading costs, taxes and financial circumstances independently before investing.

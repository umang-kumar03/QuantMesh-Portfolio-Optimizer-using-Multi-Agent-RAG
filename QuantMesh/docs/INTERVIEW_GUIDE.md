# QuantMesh — Placement Interview Guide

> Rule for every answer: say what you **built and verified**. Model performance numbers may only be quoted after you
> run the training scripts on real data — quote them from `artifacts/metrics/`, not from memory.

## 30-second explanation
"QuantMesh is an end-to-end portfolio decision-support app for Indian stocks. It downloads five years of NSE data,
stores and integrates it in SQLite with SQL, engineers 20 features, forecasts 20-day returns with models that are
validated chronologically against baselines, estimates risk with EWMA/GARCH and shrunk covariance, and optimises five
portfolio strategies under a user's risk tolerance and allocation cap. It backtests them walk-forward, recommends one
with a transparent score, converts weights into whole shares, and can read annual reports with a cited RAG module. A
LangGraph workflow coordinates it, and Streamlit and FastAPI share one service layer."

## Two-minute explanation
Problem → an investor knows *what* to buy but not *how much*. Pipeline → yfinance (`auto_adjust=False`), CSV snapshots,
SQL staging tables combined with UNION ALL, Nifty 50 LEFT JOIN, automated cleaning that flags rather than deletes
extreme returns. One `generate_features` function produces 20 features used identically for training and inference.
Target = forward 20-day return. Chronological train/validation/test with purging on target dates, plus six companies
held out completely. Five models + two baselines; purged expanding-window CV tuning; the model is selected on
validation and only *deployed* if it beats the baselines on the frozen test, otherwise a statistical fallback is used.
Risk: historical/EWMA/GARCH vol, Ledoit-Wolf covariance scaled to 20 days, beta, VaR/CVaR. Optimisation with SciPy
SLSQP: equal weight, min variance, mean-variance with λ from a slider, max Sharpe, risk parity. Walk-forward backtest
with next-day execution and costs. Deterministic recommendation score that shifts with risk tolerance.

## Five-minute technical explanation — talking points
1. **Leakage control**: trailing windows only; target created by group-wise shift before dropping rows; split filter on
   `Target_Date`; purged CV folds; unseen stocks excluded from scaler fitting, tuning and selection; test checks that
   features at t do not change when future prices change.
2. **Honest model selection**: baselines compete; eligibility = RMSE ≤ best baseline and Rank IC ≥ 0. On synthetic data
   with no signal, the pipeline correctly chose the historical-mean baseline.
3. **Unit consistency**: μ is 20-day, so Σ is 20-day (20·DRD) and r_f is converted to 20 days.
4. **Constraints**: long-only, Σw = 1, wᵢ ≤ cap; feasibility n·cap ≥ 1; solver output validated, failures reported.
5. **Slider maths**: λ(s) = λ_max(λ_min/λ_max)^(s/100), strictly decreasing; it also re-weights the recommendation score.
6. **Backtest realism**: decide at close t, fill at open t+1, 20-day rebalancing, 15 bps costs, ML only after its
   training cutoff, selection vs evaluation windows.
7. **Engineering**: LangGraph state graph with conditional routing and execution logs; FastAPI with Pydantic,
   rate limiting, timeouts; 68 automated tests; reproducible scripts and notebooks.

## Topic answers
* **Business problem** — allocation under uncertainty: forecast → risk → constrained optimisation → explanation.
* **Dataset** — 30 NSE large caps, 6 sectors × 5, Dec-2021 → Nov-2026, daily OHLCV + adjusted close, Nifty 50.
* **SQL** — per-stock staging tables, UNION ALL into a master table, LEFT JOIN with a `Nifty50` view on `DATE()`,
  matched/unmatched report, normalised `Stock_Prices` with composite key and `ON CONFLICT` upserts, indexes,
  parameterised queries.
* **Why these 5 models** — linear (interpretable), ridge (stability), RF (bagging, interactions), XGBoost and LightGBM
  (boosting, two implementations). No deep learning: tabular, small data, noisy target.
* **Why baselines** — a model that cannot beat "predict the training mean" adds noise to the optimiser.
* **Why chronological splitting** — random splits leak future regimes and overlapping 20-day labels.
* **Unseen stocks** — one per sector excluded from everything until the final test; app labels seen/unseen/custom.
* **Automatic preprocessing** — the Data Intelligence agent runs download → SQL → cleaning → features without user steps.
* **Risk tolerance** — maps to λ in mean-variance and to the recommender's weights; it is a preference, not a probability.
* **Optimisation** — SLSQP, multiple starts, analytical constraints; risk parity via squared deviation of risk
  contributions.
* **Why GARCH** — volatility clusters; GARCH(1,1) forecasts it; convergence and stationarity are checked, EWMA otherwise.
* **Backtesting** — walk-forward, next-session execution, costs, turnover, Sharpe/Sortino/drawdown vs Nifty 50.
* **LangGraph** — typed state, append reducers for logs, supervisor routing function, non-fatal optional RAG.
* **RAG** — PyMuPDF → page chunks → embeddings → FAISS → cited answer; injection text flagged and ignored.
* **Streamlit + FastAPI** — both call `quantmesh.services`; no duplicated logic; Streamlit works without the API.

## Limitations to state proactively
Low predictability of returns; six-stock unseen evaluation; survivorship bias; Yahoo data quality; synthetic-only
verification in the build environment; agents are deterministic workflow nodes.

## Future improvements
Fundamental and sentiment features with point-in-time data; walk-forward retraining in the backtest; Black-Litterman to
blend ML views with market equilibrium; transaction-cost-aware optimisation; CVaR optimisation; OCR for scanned reports.

## Role-specific questions
**Data Scientist** — How do you know the model is better than nothing? What is Rank IC and why use Spearman? How would
you detect regime change? Why might R² be negative while Rank IC is positive?
**Data Analyst** — Write the SQL for matched/unmatched benchmark rows. How did you treat extreme returns? Which EDA
findings influenced the design?
**ML Engineer** — How is train/serve skew prevented? How is the model versioned and what makes it ineligible? How would
you schedule retraining?
**AI Engineer** — What does the supervisor decide and how? How is prompt injection handled? Why can't the LLM change
weights? What happens without an API key?
**Financial Analyst** — Interpret beta, VaR vs CVaR, max drawdown. Why might min-variance beat max-Sharpe out of sample?
**Quantitative Analyst** — Derive the max-Sharpe and risk-parity objectives; why shrink covariance; why match horizons;
what biases remain in your backtest?
**Analytics Consultant** — Explain the recommendation to a client at 27 % vs 85 % tolerance; what would you tell them
about expected returns?

## Resume bullets (verified implementation facts only)
* Built QuantMesh, an end-to-end NSE portfolio decision-support system (Python, SQLite/SQL, scikit-learn, XGBoost,
  LightGBM, SciPy, Streamlit, FastAPI, LangGraph) covering data ingestion, 20-feature engineering, 20-day return
  forecasting, risk modelling, constrained optimisation and walk-forward backtesting.
* Designed leakage-safe evaluation: chronological splits purged on target dates, purged expanding-window CV, six
  fully held-out companies, and baseline-gated deployment with a documented statistical fallback.
* Implemented five long-only, capped allocation strategies (min-variance, mean-variance, max-Sharpe, risk parity, equal
  weight) with a continuous risk-tolerance → risk-aversion mapping and a transparent recommendation score.
* Added GARCH/EWMA volatility forecasting, Ledoit-Wolf covariance, beta, historical VaR/CVaR and a next-session-execution
  backtester with transaction costs and Nifty 50 benchmark.
* Built a cited PDF RAG module (PyMuPDF, FAISS) with prompt-injection flagging, orchestrated by a LangGraph workflow,
  exposed through a 20-endpoint FastAPI service and an 11-section Streamlit app; 68 automated tests.
* *(After running on real data, add one bullet with the actual validation/test metrics from `artifacts/metrics/`.)*

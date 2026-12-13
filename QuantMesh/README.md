# QuantMesh — AI-Powered Portfolio Optimization and Financial Decision Intelligence

QuantMesh helps an investor decide **how much to invest in each selected NSE stock**. It collects market data, stores
and integrates it with SQL, engineers 20 financial features, forecasts 20-trading-day returns with chronologically
validated ML models (or a documented statistical fallback), measures risk, optimises five portfolio strategies under
the investor's risk tolerance and allocation cap, backtests them, recommends one, and converts it into rupees and whole
shares. Optional **FinSight** answers questions about annual reports with page citations. A **LangGraph** workflow
coordinates five agents; **Streamlit** and **FastAPI** share one Python service layer.

> Educational decision-support project. Not investment advice, not a trading system, no guaranteed returns.

> **Real-data run, 13 December 2026.** All five ML candidates trained on Yahoo Finance history.
> The zero-return baseline won on validation RMSE. The app uses a shrunk historical estimate
> for forecasts. See the [model card](docs/MODEL_CARD.md) and [verification report](docs/TEST_REPORT.md).
> The app can run from the saved artifacts. Reproducing model training and running the full
> tests require fresh Yahoo access. The snapshot hashes identify the exact development data.

---

## Business problem
Which stocks have attractive expected returns? How risky and how correlated are they? How should money be split, under
which strategy, given my risk tolerance? How would that have worked historically? What risks do annual reports mention?

## Architecture
```
Streamlit (app.py, 11 sections) ─┐                 ┌─ FastAPI (backend/, 20 endpoints)
                                 ▼                 ▼
                 quantmesh.services  →  LangGraph workflow
         Supervisor → Data Intelligence → Quantitative Analysis → [Financial RAG] → Portfolio Strategy
                                 │
   data · database(SQLite/SQL) · features · ml · risk · optimization · backtesting · rag · reports
```
Details: `docs/ARCHITECTURE.md`.

## Project configuration
| Component | Value |
|---|---|
| Universe | 30 companies, 6 sectors (IT, Banking, FMCG, Automobile, Energy, Pharma) |
| Period | 2021-12-01 → 2026-12-01 (exclusive), daily, configurable |
| Benchmark | Nifty 50 (`^NSEI`) |
| Features | 20 (`quantmesh/features/engineering.py`) |
| Target | Forward 20-trading-day return |
| Models | Linear, Ridge, Random Forest, XGBoost, LightGBM + Zero and Historical-Mean baselines |
| Unseen holdouts | WIPRO, AXISBANK, NESTLEIND, EICHERMOT, POWERGRID, CIPLA |
| Risk techniques | Historical vol, EWMA, GARCH(1,1), correlation, Ledoit-Wolf covariance, beta, VaR, CVaR (+ max drawdown) |
| Strategies | Equal Weight, Minimum Variance, Mean-Variance, Maximum Sharpe, Risk Parity |
| Agents | Supervisor, Data Intelligence, Quantitative Analysis, Financial RAG, Portfolio Strategy |
| Storage | SQLite (`data/QuantMesh.db`) |

## Quick start
```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate      Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt               # + requirements-rag.txt for semantic embeddings (optional, PyTorch)
cp .env.example .env                          # Windows: copy .env.example .env

python scripts/initialize_database.py         # tables, views, indexes
python scripts/download_market_data.py        # 30 stocks + Nifty 50 from Yahoo Finance → data/raw/, SQLite
python scripts/prepare_dataset.py             # UNION ALL, LEFT JOIN, cleaning, features, targets, splits
python scripts/train_models.py                # 5 models + 2 baselines, purged CV tuning, selection, tests, artifact
python scripts/audit_candidates.py           # evaluate the five frozen candidates after selection
python scripts/verify_app.py                 # exercise all pages and export the live report
python scripts/evaluate_models.py             # print registry entry and evaluation files

streamlit run app.py                          # UI  → http://localhost:8501
uvicorn backend.main:app --reload             # API → http://127.0.0.1:8000/docs
pytest -q                                     # isolated tests using the verified snapshot and Yahoo access
```
Optional: `python scripts/run_demo.py` (brief's scenario at 27/50/85 % risk tolerance + edge cases) and
`python scripts/run_backtest.py --stocks RELIANCE.NS TCS.NS INFY.NS HDFCBANK.NS ITC.NS`.

**Offline demonstration:** add `--synthetic-demo` to any script, or start a separate app process with `QUANTMESH_DATA_MODE=synthetic_demo`. Synthetic
data is labelled everywhere and stored separately (`QuantMesh_demo.db`, `artifacts/models/demo/`, …).
Training time on a laptop: roughly 2–5 minutes (`--quick` for a smoke run).

## How it works
* **Data collection** — `quantmesh/data/collector.py`: ticker validation, retries, timeouts, empty-data detection,
  date-range checks, metadata, caching, incremental updates; `auto_adjust=False` so Close and Adj Close are distinct.
* **SQL integration** — staging tables → `UNION ALL` → `Master_Stock_Data`; `LEFT JOIN` with the `Nifty50` view;
  matched/unmatched report; production table `Stock_Prices` keyed by `(Stock, Date)` with idempotent upserts.
  Scripts in `sql/`.
* **Cleaning** — duplicates, invalid prices/volume/OHLC removed; extreme returns flagged, never auto-removed; report.
* **Features** — one function `generate_features(stock_data, market_data)` for training, inference, app and backtest.
* **Model training & evaluation** — `docs/ML_METHODOLOGY.md`: chronological splits purged on `Target_Date`, purged
  expanding-window CV, validation-RMSE selection, refit, frozen seen/unseen tests, baseline-gated eligibility.
* **Risk analysis** — `docs/RISK_METHODOLOGY.md`. Optimisation uses Σ₂₀ consistent with 20-day expected returns.
* **Portfolio optimisation** — `docs/OPTIMIZATION_METHODOLOGY.md`. Risk tolerance slider → λ(s) = 50·(0.01)^(s/100);
  maximum-allocation slider → hard constraint `0 ≤ wᵢ ≤ cap`, with feasibility check `n · cap ≥ 1`.
* **Recommendation** — deterministic min-max scored blend whose weights depend on tolerance; explanation shown.
* **Backtesting** — `docs/BACKTESTING_METHODOLOGY.md`: next-session execution, costs, slippage, Nifty benchmark.
* **RAG** — `docs/RAG_METHODOLOGY.md`: PyMuPDF, page-scoped chunks, FAISS, cited answers, injection flagging.
* **Agentic AI** — `docs/AGENT_ARCHITECTURE.md`: LangGraph state graph with a rule-based supervisor. No LLM computes
  numbers; the workflow runs without an API key.
* **Streamlit app** — Home, Portfolio Builder, Data & Features, Market Analysis, Model Performance, Risk Analysis,
  Portfolio Results, Backtesting, Financial RAG, AI Agents, About. PDF + CSV downloads.
* **FastAPI** — `docs/API_REFERENCE.md`.

## Notebooks
`notebooks/01 … 15` walk through the whole development process (data → SQL → cleaning → EDA → features → targets →
splits → training → tuning → final evaluation → risk → optimisation → backtesting → RAG → agents). They import the same
modules as the app, run sequentially from a fresh environment, contain no stored outputs, and include Colab setup cells.

## Testing
`pytest -q` runs 73 tests using real price histories and isolated unit checks (data, SQL, features, leakage, splits, models, fallback, risk,
optimisation constraints and slider effects, backtest look-ahead/next-session/costs, RAG citations and injection,
LangGraph routing and logs, FastAPI, Streamlit start-up, end-to-end scenario). Results: `docs/TEST_REPORT.md`.

## Limitations
See `docs/LIMITATIONS.md` — notably weak predictability of 20-day returns, six-company unseen evaluation,
survivorship bias and sensitivity to changing market conditions.

## Project structure
```
app.py  backend/  frontend/  quantmesh/  sql/  scripts/  notebooks/  tests/  docs/  config/  data/  artifacts/
```

## Developer
**Umang Kumar** — M.Sc. Mathematics, Indian Institute of Technology Delhi

> Historical notes from the original upload. For the current live run use README.md and docs/TEST_REPORT.md.

# CODEX_HANDOFF — QuantMesh

Read this first. It states exactly what is done, what was verified, and what still requires an environment with
internet access to Yahoo Finance.

## 1. Project overview
QuantMesh is an educational, end-to-end portfolio decision-support system for NSE stocks: data collection (yfinance) →
SQLite/SQL integration → cleaning → 20 features → 20-day return models (5 ML + 2 baselines, chronological validation)
→ risk (EWMA/GARCH/Ledoit-Wolf/VaR/CVaR) → 5 constrained optimisation strategies → walk-forward backtest → deterministic
recommendation → rupee and whole-share allocation → PDF/CSV reports. Optional FinSight RAG. LangGraph orchestration.
Streamlit UI and FastAPI API share `quantmesh/services`.

## 2. Architecture
`docs/ARCHITECTURE.md`. Business logic lives only in `quantmesh/`; `frontend/` and `backend/` are thin.

## 3. Folder structure
```
app.py                 Streamlit entry           backend/main.py        FastAPI entry
frontend/              pages (11), charts        backend/routers/       6 routers, 20 endpoints
quantmesh/config.py    YAML + env settings       config/*.yaml          all tunables
quantmesh/data/        collector, quality, pipeline, synthetic (demo/test only)
quantmesh/database/    db.py (SQLite), sql_pipeline.py (UNION ALL, LEFT JOIN)
quantmesh/features/    engineering.py (generate_features), targets.py
quantmesh/ml/          splits, models, tuning, training, metrics, registry, inference
quantmesh/risk/        metrics.py        quantmesh/optimization/  optimizer, risk_profile, recommend, allocation
quantmesh/backtesting/ engine.py         quantmesh/rag/           documents, embeddings, store, llm, finsight
quantmesh/agents/      workflow.py (LangGraph)   quantmesh/services/  steps, analysis, serialize
quantmesh/reports/     exports.py (PDF/CSV)      sql/                 01–06 SQL scripts
scripts/               initialize_database, download_market_data, prepare_dataset, train_models,
                       evaluate_models, run_backtest, run_demo
notebooks/             01–15 (no stored outputs)  tests/  unit / integration / end_to_end
docs/                  15 methodology/reference documents
```

## 4. Main application entry point
`streamlit run app.py`

## 5. FastAPI entry point
`uvicorn backend.main:app --reload` (OpenAPI docs at `/docs`)

## 6. Dependency installation
`pip install -r requirements.txt`; optional `requirements-rag.txt` (sentence-transformers/PyTorch);
`requirements-dev.txt` for tests/notebooks. Verified with Python 3.13.18 and: pandas 3.0.5, numpy 2.5.3,
scikit-learn 1.9.1, xgboost 3.4.1, lightgbm 4.7.0, scipy 1.18.1, arch 9.0.0, yfinance 1.8.0, streamlit 1.68.0,
fastapi 0.168.0, langgraph 1.3.3, faiss-cpu 1.16.1, pymupdf 2.2, reportlab 5.0.1, SQLAlchemy 2.1.10.
`requirements.txt` uses lower bounds; pin exact versions with `pip freeze` once your deployment target is fixed.

## 7. Environment configuration
`cp .env.example .env`. Key settings: `QUANTMESH_DATA_MODE` (`live` | `synthetic_demo`), split dates,
`LLM_PROVIDER`/`LLM_API_KEY`/`LLM_MODEL` (optional), `EMBEDDING_MODEL`, `QUANTMESH_ENABLE_TRAINING_API` (keep false).

## 8. Database initialisation
`python scripts/initialize_database.py` → `data/QuantMesh.db` (idempotent; also run automatically by the app/API).

## 9. Dataset download
`python scripts/download_market_data.py` → `data/raw/*.csv` + `data/raw/download_report.csv`. Re-runs are incremental.
**Not executed against Yahoo Finance in the build environment (proxy returned HTTP 403 for query1.finance.yahoo.com).**

## 10. Model training
`python scripts/prepare_dataset.py && python scripts/train_models.py` (≈ 2–5 min on a laptop; `--quick` for smoke).
Outputs: `artifacts/models/quantmesh_final_model.pkl` + `.json`, `artifacts/metrics/*.csv`, SQLite registry tables.

## 11. Model artifact availability
**No real-data model artifact is included.** The UI shows "Model not trained" and uses the statistical fallback until
training is run. Synthetic demo artifacts were created only for verification and are excluded from the ZIP.

## 12. Testing procedure
`pytest -q` (offline; synthetic fixtures in a temp directory; no network, no API keys).

## 13. Actual test results
`pytest -q`: **68 passed, 0 failed, 0 errors, 0 skipped** in 92.8 s (2026-12-14). All 15 notebooks executed
successfully in synthetic demo mode; real servers for Streamlit and FastAPI started and answered health checks.
Full details: `docs/TEST_REPORT.md`.

## 14. Streamlit deployment
Streamlit Community Cloud: entry `app.py`, `requirements.txt`. Run training locally first and commit
`artifacts/models/quantmesh_final_model.pkl`, its `.json` and `artifacts/metrics/*.csv` (adjust `.gitignore`, which
currently ignores them). Storage is ephemeral; market data is re-downloaded and cached per container. Details:
`docs/DEPLOYMENT.md`.

## 15. FastAPI deployment
Any container host: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`; persistent volume for `data/`, `artifacts/`.
`Dockerfile` + `docker-compose.yml` provided (not built in the build environment — no Docker daemon available).

## 16. Required environment secrets
None for core functionality. Optional: `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` (FinSight generative answers).

## 17. GitHub publishing recommendations
* Keep `.env`, databases, raw data, vector stores out of git (already in `.gitignore`).
* Decide whether to commit the trained artifact + metrics (recommended for the Streamlit demo; small files).
* Add a CI workflow: `pip install -r requirements-dev.txt && pytest -q` (≈ 2 minutes, offline).
* Add a LICENSE of the owner's choice.

## 18. Known bugs
None known in the executed paths. Bugs found and fixed during verification: CSV snapshot not written when data was
served from cache; 422 handler failing to serialise Pydantic error context; `collect_symbol` assuming an initialised
database; yfinance network errors reported as "no rows" (now retried and reported as network errors); extractive RAG
missing synonyms such as debt/borrowings.
Watch item: the live collector uses `yf.Ticker(...).history(auto_adjust=False, raise_errors=True)` and falls back to
`yf.download(auto_adjust=False)` if `Adj Close` is absent — verify column names on the first real download.

## 19. Unverified components
| Component | Why unverified | How to verify |
|---|---|---|
| Real Yahoo Finance download | network blocked | run `download_market_data.py` |
| Real-data training, metrics, eligibility | depends on the above | run `prepare_dataset.py`, `train_models.py` |
| Calibration of λ range on real data | depends on the above | notebook 12 |
| Sentence-Transformers embeddings | model download blocked; lexical fallback tested | `pip install -r requirements-rag.txt`, upload a PDF |
| LLM answer generation (OpenAI/Anthropic) | no API key in build env | set `LLM_*` vars, ask on Financial RAG page |
| Docker image build | no Docker daemon | `docker compose up --build` |
| Browser rendering of the UI | headless only (Streamlit AppTest) | `streamlit run app.py` |

## 20. Incomplete features
None of the specified features is missing in code. Real-data execution (items in §19) is pending.

## 21. Deployment limitations
Streamlit Cloud: ~1 GB RAM, ephemeral disk, possible Yahoo rate limits on shared IPs; GARCH adds ~1 s per analysis;
training must not run in the cloud app.

## 22. Recommended next steps for Codex
1. Create a venv, install `requirements-dev.txt`, run `pytest -q` (expect the counts in TEST_REPORT.md).
2. Run `download_market_data.py`; review `data/raw/download_report.csv` for failed tickers (do not substitute).
3. Run `prepare_dataset.py`; check the printed quality report and split summary.
4. Run `train_models.py`; copy actual metrics into `docs/MODEL_CARD.md` and the interview guide's metric bullet.
5. Run notebooks 01–15 in order; optionally keep outputs for the GitHub showcase.
6. `streamlit run app.py`, run the default scenario at 27 / 50 / 85 %, download the PDF report.
7. Commit, add CI, deploy Streamlit (and optionally FastAPI).

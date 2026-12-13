# API Reference

Run: `uvicorn backend.main:app --reload` → interactive docs at `http://127.0.0.1:8000/docs`.

Common body (`PortfolioRequest`): `investment_amount` (₹1,000–₹1e10), `stocks` (2–15), `period_years` (1|3|5),
`risk_tolerance` (0–100), `max_allocation` (10–100), `enable_backtest`, `enable_rag`, `session_id`, `rag_questions`.
Errors: `{"error": "...", "detail": ...}` with 400/403/404/409/413/422/429/500/504. Rate limit 60 req/min/client;
heavy operations time out after 600 s; request bodies > 25 MB are rejected.

| Method | Path | Purpose |
|---|---|---|
| GET | /health | status, version, data mode, model trained?, LLM configured? |
| GET | /stocks | 30-company universe with sectors and holdout flags |
| POST | /stocks/validate | `{symbol}` → format + availability check |
| POST | /data/collect | `{stocks, period_years}` → download/cache into SQLite |
| GET | /data/status | stored rows per stock and recent download metadata |
| POST | /data/validate | data quality report, benchmark match, readiness |
| POST | /features/generate | 20 features (latest rows) and definitions |
| GET | /models | model registry status and eligibility |
| GET | /models/metrics | evaluation CSVs (comparison, test, eligibility, tuning, company-wise, splits) |
| POST | /forecast | expected 20-day returns with method and seen/unseen status |
| POST | /risk/analyze | risk table, correlation, Σ₂₀, user risk preference |
| POST | /portfolio/optimize | recommended allocation (without backtest metrics) |
| POST | /portfolio/compare | all five strategies with scores and allocations |
| POST | /backtest | walk-forward backtest metrics and equity curves |
| POST | /documents/upload | multipart `session_id`, `file` (PDF) → index |
| POST | /documents/query | `{session_id, question}` → cited answer |
| POST | /analysis/run | full agent workflow; returns summary with `analysis_id` |
| GET | /analysis/{analysis_id} | stored summary |
| GET | /agents/{analysis_id} | agent execution logs |
| GET | /reports/{analysis_id} | PDF report |
| POST | /models/train | hidden; only with `QUANTMESH_ENABLE_TRAINING_API=true` from localhost |

Example:
```bash
curl -X POST localhost:8000/analysis/run -H "Content-Type: application/json" \
  -d '{"stocks":["RELIANCE.NS","TCS.NS","INFY.NS","HDFCBANK.NS","ITC.NS"],"risk_tolerance":50,"max_allocation":30}'
```

# Architecture

```
                ┌─────────────────────────┐       ┌────────────────────────┐
  Browser  ───▶ │ Streamlit (app.py)       │       │ FastAPI (backend/)     │ ◀── HTTP clients
                │ frontend/pages/* (11)    │       │ routers/*  schemas.py  │
                └────────────┬────────────┘       └───────────┬────────────┘
                             │  direct function calls (no HTTP needed)  │
                             ▼                                          ▼
                ┌──────────────────────────────────────────────────────────┐
                │ quantmesh.services  (analysis.py, steps.py, serialize.py) │
                │   └─ agents/workflow.py  — LangGraph StateGraph           │
                │        Supervisor → Data → Quant → [RAG] → Portfolio      │
                └───────┬───────────┬───────────┬───────────┬──────────────┘
                        ▼           ▼           ▼           ▼
                   data/        features/     ml/        risk/  optimization/  backtesting/  rag/  reports/
                   collector    engineering   training   metrics optimizer     engine        finsight exports
                   quality      targets       inference          recommend
                   pipeline                   registry           allocation
                        │
                        ▼
                 database/db.py ── SQLite (data/QuantMesh.db) ── sql/*.sql
```

## Layers
| Layer | Location | Responsibility |
|---|---|---|
| Presentation | `app.py`, `frontend/` | 11-section Streamlit UI, session state, charts |
| API | `backend/` | 20 REST endpoints, Pydantic validation, rate limit, timeouts, error format |
| Orchestration | `quantmesh/agents/workflow.py` | LangGraph state machine, routing, logs |
| Services | `quantmesh/services/` | Request validation and the four deterministic steps |
| Domain | `quantmesh/{data,features,ml,risk,optimization,backtesting,rag,reports}` | All business logic |
| Storage | `quantmesh/database/`, `sql/` | SQLite schema, upserts, UNION ALL / LEFT JOIN workflow |
| Config | `config/*.yaml`, `.env` | Every tunable value |

## Key design decisions
* **One feature function** (`generate_features`) for training, inference, app and backtest.
* **Shared service layer**: Streamlit calls Python functions directly (works on Streamlit Community Cloud without a
  separate API server); FastAPI wraps the same functions.
* **Data modes**: `live` (Yahoo Finance) and `synthetic_demo`. Demo data goes to `QuantMesh_demo.db`,
  `artifacts/models/demo/`, `artifacts/metrics/demo/`, `data/*/demo_synthetic/` and is labelled everywhere.
* **Honest fallbacks**: no trained/eligible model → shrunk historical mean; GARCH failure → EWMA → historical;
  missing LLM → extractive RAG answers.
* **Two price tables**: `Master_Stock_Data` (frozen, reproducible development dataset built from CSV snapshots via
  UNION ALL) and `Stock_Prices` (normalised, upserted, used by the live application).

# Agent Architecture (LangGraph)

```mermaid
graph TD
  START --> supervisor
  supervisor -- route() --> data_agent
  supervisor -- route() --> quant_agent
  supervisor -- route() --> rag_agent
  supervisor -- route() --> portfolio_agent
  supervisor -- route() --> finish
  data_agent --> supervisor
  quant_agent --> supervisor
  rag_agent --> supervisor
  portfolio_agent --> supervisor
  finish --> END
```

`WorkflowState` (TypedDict): request, validated, data, quant, rag, portfolio, `done` (append-reducer), `logs`
(append-reducer), fatal_error.

| Agent | What it really is | Work |
|---|---|---|
| Supervisor | **Rule-based router** (no LLM). Validates the request once, then `route()` picks the next node from state | Validation, routing, stop on fatal error |
| Data Intelligence | Deterministic tool node | ticker validation, download/cache, SQLite upsert, LEFT JOIN, cleaning, features, readiness |
| Quantitative Analysis | Deterministic tool node | artifact loading, eligibility/compatibility checks, forecasts or fallback, risk, Σ₂₀ |
| Financial RAG | Retrieval node; LLM wording only if configured | document retrieval, cited answers, insights; skipped when RAG disabled; failures are non-fatal |
| Portfolio Strategy | Deterministic tool node | 5 optimisations, backtest, recommendation, whole-share allocation |

Every node returns a log entry (status, task, start time, duration, input summary, output summary, warnings, error)
stored in `Agent_Execution_Logs` and shown on the AI Agents page. Failures in required agents set `fatal_error`, which
routes to `finish`. These are not autonomous LLM agents and are not described as such.

# Research expansion verification

## Baseline audit

The pre-expansion checkout was `f634ff3920ef0fec0fad9af80b0f515ced2a7787`.
The local backup branch `backup/quantmesh-before-research-expansion` points at
that commit. The baseline already had strict price validation, two SLSQP
objectives, chronological holdouts, private PostgreSQL and SQLite operation,
provider budgets, a persistent journal, and opt-in Groq/OpenAI explanations.
It did not have CVXPY, walk-forward optimization, a feasible frontier, PDF
retrieval, a guest dashboard or research notebooks. The expansion preserves the
baseline application and adds an advanced workspace and standalone guest app.

## Executed checks

- Python 3.12.14, disposable PostgreSQL 17 and the prior GAFA fixture enabled.
  Full suite passed 262 tests. FAISS bindings emitted three SWIG deprecation warnings.
- Ruff and `pip check` passed. The pinned dependency audit reported no known
  advisories at the time of execution.
- Local Chromium at 1440×1050 and 390×844 opened all nine guest pages,
  uploaded historical CSV and research text, navigated to the frontier,
  ran a monthly refit, checked a citation and downloaded the wealth PNG,
  weights CSV, risk CSV and two-page research PDF. Guest downloads are
  encoded in the active session to avoid shared media routes.
- Seven notebooks executed using a local Jupyter kernel. Saved outputs are
  included. Google Colab itself was not exercised.
- The eight-stock historical comparison verified all seven strategies and a
  44-point frontier. The code enforces feasibility after solving. The tests
  independently cover return and covariance arithmetic, historical VaR/CVaR,
  turnover, future-data isolation and retrieval/source validation.
- The redacted Gitleaks scan over fetched public branches and tags found
  no matches before changes. A pattern scanner cannot certify whether
  arbitrary public text is confidential.

## Publication and completion status

| Check | Evidence |
| --- | --- |
| Hosted deployment | The project owner manually confirmed the live Streamlit URL opened and worked in their browser. |
| Independent hosted smoke test | Cloud egress policy blocked requests to the homepage and `/_stcore/health`. Anonymous access, the deployed commit and hosted navigation remain independently unverified. |
| Local guest smoke test | The prior local Chromium run exercised all nine pages at desktop and mobile viewport sizes, including CSV upload, a monthly refit, source citation and report downloads. |
| GitHub CI | The expansion merged in `e6b644d`. [QuantMesh checks passed on that commit](https://github.com/umang-kumar03/QuantMesh-Portfolio-Optimizer-using-Multi-Agent-RAG/actions/runs/47609675422). |
| Historical comparison | The executed eight-stock comparison covered seven strategies and a 44-point frontier. On the 2014–2017 holdout, minimum variance recorded 12.74% annualized volatility versus 20.01% for equal-weight buy-and-hold, and 9.43% CAGR versus 27.51%. [Methodology and provenance](research-expansion.md) |
| Eight-ETF benchmark | Cloud egress policy blocked Yahoo Finance access for the planned 2015–2024 benchmark. ETF results remain unavailable. |
| Private provider tests | The new document generation tests used mocked provider responses. |
| CV project description | [Ready-to-paste CV entry and supporting bullets](interview-preparation.md#cv-project-description). |

[Live Streamlit deployment](https://quantmesh-portfolio-optimizer-using-multi-agent-rag-7ujd3x7e8m.streamlit.app/)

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

## Publication and remaining evidence

- The planned 2015–2024 eight-ETF benchmark needs Yahoo network access.
  The executed comparison uses the separately identified eight-stock snapshot.
- The private provider integration uses mocked responses in the new document
  generation tests. No real provider credential was used in that run.
- The user requested separate permission before GitHub publication. The branch
  remains local, so remote CI for the expansion has not run.
- Streamlit Community Cloud management is blocked by the running environment's
  egress policy. Hosted guest access, deployed commit and hosted smoke tests
  remain pending. The existing private deployment uses its own entrypoint.
- The CV text was not available for direct comparison. The interview document
  includes replacement bullets grounded in the executed comparison.

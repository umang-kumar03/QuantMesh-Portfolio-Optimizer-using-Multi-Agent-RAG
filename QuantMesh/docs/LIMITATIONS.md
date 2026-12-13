# Limitations

1. **Predictive performance.** All five ML candidates lost to the zero-return baseline on validation RMSE. The live portfolio relies on statistical estimates.
2. **Forecastability.** 20-day equity returns have a very low signal-to-noise ratio. Expect R² ≈ 0 or negative; the
   value lies in ranking/conditioning, and the app falls back to statistics when models do not beat baselines.
3. **Unseen-stock generalisation** is evaluated on only six companies; it does not prove generalisation to all stocks.
4. **Universe and survivorship bias.** Thirty current large caps; delisted or demoted companies are absent.
5. **Data quality.** Yahoo Finance can have gaps, late corporate-action adjustments and revisions; the pipeline flags
   but cannot verify against exchange records.
6. **Risk models** assume the recent past is informative; GARCH may fail to converge; historical VaR/CVaR depend on the
   252-day window.
7. **Optimisation** is single-period with estimated μ and Σ (estimation error); constraints are long-only with a cap.
8. **Backtests**: fractional shares, simplified costs, no taxes, price-index benchmark, eligibility decided on the test
   window.
9. **RAG**: no OCR for scanned PDFs; extractive mode quotes sentences rather than reasoning; LLM answers depend on the
   provider and must be checked against citations.
10. **Agents** are deterministic workflow nodes coordinated by LangGraph, not autonomous LLM agents.
11. **Streamlit Cloud** storage is ephemeral and memory-limited.
12. **Educational use only** — not investment advice, no live trading, no performance guarantee.

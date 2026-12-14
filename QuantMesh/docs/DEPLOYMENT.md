# Streamlit Community Cloud deployment

## Publish the existing branch

1. Sign into [Community Cloud](https://share.streamlit.io/) with the connected GitHub account. Check the workspace for an existing QuantMesh app before creating another. For an existing deployment, check its branch and entry point and wait for the new commit to redeploy.
2. Select **Create app**, then **Deploy a public app from GitHub**. Pick the repository from the list or enter it manually.
3. Use the following settings, including capitalization.

| Field | Value |
|---|---|
| Repository | `umang-kumar03/QuantMesh-Portfolio-Optimizer-using-Multi-Agent-RAG` |
| Branch | `main` |
| Main file path | `QuantMesh/app.py` |
| Advanced settings → Python version | `3.12` |
| Secrets | Leave empty for the standard app |

4. Save the advanced settings and select **Deploy**. Wait for startup to finish. Use the deployment logs to diagnose package or network failures.
5. Copy the assigned public URL and open it in a signed-out window. Check the [existing app](https://quantmesh-portfolio-optimizer-using-multi-agent-rag-ae9uzosbru.streamlit.app/) for one Portfolio Builder with both sliders, optional PDFs and the market upload expander. Confirm no sidebar or chat. Run the default portfolio, check Backtesting and download the PDF. Only a successful public visit confirms deployment.

## Runtime and privacy

- From the repository root the equivalent local command is `streamlit run QuantMesh/app.py`. The root `.streamlit/config.toml` sets the light theme with green controls. Dependencies are pinned in `QuantMesh/requirements.txt`. App paths resolve relative to the project source. FastAPI, training, optional semantic embeddings and an LLM key are unnecessary.
- Keep `QUANTMESH_ENABLE_TRAINING_API` unset. No Streamlit training control is provided. Only load trusted repository models. Keep private PDFs, API tokens, secrets files, SQLite databases and local caches out of Git. Use public documents only in the hosted demo. Session isolation does not make hosted storage a private vault.
- SQLite is created on first use. Local storage can disappear on restart. The research archive remains in Git. Uploaded statements and prices stay out of the shared cache. The portfolio downloads fresh market data on demand. If Yahoo Finance rate-limits the host, report the failure and retry later. Never substitute generated prices.
- For memory checks and startup evidence see the [test report](TEST_REPORT.md). Production limits depend on shared resources, concurrent sessions and uploads. Leave heavy optional embedding packages out of the default deployment.

## FastAPI (Render, Railway, Fly.io, a VM…)
`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`. Mount a persistent volume for `data/` and `artifacts/`.
Put it behind HTTPS; keep `QUANTMESH_ENABLE_TRAINING_API` unset.

## Docker
`docker compose up --build` → UI on :8501, API on :8000, `data/` and `artifacts/` mounted as volumes.

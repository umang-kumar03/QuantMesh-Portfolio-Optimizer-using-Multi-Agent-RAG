# Deployment

## Local
See README (venv → `pip install -r requirements.txt` → scripts → `streamlit run app.py` / `uvicorn backend.main:app`).

## Streamlit Community Cloud
* Entry point `QuantMesh/app.py` from branch `main`, Python 3.12, `requirements.txt` (keep `requirements-rag.txt` out unless you need semantic
  embeddings — PyTorch is large).
* The app calls the service layer directly; no FastAPI server is needed.
* Secrets (optional): `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` in *App settings → Secrets* (they become env vars).
* **Storage is ephemeral**: `data/QuantMesh.db`, downloads and the vector store reset on restart. Commit the trained
  model artifact (`artifacts/models/quantmesh_final_model.pkl` + `.json`, a few MB) and the `artifacts/metrics/*.csv`
  files so the deployed app has the model and evaluation pages; market data is re-downloaded on demand and cached.
* Resource limits (~1 GB RAM): do not train in the cloud app; training is script-only by design.
* Yahoo Finance may rate-limit shared cloud IPs; the collector retries, then reports the failure.

## FastAPI (Render, Railway, Fly.io, a VM…)
`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`. Mount a persistent volume for `data/` and `artifacts/`.
Put it behind HTTPS; keep `QUANTMESH_ENABLE_TRAINING_API` unset.

## Docker
`docker compose up --build` → UI on :8501, API on :8000, `data/` and `artifacts/` mounted as volumes.

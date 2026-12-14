# QuantMesh
QuantMesh analyzes NSE portfolios with Yahoo Finance data, a Nifty 50 benchmark and a 20-session return forecast. Portfolio forecasts currently use a statistical fallback that blends stock and pooled historical returns.

[Application and setup](QuantMesh/README.md) · [Model evaluation](QuantMesh/docs/MODEL_CARD.md) · [Verification](QuantMesh/docs/TEST_REPORT.md) · [Portfolio report](QuantMesh/artifacts/reports/live/QuantMesh.pdf)

![Calculated portfolio](QuantMesh/docs/screenshots/desktop.png)

## Planner and ML Research Lab archive

The [single-page planner](https://quantmesh-portfolio-optimizer-using-multi-agent-rag-ae9uzosbru.streamlit.app/) uses real Yahoo prices or uploaded CSV/XLSX files. Optional company PDFs can affect current allocation under the [documented health and risk rules](QuantMesh/docs/PLANNER.md). The research archive preserves training, validation, tuning, importance, seen and unseen results and [actual versus predicted returns](QuantMesh/research/predictions-v20261213201327.csv.gz). No ML candidate beat zero return on validation RMSE.

[Research roadmap](QuantMesh/research/README.md) · [Streamlit deployment](QuantMesh/docs/DEPLOYMENT.md)

## Run locally with Python 3.12

```bash
cd QuantMesh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Streamlit Community Cloud uses `QuantMesh/app.py` on `main`. The app downloads quotes as needed and works without an LLM key or retraining. Model artifacts and evaluation outputs are included. Raw provider data, local caches and secrets stay outside Git.

## Results from the December 2026 run

All five models were trained on actual NSE prices. The zero-return baseline had lower validation RMSE than any ML candidate. The default five-stock risk-parity backtest returned 26.35% after modeled costs, versus 50.00% for the Nifty 50 price index from 23 November 2021 to 11 December 2026.

For educational use. Historical performance does not predict future returns.

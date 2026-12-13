# QuantMesh
QuantMesh analyzes NSE portfolios with Yahoo Finance data, a Nifty 50 benchmark and a 20-session return forecast. The app uses a statistical fallback when ML candidates fail validation.

[Application and setup](QuantMesh/README.md) · [Model evaluation](QuantMesh/docs/MODEL_CARD.md) · [Verification](QuantMesh/docs/TEST_REPORT.md) · [Portfolio report](QuantMesh/artifacts/reports/live/QuantMesh.pdf)

## Run locally with Python 3.12

```bash
cd QuantMesh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Streamlit Community Cloud uses `QuantMesh/app.py` on `main`. The app downloads quotes as needed. Model artifacts and evaluation outputs are included. Raw provider data, local caches and secrets stay outside Git.

## Results from the December 2026 run

All five models were trained on actual NSE prices. The zero-return baseline had lower validation RMSE than any ML candidate. The default five-stock risk-parity backtest returned 26.35% after modeled costs, versus 50.00% for the Nifty 50 price index from 23 November 2021 to 11 December 2026.

For educational use. Historical performance does not predict future returns.

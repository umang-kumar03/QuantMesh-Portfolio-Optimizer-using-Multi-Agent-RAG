from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.dependencies import rate_limit, run_blocking, to_request, training_api_allowed
from backend.schemas import PortfolioRequest
from quantmesh.config import get_settings
from quantmesh.ml.registry import model_status
from quantmesh.services import steps
from quantmesh.services.serialize import to_jsonable

router = APIRouter(tags=["models"], dependencies=[Depends(rate_limit)])


@router.get("/models")
def models():
    return to_jsonable(model_status())


@router.get("/models/metrics")
def metrics():
    d = get_settings().metrics_dir
    out = {}
    for name in ["Model_Comparison", "Final_Test_Results", "Model_Eligibility", "Hyperparameter_Tuning",
                 "Company_Wise_Performance", "Split_Summary", "Candidate_Audit"]:
        p = d / f"{name}.csv"
        out[name] = pd.read_csv(p) if p.exists() else None
    if all(v is None for v in out.values()):
        return {"available": False, "message": "No evaluation files found. Run scripts/train_models.py."}
    return to_jsonable({"available": True, **out})


def _forecast(body: PortfolioRequest) -> dict:
    req = to_request(body)
    try:
        d = steps.data_step(req)
        q = steps.quant_step(d)
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"forecasts": q["predictions"], "model": q["artifact_info"], "horizon_trading_days": 20}


@router.post("/forecast")
async def forecast(body: PortfolioRequest):
    return to_jsonable(await run_blocking(_forecast, body))


@router.post("/models/train", include_in_schema=False)
async def train(request: Request):
    """Local development only: disabled unless QUANTMESH_ENABLE_TRAINING_API=true and the caller is localhost."""
    if not training_api_allowed(request):
        raise HTTPException(status_code=403, detail="Model training is only available via scripts/train_models.py "
                                                    "or locally with QUANTMESH_ENABLE_TRAINING_API=true.")
    from quantmesh.ml.training import train_all
    res = await run_blocking(train_all, True, timeout=3600)
    return to_jsonable({"selected": res["selected"], "reason": res["reason"], "eligibility": res["eligibility"]})

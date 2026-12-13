from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.dependencies import rate_limit, run_blocking
from backend.schemas import HealthResponse, TickerRequest
from quantmesh import __version__
from quantmesh.config import get_settings
from quantmesh.data.collector import validate_ticker
from quantmesh.ml.registry import model_status

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health():
    s = get_settings()
    return HealthResponse(status="ok", version=__version__, data_mode=s.data_mode,
                          model_trained=model_status()["trained"], llm_configured=s.llm_configured)


@router.get("/stocks")
def stocks():
    s = get_settings()
    return {"universe": [{"symbol": t, **meta, "unseen_holdout": t in s.unseen_stocks} for t, meta in s.universe().items()],
            "custom_symbols_supported": True, "benchmark": s.benchmark}


@router.post("/stocks/validate", dependencies=[Depends(rate_limit)])
async def validate(body: TickerRequest):
    ok, msg, norm = await run_blocking(validate_ticker, body.symbol, timeout=60)
    return {"valid": ok, "symbol": norm, "message": msg}

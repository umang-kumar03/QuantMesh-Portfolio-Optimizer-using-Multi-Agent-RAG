from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.dependencies import rate_limit, run_blocking
from backend.schemas import DataCollectRequest
from quantmesh.database import db
from quantmesh.features.engineering import FEATURE_COLUMNS, FEATURE_DESCRIPTIONS
from quantmesh.services import steps
from quantmesh.services.serialize import to_jsonable
from quantmesh.utils.symbols import InvalidTickerError, normalize_symbol

router = APIRouter(tags=["data"], dependencies=[Depends(rate_limit)])


def _data(body: DataCollectRequest) -> dict:
    if body.period_years not in (1, 2, 3, 5):
        raise HTTPException(status_code=422, detail="period_years must be 1, 2, 3 or 5")
    try:
        symbols = list(dict.fromkeys(normalize_symbol(t) for t in body.stocks))
    except InvalidTickerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    req = steps.AnalysisRequest(stocks=symbols, period_years=body.period_years, max_allocation=100)
    try:
        return steps.data_step(req, min_stocks=1)
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/data/collect")
async def collect(body: DataCollectRequest):
    d = await run_blocking(_data, body)
    return to_jsonable({"stocks": d["stocks"], "excluded": d["excluded"], "downloads": d["downloads"],
                        "warnings": d["warnings"], "start": d["start"], "end": d["end"], "sources": d["data_sources"]})


@router.get("/data/status")
def status():
    db.initialize_database()
    prices = db.query_df("""SELECT Stock, COUNT(*) AS Records, MIN(Date) AS First_Date, MAX(Date) AS Last_Date,
                            MAX(Source) AS Source FROM Stock_Prices GROUP BY Stock ORDER BY Stock""")
    meta = db.query_df("SELECT * FROM Download_Metadata ORDER BY Downloaded_At DESC LIMIT 50")
    return to_jsonable({"stocks": prices, "recent_downloads": meta})


@router.post("/data/validate")
async def validate(body: DataCollectRequest):
    d = await run_blocking(_data, body)
    q = {k: v for k, v in d["quality"].items() if not k.startswith("_")}
    return to_jsonable({"quality": q, "benchmark_match": d["benchmark_match"], "readiness": d["readiness"]})


@router.post("/features/generate")
async def features(body: DataCollectRequest):
    d = await run_blocking(_data, body)
    latest = d["features"].dropna(subset=FEATURE_COLUMNS).groupby("Stock").tail(5)
    return to_jsonable({"feature_columns": FEATURE_COLUMNS, "descriptions": FEATURE_DESCRIPTIONS,
                        "rows": len(d["features"]), "latest_rows": latest})

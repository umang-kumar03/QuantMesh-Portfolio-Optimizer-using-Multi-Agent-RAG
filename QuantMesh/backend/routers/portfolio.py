from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.dependencies import rate_limit, run_blocking, to_request
from backend.schemas import PortfolioRequest
from quantmesh.config import get_settings
from quantmesh.ml.registry import load_artifact
from quantmesh.optimization.risk_profile import risk_profile
from quantmesh.services import steps
from quantmesh.services.serialize import to_jsonable

router = APIRouter(tags=["portfolio"], dependencies=[Depends(rate_limit)])


def _dq(body: PortfolioRequest):
    req = to_request(body)
    try:
        d = steps.data_step(req)
        return req, d, steps.quant_step(d)
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _risk(body):
    req, d, q = _dq(body)
    return {"risk_table": q["risk_table"], "correlation": q["correlation"], "covariance_20d": q["sigma_20d"],
            "covariance_info": q["cov_info"], "user_risk_preference": risk_profile(req.risk_tolerance).__dict__}


def _optimize(body, include_backtest: bool):
    req, d, q = _dq(body)
    req.enable_backtest = include_backtest
    p = steps.portfolio_step(req, d, q)
    return req, p


@router.post("/risk/analyze")
async def risk(body: PortfolioRequest):
    return to_jsonable(await run_blocking(_risk, body))


@router.post("/portfolio/optimize")
async def optimize(body: PortfolioRequest):
    def work():
        req, p = _optimize(body, False)
        rec = p["recommended"]
        return {"profile": p["profile"], "recommended": rec, "explanation": p["explanation"],
                "allocation": p["allocations"][rec], "remaining_cash": p["remaining_cash"][rec],
                "note": "Recommendation computed without backtest metrics (use /analysis/run for the full workflow)."}
    return to_jsonable(await run_blocking(work))


@router.post("/portfolio/compare")
async def compare(body: PortfolioRequest):
    def work():
        req, p = _optimize(body, False)
        return {"comparison": p["comparison"], "allocations": p["allocations"], "recommended": p["recommended"]}
    return to_jsonable(await run_blocking(work))


@router.post("/backtest")
async def backtest(body: PortfolioRequest):
    def work():
        from quantmesh.backtesting.engine import run_backtest
        s = get_settings()
        req, d, q = _dq(body)
        cfg = dict(s.backtesting)
        cfg["initial_capital"] = req.investment_amount
        bt = run_backtest(d["cleaned"], d["market"], req.max_allocation, risk_profile(req.risk_tolerance).risk_aversion,
                          cfg, s.optimization, s.risk, load_artifact(str(s.model_artifact_path)),
                          features=d["features"])
        return {"period": bt["period"], "metrics": bt["metrics"], "assumptions": bt["assumptions"],
                "equity_curves": bt["values"].iloc[::5]}
    return to_jsonable(await run_blocking(work))

"""Single entry point for a full portfolio analysis (used by Streamlit and FastAPI)."""
from __future__ import annotations

import json
import pickle
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from quantmesh.agents.workflow import run_workflow
from quantmesh.config import get_settings
from quantmesh.database import db
from quantmesh.services.steps import AnalysisRequest
from quantmesh.utils.logging import get_logger

log = get_logger(__name__)
_CACHE: dict[str, dict] = {}


def _result_dir(analysis_id: str, create: bool = True) -> Path:
    d = get_settings().path("reports_dir") / ("demo" if get_settings().is_demo else "") / analysis_id
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def run_analysis(request: AnalysisRequest) -> dict:
    s = get_settings()
    analysis_id = datetime.now(timezone.utc).strftime("A%Y%m%d%H%M%S") + uuid.uuid4().hex[:6]
    state = run_workflow(request, analysis_id)
    result = {
        "analysis_id": analysis_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data_mode": s.data_mode,
        "request": asdict(state["request"]),
        "status": "failed" if state.get("fatal_error") else "completed",
        "error": state.get("fatal_error"),
        "logs": pd.DataFrame(state.get("logs", [])),
        "data": state.get("data"),
        "quant": state.get("quant"),
        "rag": state.get("rag"),
        "portfolio": state.get("portfolio"),
    }
    _persist(result)
    _CACHE[analysis_id] = result
    return result


def _persist(result: dict) -> None:
    aid = result["analysis_id"]
    try:
        db.initialize_database()
        p = result.get("portfolio") or {}
        db.execute("""INSERT OR REPLACE INTO Analysis_History (Analysis_Id, Created_At, Data_Mode, Request, Status,
                      Recommended_Strategy, Summary) VALUES (?,?,?,?,?,?,?)""",
                   (aid, result["created_at"], result["data_mode"], json.dumps(result["request"], default=str),
                    result["status"], p.get("recommended"), (p.get("explanation") or result.get("error") or "")[:2000]))
        logs = result["logs"]
        if len(logs):
            db.append_df(logs.assign(Analysis_Id=aid)[["Analysis_Id", "Agent", "Status", "Task", "Started_At",
                                                         "Duration_Seconds", "Input_Summary", "Output_Summary",
                                                         "Warnings", "Error"]], "Agent_Execution_Logs")
        q = result.get("quant")
        if q:
            pr = q["predictions"]
            db.append_df(pd.DataFrame({"Analysis_Id": aid, "Stock": pr["Stock"], "As_Of_Date": pr["As_Of_Date"],
                                       "Expected_Return_20D": pr["Expected_Return_20D"], "Method": pr["Method"],
                                       "Model_Version": pr["Model_Version"], "Seen_Status": pr["Seen_Status"],
                                       "Warning": pr["Warning"]}), "Stock_Return_Predictions")
            rt = q["risk_table"]
            db.append_df(rt[["Stock", "Hist_Vol_Annual", "EWMA_Vol_Annual", "GARCH_Vol_Annual", "Vol_Method", "Beta",
                             "VaR_95", "VaR_99", "CVaR_95", "CVaR_99", "Max_Drawdown"]].assign(Analysis_Id=aid),
                         "Risk_Analysis")
        if p:
            c = p["comparison"]
            db.append_df(pd.DataFrame({"Analysis_Id": aid, "Strategy": c["Strategy"],
                                       "Expected_Return_20D": c.get("Expected_Return_20D"),
                                       "Volatility_20D": c.get("Volatility_20D"), "Sharpe_20D": c.get("Sharpe_20D"),
                                       "VaR_95": c.get("VaR_95_1D"), "CVaR_95": c.get("CVaR_95_1D"), "HHI": c.get("HHI"),
                                       "Score": c.get("Score"), "Recommended": (c["Strategy"] == p["recommended"]).astype(int),
                                       "Status": c["Message"]}), "Portfolio_Analysis")
            for strat, tbl in p["allocations"].items():
                db.append_df(pd.DataFrame({"Analysis_Id": aid, "Strategy": strat, "Stock": tbl["Stock"],
                                           "Weight": tbl["Target_Weight"], "Amount": tbl["Target_Amount"],
                                           "Reference_Price": tbl["Reference_Price"], "Shares": tbl["Shares"],
                                           "Invested": tbl["Invested_Amount"]}), "Portfolio_Allocations")
            bt = p.get("backtest")
            if bt is not None:
                m = bt["metrics"]
                db.append_df(pd.DataFrame({"Analysis_Id": aid, "Strategy": m["Strategy"], "Window": m["Window"],
                                           "Total_Return": m["Total_Return"], "CAGR": m["CAGR"],
                                           "Annual_Volatility": m["Annual_Volatility"], "Sharpe": m["Sharpe"],
                                           "Sortino": m["Sortino"], "Max_Drawdown": m["Max_Drawdown"],
                                           "VaR_95": m["VaR_95"], "CVaR_95": m["CVaR_95"],
                                           "Transaction_Costs": m["Transaction_Costs"],
                                           "Turnover": m["Avg_Turnover_Per_Rebalance"],
                                           "Final_Value": m["Final_Value"]}), "Backtest_Results")
    except Exception as exc:  # persistence must never break the user-facing result
        log.warning("Could not persist analysis %s to SQLite: %s", aid, exc)
    try:
        with open(_result_dir(aid) / "result.pkl", "wb") as fh:
            pickle.dump(result, fh)
    except Exception as exc:
        log.warning("Could not pickle analysis %s: %s", aid, exc)


def get_analysis(analysis_id: str) -> dict | None:
    if analysis_id in _CACHE:
        return _CACHE[analysis_id]
    if not analysis_id.replace("_", "").isalnum():
        return None
    p = _result_dir(analysis_id, create=False) / "result.pkl"
    if p.exists():
        with open(p, "rb") as fh:   # written by this application only
            _CACHE[analysis_id] = pickle.load(fh)
        return _CACHE[analysis_id]
    return None


def history(limit: int = 20) -> pd.DataFrame:
    db.initialize_database()
    return db.query_df("SELECT * FROM Analysis_History ORDER BY Created_At DESC LIMIT ?", [limit])

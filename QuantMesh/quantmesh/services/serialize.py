"""Convert analysis results (DataFrames, numpy, dates) into JSON-safe structures for the API."""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd


def to_jsonable(obj, max_rows: int = 5000):
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) or math.isinf(obj) else obj
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return to_jsonable(float(obj))
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, dt.date, dt.datetime)):
        return obj.isoformat()
    if isinstance(obj, pd.DataFrame):
        df = obj.head(max_rows).reset_index() if not isinstance(obj.index, pd.RangeIndex) else obj.head(max_rows)
        return [to_jsonable(r) for r in df.to_dict(orient="records")]
    if isinstance(obj, pd.Series):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, np.ndarray):
        return [to_jsonable(x) for x in obj.tolist()]
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(x) for x in obj]
    if hasattr(obj, "__dict__"):
        return to_jsonable(vars(obj))
    return str(obj)


def summarize_result(result: dict) -> dict:
    """Compact JSON view of a full analysis (large raw tables omitted)."""
    out = {k: result.get(k) for k in ("analysis_id", "created_at", "data_mode", "request", "status", "error")}
    d, q, p = result.get("data"), result.get("quant"), result.get("portfolio")
    if d:
        out["data"] = {"stocks": d["stocks"], "excluded": d["excluded"], "start": d["start"], "end": d["end"],
                       "latest_date": d["latest_date"], "quality": {k: v for k, v in d["quality"].items() if not k.startswith("_")},
                       "benchmark_match": d["benchmark_match"], "warnings": d["warnings"], "sources": d["data_sources"]}
    if q:
        out["forecasts"] = q["predictions"]
        out["risk"] = q["risk_table"]
        out["model"] = q["artifact_info"]
    if p:
        out["portfolio"] = {"profile": p["profile"], "recommended": p["recommended"], "explanation": p["explanation"],
                            "comparison": p["comparison"],
                            "allocation": p["allocations"][p["recommended"]],
                            "remaining_cash": p["remaining_cash"][p["recommended"]],
                            "all_allocations": p["allocations"]}
        if p.get("backtest") is not None:
            out["backtest"] = {"period": p["backtest"]["period"], "metrics": p["backtest"]["metrics"],
                               "assumptions": p["backtest"]["assumptions"]}
    if result.get("rag"):
        out["rag"] = result["rag"]
    return to_jsonable(out)

from __future__ import annotations

import io
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.dependencies import rate_limit, run_blocking, to_request
from backend.schemas import PortfolioRequest
from quantmesh.agents.workflow import AGENT_KIND
from quantmesh.reports.exports import build_pdf_report
from quantmesh.services.analysis import get_analysis, run_analysis
from quantmesh.services.serialize import summarize_result, to_jsonable

router = APIRouter(tags=["analysis"], dependencies=[Depends(rate_limit)])
_ID = re.compile(r"^A\d{14}[0-9a-f]{6}$")


def _get(analysis_id: str) -> dict:
    if not _ID.match(analysis_id):
        raise HTTPException(status_code=400, detail="Malformed analysis id.")
    r = get_analysis(analysis_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    return r


@router.post("/analysis/run")
async def run(body: PortfolioRequest):
    req = to_request(body)
    result = await run_blocking(run_analysis, req)
    return summarize_result(result)


@router.get("/analysis/{analysis_id}")
def get(analysis_id: str):
    return summarize_result(_get(analysis_id))


@router.get("/agents/{analysis_id}")
def agents(analysis_id: str):
    r = _get(analysis_id)
    return to_jsonable({"analysis_id": analysis_id, "status": r["status"], "agent_types": AGENT_KIND, "logs": r["logs"]})


@router.get("/reports/{analysis_id}")
def report(analysis_id: str):
    r = _get(analysis_id)
    if r["status"] != "completed":
        raise HTTPException(status_code=409, detail=f"Analysis did not complete: {r.get('error')}")
    pdf = build_pdf_report(r)
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="QuantMesh_Report_{analysis_id}.pdf"'})

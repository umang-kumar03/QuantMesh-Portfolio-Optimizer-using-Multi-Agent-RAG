from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.dependencies import rate_limit, run_blocking
from backend.schemas import DocumentQuery
from quantmesh.config import get_settings
from quantmesh.rag.documents import DocumentError
from quantmesh.services.serialize import to_jsonable

router = APIRouter(tags=["documents"], dependencies=[Depends(rate_limit)])


@router.post("/documents/upload")
async def upload(session_id: str = Form(..., pattern=r"^[A-Za-z0-9_-]{4,64}$"), file: UploadFile = File(...)):
    max_bytes = int(float(get_settings().raw["app"]["max_upload_mb"]) * 1024 * 1024)
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="File too large.")
    from quantmesh.rag.finsight import FinSight

    def work():
        return FinSight(session_id).ingest(data, file.filename or "upload.pdf")
    try:
        return to_jsonable(await run_blocking(work, timeout=300))
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/documents/query")
async def query(body: DocumentQuery):
    from quantmesh.rag.finsight import FinSight

    def work():
        return FinSight(body.session_id).ask(body.question)
    return to_jsonable(await run_blocking(work, timeout=120))

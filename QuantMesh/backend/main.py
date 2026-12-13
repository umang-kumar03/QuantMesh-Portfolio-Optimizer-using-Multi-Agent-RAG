"""QuantMesh FastAPI backend. Run: uvicorn backend.main:app --reload

Shares all business logic with the Streamlit app through quantmesh.services.*.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.encoders import jsonable_encoder  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402

from backend.routers import analysis, data, documents, models, portfolio, system  # noqa: E402
from quantmesh import __version__  # noqa: E402
from quantmesh.database.db import initialize_database  # noqa: E402
from quantmesh.utils.logging import get_logger  # noqa: E402

log = get_logger("quantmesh.api")
MAX_BODY_BYTES = 25 * 1024 * 1024

app = FastAPI(
    title="QuantMesh API",
    version=__version__,
    description="AI-powered portfolio optimisation and financial decision intelligence (educational). "
                "Numerical results come from deterministic Python functions; no endpoint guarantees returns.",
)


@app.on_event("startup")
def _startup() -> None:
    initialize_database()


@app.middleware("http")
async def limits_and_logging(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413, content={"error": "Request body too large."})
    t0 = time.perf_counter()
    response = await call_next(request)
    log.info("%s %s -> %s (%.2fs)", request.method, request.url.path, response.status_code, time.perf_counter() - t0)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    detail = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
    return JSONResponse(status_code=422, content={"error": "Invalid request", "detail": detail})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"error": "Internal server error", "detail": type(exc).__name__})


for r in (system.router, data.router, models.router, portfolio.router, documents.router, analysis.router):
    app.include_router(r)

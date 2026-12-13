"""Shared helpers: timeouts, simple per-client rate limiting, request -> service conversion."""
from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from quantmesh.config import get_settings
from quantmesh.services.steps import AnalysisRequest, RequestValidationError, validate_request

_HITS: dict[str, deque] = defaultdict(deque)
RATE_LIMIT_PER_MINUTE = 60
HEAVY_TIMEOUT_S = float(get_settings().raw["app"]["analysis_timeout_seconds"])


def rate_limit(request: Request) -> None:
    key = request.client.host if request.client else "local"
    now = time.time()
    q = _HITS[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Rate limit exceeded (60 requests/minute).")
    q.append(now)


async def run_blocking(fn, *args, timeout: float = HEAVY_TIMEOUT_S):
    try:
        return await asyncio.wait_for(run_in_threadpool(fn, *args), timeout=timeout)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail=f"Operation exceeded {timeout:.0f}s timeout.") from exc


def to_request(body) -> AnalysisRequest:
    req = AnalysisRequest(**body.model_dump())
    try:
        req, _ = validate_request(req)
    except RequestValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return req


def training_api_allowed(request: Request) -> bool:
    enabled = get_settings().env.get("QUANTMESH_ENABLE_TRAINING_API", "").lower() in ("1", "true", "yes")
    host = request.client.host if request.client else ""
    return enabled and host in ("127.0.0.1", "::1", "localhost", "testclient")

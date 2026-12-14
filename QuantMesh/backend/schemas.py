"""Pydantic request/response schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class StockList(BaseModel):
    stocks: list[str] = Field(..., min_length=1, max_length=15)


class TickerRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=25)


class DataCollectRequest(BaseModel):
    stocks: list[str] = Field(..., min_length=1, max_length=15)
    period_years: int = Field(5, ge=1, le=5)


class PortfolioRequest(BaseModel):
    investment_amount: float = Field(1_000_000, ge=1_000, le=1e10)
    stocks: list[str] = Field(default_factory=lambda: ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ITC.NS"],
                              min_length=2, max_length=15)
    period_years: int = 5
    risk_tolerance: int = Field(50, ge=0, le=100)
    max_allocation: float = Field(30, ge=10, le=100)
    enable_backtest: bool = True
    enable_rag: bool = False
    session_id: str = Field("api", pattern=r"^[A-Za-z0-9_-]{4,64}$")
    rag_questions: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("period_years")
    @classmethod
    def _period(cls, v: int) -> int:
        if v not in (1, 2, 3, 5):
            raise ValueError("period_years must be 1, 2, 3 or 5")
        return v


class DocumentQuery(BaseModel):
    session_id: str = Field(..., pattern=r"^[A-Za-z0-9_-]{4,64}$")
    question: str = Field(..., min_length=3, max_length=500)


class ErrorResponse(BaseModel):
    error: str
    detail: Any | None = None


class HealthResponse(BaseModel):
    status: str
    version: str
    data_mode: str
    model_trained: bool
    llm_configured: bool

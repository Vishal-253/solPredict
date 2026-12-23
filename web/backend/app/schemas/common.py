"""Shared Pydantic response envelope, metadata, and pagination models."""
from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

OriginType = Literal["measured", "modeled_history", "prediction", "simulation", "mixed", "system"]
TimeBasisType = Literal["utc", "local_unresolved", "ordinal_hour", "none"]
PolicyType = Literal[
    "fixed",
    "astronomical",
    "physics_persistence",
    "ml_current_max",
    "ml_current_net",
    "ml_forecast_net",
    "ml_forecast_robust",
]

T = TypeVar("T")


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: OriginType
    source_ids: list[str]
    units: dict[str, str] = Field(default_factory=dict)
    time_basis: TimeBasisType
    aggregation: str | None = None
    warnings: list[str] = Field(default_factory=list)


class Envelope(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")

    data: T
    meta: Meta


class Page(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")

    rows: list[T]
    next_cursor: str | None = None
    returned: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail

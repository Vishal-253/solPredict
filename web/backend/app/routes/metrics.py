"""Evaluation metrics route."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.responses import MetricsData
from ..services.metrics_service import get_metrics

router = APIRouter(prefix="/api", tags=["evaluation"])


@router.get("/metrics", response_model=Envelope[MetricsData])
def metrics(
    request: Request,
    family: str = Query(...),
    dataset: str | None = Query(default=None),
    variant: str | None = Query(default=None),
    target: str | None = Query(default=None),
    model: str | None = Query(default=None),
    split: str | None = Query(default=None),
    horizon_minutes: int | None = Query(default=None),
):
    data, units, warnings = get_metrics(
        request.app.state.services,
        family=family,
        dataset=dataset,
        variant=variant,
        target=target,
        model=model,
        split=split,
        horizon_minutes=horizon_minutes,
    )
    origin = "simulation" if family in ("power", "power_importance") else "prediction"
    return {
        "data": data,
        "meta": make_meta(
            origin=origin,  # type: ignore[arg-type]
            source_ids=[f"metrics:{family}"],
            time_basis="none",
            units=units,
            warnings=warnings,
        ),
    }

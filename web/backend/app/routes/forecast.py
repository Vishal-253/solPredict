"""Forecast evaluation and live irradiance prediction routes."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope, Page
from ..schemas.requests import PredictIrradianceRequest
from ..schemas.responses import ForecastResult, PredictIrradianceData
from ..services.forecast_service import get_forecast_results, predict_irradiance

router = APIRouter(prefix="/api", tags=["forecast"])


@router.get("/forecast/results", response_model=Envelope[Page[ForecastResult]])
def forecast_results(
    request: Request,
    target: str = Query(...),
    horizon_minutes: int = Query(...),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    daylight: bool | None = Query(default=None),
    ghi_ramp_100: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
):
    page = get_forecast_results(
        request.app.state.services,
        target=target,
        horizon_minutes=horizon_minutes,
        start=start,
        end=end,
        daylight=daylight,
        ghi_ramp_100=ghi_ramp_100,
        limit=limit,
        cursor=cursor,
    )
    return {
        "data": page,
        "meta": make_meta(
            origin="mixed",
            source_ids=["forecast_predictions", "folsom"],
            time_basis="utc",
            units={"actual": "W/m²", "ml": "W/m²", "persistence": "W/m²", "smart_persistence": "W/m²"},
            warnings=["Historical forecast rows do not include per-point prediction intervals; plot against valid_utc."],
        ),
    }


@router.post("/predict/irradiance", response_model=Envelope[PredictIrradianceData])
async def predict_irradiance_endpoint(payload: PredictIrradianceRequest, request: Request):
    svc = request.app.state.services
    async with svc.inference_semaphore:
        data, warnings = await asyncio.to_thread(predict_irradiance, svc, payload)
    return {
        "data": data,
        "meta": make_meta(
            origin="prediction",
            source_ids=[m["id"] for m in data["models"]],
            time_basis="utc",
            units={"ghi_wm2": "W/m²", "dni_wm2": "W/m²", "dhi_wm2": "W/m²"},
            warnings=warnings,
        ),
    }

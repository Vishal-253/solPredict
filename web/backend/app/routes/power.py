"""Power results, sweep extraction, and power inference routes."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.requests import MeasuredPowerRequest, PredictPowerRequest
from ..schemas.responses import (
    MeasuredPowerResponse,
    PowerResultsData,
    PowerSweepData,
    SurrogatePowerResponse,
)
from ..services.power_service import (
    get_power_results,
    get_power_sweep,
    predict_measured_power,
    predict_surrogate_power,
)

router = APIRouter(prefix="/api", tags=["power"])


@router.get("/power/results", response_model=Envelope[PowerResultsData])
def power_results(
    request: Request,
    model_id: str = Query(...),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    angle_deg: float | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
):
    data, warnings = get_power_results(
        request.app.state.services,
        model_id=model_id,
        start=start,
        end=end,
        angle_deg=angle_deg,
        limit=limit,
        cursor=cursor,
    )
    origin = "simulation" if model_id == "power_open_meteo" else "mixed"
    return {
        "data": data,
        "meta": make_meta(
            origin=origin,  # type: ignore[arg-type]
            source_ids=[model_id],
            time_basis=data["time_basis"],
            units={"output": data["units"]},
            warnings=warnings,
        ),
    }


@router.get("/power/sweep", response_model=Envelope[PowerSweepData])
async def power_sweep(
    request: Request,
    timestamp_utc: str = Query(...),
):
    svc = request.app.state.services
    data, warnings = await asyncio.to_thread(get_power_sweep, svc, timestamp_utc)
    return {
        "data": data,
        "meta": make_meta(
            origin="simulation",
            source_ids=["open_meteo_sweep"],
            time_basis="utc",
            units={
                "tracker_angle_deg": "deg",
                "surface_tilt_deg": "deg",
                "surface_azimuth_deg": "deg",
                "poa_wm2": "W/m²",
                "cell_temp_c": "°C",
                "power_w": "W",
                "power_pu": "p.u.",
            },
            warnings=warnings,
        ),
    }


@router.post("/predict/power", response_model=Envelope[MeasuredPowerResponse | SurrogatePowerResponse])
async def predict_power_endpoint(payload: PredictPowerRequest, request: Request):
    svc = request.app.state.services
    async with svc.inference_semaphore:
        if isinstance(payload, MeasuredPowerRequest):
            data, warnings = await asyncio.to_thread(predict_measured_power, svc, payload)
            return {
                "data": data,
                "meta": make_meta(
                    origin="prediction",
                    source_ids=[payload.model_id],
                    time_basis="none",
                    units={"value": "native"},
                    warnings=warnings,
                ),
            }
        data, warnings = await asyncio.to_thread(predict_surrogate_power, svc, payload)
        return {
            "data": data,
            "meta": make_meta(
                origin="simulation",
                source_ids=[data["model_id"], payload.site_id],
                time_basis="utc",
                units={
                    "angle_deg": "deg",
                    "poa_wm2": "W/m²",
                    "physics_power_w": "W",
                    "predicted_pu": "p.u.",
                    "predicted_w": "W",
                },
                warnings=warnings,
            ),
        }

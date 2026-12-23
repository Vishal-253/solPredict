"""Tracking optimization route."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.requests import OptimizeRequest
from ..schemas.responses import OptimizeData
from ..services.optimize_service import optimize_tracking

router = APIRouter(prefix="/api", tags=["tracking"])


@router.post("/optimize", response_model=Envelope[OptimizeData])
async def optimize_endpoint(payload: OptimizeRequest, request: Request):
    svc = request.app.state.services
    async with svc.inference_semaphore:
        data, warnings = await asyncio.to_thread(optimize_tracking, svc, payload)
    source_ids = ["folsom", "power_open_meteo"]
    if data["provenance"]["irradiance_source"] == "folsom_forecast":
        source_ids.append("folsom_forecast_models")
    if data["provenance"]["uncertainty_calibrated"]:
        source_ids.append("replay_manifest_calibration")
    return {
        "data": data,
        "meta": make_meta(
            origin="simulation",
            source_ids=source_ids,
            time_basis="utc",
            units={
                "angle_deg": "deg",
                "mean_power_w": "W",
                "gross_wh": "Wh",
                "motor_wh": "Wh",
                "net_wh": "Wh",
                "penalty_wh": "Wh",
                "risk_adjusted_gain_wh": "Wh",
            },
            warnings=warnings,
        ),
    }

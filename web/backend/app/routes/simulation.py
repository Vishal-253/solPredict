"""Simulation replay comparison and results routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.responses import SimulationComparisonData, SimulationResultsData
from ..services.simulation_service import get_simulation_comparison, get_simulation_results

router = APIRouter(prefix="/api", tags=["simulation"])


@router.get("/simulation/comparison", response_model=Envelope[SimulationComparisonData])
def simulation_comparison(
    request: Request,
    motor_multiplier: float = Query(default=1.0),
    policy: str | None = Query(default=None),
):
    data, warnings = get_simulation_comparison(
        request.app.state.services,
        motor_multiplier=motor_multiplier,
        policy=policy,
    )
    return {
        "data": data,
        "meta": make_meta(
            origin="simulation",
            source_ids=["replay_metrics", "replay_manifest", "replay_sensitivity"],
            time_basis="utc",
            units={
                "gross_wh": "Wh",
                "motor_wh": "Wh",
                "net_wh": "Wh",
                "delta_vs_astronomical_wh": "Wh",
                "pct_vs_astronomical": "%",
                "travel_deg": "deg",
                "controller_ms": "ms",
                "preparation_ms": "ms",
            },
            warnings=warnings,
        ),
    }


@router.get("/simulation/results", response_model=Envelope[SimulationResultsData])
def simulation_results(
    request: Request,
    view: str = Query(...),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    policy: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
):
    data, time_basis, warnings = get_simulation_results(
        request.app.state.services,
        view=view,
        start=start,
        end=end,
        policy=policy,
        limit=limit,
        cursor=cursor,
    )
    return {
        "data": data,
        "meta": make_meta(
            origin="simulation",
            source_ids=[f"replay:{view}"],
            time_basis=time_basis,  # type: ignore[arg-type]
            units={
                "gross_wh": "Wh",
                "motor_wh": "Wh",
                "net_wh": "Wh",
                "angle_deg": "deg",
                "travel_deg": "deg",
                "mean_power_w": "W",
                "penalty_wh": "Wh",
                "risk_adjusted_gain_wh": "Wh",
            },
            warnings=warnings,
        ),
    }

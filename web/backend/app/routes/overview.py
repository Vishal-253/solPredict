"""Overview route."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.responses import OverviewData
from ..services.overview_service import get_overview

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/overview", response_model=Envelope[OverviewData])
def overview(request: Request):
    data, warnings = get_overview(request.app.state.services)
    return {
        "data": data,
        "meta": make_meta(
            origin="mixed",
            source_ids=["replay_metrics", "replay_manifest", "forecast_metrics", "power_metrics"],
            time_basis="utc",
            units={
                "energy": "Wh",
                "pct_vs_astronomical": "%",
                "forecast_errors": "W/m²",
                "power_errors": "per_unit",
                "skill_vs_persistence": "fraction",
            },
            warnings=warnings,
        ),
    }

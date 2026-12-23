"""Health and capability routes."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.responses import HealthData
from ..services.health_service import check_health

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=Envelope[HealthData])
def health(request: Request):
    data = check_health(request.app.state.services)
    warnings = []
    if data["status"] == "degraded":
        missing = [k for k, v in data["capabilities"].items() if not v]
        warnings.append(f"Degraded capabilities: {', '.join(missing)}")
    return {
        "data": data,
        "meta": make_meta(
            origin="system",
            source_ids=["config", "artifacts", "reports"],
            time_basis="none",
            warnings=warnings,
        ),
    }

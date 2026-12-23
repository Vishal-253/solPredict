"""Model metadata listing route (never exposes joblib binaries or coefficients)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.responses import ModelInfo

router = APIRouter(prefix="/api", tags=["models"])


@router.get("/models", response_model=Envelope[list[ModelInfo]])
def list_models(request: Request):
    items = request.app.state.services.models.list_public_models()
    return {
        "data": items,
        "meta": make_meta(
            origin="system",
            source_ids=["artifacts/models"],
            time_basis="none",
            warnings=["Binary artifacts and serialized linear parameters are not served over HTTP."],
        ),
    }

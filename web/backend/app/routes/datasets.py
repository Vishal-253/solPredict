"""Dataset explorer routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from ..adapters.fs_utils import make_meta
from ..catalog import DATASET_SPECS
from ..schemas.common import Envelope, Page
from ..schemas.responses import DatasetDetail
from ..services.dataset_service import get_dataset_detail, get_dataset_records, list_datasets

router = APIRouter(prefix="/api", tags=["datasets"])


@router.get("/datasets", response_model=Envelope[list[DatasetDetail]])
def datasets_list(request: Request):
    data = list_datasets(request.app.state.services)
    return {
        "data": data,
        "meta": make_meta(
            origin="mixed",
            source_ids=["manifest", "data_quality", "splits"],
            time_basis="none",
            warnings=["Source manifest absolute root path is kept server-side."],
        ),
    }


@router.get("/datasets/{dataset_id}", response_model=Envelope[DatasetDetail])
def dataset_detail(dataset_id: str, request: Request):
    data = get_dataset_detail(request.app.state.services, dataset_id)
    spec = DATASET_SPECS[dataset_id]
    return {
        "data": data,
        "meta": make_meta(
            origin=spec.origin,  # type: ignore[arg-type]
            source_ids=[dataset_id, "manifest", "data_quality", "splits"],
            time_basis=spec.time_basis,  # type: ignore[arg-type]
        ),
    }


@router.get("/datasets/{dataset_id}/records", response_model=Envelope[Page[dict[str, Any]]])
def dataset_records(
    dataset_id: str,
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    columns: str | None = Query(default=None),
    quality_flag: str | None = Query(default=None),
    panel_id: str | None = Query(default=None),
    inverter_id: str | None = Query(default=None),
):
    page, units, time_basis, warnings = get_dataset_records(
        request.app.state.services,
        dataset_id,
        limit=limit,
        cursor=cursor,
        start=start,
        end=end,
        columns=columns,
        quality_flag=quality_flag,
        panel_id=panel_id,
        inverter_id=inverter_id,
    )
    spec = DATASET_SPECS[dataset_id]
    return {
        "data": page,
        "meta": make_meta(
            origin=spec.origin,  # type: ignore[arg-type]
            source_ids=[dataset_id],
            time_basis=time_basis,  # type: ignore[arg-type]
            units=units,
            warnings=warnings,
        ),
    }

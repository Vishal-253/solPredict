"""Weather history route."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request

from ..adapters.fs_utils import make_meta
from ..schemas.common import Envelope
from ..schemas.responses import WeatherHistoryData
from ..services.weather_service import get_weather_history

router = APIRouter(prefix="/api", tags=["weather"])


@router.get("/weather/history", response_model=Envelope[WeatherHistoryData])
def weather_history(
    request: Request,
    dataset: str = Query(...),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
    bucket: str = Query(default="native"),
    fields: str | None = Query(default=None),
):
    data, origin, units, aggregation, warnings = get_weather_history(
        request.app.state.services,
        dataset=dataset,
        start=start,
        end=end,
        bucket=bucket,
        fields=fields,
    )
    return {
        "data": data,
        "meta": make_meta(
            origin=origin,  # type: ignore[arg-type]
            source_ids=[dataset],
            time_basis="utc",
            units=units,
            aggregation=aggregation,
            warnings=warnings,
        ),
    }

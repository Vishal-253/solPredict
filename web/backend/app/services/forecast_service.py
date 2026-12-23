"""Forecast results pagination and cached-model live irradiance inference service."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..adapters.fs_utils import decode_cursor, encode_cursor, hash_filters, parse_utc_timestamp
from ..catalog import FORECAST_HORIZONS, FORECAST_TARGETS
from ..errors import ApiError
from ..schemas.requests import PredictIrradianceRequest
from . import AppServices


def get_forecast_results(
    svc: AppServices,
    *,
    target: str,
    horizon_minutes: int,
    start: str | None,
    end: str | None,
    daylight: bool | None,
    ghi_ramp_100: bool | None,
    limit: int,
    cursor: str | None,
) -> dict[str, Any]:
    if target not in FORECAST_TARGETS:
        raise ApiError(422, "invalid_target", f"target must be one of: {', '.join(FORECAST_TARGETS)}")
    if horizon_minutes not in FORECAST_HORIZONS:
        raise ApiError(422, "invalid_horizon", f"horizon_minutes must be one of: {FORECAST_HORIZONS}")

    start_ts = parse_utc_timestamp(start, "start") if start else None
    end_ts = parse_utc_timestamp(end, "end") if end else None
    if start_ts is not None and end_ts is not None and start_ts >= end_ts:
        raise ApiError(422, "invalid_range", "start must be strictly before end")

    df, fp = svc.reports.read_forecast_predictions(target, horizon_minutes)
    if start_ts is not None:
        df = df.loc[df["valid_utc"] >= start_ts]
    if end_ts is not None:
        df = df.loc[df["valid_utc"] < end_ts]
    if daylight is not None:
        df = df.loc[df["daylight"].astype(bool) == daylight]
    if ghi_ramp_100 is not None:
        df = df.loc[df["ghi_ramp_100"].astype(bool) == ghi_ramp_100]

    fhash = hash_filters(
        {
            "target": target,
            "horizon_minutes": horizon_minutes,
            "start": start,
            "end": end,
            "daylight": daylight,
            "ghi_ramp_100": ghi_ramp_100,
        }
    )
    offset = decode_cursor(cursor, "forecast_results", fhash, fp) if cursor else 0
    page_df = df.iloc[offset : offset + limit].copy()
    has_more = (offset + limit) < len(df)
    next_cursor = encode_cursor("forecast_results", fhash, fp, offset + len(page_df)) if has_more else None

    if not page_df.empty:
        page_df["issued_utc"] = page_df["issued_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        page_df["valid_utc"] = page_df["valid_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        page_df["daylight"] = page_df["daylight"].astype(bool)
        page_df["ghi_ramp_100"] = page_df["ghi_ramp_100"].astype(bool)

    rows = page_df.to_dict(orient="records")
    return {"rows": rows, "next_cursor": next_cursor, "returned": len(rows)}


def cached_forecast_df(
    svc: AppServices,
    history: pd.DataFrame,
    horizons: list[int],
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Reproduce solar_ml.forecasting.forecast using cached models & core helpers."""
    from solar_ml.forecasting import CLOCK, features, folsom_location, irradiance_regime, minute_grid
    from solar_ml.models import predict as ml_predict

    grid = minute_grid(history)
    x = features(grid).iloc[[-1]]
    ghi = float(x["ghi_wm2"].item())
    if not np.isfinite(x.to_numpy()).all():
        raise ValueError("Forecast requires complete recent observations on the minute grid")

    rows: list[dict[str, Any]] = []
    used_models: list[dict[str, Any]] = []
    location_cache: dict[tuple[float, float, float], Any] = {}

    for horizon in horizons:
        valid_ts = x.index[-1] + pd.Timedelta(minutes=horizon)
        row: dict[str, Any] = {CLOCK: valid_ts, "forecast_horizon_min": horizon}
        for variable in FORECAST_TARGETS:
            model_id = f"folsom_{variable}_{horizon}"
            model, metadata = svc.models.get_model(model_id)
            used_models.append(
                {
                    "target": variable,
                    "horizon_minutes": horizon,
                    "id": model_id,
                    "candidate": str(metadata.get("candidate", "")),
                }
            )
            value = float(ml_predict(model, x[metadata["features"]].to_numpy())[0])
            site = metadata.get("solar_site")
            if site is not None:
                key = (float(site["latitude_deg"]), float(site["longitude_deg"]), float(site["elevation_m"]))
                loc = location_cache.get(key)
                if loc is None:
                    loc = folsom_location(site)
                    location_cache[key] = loc
                at = pd.DatetimeIndex([valid_ts])
                dark = bool(loc.get_solarposition(at).apparent_zenith.iloc[0] >= 90)
                if dark:
                    row[variable] = row[f"{variable}_lower"] = row[f"{variable}_upper"] = 0.0
                    continue
            row[variable] = value
            regimes = metadata.get("interval_radius_wm2", {})
            radius = regimes.get(irradiance_regime(ghi))
            row[f"{variable}_lower"] = max(0.0, value - float(radius)) if radius is not None else None
            row[f"{variable}_upper"] = value + float(radius) if radius is not None else None
        rows.append(row)
    return pd.DataFrame(rows), used_models


def predict_irradiance(svc: AppServices, req: PredictIrradianceRequest) -> tuple[dict[str, Any], list[str]]:
    issued_ts = parse_utc_timestamp(req.issued_at, "issued_at")
    if issued_ts.floor("min") != issued_ts:
        raise ApiError(422, "invalid_cadence", "issued_at must lie on an exact minute boundary")

    parsed_rows = []
    for i, item in enumerate(req.history):
        ts = parse_utc_timestamp(item.timestamp_utc, f"history[{i}].timestamp_utc")
        if ts.floor("min") != ts:
            raise ApiError(422, "invalid_cadence", f"history[{i}].timestamp_utc must lie on an exact minute boundary")
        parsed_rows.append(
            {
                "timestamp_utc": ts,
                "ghi_wm2": float(item.ghi_wm2),
                "dni_wm2": float(item.dni_wm2),
                "dhi_wm2": float(item.dhi_wm2),
            }
        )

    history_df = pd.DataFrame(parsed_rows)
    times = pd.DatetimeIndex(history_df["timestamp_utc"])
    if times.has_duplicates:
        raise ApiError(422, "duplicate_timestamps", "history timestamps must be unique")
    if not times.is_monotonic_increasing:
        raise ApiError(422, "unsorted_timestamps", "history timestamps must be sorted ascending")
    diffs = times.to_series().diff().dropna()
    if not diffs.eq(pd.Timedelta(minutes=1)).all():
        raise ApiError(422, "cadence_gap", "history must contain 16 consecutive 1-minute observations with no gaps")
    if times[-1] != issued_ts:
        raise ApiError(422, "issue_mismatch", "Final history timestamp must equal issued_at")

    horizons = sorted(req.horizons_minutes)
    try:
        out_df, used_models = cached_forecast_df(svc, history_df, horizons)
    except ApiError:
        raise
    except ValueError as exc:
        raise ApiError(422, "invalid_forecast_input", str(exc)) from exc
    except Exception as exc:
        raise ApiError(503, "inference_unavailable", "Irradiance forecasting model could not be executed") from exc

    points: list[dict[str, Any]] = []
    for row in out_df.itertuples(index=False):
        bounds = {
            var: {
                "lower": getattr(row, f"{var}_lower"),
                "upper": getattr(row, f"{var}_upper"),
            }
            for var in FORECAST_TARGETS
        }
        points.append(
            {
                "valid_utc": pd.Timestamp(row.timestamp_utc).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
                "horizon_minutes": int(row.forecast_horizon_min),
                "ghi_wm2": float(row.ghi_wm2),
                "dni_wm2": float(row.dni_wm2),
                "dhi_wm2": float(row.dhi_wm2),
                "bounds": bounds,
            }
        )

    warnings = [
        "Forecast intervals use empirical residual quantiles conditioned on current GHI regime (<20, 20-<400, >=400 W/m²).",
        "Nighttime forecasts and bounds are masked to zero using pvlib solar position.",
    ]
    return (
        {
            "issued_at": issued_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "points": points,
            "models": used_models,
        },
        warnings,
    )

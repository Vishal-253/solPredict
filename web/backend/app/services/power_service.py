"""Power results, sweep lookup, measured inference, and surrogate scenario inference."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..adapters.fs_utils import (
    decode_cursor,
    encode_cursor,
    hash_filters,
    parse_local_timestamp,
    parse_utc_timestamp,
)
from ..catalog import MEASURED_MODEL_IDS, OPEN_METEO_SITE, SURROGATE_MODEL_ID
from ..errors import ApiError
from ..schemas.requests import MeasuredPowerRequest, SurrogatePowerRequest
from . import AppServices


def get_power_results(
    svc: AppServices,
    *,
    model_id: str,
    start: str | None,
    end: str | None,
    angle_deg: float | None,
    limit: int,
    cursor: str | None,
) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    if model_id == SURROGATE_MODEL_ID:
        start_ts = parse_utc_timestamp(start, "start") if start else None
        end_ts = parse_utc_timestamp(end, "end") if end else None
        if start_ts is not None and end_ts is not None and start_ts >= end_ts:
            raise ApiError(422, "invalid_range", "start must be strictly before end")
        filename = "power_test_predictions.csv.gz"
        fp = svc.reports.fingerprint(filename)
        df = svc.reports.read_csv(filename, parse_utc_cols=("timestamp_utc",))
        if start_ts is not None:
            df = df.loc[df["timestamp_utc"] >= start_ts]
        if end_ts is not None:
            df = df.loc[df["timestamp_utc"] < end_ts]
        if angle_deg is not None:
            if not -60.0 <= angle_deg <= 60.0:
                raise ApiError(422, "invalid_angle", "angle_deg must be within [-60, 60]")
            df = df.loc[np.isclose(df["tracker_angle_deg"].to_numpy(dtype=float), angle_deg, atol=1e-6)]

        fhash = hash_filters({"model_id": model_id, "start": start, "end": end, "angle_deg": angle_deg})
        offset = decode_cursor(cursor, f"power_results:{model_id}", fhash, fp) if cursor else 0
        page_df = df.iloc[offset : offset + limit].copy()
        has_more = (offset + limit) < len(df)
        next_cursor = encode_cursor(f"power_results:{model_id}", fhash, fp, offset + len(page_df)) if has_more else None
        if not page_df.empty:
            page_df["timestamp_utc"] = page_df["timestamp_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = page_df.to_dict(orient="records")
        warnings.append("Surrogate test predictions against PVWatts physics labels (simulated=True), not field measurements.")
        return (
            {
                "model_id": model_id,
                "time_basis": "utc",
                "units": "per_unit",
                "page": {"rows": rows, "next_cursor": next_cursor, "returned": len(rows)},
            },
            warnings,
        )

    info = MEASURED_MODEL_IDS.get(model_id)
    if info is None:
        raise ApiError(404, "unknown_model", f"Unknown power results model '{model_id}'")
    if angle_deg is not None:
        raise ApiError(422, "invalid_filter", "angle_deg is only supported for power_open_meteo")

    filename = f"{model_id}_predictions.csv"
    fp = svc.reports.fingerprint(filename)
    df = svc.reports.read_csv(filename)
    time_basis = info["time_basis"]
    if time_basis == "local_unresolved":
        start_str = parse_local_timestamp(start, "start") if start else None
        end_str = parse_local_timestamp(end, "end") if end else None
        if start_str is not None and end_str is not None and start_str >= end_str:
            raise ApiError(422, "invalid_range", "start must be strictly before end")
        df = df.copy()
        df["time"] = df["time"].astype(str)
        if start_str is not None:
            df = df.loc[df["time"] >= start_str]
        if end_str is not None:
            df = df.loc[df["time"] < end_str]
        warnings.append("Multiple inverter rows share timestamps; do not join to weather tables by timestamp alone.")
    else:
        start_ord: int | None = None
        end_ord: int | None = None
        if start is not None:
            try:
                start_ord = int(start)
            except ValueError as exc:
                raise ApiError(422, "invalid_range", "start must be an integer ordinal hour") from exc
        if end is not None:
            try:
                end_ord = int(end)
            except ValueError as exc:
                raise ApiError(422, "invalid_range", "end must be an integer ordinal hour") from exc
        if start_ord is not None and end_ord is not None and start_ord >= end_ord:
            raise ApiError(422, "invalid_range", "start must be strictly before end")
        if start_ord is not None:
            df = df.loc[df["time"] >= start_ord]
        if end_ord is not None:
            df = df.loc[df["time"] < end_ord]
        warnings.append("Multiple panel rows share ordinal hours; do not join to prepared orientation rows by hour alone.")

    fhash = hash_filters({"model_id": model_id, "start": start, "end": end})
    offset = decode_cursor(cursor, f"power_results:{model_id}", fhash, fp) if cursor else 0
    page_df = df.iloc[offset : offset + limit].copy()
    has_more = (offset + limit) < len(df)
    next_cursor = encode_cursor(f"power_results:{model_id}", fhash, fp, offset + len(page_df)) if has_more else None
    rows = page_df.to_dict(orient="records")
    return (
        {
            "model_id": model_id,
            "time_basis": time_basis,
            "units": "native",
            "page": {"rows": rows, "next_cursor": next_cursor, "returned": len(rows)},
        },
        warnings,
    )


def get_power_sweep(svc: AppServices, timestamp_utc: str) -> tuple[dict[str, Any], list[str]]:
    ts = parse_utc_timestamp(timestamp_utc, "timestamp_utc")
    found = svc.sweep.get_timestamp(ts)
    if found is None:
        return (
            {
                "timestamp_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "timestamp_geometry_utc": None,
                "rated_power_w": None,
                "points": [],
            },
            ["No saved sweep found for the exact requested Open-Meteo interval-end timestamp."],
        )
    return (
        found,
        [
            "Saved physics sweep from PVWatts DC + isotropic POA + Faiman cell temperature (simulated=True).",
            "Solar geometry is evaluated at preceding-hour midpoint (timestamp_geometry_utc).",
        ],
    )


def predict_measured_power(svc: AppServices, req: MeasuredPowerRequest) -> tuple[dict[str, Any], list[str]]:
    model, meta = svc.models.get_model(req.model_id)
    expected = [str(f) for f in meta["features"]]
    supplied = set(req.features.keys())
    if supplied != set(expected):
        missing = sorted(set(expected) - supplied)
        extra = sorted(supplied - set(expected))
        raise ApiError(
            422,
            "invalid_features",
            f"Feature keys must exactly match model requirements ({', '.join(expected)})",
            {"missing": missing, "extra": extra},
        )

    for key, val in req.features.items():
        if key in ("irradiation_native", "radiation_wm2") and (val < 0 or val > 2000):
            raise ApiError(422, "invalid_feature_range", f"{key} must be in [0, 2000]")
        if key == "ambient_temp_c" and not (-50.0 <= val <= 70.0):
            raise ApiError(422, "invalid_feature_range", "ambient_temp_c must be in [-50, 70]")
        if key == "panel_temp_c" and not (-50.0 <= val <= 120.0):
            raise ApiError(422, "invalid_feature_range", "panel_temp_c must be in [-50, 120]")
        if key == "cos_aoi" and not (-1.0 <= val <= 1.0):
            raise ApiError(422, "invalid_feature_range", "cos_aoi must be dimensionless in [-1, 1]")
        if key == "surface_tilt_deg" and not (0.0 <= val <= 90.0):
            raise ApiError(422, "invalid_feature_range", "surface_tilt_deg must be in [0, 90]")

    from solar_ml.models import predict as ml_predict

    x = np.array([[float(req.features[f]) for f in expected]], dtype=float)
    pred = float(ml_predict(model, x)[0])
    return (
        {
            "mode": "measured",
            "model_id": req.model_id,
            "value": pred,
            "units": "native",
        },
        ["Measured model prediction in native source units; not converted to Watts or comparable with the surrogate."],
    )


def predict_surrogate_power(svc: AppServices, req: SurrogatePowerRequest) -> tuple[dict[str, Any], list[str]]:
    ts = parse_utc_timestamp(req.timestamp_utc, "timestamp_utc")
    cfg = svc.settings.runtime_ml_settings()
    model, meta = svc.models.get_model(SURROGATE_MODEL_ID)
    geom_cfg = dict(meta["geometry"])
    panel_cfg = dict(meta["panel"])

    if req.current_deg is not None and not (geom_cfg["min_deg"] <= req.current_deg <= geom_cfg["max_deg"]):
        raise ApiError(
            422,
            "invalid_angle",
            f"current_deg must be within [{geom_cfg['min_deg']}, {geom_cfg['max_deg']}]",
        )

    warnings: list[str] = [
        "Instantaneous hypothetical scenario (interval_minutes=0); not a calibrated tracking decision.",
    ]

    if req.site_id == "folsom_sim":
        site = dict(cfg["replay_site"])
        ambient = float(req.ambient_temp_c) if req.ambient_temp_c is not None else float(site["ambient_temp_c"])
        wind = float(req.wind_speed_ms) if req.wind_speed_ms is not None else float(site["wind_speed_ms"])
        lat, lon, elev = float(site["latitude_deg"]), float(site["longitude_deg"]), float(site["elevation_m"])
        warnings.append("Cross-site surrogate transfer: Open-Meteo-trained model evaluated at Folsom simulation site.")
    else:
        if req.ambient_temp_c is None or req.wind_speed_ms is None:
            raise ApiError(
                422,
                "missing_weather",
                "open_meteo_grid scenarios require explicit ambient_temp_c and wind_speed_ms",
            )
        ambient = float(req.ambient_temp_c)
        wind = float(req.wind_speed_ms)
        lat, lon, elev = OPEN_METEO_SITE["latitude_deg"], OPEN_METEO_SITE["longitude_deg"], OPEN_METEO_SITE["elevation_m"]

    if ambient < -10.0 or ambient > 45.0 or wind > 25.0:
        warnings.append("Input weather lies near or outside typical training support; interpret extrapolation carefully.")

    from solar_ml.power import predict_pu
    from solar_ml.simulation import Geometry, sweep

    weather = pd.DataFrame(
        [
            {
                "timestamp_utc": ts,
                "ghi_wm2": float(req.irradiance.ghi_wm2),
                "dni_wm2": float(req.irradiance.dni_wm2),
                "dhi_wm2": float(req.irradiance.dhi_wm2),
                "ambient_temp_c": ambient,
                "wind_speed_ms": wind,
                "interval_minutes": 0.0,
                "latitude_deg": lat,
                "longitude_deg": lon,
                "elevation_m": elev,
            }
        ]
    )
    geometry = Geometry(**geom_cfg)
    swept = sweep(weather, geometry, panel_cfg, current=req.current_deg)
    pred_pu = predict_pu(swept, model)
    rated_w = float(panel_cfg["rated_power_w"])

    points = []
    for row, pu in zip(swept.itertuples(index=False), pred_pu):
        pu_f = float(pu)
        points.append(
            {
                "angle_deg": float(row.tracker_angle_deg),
                "surface_tilt_deg": float(row.surface_tilt_deg),
                "surface_azimuth_deg": float(row.surface_azimuth_deg),
                "poa_wm2": float(row.poa_wm2),
                "physics_power_w": float(row.power_w),
                "predicted_pu": pu_f,
                "predicted_w": pu_f * rated_w,
                "closure_flag": bool(row.closure_flag),
            }
        )

    return (
        {
            "mode": "surrogate",
            "model_id": SURROGATE_MODEL_ID,
            "timestamp_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "rated_power_w": rated_w,
            "solar_zenith_deg": float(swept["solar_zenith_deg"].iloc[0]),
            "solar_azimuth_deg": float(swept["solar_azimuth_deg"].iloc[0]),
            "points": points,
        },
        warnings,
    )

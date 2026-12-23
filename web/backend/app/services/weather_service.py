"""Weather history slicing and physically correct aggregation service."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from ..adapters.fs_utils import parse_utc_timestamp
from ..catalog import CIRCULAR_AGG_FIELDS, DATASET_SPECS, SUM_AGG_FIELDS, UNIT_MAP
from ..errors import ApiError
from . import AppServices

BUCKET_TO_FREQ = {
    "15min": "15min",
    "1h": "1h",
    "1d": "1D",
}

DEFAULT_WINDOWS = {
    "folsom": ("2016-09-14T00:00:00Z", "2016-09-15T00:00:00Z"),
    "open_meteo": ("2026-01-07T00:00:00Z", "2026-01-14T00:00:00Z"),
}


def _circular_mean_deg(series: pd.Series) -> float | None:
    vals = series.dropna().to_numpy(dtype=float)
    if not len(vals):
        return None
    rads = np.deg2rad(vals)
    sin_mean = float(np.mean(np.sin(rads)))
    cos_mean = float(np.mean(np.cos(rads)))
    if math.isclose(sin_mean, 0.0, abs_tol=1e-12) and math.isclose(cos_mean, 0.0, abs_tol=1e-12):
        return None
    angle = math.degrees(math.atan2(sin_mean, cos_mean))
    return float(angle % 360.0)


def get_weather_history(
    svc: AppServices,
    *,
    dataset: str,
    start: str | None,
    end: str | None,
    bucket: str,
    fields: str | None,
) -> tuple[dict[str, Any], str, dict[str, str], str | None, list[str]]:
    if dataset not in ("folsom", "open_meteo"):
        raise ApiError(422, "invalid_dataset", "dataset must be 'folsom' or 'open_meteo'")
    spec = DATASET_SPECS[dataset]
    if bucket not in ("native", "15min", "1h", "1d"):
        raise ApiError(422, "invalid_bucket", "bucket must be one of native, 15min, 1h, 1d")
    if dataset == "open_meteo" and bucket == "15min":
        raise ApiError(422, "invalid_bucket", "open_meteo is hourly; 15min bucket is not supported")

    if fields:
        selected = [f.strip() for f in fields.split(",") if f.strip()]
        disallowed = [f for f in selected if f not in spec.allowed_weather_fields]
        if disallowed:
            raise ApiError(
                422,
                "invalid_field",
                f"Fields not available for '{dataset}': {', '.join(disallowed)}",
            )
    else:
        selected = list(spec.default_weather_fields)

    warnings: list[str] = []
    if start is None and end is None:
        def_s, def_e = DEFAULT_WINDOWS[dataset]
        start_ts = parse_utc_timestamp(def_s, "start")
        end_ts = parse_utc_timestamp(def_e, "end")
        warnings.append(f"Using default server window {def_s} to {def_e}.")
    else:
        start_ts = parse_utc_timestamp(start, "start") if start else None
        end_ts = parse_utc_timestamp(end, "end") if end else None
        if start_ts is None or end_ts is None:
            raise ApiError(422, "invalid_range", "Both start and end must be provided for weather history")
    if start_ts >= end_ts:
        raise ApiError(422, "invalid_range", "start must be strictly before end")

    span = end_ts - start_ts
    if bucket == "native":
        max_span = pd.Timedelta(hours=24) if dataset == "folsom" else pd.Timedelta(days=31)
        if span > max_span:
            raise ApiError(
                422,
                "window_too_large",
                f"Native resolution for '{dataset}' is capped at {max_span}. Request a coarser bucket (e.g. 15min, 1h, 1d).",
            )
    else:
        max_span = pd.Timedelta(days=366) if dataset == "folsom" else pd.Timedelta(days=3650)
        if span > max_span:
            raise ApiError(422, "window_too_large", f"Requested window exceeds {max_span}")

    df, _ = svc.datasets.slice_utc(dataset, start_ts, end_ts)
    if dataset == "open_meteo":
        warnings.append("Modeled historical weather grid (27.38137° N, 88.39106° E, 1,919 m). Preceding-hour means/totals.")
    else:
        warnings.append("Measured Folsom irradiance only; no temperature, humidity, wind, or cloud fields exist.")

    series_list: list[dict[str, Any]] = []
    if df.empty:
        for field in selected:
            series_list.append(
                {"field": field, "origin": spec.origin, "unit": UNIT_MAP.get(field, ""), "points": []}
            )
    elif bucket == "native":
        ts_iso = df["timestamp_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ").tolist()
        for field in selected:
            vals = df[field].to_numpy(dtype=float)
            points = []
            for t, v in zip(ts_iso, vals):
                if np.isfinite(v):
                    fv = float(v)
                    points.append({"timestamp_utc": t, "value": fv, "min": fv, "max": fv, "count": 1})
                else:
                    points.append({"timestamp_utc": t, "value": None, "min": None, "max": None, "count": 0})
            series_list.append(
                {"field": field, "origin": spec.origin, "unit": UNIT_MAP.get(field, ""), "points": points}
            )
    else:
        freq = BUCKET_TO_FREQ[bucket]
        indexed = df.set_index("timestamp_utc")
        for field in selected:
            col = pd.to_numeric(indexed[field], errors="coerce")
            grouped = col.resample(freq, origin="start_day")
            counts = grouped.count()
            mins = grouped.min()
            maxs = grouped.max()
            if field in SUM_AGG_FIELDS:
                values = grouped.sum(min_count=1)
            elif field in CIRCULAR_AGG_FIELDS:
                values = grouped.apply(_circular_mean_deg)
            else:
                values = grouped.mean()
            points = []
            for ts in values.index:
                c = int(counts.loc[ts])
                if c == 0:
                    points.append(
                        {
                            "timestamp_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "value": None,
                            "min": None,
                            "max": None,
                            "count": 0,
                        }
                    )
                else:
                    v = values.loc[ts]
                    mn = mins.loc[ts]
                    mx = maxs.loc[ts]
                    points.append(
                        {
                            "timestamp_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "value": float(v) if pd.notna(v) and np.isfinite(float(v)) else None,
                            "min": float(mn) if pd.notna(mn) and np.isfinite(float(mn)) else None,
                            "max": float(mx) if pd.notna(mx) and np.isfinite(float(mx)) else None,
                            "count": c,
                        }
                    )
            series_list.append(
                {"field": field, "origin": spec.origin, "unit": UNIT_MAP.get(field, ""), "points": points}
            )

    units = {f: UNIT_MAP.get(f, "") for f in selected}
    agg_note = "native" if bucket == "native" else f"{bucket} (mean; sum for rain/precip; circular mean for wind bearing)"
    return {"series": series_list}, spec.origin, units, agg_note, warnings

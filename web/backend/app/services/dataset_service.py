"""Dataset metadata, quality profiling, and bounded record pagination service."""
from __future__ import annotations

from typing import Any

import pandas as pd

from ..adapters.fs_utils import (
    decode_cursor,
    encode_cursor,
    hash_filters,
    parse_local_timestamp,
    parse_utc_timestamp,
)
from ..catalog import DATASET_SPECS
from ..errors import ApiError
from . import AppServices


def _extract_manifest_entry(manifest: dict[str, Any], dataset_id: str) -> list[dict[str, Any]]:
    files = manifest.get("files", [])
    return [f for f in files if isinstance(f, dict) and f.get("dataset") == dataset_id]


def _build_detail(svc: AppServices, dataset_id: str) -> dict[str, Any]:
    spec = DATASET_SPECS.get(dataset_id)
    if spec is None:
        raise ApiError(404, "unknown_dataset", f"Unknown dataset '{dataset_id}'")

    manifest = svc.reports.read_json("manifest.json") if svc.reports.has_file("manifest.json") else {"files": []}
    quality = svc.reports.read_json("data_quality.json") if svc.reports.has_file("data_quality.json") else {}
    splits = svc.reports.read_json("splits.json") if svc.reports.has_file("splits.json") else {}

    entries = _extract_manifest_entry(manifest, dataset_id)
    # Match raw_files order and NEVER include manifest["root"] or absolute paths
    by_name = {str(e.get("path", "")).split("/")[-1]: e for e in entries}
    raw_counts: list[int] = []
    raw_missing: dict[str, int] = {}

    for rf in spec.raw_files:
        entry = by_name.get(rf)
        if entry is None:
            raw_counts.append(0)
            continue
        if dataset_id == "orientation" and isinstance(entry.get("DATA"), dict):
            data_sec = entry["DATA"]
            raw_counts.append(int(data_sec.get("rows", 0)))
            for k, v in (data_sec.get("missing") or {}).items():
                raw_missing[str(k)] = int(v)
        else:
            raw_counts.append(int(entry.get("rows", 0)))
            for k, v in (entry.get("missing") or {}).items():
                key = f"{rf}:{k}" if len(spec.raw_files) > 1 else str(k)
                raw_missing[key] = int(v)

    q_info = dict(quality.get(dataset_id, {})) if isinstance(quality.get(dataset_id), dict) else {}
    if dataset_id == "folsom" and svc.reports.has_file("folsom_closure.json"):
        q_info["closure"] = svc.reports.read_json("folsom_closure.json")
    if dataset_id in splits:
        q_info["splits"] = splits[dataset_id]

    processed_count = int(q_info.get("rows", 0))
    cov_start = None
    cov_end = None
    if svc.datasets.has_dataset(dataset_id):
        if not processed_count or dataset_id in ("kaggle_1", "kaggle_2"):
            bounds = svc.datasets.dataset_bounds(dataset_id)
            processed_count = int(bounds["rows"])
            cov_start = bounds["start"]
            cov_end = bounds["end"]
        elif dataset_id in splits and isinstance(splits[dataset_id], dict):
            s = splits[dataset_id]
            cov_start = str(s.get("train", {}).get("start")) if s.get("train") else None
            cov_end = str(s.get("test", {}).get("end")) if s.get("test") else None
        else:
            bounds = svc.datasets.dataset_bounds(dataset_id)
            cov_start = bounds["start"]
            cov_end = bounds["end"]
    elif dataset_id in splits and isinstance(splits[dataset_id], dict):
        s = splits[dataset_id]
        cov_start = str(s.get("train", {}).get("start")) if s.get("train") else None
        cov_end = str(s.get("test", {}).get("end")) if s.get("test") else None

    return {
        "id": spec.id,
        "title": spec.title,
        "origin": spec.origin,
        "source_url": spec.source_url,
        "license_note": spec.license_note,
        "raw_files": list(spec.raw_files),
        "raw_counts": raw_counts,
        "processed_count": processed_count,
        "cadence_minutes": spec.cadence_minutes,
        "coverage": {
            "start": cov_start,
            "end": cov_end,
            "time_basis": spec.time_basis,
        },
        "columns": [
            {"name": c.name, "dtype": c.dtype, "unit": c.unit, "nullable": c.nullable}
            for c in spec.columns
        ],
        "missing": raw_missing,
        "quality_summary": q_info,
        "preprocessing": list(spec.preprocessing),
    }


def list_datasets(svc: AppServices) -> list[dict[str, Any]]:
    return [_build_detail(svc, ds_id) for ds_id in DATASET_SPECS]


def get_dataset_detail(svc: AppServices, dataset_id: str) -> dict[str, Any]:
    return _build_detail(svc, dataset_id)


def get_dataset_records(
    svc: AppServices,
    dataset_id: str,
    *,
    limit: int,
    cursor: str | None,
    start: str | None,
    end: str | None,
    columns: str | None,
    quality_flag: str | None,
    panel_id: str | None,
    inverter_id: str | None,
) -> tuple[dict[str, Any], dict[str, str], str, list[str]]:
    spec = DATASET_SPECS.get(dataset_id)
    if spec is None:
        raise ApiError(404, "unknown_dataset", f"Unknown dataset '{dataset_id}'")

    if panel_id is not None and "panel_id" not in spec.filter_fields:
        raise ApiError(422, "invalid_filter", f"panel_id is not valid for dataset '{dataset_id}'")
    if inverter_id is not None and "inverter_id" not in spec.filter_fields:
        raise ApiError(422, "invalid_filter", f"inverter_id is not valid for dataset '{dataset_id}'")
    if quality_flag is not None and "quality_flag" not in spec.filter_fields:
        raise ApiError(422, "invalid_filter", f"quality_flag is not valid for dataset '{dataset_id}'")

    allowed_col_names = [c.name for c in spec.columns]
    if columns:
        selected_cols = [c.strip() for c in columns.split(",") if c.strip()]
        invalid = [c for c in selected_cols if c not in allowed_col_names]
        if invalid:
            raise ApiError(422, "invalid_columns", f"Unknown or disallowed columns: {', '.join(invalid)}")
        if not selected_cols:
            selected_cols = allowed_col_names
    else:
        selected_cols = allowed_col_names

    # Parse filters strictly by dataset time basis
    if spec.time_basis == "utc":
        start_ts = parse_utc_timestamp(start, "start") if start else None
        end_ts = parse_utc_timestamp(end, "end") if end else None
        if start_ts is not None and end_ts is not None and start_ts >= end_ts:
            raise ApiError(422, "invalid_range", "start must be strictly before end")
        df, fp = svc.datasets.slice_utc(dataset_id, start_ts, end_ts)
    elif spec.time_basis == "local_unresolved":
        start_str = parse_local_timestamp(start, "start") if start else None
        end_str = parse_local_timestamp(end, "end") if end else None
        if start_str is not None and end_str is not None and start_str >= end_str:
            raise ApiError(422, "invalid_range", "start must be strictly before end")
        df, fp = svc.datasets.load(dataset_id)
        if start_str is not None:
            df = df.loc[df["timestamp_local"] >= start_str]
        if end_str is not None:
            df = df.loc[df["timestamp_local"] < end_str]
    else:
        # ordinal_hour
        start_ord: int | None = None
        end_ord: int | None = None
        if start is not None:
            try:
                start_ord = int(start)
            except ValueError as exc:
                raise ApiError(422, "invalid_range", "start must be an integer ordinal_hour") from exc
            if not 1 <= start_ord <= 7080:
                raise ApiError(422, "invalid_range", "start ordinal_hour must be in [1, 7080]")
        if end is not None:
            try:
                end_ord = int(end)
            except ValueError as exc:
                raise ApiError(422, "invalid_range", "end must be an integer ordinal_hour") from exc
            if not 1 <= end_ord <= 7081:
                raise ApiError(422, "invalid_range", "end ordinal_hour must be in [1, 7081]")
        if start_ord is not None and end_ord is not None and start_ord >= end_ord:
            raise ApiError(422, "invalid_range", "start must be strictly before end")
        df, fp = svc.datasets.load(dataset_id)
        if start_ord is not None:
            df = df.loc[df["ordinal_hour"] >= start_ord]
        if end_ord is not None:
            df = df.loc[df["ordinal_hour"] < end_ord]

    if quality_flag is not None:
        df = df.loc[df["quality_flag"].astype(str) == quality_flag]
    if panel_id is not None:
        df = df.loc[df["panel_id"].astype(str) == panel_id]
    if inverter_id is not None:
        df = df.loc[df["inverter_id"].astype(str) == inverter_id]

    fhash = hash_filters(
        {
            "dataset": dataset_id,
            "start": start,
            "end": end,
            "columns": selected_cols,
            "quality_flag": quality_flag,
            "panel_id": panel_id,
            "inverter_id": inverter_id,
        }
    )
    offset = 0
    if cursor is not None:
        offset = decode_cursor(cursor, f"dataset:{dataset_id}", fhash, fp)

    page_df = df.iloc[offset : offset + limit].copy()
    has_more = (offset + limit) < len(df)
    next_cursor = encode_cursor(f"dataset:{dataset_id}", fhash, fp, offset + len(page_df)) if has_more else None

    keep_cols = [c for c in selected_cols if c in page_df.columns]
    page_df = page_df[keep_cols]
    for col in page_df.columns:
        if isinstance(page_df[col].dtype, pd.DatetimeTZDtype):
            page_df[col] = page_df[col].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        elif isinstance(page_df[col].dtype, pd.CategoricalDtype):
            page_df[col] = page_df[col].astype(str)

    rows = page_df.to_dict(orient="records")
    units = {c.name: c.unit for c in spec.columns if c.name in keep_cols}
    warnings: list[str] = []
    if spec.time_basis == "local_unresolved":
        warnings.append("Plant timestamps have unresolved local timezone; no UTC offset is attached.")
    elif spec.time_basis == "ordinal_hour":
        warnings.append("No confirmed absolute calendar; rows are indexed by ordinal_hour (1-7,080).")
    if dataset_id == "open_meteo":
        warnings.append("Modeled historical weather grid (simulated=False); separate site from Folsom.")
    return (
        {"rows": rows, "next_cursor": next_cursor, "returned": len(rows)},
        units,
        spec.time_basis,
        warnings,
    )

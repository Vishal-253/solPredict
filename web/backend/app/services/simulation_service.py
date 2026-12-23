"""Simulation replay comparison and paginated result logs service."""
from __future__ import annotations

from typing import Any

import pandas as pd

from ..adapters.fs_utils import decode_cursor, encode_cursor, hash_filters, parse_utc_timestamp
from ..catalog import MOTOR_MULTIPLIERS, VALID_POLICIES
from ..errors import ApiError
from . import AppServices


def get_simulation_comparison(
    svc: AppServices,
    *,
    motor_multiplier: float,
    policy: str | None,
) -> tuple[dict[str, Any], list[str]]:
    if motor_multiplier not in MOTOR_MULTIPLIERS:
        raise ApiError(422, "invalid_multiplier", "motor_multiplier must be one of 0.5, 1, 2")
    if policy is not None and policy not in VALID_POLICIES:
        raise ApiError(422, "invalid_policy", f"Unknown policy '{policy}'")

    metrics_df = svc.reports.read_csv("replay_metrics.csv")
    summary_df = metrics_df.loc[metrics_df["motor_multiplier"] == float(motor_multiplier)]
    if policy is not None:
        summary_df = summary_df.loc[summary_df["policy"] == policy]

    manifest = svc.reports.read_json("replay_manifest.json")
    sens_df = svc.reports.read_csv("replay_sensitivity.csv")
    if policy is not None:
        sens_df = sens_df.loc[sens_df["policy"] == policy]

    warnings = [
        "Offline simulation results on 12 representative UTC test days (1,087 windows, 271.75 h), not field-validated savings.",
        "Sensitivity rows represent separate scenario reruns and must not be summed with base replay totals.",
    ]
    return (
        {
            "summary": summary_df.to_dict(orient="records"),
            "manifest": manifest,
            "sensitivity": sens_df.to_dict(orient="records"),
        },
        warnings,
    )


def get_simulation_results(
    svc: AppServices,
    *,
    view: str,
    start: str | None,
    end: str | None,
    policy: str | None,
    limit: int,
    cursor: str | None,
) -> tuple[dict[str, Any], str, list[str]]:
    if view not in ("decisions", "daily", "paired_daily", "candidate_example"):
        raise ApiError(
            422,
            "invalid_view",
            "view must be one of: decisions, daily, paired_daily, candidate_example",
        )

    warnings: list[str] = []
    if view == "candidate_example":
        if start is not None or end is not None or policy is not None:
            raise ApiError(
                422,
                "invalid_filter",
                "candidate_example is a static untimed example and does not accept start, end, or policy filters",
            )
        filename = "candidate_scores.csv"
        fp = svc.reports.fingerprint(filename)
        df = svc.reports.read_csv(filename)
        fhash = hash_filters({"view": view})
        offset = decode_cursor(cursor, f"sim:{view}", fhash, fp) if cursor else 0
        page_df = df.iloc[offset : offset + limit]
        has_more = (offset + limit) < len(df)
        next_cursor = encode_cursor(f"sim:{view}", fhash, fp, offset + len(page_df)) if has_more else None
        warnings.append("Static untimed robust replay example — do not attach to a selected replay window.")
        return (
            {
                "view": view,
                "motor_multiplier": 1,
                "page": {"rows": page_df.to_dict(orient="records"), "next_cursor": next_cursor, "returned": len(page_df)},
            },
            "none",
            warnings,
        )

    if view == "paired_daily" and policy is not None:
        raise ApiError(422, "invalid_filter", "paired_daily contains one column per policy and does not accept policy filter")
    if policy is not None and policy not in VALID_POLICIES:
        raise ApiError(422, "invalid_policy", f"Unknown policy '{policy}'")

    start_ts = parse_utc_timestamp(start, "start") if start else None
    end_ts = parse_utc_timestamp(end, "end") if end else None
    if start_ts is not None and end_ts is not None and start_ts >= end_ts:
        raise ApiError(422, "invalid_range", "start must be strictly before end")

    if view == "decisions":
        filename = "replay_decisions.csv.gz"
        time_col = "timestamp_utc"
        warnings.append("Decision logs exist only for base motor_multiplier=1.")
        warnings.append("Astronomical policy stay_*/selected_* scores are artificial ranking signals, not physical predictions.")
    elif view == "daily":
        filename = "replay_daily.csv"
        time_col = "day"
        warnings.append("Daily aggregates exist only for base motor_multiplier=1.")
    else:
        filename = "replay_paired_daily.csv"
        time_col = "day"
        warnings.append("Paired daily net Wh differences are relative to astronomical tracking (motor_multiplier=1).")

    fp = svc.reports.fingerprint(filename)
    df = svc.reports.read_csv(filename, parse_utc_cols=(time_col,))
    if start_ts is not None:
        df = df.loc[df[time_col] >= start_ts]
    if end_ts is not None:
        df = df.loc[df[time_col] < end_ts]
    if policy is not None and "policy" in df.columns:
        df = df.loc[df["policy"] == policy]

    sort_cols = [time_col, "policy"] if "policy" in df.columns else [time_col]
    df = df.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)

    fhash = hash_filters({"view": view, "start": start, "end": end, "policy": policy})
    offset = decode_cursor(cursor, f"sim:{view}", fhash, fp) if cursor else 0
    page_df = df.iloc[offset : offset + limit].copy()
    has_more = (offset + limit) < len(df)
    next_cursor = encode_cursor(f"sim:{view}", fhash, fp, offset + len(page_df)) if has_more else None

    if not page_df.empty:
        page_df[time_col] = page_df[time_col].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        if view == "decisions":
            # Suppress artificial astronomical ranking scores as physical predictions
            astro_mask = page_df["policy"] == "astronomical"
            if astro_mask.any():
                score_cols = [c for c in page_df.columns if c.startswith(("stay_", "selected_"))]
                page_df.loc[astro_mask, score_cols] = pd.NA

    return (
        {
            "view": view,
            "motor_multiplier": 1,
            "page": {"rows": page_df.to_dict(orient="records"), "next_cursor": next_cursor, "returned": len(page_df)},
        },
        "utc",
        warnings,
    )

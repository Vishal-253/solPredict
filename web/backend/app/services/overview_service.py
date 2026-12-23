"""Overview dashboard aggregation service."""
from __future__ import annotations

from typing import Any

from ..errors import ApiError
from . import AppServices
from .health_service import check_health


def get_overview(svc: AppServices) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    health = check_health(svc)

    replay_rows: list[dict[str, Any]] = []
    try:
        df = svc.reports.read_csv("replay_metrics.csv")
        base = df.loc[df["motor_multiplier"] == 1.0]
        replay_rows = base.to_dict(orient="records")
    except ApiError as exc:
        warnings.append(f"Replay metrics unavailable: {exc.message}")

    coverage = None
    try:
        manifest = svc.reports.read_json("replay_manifest.json")
        coverage = {
            "windows": int(manifest["windows"]),
            "hours_evaluated": float(manifest["hours_evaluated"]),
            "first_issue": str(manifest["first_issue"]),
            "last_issue": str(manifest["last_issue"]),
        }
    except (ApiError, KeyError, TypeError) as exc:
        warnings.append("Replay coverage metadata unavailable.")

    forecast_ghi: list[dict[str, Any]] = []
    try:
        df = svc.reports.read_csv("forecast_metrics.csv")
        mask = (df["target"] == "ghi_wm2") & (df["split"] == "test")
        forecast_ghi = df.loc[mask].sort_values(["horizon_minutes", "model"]).to_dict(orient="records")
    except ApiError as exc:
        warnings.append(f"Forecast metrics unavailable: {exc.message}")

    power_test = None
    try:
        df = svc.reports.read_csv("power_metrics.csv")
        mask = (df["split"] == "test") & (df["model"] != "pvwatts_label_reference")
        sub = df.loc[mask]
        if not sub.empty:
            power_test = sub.iloc[0].to_dict()
    except ApiError as exc:
        warnings.append(f"Power metrics unavailable: {exc.message}")

    return (
        {
            "replay": replay_rows,
            "coverage": coverage,
            "forecast_ghi": forecast_ghi,
            "power_test": power_test,
            "availability": health["capabilities"],
        },
        warnings,
    )

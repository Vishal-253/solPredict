"""Evaluation metrics query service with strict per-family filter validation."""
from __future__ import annotations

from typing import Any

from ..catalog import FORECAST_HORIZONS, FORECAST_TARGETS
from ..errors import ApiError
from . import AppServices

VALID_FAMILIES = {
    "measured": {
        "file": "measured_metrics.csv",
        "allowed_filters": {"dataset", "variant", "model", "split"},
        "valid_splits": {"validation", "test"},
    },
    "forecast": {
        "file": "forecast_metrics.csv",
        "allowed_filters": {"target", "model", "split", "horizon_minutes"},
        "valid_splits": {"validation", "test", "test_daylight", "test_ghi_ramp_100"},
    },
    "forecast_intervals": {
        "file": "forecast_interval_metrics.csv",
        "allowed_filters": {"target", "horizon_minutes"},
        "valid_splits": set(),
    },
    "power": {
        "file": "power_metrics.csv",
        "allowed_filters": {"model", "split"},
        "valid_splits": {"validation", "test"},
    },
    "power_importance": {
        "file": "power_feature_importance.csv",
        "allowed_filters": set(),
        "valid_splits": set(),
    },
}


def get_metrics(
    svc: AppServices,
    *,
    family: str,
    dataset: str | None = None,
    variant: str | None = None,
    target: str | None = None,
    model: str | None = None,
    split: str | None = None,
    horizon_minutes: int | None = None,
) -> tuple[dict[str, Any], dict[str, str], list[str]]:
    cfg = VALID_FAMILIES.get(family)
    if cfg is None:
        raise ApiError(
            422,
            "invalid_family",
            f"Unsupported metrics family '{family}'. Expected one of: {', '.join(sorted(VALID_FAMILIES))}",
        )

    supplied = {
        "dataset": dataset,
        "variant": variant,
        "target": target,
        "model": model,
        "split": split,
        "horizon_minutes": horizon_minutes,
    }
    for key, val in supplied.items():
        if val is not None and key not in cfg["allowed_filters"]:
            raise ApiError(422, "invalid_filter", f"Filter '{key}' is not valid for family '{family}'")

    if split is not None and split not in cfg["valid_splits"]:
        raise ApiError(
            422,
            "invalid_split",
            f"Invalid split '{split}' for family '{family}'. Allowed: {', '.join(sorted(cfg['valid_splits']))}",
        )
    if target is not None and target not in FORECAST_TARGETS:
        raise ApiError(422, "invalid_target", f"Invalid target '{target}'")
    if horizon_minutes is not None and horizon_minutes not in FORECAST_HORIZONS:
        raise ApiError(422, "invalid_horizon", f"Invalid horizon_minutes '{horizon_minutes}'")

    df = svc.reports.read_csv(cfg["file"])
    if dataset is not None and "dataset" in df.columns:
        df = df.loc[df["dataset"] == dataset]
    if variant is not None and "variant" in df.columns:
        df = df.loc[df["variant"] == variant]
    if target is not None and "target" in df.columns:
        df = df.loc[df["target"] == target]
    if model is not None and "model" in df.columns:
        df = df.loc[df["model"] == model]
    if split is not None and "split" in df.columns:
        df = df.loc[df["split"] == split]
    if horizon_minutes is not None and "horizon_minutes" in df.columns:
        df = df.loc[df["horizon_minutes"] == horizon_minutes]

    warnings: list[str] = []
    if family == "measured":
        units = {"errors": "native", "relative_mae": "fraction", "r2": "dimensionless"}
        warnings.append("Measured target errors use native dataset units; do not compare across datasets as W.")
    elif family == "forecast":
        units = {"errors": "W/m²", "skill_vs_persistence": "fraction", "relative_mae": "fraction"}
    elif family == "forecast_intervals":
        units = {"radius": "W/m²", "mean_width": "W/m²", "coverage": "fraction", "nominal_coverage": "fraction"}
    elif family == "power":
        units = {"errors": "per_unit", "mean_angular_regret_pu": "per_unit", "coverage": "fraction"}
        warnings.append("pvwatts_label_reference is a label-generator identity check, not independent validation.")
    else:
        units = {"gain_or_impurity_importance": "fraction"}
        warnings.append("Tree impurity importance is descriptive only and not a causal attribution.")

    return {"family": family, "rows": df.to_dict(orient="records")}, units, warnings

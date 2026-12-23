"""Health and capability checks without triggering training or file writes."""
from __future__ import annotations

import importlib.util
from typing import Any

from ..catalog import DATASET_SPECS, FORECAST_HORIZONS, FORECAST_TARGETS, SURROGATE_MODEL_ID
from . import AppServices


def check_health(svc: AppServices) -> dict[str, Any]:
    has_reports = all(
        svc.reports.has_file(name)
        for name in (
            "manifest.json",
            "replay_metrics.csv",
            "forecast_metrics.csv",
            "power_metrics.csv",
        )
    )
    has_datasets = all(svc.datasets.has_dataset(ds_id) for ds_id in DATASET_SPECS)

    ml_imports_ok = (
        importlib.util.find_spec("solar_ml") is not None
        and importlib.util.find_spec("pvlib") is not None
    )

    irradiance_models_ok = all(
        svc.models.has_model(f"folsom_{target}_{h}")
        for target in FORECAST_TARGETS
        for h in FORECAST_HORIZONS
    )
    irradiance_inference = ml_imports_ok and irradiance_models_ok

    power_inference = ml_imports_ok and svc.models.has_model(SURROGATE_MODEL_ID)

    calibration_ok = False
    if svc.reports.has_file("replay_manifest.json"):
        try:
            manifest = svc.reports.read_json("replay_manifest.json")
            cal = manifest.get("calibration")
            calibration_ok = isinstance(cal, dict) and cal.get("penalty_wh") is not None
        except Exception:
            calibration_ok = False

    optimize_ok = (
        irradiance_inference
        and power_inference
        and svc.datasets.has_dataset("folsom")
        and svc.settings.config_path.is_file()
    )

    capabilities = {
        "reports": has_reports,
        "datasets": has_datasets,
        "irradiance_inference": irradiance_inference,
        "power_inference": power_inference,
        "optimize": optimize_ok,
        "calibration": calibration_ok,
    }
    status = "ready" if all(capabilities.values()) else "degraded"
    return {
        "status": status,
        "capabilities": capabilities,
        "radar_available": False,
        "hardware_available": False,
    }

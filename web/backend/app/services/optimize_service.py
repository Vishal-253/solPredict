"""Cached tracking optimization service matching solar_ml.controller.recommend parity."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..adapters.fs_utils import parse_utc_timestamp
from ..catalog import SURROGATE_MODEL_ID
from ..errors import ApiError
from ..schemas.requests import OptimizeRequest
from . import AppServices
from .forecast_service import cached_forecast_df


def _load_calibration(svc: AppServices):
    from solar_ml.uncertainty import PairedEnergyCalibration

    manifest = svc.reports.read_json("replay_manifest.json")
    cal_dict = manifest.get("calibration")
    if not isinstance(cal_dict, dict):
        raise ApiError(503, "missing_calibration", "Replay calibration metadata is unavailable")
    return PairedEnergyCalibration(**cal_dict)


def _derive_geometry(issued_at: pd.Timestamp, geometry_cfg: dict[str, Any], site_cfg: dict[str, Any], current_deg: float):
    from solar_ml.simulation import Geometry, require_pvlib

    pvlib = require_pvlib()
    geometry = Geometry(**geometry_cfg)
    angles = geometry.candidates(current_deg)
    solar = pvlib.solarposition.get_solarposition(
        pd.DatetimeIndex([issued_at]),
        float(site_cfg["latitude_deg"]),
        float(site_cfg["longitude_deg"]),
        altitude=float(site_cfg["elevation_m"]),
    )
    surface = pvlib.tracking.calc_surface_orientation(
        geometry.sign * angles,
        geometry.axis_tilt_deg,
        geometry.axis_azimuth_deg,
    )
    orientations = [
        {
            "angle_deg": float(a),
            "surface_tilt_deg": float(t),
            "surface_azimuth_deg": float(az),
        }
        for a, t, az in zip(angles, surface["surface_tilt"], surface["surface_azimuth"])
    ]
    return {
        "axis_tilt_deg": float(geometry.axis_tilt_deg),
        "axis_azimuth_deg": float(geometry.axis_azimuth_deg),
        "sign": int(geometry.sign),
        "solar_zenith_deg": float(solar["apparent_zenith"].iloc[0]),
        "solar_azimuth_deg": float(solar["azimuth"].iloc[0]),
        "at_utc": issued_at.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
        "orientations": orientations,
    }


def optimize_tracking(svc: AppServices, req: OptimizeRequest) -> tuple[dict[str, Any], list[str]]:
    issued_at = parse_utc_timestamp(req.issued_at, "issued_at")
    last_move = parse_utc_timestamp(req.last_move, "last_move") if req.last_move is not None else None
    if last_move is not None and last_move > issued_at:
        raise ApiError(422, "future_last_move", "last_move cannot be after issued_at")

    cfg = svc.settings.runtime_ml_settings()
    geom_cfg = dict(cfg["geometry"])
    panel_cfg = dict(cfg["simulation_panel"])
    site_cfg = dict(cfg["replay_site"])

    if not (geom_cfg["min_deg"] <= req.current_deg <= geom_cfg["max_deg"]):
        raise ApiError(
            422,
            "invalid_angle",
            f"current_deg must be within [{geom_cfg['min_deg']}, {geom_cfg['max_deg']}]",
        )

    allow_uncalibrated = req.mode == "uncalibrated_demo"
    calibration = None
    warnings: list[str] = []
    if req.mode == "robust":
        calibration = _load_calibration(svc)
    else:
        warnings.append("Running in explicit uncalibrated_demo mode; paired energy uncertainty penalty is disabled.")

    # Never select future rows
    history = svc.datasets.folsom_history_until(issued_at, count=16)

    from solar_ml.data.loaders import IRRADIANCE
    from solar_ml.data.radar import NoRadar
    from solar_ml.forecasting import CLOCK
    from solar_ml.optimizer import Motor, Policy, choose
    from solar_ml.power import predict_pu
    from solar_ml.simulation import Geometry, sweep

    geometry = Geometry(**geom_cfg)
    policy = Policy(**cfg["policy"])
    motor = Motor(**cfg["motor"])
    now = history.iloc[-1] if len(history) else None
    stamp = now[CLOCK] if now is not None else issued_at
    ghi = float(now["ghi_wm2"]) if now is not None and pd.notna(now["ghi_wm2"]) else float("nan")
    if len(history) >= 6 and pd.notna(history["ghi_wm2"].iloc[-6]):
        ghi_change = ghi - float(history["ghi_wm2"].iloc[-6])
    else:
        ghi_change = float("nan")

    horizons = sorted(cfg["horizons_minutes"])
    hours = np.diff(np.r_[0, horizons]) / 60.0
    angles = geometry.candidates(req.current_deg)
    power = np.full((len(hours), len(angles)), np.nan)
    source = "unavailable"
    model_name: str | None = None

    if (
        now is not None
        and np.isfinite(now[IRRADIANCE].to_numpy(dtype=float)).all()
        and (issued_at - stamp <= pd.Timedelta(minutes=policy.max_age_min))
    ):
        try:
            if stamp != issued_at:
                raise ValueError("Direct forecast requires a current-minute reading")
            trajectory, _ = cached_forecast_df(svc, history, horizons)
        except ValueError:
            trajectory = pd.DataFrame({key: [float(now[key])] * len(horizons) for key in IRRADIANCE})
            source = "persistence"
            warnings.append("Direct ML forecast fell back to persistence due to gap or incomplete history.")
        else:
            source = "folsom_forecast"
        trajectory[CLOCK] = issued_at + pd.to_timedelta(horizons, unit="min")
        scenarios = sweep(trajectory.assign(interval_minutes=0.0, **site_cfg), geometry, panel_cfg, req.current_deg)
        p_model, p_meta = svc.models.get_model(SURROGATE_MODEL_ID)
        if p_meta["geometry"] != cfg["geometry"] or p_meta["panel"] != panel_cfg:
            raise ApiError(503, "incompatible_artifact", "Power model and runtime geometry or rating differ")
        model_name = str(p_meta["candidate"])
        power = predict_pu(scenarios, p_model).reshape(power.shape) * float(panel_cfg["rated_power_w"])

    penalty = 0.0 if allow_uncalibrated else None
    if calibration is not None:
        penalty = calibration.penalty(ghi) if source == "folsom_forecast" else None
        if req.current_deg not in geometry.candidates():
            penalty = None
            warnings.append("Off-grid current_deg is outside replay calibration grid; robust hold applies.")

    decision = choose(
        issued_at=issued_at,
        observation_time=stamp,
        ghi=ghi,
        ghi_change=ghi_change,
        current=req.current_deg,
        last_move=last_move,
        geometry=geometry,
        motor=motor,
        policy=policy,
        hours=hours,
        power=power,
        penalty_wh=penalty,
        require_uncertainty=not allow_uncalibrated or calibration is not None,
    )
    snapshot = NoRadar().latest(issued_at)
    provenance = {
        "irradiance_source": source,
        "power_model": model_name,
        "radar_available": bool(snapshot.available),
        "radar_used": False,
        "uncertainty_calibrated": bool(calibration is not None and penalty is not None),
    }

    summary = decision.summary()
    summary["issued_at"] = pd.Timestamp(summary["issued_at"]).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    candidates = decision.candidates.reset_index().to_dict(orient="records") if not decision.candidates.empty else []
    geometry_dto = _derive_geometry(issued_at, geom_cfg, site_cfg, req.current_deg)

    warnings.append("No hardware side effect. Replay site uses assumed ambient 20°C and wind 1 m/s.")
    return (
        {
            "decision": summary,
            "provenance": provenance,
            "candidates": candidates,
            "geometry": geometry_dto,
        },
        warnings,
    )

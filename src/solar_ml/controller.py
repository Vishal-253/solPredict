"""Callable Folsom proof-of-concept recommendation backed by saved models."""
from pathlib import Path

import numpy as np
import pandas as pd

from .data.loaders import IRRADIANCE
from .data.radar import NoRadar
from .forecasting import CLOCK, forecast
from .models import load_model
from .optimizer import Motor, Policy, choose
from .power import predict_pu
from .simulation import Geometry, sweep
from .uncertainty import PairedEnergyCalibration


def recommend(history, settings, *, issued_at, current_deg, last_move=None,
              calibration: PairedEnergyCalibration | None = None, radar=None, allow_uncalibrated=False):
    """Return a recommendation and provenance. The observation stream is Folsom-schema minute data."""
    issued_at = pd.Timestamp(issued_at)
    if issued_at.tz is None:
        raise ValueError("Use a timezone-aware decision timestamp")
    if not isinstance(history[CLOCK].dtype, pd.DatetimeTZDtype):
        raise ValueError("Expected timezone-aware observation timestamps")
    available = history.loc[history[CLOCK].le(issued_at)].sort_values(CLOCK).tail(16)
    geometry = Geometry(**settings["geometry"])
    policy = Policy(**settings["policy"])
    motor = Motor(**settings["motor"])
    source_models = Path(settings["artifacts"]) / "models"
    panel = settings["simulation_panel"]
    now = available.iloc[-1] if len(available) else None
    stamp = now[CLOCK] if now is not None else issued_at
    ghi = now.ghi_wm2 if now is not None else np.nan
    irradiance_change = ghi - available.ghi_wm2.iloc[-6] if len(available) >= 6 else np.nan
    horizons = sorted(settings["horizons_minutes"])
    hours = np.diff(np.r_[0, horizons]) / 60
    power = np.full((len(hours), len(geometry.candidates(current_deg))), np.nan)
    source = "unavailable"
    model_name = None
    if now is not None and np.isfinite(now[IRRADIANCE].to_numpy(dtype=float)).all() and (
            issued_at - stamp <= pd.Timedelta(minutes=policy.max_age_min)):
        try:
            if stamp != issued_at:
                raise ValueError("Direct forecast requires a current-minute reading")
            trajectory = forecast(available, source_models, horizons)
        except ValueError:
            trajectory = pd.DataFrame({key: [now[key]] * len(horizons) for key in IRRADIANCE})
            source = "persistence"
        else:
            source = "folsom_forecast"
        trajectory[CLOCK] = issued_at + pd.to_timedelta(horizons, unit="min")
        scenarios = sweep(trajectory.assign(interval_minutes=0., **settings["replay_site"]),
                          geometry, panel, current_deg)
        model, metadata = load_model(source_models / "power_open_meteo.json")
        if metadata["geometry"] != settings["geometry"] or metadata["panel"] != panel:
            raise ValueError("Power model and runtime geometry or rating differ")
        model_name = metadata["candidate"]
        power = predict_pu(scenarios, model).reshape(power.shape) * panel["rated_power_w"]
    penalty = 0. if allow_uncalibrated else None
    if calibration is not None:
        penalty = calibration.penalty(ghi) if source == "folsom_forecast" else None
        if current_deg not in geometry.candidates():
            # Replay calibration uses the configured grid only.
            penalty = None
    decision = choose(issued_at=issued_at, observation_time=stamp, ghi=ghi, ghi_change=irradiance_change,
                      current=current_deg, last_move=last_move, geometry=geometry, motor=motor,
                      policy=policy, hours=hours, power=power, penalty_wh=penalty,
                      require_uncertainty=not allow_uncalibrated or calibration is not None)
    snapshot = (radar or NoRadar()).latest(issued_at)
    return decision, {"irradiance_source": source, "power_model": model_name,
                      "radar_available": snapshot.available, "radar_used": False,
                      "uncertainty_calibrated": calibration is not None and penalty is not None}

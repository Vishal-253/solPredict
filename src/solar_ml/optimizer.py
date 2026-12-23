"""Score mechanically feasible fixed angles over a forecast trajectory."""
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from .simulation import Geometry


@dataclass(frozen=True)
class Motor:
    wh_per_degree: float
    startup_wh: float

    def energy(self, displacement):
        if not np.isfinite([self.wh_per_degree, self.startup_wh]).all() or min(
                self.wh_per_degree, self.startup_wh) < 0:
            raise ValueError("Motor energy parameters must be finite and nonnegative")
        return self.wh_per_degree * displacement + self.startup_wh * (displacement > 0)


@dataclass(frozen=True)
class Policy:
    min_gain_wh: float
    min_move_deg: float
    cooldown_min: float
    max_age_min: float
    low_light_wm2: float
    min_reeval_min: int
    max_reeval_min: int
    rapid_change_wm2: float

    def validate(self):
        if (not np.isfinite(list(vars(self).values())).all() or min(vars(self).values()) < 0
                or not 0 < self.min_reeval_min <= self.max_reeval_min):
            raise ValueError("Invalid control policy thresholds")


@dataclass
class Decision:
    issued_at: datetime
    current_deg: float
    recommended_deg: float
    move: bool
    reason: str
    reevaluate_minutes: int
    candidates: pd.DataFrame

    def summary(self):
        result = {name: value for name, value in vars(self).items() if name != "candidates"}
        if not self.candidates.empty:
            for prefix, angle in (("stay", self.current_deg), ("selected", self.recommended_deg)):
                record = self.candidates.loc[angle]
                result.update({f"{prefix}_{key}": float(value) for key, value in record.items()})
        return result


def choose(*, issued_at, observation_time, ghi, ghi_change, current, last_move, geometry: Geometry,
           motor: Motor, policy: Policy, hours, power, penalty_wh=0.0, require_uncertainty=False):
    """Accept power shaped [interval, angle], with angles from geometry.candidates(current)."""
    policy.validate()
    angles = geometry.candidates(current)
    if issued_at.tzinfo is None or observation_time.tzinfo is None:
        raise ValueError("Use timezone-aware controller timestamps")
    age = issued_at - observation_time
    rapid = np.isfinite(ghi_change) and abs(ghi_change) >= policy.rapid_change_wm2
    delay = policy.min_reeval_min if rapid else policy.max_reeval_min
    decision = Decision(issued_at, current, current, False, "invalid_inputs", delay, pd.DataFrame())
    if age < timedelta(0) or age > timedelta(minutes=policy.max_age_min):
        decision.reason = "stale_or_future_observation"
        return decision
    if not np.isfinite(ghi) or ghi < 0:
        return decision
    if penalty_wh is None and require_uncertainty:
        decision.reason = "unavailable_uncertainty"
        return decision
    hours, power = np.asarray(hours, dtype=float), np.asarray(power, dtype=float)
    if (hours.ndim != 1 or not hours.size or power.shape != (len(hours), len(angles))
            or not np.isfinite(hours).all() or np.any(hours <= 0)
            or not np.isfinite(power).all() or np.any(power < 0)):
        return decision
    movement = np.abs(angles - current)
    stay = np.flatnonzero(movement == 0).item()
    motor_wh = motor.energy(movement)
    gross = hours @ power
    net = gross - motor_wh
    penalty = np.broadcast_to(0 if penalty_wh is None else penalty_wh, angles.shape).copy()
    if not np.isfinite(penalty).all() or np.any(penalty < 0):
        return decision
    penalty[stay] = 0
    gain = net - net[stay] - penalty
    decision.candidates = pd.DataFrame({
        "mean_power_w": gross / hours.sum(), "gross_wh": gross, "motor_wh": motor_wh,
        "net_wh": net, "penalty_wh": penalty, "risk_adjusted_gain_wh": gain,
    }, index=pd.Index(angles, name="angle_deg"))
    if ghi < policy.low_light_wm2:
        decision.reason = "low_light"
        return decision
    if last_move is not None and issued_at - last_move < timedelta(minutes=policy.cooldown_min):
        decision.reason = "cooldown"
        return decision
    feasible = np.flatnonzero((movement >= policy.min_move_deg) & (gain > policy.min_gain_wh))
    if not len(feasible):
        decision.reason = "insufficient_gain"
        return decision
    leaders = feasible[np.isclose(gain[feasible], gain[feasible].max(), rtol=1e-9, atol=1e-9)]
    best = leaders[movement[leaders].argmin()]
    decision.move = True
    decision.recommended_deg = float(angles[best])
    decision.reason = "positive_risk_adjusted_gain"
    return decision

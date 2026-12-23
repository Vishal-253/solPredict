"""Calibrate residuals on reserved data before testing frozen policies."""
from dataclasses import dataclass

import numpy as np


def upper_order_statistic(errors, coverage):
    values = np.asarray(errors, dtype=float)
    if values.ndim != 1 or not np.isfinite(values).all() or not 0 < coverage < 1:
        raise ValueError("Expected finite calibration residuals and coverage strictly inside (0, 1)")
    rank = int(np.ceil((len(values) + 1) * coverage))
    if rank > len(values):
        return None
    return float(np.partition(values, rank - 1)[rank - 1])


@dataclass(frozen=True)
class PairedEnergyCalibration:
    penalty_wh: float | None
    min_ghi_wm2: float
    max_ghi_wm2: float
    cases: int

    @classmethod
    def fit(cls, errors, ghi, coverage=.9):
        """Use maximum overestimation of incremental energy per issuance."""
        values = np.asarray(ghi)
        if len(values) != len(errors) or not np.isfinite(values).all():
            raise ValueError("One finite calibration GHI value is required per paired error")
        if not len(values):
            return cls(None, 0, 0, 0)
        upper = upper_order_statistic(errors, coverage)
        return cls(None if upper is None else max(0.0, upper), float(values.min()),
                   float(values.max()), len(values))

    def penalty(self, ghi):
        if self.min_ghi_wm2 <= ghi <= self.max_ghi_wm2:
            return self.penalty_wh
        return None


def interval_summary(actual, estimated, radius):
    actual, estimated = np.asarray(actual, dtype=float), np.asarray(estimated, dtype=float)
    if not len(actual) or actual.shape != estimated.shape:
        raise ValueError("Interval evaluation requires matching nonempty actuals and predictions")
    lower = np.maximum(estimated - radius, 0)
    upper = estimated + radius
    return {"samples": len(actual), "radius": radius,
            "coverage": float(np.mean((actual >= lower) & (actual <= upper))),
            "mean_width": float(np.mean(upper - lower))}

"""Strict Pydantic request schemas for inference and optimization endpoints."""
from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class IrradianceInputRow(StrictBaseModel):
    timestamp_utc: str
    ghi_wm2: float = Field(ge=0.0, le=1600.0)
    dni_wm2: float = Field(ge=0.0, le=1600.0)
    dhi_wm2: float = Field(ge=0.0, le=1600.0)


class PredictIrradianceRequest(StrictBaseModel):
    issued_at: str
    horizons_minutes: list[Literal[5, 10, 15]] = Field(min_length=1, max_length=3)
    history: list[IrradianceInputRow] = Field(min_length=16, max_length=16)

    @field_validator("horizons_minutes")
    @classmethod
    def distinct_horizons(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("horizons_minutes must contain distinct values")
        return value


class MeasuredPowerRequest(StrictBaseModel):
    mode: Literal["measured"]
    model_id: Literal[
        "kaggle_1_ambient",
        "kaggle_1_module",
        "kaggle_2_ambient",
        "kaggle_2_module",
        "orientation_weather",
        "orientation_angle",
        "orientation_angle_and_tilt",
    ]
    features: dict[str, float]

    @field_validator("features")
    @classmethod
    def finite_features(cls, value: dict[str, float]) -> dict[str, float]:
        for key, num in value.items():
            if not math.isfinite(num):
                raise ValueError(f"Feature '{key}' must be finite")
        return value


class IrradianceTriplet(StrictBaseModel):
    ghi_wm2: float = Field(ge=0.0, le=1600.0)
    dni_wm2: float = Field(ge=0.0, le=1600.0)
    dhi_wm2: float = Field(ge=0.0, le=1600.0)


class SurrogatePowerRequest(StrictBaseModel):
    mode: Literal["surrogate"]
    site_id: Literal["folsom_sim", "open_meteo_grid"]
    timestamp_utc: str
    irradiance: IrradianceTriplet
    ambient_temp_c: float | None = Field(default=None, ge=-50.0, le=70.0)
    wind_speed_ms: float | None = Field(default=None, ge=0.0, le=60.0)
    current_deg: float | None = Field(default=None, ge=-60.0, le=60.0)


PredictPowerRequest = Annotated[
    MeasuredPowerRequest | SurrogatePowerRequest,
    Field(discriminator="mode"),
]


class OptimizeRequest(StrictBaseModel):
    issued_at: str
    current_deg: float = Field(ge=-60.0, le=60.0)
    last_move: str | None = None
    mode: Literal["robust", "uncalibrated_demo"] = "robust"

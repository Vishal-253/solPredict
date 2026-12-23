"""Pydantic response schemas matching exact source tables and API contract."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from .common import OriginType, Page, TimeBasisType


class Capabilities(BaseModel):
    reports: bool
    datasets: bool
    irradiance_inference: bool
    power_inference: bool
    optimize: bool
    calibration: bool


class HealthData(BaseModel):
    status: Literal["ready", "degraded"]
    capabilities: Capabilities
    radar_available: Literal[False] = False
    hardware_available: Literal[False] = False


class ReplaySummary(BaseModel):
    policy: str
    gross_wh: float
    motor_wh: float
    net_wh: float
    moves: int
    travel_deg: float
    unnecessary_moves: int
    controller_ms: float
    preparation_ms: float
    delta_vs_astronomical_wh: float
    pct_vs_astronomical: float
    motor_multiplier: float


class ReplayCoverage(BaseModel):
    windows: int
    hours_evaluated: float
    first_issue: str
    last_issue: str


class ForecastMetric(BaseModel):
    horizon_minutes: int
    target: str
    units: str
    train_rows: int
    model: str
    split: str
    samples: int
    mae: float
    rmse: float
    r2: float | None = None
    bias: float
    relative_mae: float | None = None
    max_absolute_error: float
    skill_vs_persistence: float | None = None


class IntervalMetric(BaseModel):
    horizon_minutes: int
    target: str
    units: str
    train_rows: int
    regime: str
    nominal_coverage: float
    calibration_rows: int
    samples: int
    radius: float
    coverage: float
    mean_width: float


class MeasuredMetric(BaseModel):
    dataset: str
    variant: str
    model: str
    split: str
    target_units: str
    samples: int
    mae: float
    rmse: float
    r2: float | None = None
    bias: float
    relative_mae: float | None = None
    max_absolute_error: float


class PowerMetric(BaseModel):
    model: str
    split: str
    samples: int
    mae: float
    rmse: float
    r2: float | None = None
    bias: float
    relative_mae: float | None = None
    max_absolute_error: float
    mean_angular_regret_pu: float | None = None
    interval_radius_pu: float | None = None
    marginal_interval_coverage: float | None = None
    mean_interval_width_pu: float | None = None
    nominal_coverage: float | None = None


class ImportanceRow(BaseModel):
    feature: str
    gain_or_impurity_importance: float


class OverviewData(BaseModel):
    replay: list[ReplaySummary]
    coverage: ReplayCoverage | None = None
    forecast_ghi: list[ForecastMetric]
    power_test: PowerMetric | None = None
    availability: Capabilities


class DatasetColumn(BaseModel):
    name: str
    dtype: str
    unit: str
    nullable: bool


class DatasetCoverage(BaseModel):
    start: str | None = None
    end: str | None = None
    time_basis: TimeBasisType


class DatasetDetail(BaseModel):
    id: str
    title: str
    origin: OriginType
    source_url: str
    license_note: str
    raw_files: list[str]
    raw_counts: list[int]
    processed_count: int
    cadence_minutes: int | None = None
    coverage: DatasetCoverage
    columns: list[DatasetColumn]
    missing: dict[str, int]
    quality_summary: dict[str, Any]
    preprocessing: list[str]


class ModelInfo(BaseModel):
    id: str
    dataset: str
    candidate: str
    target: str
    format: str
    features: list[str]
    units: str
    train_rows: int | None = None
    train_start: str | None = None
    train_end: str | None = None
    available: bool


class MetricsData(BaseModel):
    family: str
    rows: list[dict[str, Any]]


class SeriesPoint(BaseModel):
    timestamp_utc: str
    value: float | None = None
    min: float | None = None
    max: float | None = None
    count: int


class WeatherSeries(BaseModel):
    field: str
    origin: OriginType
    unit: str
    points: list[SeriesPoint]


class WeatherHistoryData(BaseModel):
    series: list[WeatherSeries]


class ForecastResult(BaseModel):
    issued_utc: str
    valid_utc: str
    actual: float
    ml: float
    persistence: float
    smart_persistence: float
    target: str
    horizon_minutes: int
    daylight: bool
    ghi_ramp_100: bool


class IntervalBound(BaseModel):
    lower: float | None = None
    upper: float | None = None


class ForecastPoint(BaseModel):
    valid_utc: str
    horizon_minutes: int
    ghi_wm2: float
    dni_wm2: float
    dhi_wm2: float
    bounds: dict[str, IntervalBound]


class UsedForecastModel(BaseModel):
    target: str
    horizon_minutes: int
    id: str
    candidate: str


class PredictIrradianceData(BaseModel):
    issued_at: str
    points: list[ForecastPoint]
    models: list[UsedForecastModel]


class PowerResultsData(BaseModel):
    model_id: str
    time_basis: TimeBasisType
    units: str
    page: Page[dict[str, Any]]


class SweepPoint(BaseModel):
    tracker_angle_deg: float
    surface_tilt_deg: float
    surface_azimuth_deg: float
    poa_wm2: float
    cell_temp_c: float
    power_w: float
    power_pu: float
    closure_flag: bool


class PowerSweepData(BaseModel):
    timestamp_utc: str
    timestamp_geometry_utc: str | None = None
    rated_power_w: float | None = None
    points: list[SweepPoint]


class MeasuredPowerResponse(BaseModel):
    mode: Literal["measured"]
    model_id: str
    value: float
    units: Literal["native"] = "native"


class SurrogatePoint(BaseModel):
    angle_deg: float
    surface_tilt_deg: float
    surface_azimuth_deg: float
    poa_wm2: float
    physics_power_w: float
    predicted_pu: float
    predicted_w: float
    closure_flag: bool


class SurrogatePowerResponse(BaseModel):
    mode: Literal["surrogate"]
    model_id: str
    timestamp_utc: str
    rated_power_w: float
    solar_zenith_deg: float
    solar_azimuth_deg: float
    points: list[SurrogatePoint]


class Candidate(BaseModel):
    angle_deg: float
    mean_power_w: float
    gross_wh: float
    motor_wh: float
    net_wh: float
    penalty_wh: float
    risk_adjusted_gain_wh: float


class DecisionDTO(BaseModel):
    model_config = ConfigDict(extra="allow")

    issued_at: str
    current_deg: float
    recommended_deg: float
    move: bool
    reason: str
    reevaluate_minutes: int
    stay_mean_power_w: float | None = None
    stay_gross_wh: float | None = None
    stay_motor_wh: float | None = None
    stay_net_wh: float | None = None
    stay_penalty_wh: float | None = None
    stay_risk_adjusted_gain_wh: float | None = None
    selected_mean_power_w: float | None = None
    selected_gross_wh: float | None = None
    selected_motor_wh: float | None = None
    selected_net_wh: float | None = None
    selected_penalty_wh: float | None = None
    selected_risk_adjusted_gain_wh: float | None = None


class ProvenanceDTO(BaseModel):
    irradiance_source: str
    power_model: str | None = None
    radar_available: bool
    radar_used: bool
    uncertainty_calibrated: bool


class CandidateGeometry(BaseModel):
    angle_deg: float
    surface_tilt_deg: float
    surface_azimuth_deg: float


class GeometryDTO(BaseModel):
    axis_tilt_deg: float
    axis_azimuth_deg: float
    sign: int
    solar_zenith_deg: float
    solar_azimuth_deg: float
    at_utc: str
    orientations: list[CandidateGeometry]


class OptimizeData(BaseModel):
    decision: DecisionDTO
    provenance: ProvenanceDTO
    candidates: list[Candidate]
    geometry: GeometryDTO


class ReplaySensitivity(BaseModel):
    scenario: str
    policy: str
    gross_wh: float
    motor_wh: float
    net_wh: float
    move: int


class ReplayManifest(BaseModel):
    evaluation: str
    windows: int
    calibration_windows: int
    hours_evaluated: float
    first_issue: str
    last_issue: str
    calibration: dict[str, Any]
    paired_test_coverage: float | None = None
    paired_test_cases: int | None = None
    site_and_assumed_weather: dict[str, Any]


class SimulationComparisonData(BaseModel):
    summary: list[ReplaySummary]
    manifest: ReplayManifest
    sensitivity: list[ReplaySensitivity]


class SimulationResultsData(BaseModel):
    view: str
    motor_multiplier: int = 1
    page: Page[dict[str, Any]]

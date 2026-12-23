export type OriginType =
  | "measured"
  | "modeled_history"
  | "prediction"
  | "simulation"
  | "mixed"
  | "system";

export type TimeBasisType = "utc" | "local_unresolved" | "ordinal_hour" | "none";

export interface Meta {
  origin: OriginType;
  source_ids: string[];
  units: Record<string, string>;
  time_basis: TimeBasisType;
  aggregation?: string | null;
  warnings: string[];
}

export interface Envelope<T> {
  data: T;
  meta: Meta;
}

export interface Page<T> {
  rows: T[];
  next_cursor: string | null;
  returned: number;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}

export interface Capabilities {
  reports: boolean;
  datasets: boolean;
  irradiance_inference: boolean;
  power_inference: boolean;
  optimize: boolean;
  calibration: boolean;
}

export interface HealthData {
  status: "ready" | "degraded";
  capabilities: Capabilities;
  radar_available: false;
  hardware_available: false;
}

export interface ReplaySummary {
  policy: string;
  gross_wh: number;
  motor_wh: number;
  net_wh: number;
  moves: number;
  travel_deg: number;
  unnecessary_moves: number;
  controller_ms: number;
  preparation_ms: number;
  delta_vs_astronomical_wh: number;
  pct_vs_astronomical: number;
  motor_multiplier: number;
}

export interface ReplayCoverage {
  windows: number;
  hours_evaluated: number;
  first_issue: string;
  last_issue: string;
}

export interface ForecastMetric {
  horizon_minutes: number;
  target: string;
  units: string;
  train_rows: number;
  model: string;
  split: string;
  samples: number;
  mae: number;
  rmse: number;
  r2: number | null;
  bias: number;
  relative_mae: number | null;
  max_absolute_error: number;
  skill_vs_persistence: number | null;
}

export interface IntervalMetric {
  horizon_minutes: number;
  target: string;
  units: string;
  train_rows: number;
  regime: string;
  nominal_coverage: number;
  calibration_rows: number;
  samples: number;
  radius: number;
  coverage: number;
  mean_width: number;
}

export interface MeasuredMetric {
  dataset: string;
  variant: string;
  model: string;
  split: string;
  target_units: string;
  samples: number;
  mae: number;
  rmse: number;
  r2: number | null;
  bias: number;
  relative_mae: number | null;
  max_absolute_error: number;
}

export interface PowerMetric {
  model: string;
  split: string;
  samples: number;
  mae: number;
  rmse: number;
  r2: number | null;
  bias: number;
  relative_mae: number | null;
  max_absolute_error: number;
  mean_angular_regret_pu: number | null;
  interval_radius_pu: number | null;
  marginal_interval_coverage: number | null;
  mean_interval_width_pu: number | null;
  nominal_coverage: number | null;
}

export interface ImportanceRow {
  feature: string;
  gain_or_impurity_importance: number;
}

export interface OverviewData {
  replay: ReplaySummary[];
  coverage: ReplayCoverage | null;
  forecast_ghi: ForecastMetric[];
  power_test: PowerMetric | null;
  availability: Capabilities;
}

export interface DatasetColumn {
  name: string;
  dtype: string;
  unit: string;
  nullable: boolean;
}

export interface DatasetDetail {
  id: string;
  title: string;
  origin: OriginType;
  source_url: string;
  license_note: string;
  raw_files: string[];
  raw_counts: number[];
  processed_count: number;
  cadence_minutes: number | null;
  coverage: {
    start: string | null;
    end: string | null;
    time_basis: TimeBasisType;
  };
  columns: DatasetColumn[];
  missing: Record<string, number>;
  quality_summary: Record<string, unknown>;
  preprocessing: string[];
}

export interface ModelInfo {
  id: string;
  dataset: string;
  candidate: string;
  target: string;
  format: string;
  features: string[];
  units: string;
  train_rows: number | null;
  train_start: string | null;
  train_end: string | null;
  available: boolean;
}

export interface SeriesPoint {
  timestamp_utc: string;
  value: number | null;
  min: number | null;
  max: number | null;
  count: number;
}

export interface WeatherSeries {
  field: string;
  origin: OriginType;
  unit: string;
  points: SeriesPoint[];
}

export interface ForecastResult {
  issued_utc: string;
  valid_utc: string;
  actual: number;
  ml: number;
  persistence: number;
  smart_persistence: number;
  target: string;
  horizon_minutes: number;
  daylight: boolean;
  ghi_ramp_100: boolean;
}

export interface ForecastPoint {
  valid_utc: string;
  horizon_minutes: number;
  ghi_wm2: number;
  dni_wm2: number;
  dhi_wm2: number;
  bounds: Record<string, { lower: number | null; upper: number | null }>;
}

export interface PredictIrradianceResponse {
  issued_at: string;
  points: ForecastPoint[];
  models: { target: string; horizon_minutes: number; id: string; candidate: string }[];
}

export interface SweepPoint {
  tracker_angle_deg: number;
  surface_tilt_deg: number;
  surface_azimuth_deg: number;
  poa_wm2: number;
  cell_temp_c: number;
  power_w: number;
  power_pu: number;
  closure_flag: boolean;
}

export interface PowerSweepData {
  timestamp_utc: string;
  timestamp_geometry_utc: string | null;
  rated_power_w: number | null;
  points: SweepPoint[];
}

export interface SurrogatePoint {
  angle_deg: number;
  surface_tilt_deg: number;
  surface_azimuth_deg: number;
  poa_wm2: number;
  physics_power_w: number;
  predicted_pu: number;
  predicted_w: number;
  closure_flag: boolean;
}

export interface SurrogatePowerResponse {
  mode: "surrogate";
  model_id: string;
  timestamp_utc: string;
  rated_power_w: number;
  solar_zenith_deg: number;
  solar_azimuth_deg: number;
  points: SurrogatePoint[];
}

export interface MeasuredPowerResponse {
  mode: "measured";
  model_id: string;
  value: number;
  units: "native";
}

export interface Candidate {
  angle_deg: number;
  mean_power_w: number;
  gross_wh: number;
  motor_wh: number;
  net_wh: number;
  penalty_wh: number;
  risk_adjusted_gain_wh: number;
}

export interface DecisionDTO {
  issued_at: string;
  current_deg: number;
  recommended_deg: number;
  move: boolean;
  reason: string;
  reevaluate_minutes: number;
  stay_mean_power_w?: number | null;
  stay_gross_wh?: number | null;
  stay_motor_wh?: number | null;
  stay_net_wh?: number | null;
  stay_penalty_wh?: number | null;
  stay_risk_adjusted_gain_wh?: number | null;
  selected_mean_power_w?: number | null;
  selected_gross_wh?: number | null;
  selected_motor_wh?: number | null;
  selected_net_wh?: number | null;
  selected_penalty_wh?: number | null;
  selected_risk_adjusted_gain_wh?: number | null;
}

export interface OptimizeData {
  decision: DecisionDTO;
  provenance: {
    irradiance_source: string;
    power_model: string | null;
    radar_available: boolean;
    radar_used: boolean;
    uncertainty_calibrated: boolean;
  };
  candidates: Candidate[];
  geometry: {
    axis_tilt_deg: number;
    axis_azimuth_deg: number;
    sign: number;
    solar_zenith_deg: number;
    solar_azimuth_deg: number;
    at_utc: string;
    orientations: { angle_deg: number; surface_tilt_deg: number; surface_azimuth_deg: number }[];
  };
}

export interface ReplaySensitivity {
  scenario: string;
  policy: string;
  gross_wh: number;
  motor_wh: number;
  net_wh: number;
  move: number;
}

export interface ReplayManifest {
  evaluation: string;
  windows: number;
  calibration_windows: number;
  hours_evaluated: number;
  first_issue: string;
  last_issue: string;
  calibration: { penalty_wh: number | null; min_ghi_wm2: number; max_ghi_wm2: number; cases: number };
  paired_test_coverage: number | null;
  paired_test_cases: number | null;
  site_and_assumed_weather: Record<string, number>;
}

export interface SimulationComparisonData {
  summary: ReplaySummary[];
  manifest: ReplayManifest;
  sensitivity: ReplaySensitivity[];
}

export interface ReplayDecisionRow {
  policy: string;
  timestamp_utc: string;
  angle_deg: number;
  previous_deg: number;
  evaluated: boolean;
  reason: string;
  move: boolean;
  travel_deg: number;
  gross_wh: number;
  motor_wh: number;
  net_wh: number;
  unnecessary: boolean;
  controller_ms: number;
  preparation_ms: number;
  forecast_fallback: boolean;
  radar_available: boolean;
  stay_net_wh?: number | null;
  selected_net_wh?: number | null;
}

export interface ReplayDailyRow {
  day: string;
  policy: string;
  gross_wh: number;
  motor_wh: number;
  net_wh: number;
  move: number;
  travel_deg: number;
}

export interface ReplayPairedDayRow {
  day: string;
  [policy: string]: string | number | null;
}

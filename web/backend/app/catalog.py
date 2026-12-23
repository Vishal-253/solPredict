"""Allowlisted static catalog mapping public IDs to fixed source specifications."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    dtype: str
    unit: str
    nullable: bool = False


@dataclass(frozen=True)
class DatasetSpec:
    id: str
    title: str
    origin: str
    time_basis: str
    processed_file: str
    raw_files: tuple[str, ...]
    source_url: str
    license_note: str
    cadence_minutes: int | None
    time_column: str
    columns: tuple[ColumnSpec, ...]
    preprocessing: tuple[str, ...]
    filter_fields: tuple[str, ...] = ()
    default_weather_fields: tuple[str, ...] = ()
    allowed_weather_fields: tuple[str, ...] = ()


DATASET_SPECS: dict[str, DatasetSpec] = {
    "folsom": DatasetSpec(
        id="folsom",
        title="Folsom High-Frequency Irradiance",
        origin="measured",
        time_basis="utc",
        processed_file="folsom.csv.gz",
        raw_files=("Folsom_irradiance.csv",),
        source_url="https://doi.org/10.5281/zenodo.2826939",
        license_note="CC BY (registry)",
        cadence_minutes=1,
        time_column="timestamp_utc",
        columns=(
            ColumnSpec("timestamp_utc", "datetime64[ns, UTC]", "UTC"),
            ColumnSpec("ghi_wm2", "float64", "W/m²"),
            ColumnSpec("dni_wm2", "float64", "W/m²"),
            ColumnSpec("dhi_wm2", "float64", "W/m²", nullable=True),
            ColumnSpec("site_id", "string", "id"),
            ColumnSpec("quality_flag", "string", "flag"),
            ColumnSpec("dataset_id", "string", "id"),
            ColumnSpec("source", "string", "url"),
            ColumnSpec("observation_kind", "string", "enum"),
            ColumnSpec("simulated", "bool", "flag"),
        ),
        preprocessing=(
            "Parsed UTC timestamps with 1-minute cadence and preserved gaps without interpolation.",
            "Flagged 618 incomplete rows missing DHI as quality_flag='incomplete'.",
            "Ran physical closure diagnostic (5 of 1,551,702 complete rows flagged; retained as measurements).",
            "No ambient temperature, humidity, wind, or cloud cover fields exist in this dataset.",
        ),
        filter_fields=("quality_flag",),
        default_weather_fields=("ghi_wm2", "dni_wm2", "dhi_wm2"),
        allowed_weather_fields=("ghi_wm2", "dni_wm2", "dhi_wm2"),
    ),
    "open_meteo": DatasetSpec(
        id="open_meteo",
        title="Open-Meteo Modeled Historical Weather",
        origin="modeled_history",
        time_basis="utc",
        processed_file="open_meteo.csv.gz",
        raw_files=("open-meteo-27.38N88.39E1919m.csv",),
        source_url="https://open-meteo.com/en/docs/historical-weather-api",
        license_note="CC BY 4.0 (Open-Meteo)",
        cadence_minutes=60,
        time_column="timestamp_utc",
        columns=(
            ColumnSpec("time", "string", "ISO-8601 UTC"),
            ColumnSpec("timestamp_utc", "datetime64[ns, UTC]", "UTC"),
            ColumnSpec("ambient_temp_c", "float64", "°C"),
            ColumnSpec("humidity_pct", "float64", "%"),
            ColumnSpec("cloud_cover_pct", "float64", "%"),
            ColumnSpec("precipitation_mm", "float64", "mm"),
            ColumnSpec("rain_mm", "float64", "mm"),
            ColumnSpec("wind_speed_ms", "float64", "m/s"),
            ColumnSpec("wind_direction_deg", "float64", "deg"),
            ColumnSpec("ghi_wm2", "float64", "W/m²"),
            ColumnSpec("dni_wm2", "float64", "W/m²"),
            ColumnSpec("dhi_wm2", "float64", "W/m²"),
            ColumnSpec("pressure_hpa", "float64", "hPa"),
            ColumnSpec("latitude_deg", "float64", "deg"),
            ColumnSpec("longitude_deg", "float64", "deg"),
            ColumnSpec("elevation_m", "float64", "m"),
            ColumnSpec("interval_minutes", "int64", "min"),
            ColumnSpec("site_id", "string", "id"),
            ColumnSpec("quality_flag", "string", "flag"),
            ColumnSpec("dataset_id", "string", "id"),
            ColumnSpec("source", "string", "url"),
            ColumnSpec("observation_kind", "string", "enum"),
            ColumnSpec("simulated", "bool", "flag"),
        ),
        preprocessing=(
            "Stripped Open-Meteo metadata preamble and mapped grid location (27.38137° N, 88.39106° E, 1,919 m).",
            "Converted wind speed from km/h to m/s; retained precipitation and rain as preceding-hour totals.",
            "Irradiance values are preceding-hour means; labeled observation_kind='modeled' with simulated=False.",
            "Separate geographic site from Folsom — never merge into one weather series.",
        ),
        filter_fields=("quality_flag",),
        default_weather_fields=("ghi_wm2", "dni_wm2", "dhi_wm2"),
        allowed_weather_fields=(
            "ghi_wm2",
            "dni_wm2",
            "dhi_wm2",
            "ambient_temp_c",
            "humidity_pct",
            "cloud_cover_pct",
            "precipitation_mm",
            "rain_mm",
            "wind_speed_ms",
            "wind_direction_deg",
            "pressure_hpa",
        ),
    ),
    "kaggle_1": DatasetSpec(
        id="kaggle_1",
        title="Kaggle Solar Plant 1 (Inverter & Weather)",
        origin="measured",
        time_basis="local_unresolved",
        processed_file="kaggle_1.csv.gz",
        raw_files=("Plant_1_Generation_Data.csv", "Plant_1_Weather_Sensor_Data.csv"),
        source_url="https://www.kaggle.com/datasets/anikannal/solar-power-generation-data",
        license_note="See publisher terms (Kaggle)",
        cadence_minutes=15,
        time_column="timestamp_local",
        columns=(
            ColumnSpec("DATE_TIME", "string", "local string"),
            ColumnSpec("timestamp_local", "string", "local unresolved"),
            ColumnSpec("site_id", "int64", "id"),
            ColumnSpec("inverter_id", "string", "id"),
            ColumnSpec("power_native", "float64", "native"),
            ColumnSpec("AC_POWER", "float64", "native"),
            ColumnSpec("DAILY_YIELD", "float64", "native"),
            ColumnSpec("TOTAL_YIELD", "float64", "native"),
            ColumnSpec("ambient_temp_c", "float64", "°C", nullable=True),
            ColumnSpec("panel_temp_c", "float64", "°C", nullable=True),
            ColumnSpec("irradiation_native", "float64", "native", nullable=True),
            ColumnSpec("weather_sensor_ids", "string", "id", nullable=True),
            ColumnSpec("quality_flag", "string", "flag"),
            ColumnSpec("dataset_id", "string", "id"),
            ColumnSpec("source", "string", "url"),
            ColumnSpec("observation_kind", "string", "enum"),
            ColumnSpec("simulated", "bool", "flag"),
        ),
        preprocessing=(
            "Many-to-one join from inverter generation to aggregated plant weather sensor records on site and timestamp.",
            "Preserved 4 unmatched generation rows with null weather fields.",
            "Kept native power and irradiation scales; no verified W conversion or timezone is attached.",
            "Kept plant 1 separate from plant 2 and retained inverter_id distinction.",
        ),
        filter_fields=("quality_flag", "inverter_id"),
    ),
    "kaggle_2": DatasetSpec(
        id="kaggle_2",
        title="Kaggle Solar Plant 2 (Inverter & Weather)",
        origin="measured",
        time_basis="local_unresolved",
        processed_file="kaggle_2.csv.gz",
        raw_files=("Plant_2_Generation_Data.csv", "Plant_2_Weather_Sensor_Data.csv"),
        source_url="https://www.kaggle.com/datasets/anikannal/solar-power-generation-data",
        license_note="See publisher terms (Kaggle)",
        cadence_minutes=15,
        time_column="timestamp_local",
        columns=(
            ColumnSpec("DATE_TIME", "string", "local string"),
            ColumnSpec("timestamp_local", "string", "local unresolved"),
            ColumnSpec("site_id", "int64", "id"),
            ColumnSpec("inverter_id", "string", "id"),
            ColumnSpec("power_native", "float64", "native"),
            ColumnSpec("AC_POWER", "float64", "native"),
            ColumnSpec("DAILY_YIELD", "float64", "native"),
            ColumnSpec("TOTAL_YIELD", "float64", "native"),
            ColumnSpec("ambient_temp_c", "float64", "°C", nullable=True),
            ColumnSpec("panel_temp_c", "float64", "°C", nullable=True),
            ColumnSpec("irradiation_native", "float64", "native", nullable=True),
            ColumnSpec("weather_sensor_ids", "string", "id", nullable=True),
            ColumnSpec("quality_flag", "string", "flag"),
            ColumnSpec("dataset_id", "string", "id"),
            ColumnSpec("source", "string", "url"),
            ColumnSpec("observation_kind", "string", "enum"),
            ColumnSpec("simulated", "bool", "flag"),
        ),
        preprocessing=(
            "Many-to-one join from inverter generation to aggregated plant weather sensor records on site and timestamp.",
            "Zero unmatched generation rows in plant 2.",
            "Kept native power and irradiation scales; no verified W conversion or timezone is attached.",
            "Kept plant 2 separate from plant 1 and retained inverter_id distinction.",
        ),
        filter_fields=("quality_flag", "inverter_id"),
    ),
    "orientation": DatasetSpec(
        id="orientation",
        title="Multi-Tilt Orientation Panel Study",
        origin="measured",
        time_basis="ordinal_hour",
        processed_file="orientation.csv.gz",
        raw_files=("PV_Data.xlsx",),
        source_url="https://doi.org/10.5281/zenodo.19245713",
        license_note="CC BY 4.0",
        cadence_minutes=60,
        time_column="ordinal_hour",
        columns=(
            ColumnSpec("ordinal_hour", "int64", "hour (1-7080)"),
            ColumnSpec("day_of_year", "int64", "day"),
            ColumnSpec("hour_of_day", "int64", "hour"),
            ColumnSpec("workbook_row", "int64", "row"),
            ColumnSpec("panel_id", "string", "id"),
            ColumnSpec("rated_power_w", "int64", "W"),
            ColumnSpec("latitude_deg", "float64", "deg"),
            ColumnSpec("longitude_deg", "float64", "deg"),
            ColumnSpec("surface_tilt_deg", "int64", "deg"),
            ColumnSpec("surface_azimuth_deg", "float64", "deg", nullable=True),
            ColumnSpec("ambient_temp_c", "float64", "°C"),
            ColumnSpec("radiation_wm2", "float64", "W/m²"),
            ColumnSpec("cos_aoi", "float64", "dimensionless"),
            ColumnSpec("power_native", "float64", "native"),
            ColumnSpec("quality_flag", "string", "flag"),
            ColumnSpec("dataset_id", "string", "id"),
            ColumnSpec("source", "string", "url"),
            ColumnSpec("observation_kind", "string", "enum"),
            ColumnSpec("simulated", "bool", "flag"),
        ),
        preprocessing=(
            "Reshaped 7,080 wide hourly observations across 5 fixed panels (PV-1..PV-5) into 35,400 long-form rows.",
            "Documented fixed tilts: 30°, 60°, 45°, 30°, 15°. Only PV-1 has a prepared azimuth (180°).",
            "No confirmed absolute calendar year; indexed by ordinal_hour 1–7,080.",
            "Radiation plane and target W vs Wh remain unresolved; cos_aoi is dimensionless, not tracker rotation.",
        ),
        filter_fields=("quality_flag", "panel_id"),
    ),
}

VALID_POLICIES: tuple[str, ...] = (
    "fixed",
    "astronomical",
    "physics_persistence",
    "ml_current_max",
    "ml_current_net",
    "ml_forecast_net",
    "ml_forecast_robust",
)

MEASURED_MODEL_IDS: dict[str, dict[str, str]] = {
    "kaggle_1_ambient": {"time_basis": "local_unresolved", "units": "native", "dataset": "kaggle_1", "variant": "ambient"},
    "kaggle_1_module": {"time_basis": "local_unresolved", "units": "native", "dataset": "kaggle_1", "variant": "module"},
    "kaggle_2_ambient": {"time_basis": "local_unresolved", "units": "native", "dataset": "kaggle_2", "variant": "ambient"},
    "kaggle_2_module": {"time_basis": "local_unresolved", "units": "native", "dataset": "kaggle_2", "variant": "module"},
    "orientation_weather": {"time_basis": "ordinal_hour", "units": "native", "dataset": "orientation", "variant": "weather"},
    "orientation_angle": {"time_basis": "ordinal_hour", "units": "native", "dataset": "orientation", "variant": "angle"},
    "orientation_angle_and_tilt": {"time_basis": "ordinal_hour", "units": "native", "dataset": "orientation", "variant": "angle_and_tilt"},
}

SURROGATE_MODEL_ID = "power_open_meteo"

ALL_MODEL_IDS: tuple[str, ...] = (
    "folsom_ghi_wm2_5",
    "folsom_ghi_wm2_10",
    "folsom_ghi_wm2_15",
    "folsom_dni_wm2_5",
    "folsom_dni_wm2_10",
    "folsom_dni_wm2_15",
    "folsom_dhi_wm2_5",
    "folsom_dhi_wm2_10",
    "folsom_dhi_wm2_15",
    *MEASURED_MODEL_IDS.keys(),
    SURROGATE_MODEL_ID,
)

FORECAST_TARGETS: tuple[str, ...] = ("ghi_wm2", "dni_wm2", "dhi_wm2")
FORECAST_HORIZONS: tuple[int, ...] = (5, 10, 15)
MOTOR_MULTIPLIERS: tuple[float, ...] = (0.5, 1.0, 2.0)

UNIT_MAP: dict[str, str] = {
    "ghi_wm2": "W/m²",
    "dni_wm2": "W/m²",
    "dhi_wm2": "W/m²",
    "radiation_wm2": "W/m²",
    "poa_wm2": "W/m²",
    "ambient_temp_c": "°C",
    "panel_temp_c": "°C",
    "cell_temp_c": "°C",
    "humidity_pct": "%",
    "cloud_cover_pct": "%",
    "precipitation_mm": "mm",
    "rain_mm": "mm",
    "wind_speed_ms": "m/s",
    "wind_direction_deg": "deg",
    "pressure_hpa": "hPa",
    "cos_aoi": "dimensionless",
    "power_native": "native",
    "irradiation_native": "native",
    "power_w": "W",
    "power_pu": "p.u.",
}

SUM_AGG_FIELDS = frozenset({"precipitation_mm", "rain_mm"})
CIRCULAR_AGG_FIELDS = frozenset({"wind_direction_deg"})

OPEN_METEO_SITE = {
    "latitude_deg": 27.38137,
    "longitude_deg": 88.39106,
    "elevation_m": 1919.0,
}

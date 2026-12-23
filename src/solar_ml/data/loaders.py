"""Source-specific adapters with explicit names and native units."""
from datetime import timedelta, timezone
import json

import pandas as pd

from .audit import SOURCES, kaggle_date_format, orientation_raw

IRRADIANCE = ["ghi_wm2", "dni_wm2", "dhi_wm2"]
OPEN_FIELDS = {
    "temperature_2m": ("°C", "ambient_temp_c"),
    "relative_humidity_2m": ("%", "humidity_pct"),
    "cloud_cover": ("%", "cloud_cover_pct"),
    "precipitation": ("mm", "precipitation_mm"),
    "rain": ("mm", "rain_mm"),
    "wind_speed_10m": ("km/h", "wind_speed_ms"),
    "wind_direction_10m": ("°", "wind_direction_deg"),
    "diffuse_radiation": ("W/m²", "dhi_wm2"),
    "shortwave_radiation": ("W/m²", "ghi_wm2"),
    "direct_normal_irradiance": ("W/m²", "dni_wm2"),
    "surface_pressure": ("hPa", "pressure_hpa"),
}
WEATHER = {"AMBIENT_TEMPERATURE": "ambient_temp_c", "MODULE_TEMPERATURE": "panel_temp_c",
           "IRRADIATION": "irradiation_native"}


def provenance(frame, dataset, kind):
    return frame.assign(dataset_id=dataset, source=SOURCES[dataset][0],
                        observation_kind=kind, simulated=False)


def load_orientation(path):
    with pd.ExcelFile(path, engine="openpyxl") as workbook:
        raw = orientation_raw(workbook)
    weather = raw.rename(columns={"Day": "day_of_year", "Hour": "hour_of_day",
                                  "Air Temperature": "ambient_temp_c", "Solar Radiation": "radiation_wm2"})
    shared = weather[["day_of_year", "hour_of_day", "ambient_temp_c", "radiation_wm2"]].copy()
    shared["ordinal_hour"] = (shared.day_of_year - 1) * 24 + shared.hour_of_day
    if shared.ordinal_hour.duplicated().any():
        raise ValueError("Orientation workbook has ambiguous day/hour keys")
    shared["workbook_row"] = raw.index + 1
    panels = []
    # Fixed tilt by panel from the associated PeerJ experimental setup.
    for panel, tilt in enumerate((30, 60, 45, 30, 15), start=1):
        tag = f"PV-{panel}"
        panels.append(shared.assign(panel_id=tag, rated_power_w=300,
                                    latitude_deg=38.029947, longitude_deg=32.505357,
                                    surface_tilt_deg=tilt,
                                    surface_azimuth_deg=180.0 if panel == 1 else float("nan"),
                                    cos_aoi=raw[f"{tag} Cosine Value of the Solar Incidence Angle"],
                                    power_native=raw[f"{tag} Power"]))
    frame = pd.concat(panels, ignore_index=True).sort_values("ordinal_hour")
    invalid = (~frame.cos_aoi.between(-1, 1) | (frame.power_native < 0) |
               (frame.radiation_wm2 < 0))
    return provenance(frame.assign(quality_flag=invalid.map({True: "invalid", False: "ok"})),
                      "orientation", "measured")


def load_kaggle(generation_path, weather_path):
    generation = pd.read_csv(generation_path, dtype={"PLANT_ID": str, "SOURCE_KEY": str})
    weather = pd.read_csv(weather_path, dtype={"PLANT_ID": str, "SOURCE_KEY": str})
    for frame, path in ((generation, generation_path), (weather, weather_path)):
        frame["timestamp_local"] = pd.to_datetime(frame.DATE_TIME, format=kaggle_date_format(path))
    keys = ["PLANT_ID", "timestamp_local"]
    generation = generation.drop_duplicates()
    if generation.duplicated(keys + ["SOURCE_KEY"]).any():
        raise ValueError(f"Conflicting duplicate inverter keys in {generation_path.name}")
    weather = weather.drop_duplicates()
    aggregation = dict.fromkeys(WEATHER, "mean")
    aggregation["SOURCE_KEY"] = lambda values: "|".join(sorted(set(values)))
    unique_weather = weather.groupby(keys, as_index=False).agg(aggregation)
    unique_weather = unique_weather.rename(columns={"SOURCE_KEY": "weather_sensor_ids", **WEATHER})
    merged = generation.merge(unique_weather, on=keys, how="left", validate="many_to_one", indicator=True)
    merged = merged.rename(columns={"PLANT_ID": "site_id", "SOURCE_KEY": "inverter_id",
                                    "DC_POWER": "power_native"})
    matched = merged.pop("_merge").eq("both")
    merged["quality_flag"] = "ok"
    merged.loc[~matched, "quality_flag"] = "unmatched_weather"
    merged.loc[(merged.power_native < 0) | (merged.irradiation_native < 0), "quality_flag"] = "invalid"
    return provenance(merged, "kaggle", "measured"), {
        "generation_rows": len(generation), "weather_rows": len(weather),
        "weather_rows_collapsed": len(weather) - len(unique_weather),
        "unmatched_generation_rows": int((~matched).sum()),
    }


def irradiance_quality(frame):
    invalid = (frame[IRRADIANCE] < 0) | (frame[IRRADIANCE] > 1600)
    frame[IRRADIANCE] = frame[IRRADIANCE].mask(invalid)
    frame["quality_flag"] = "ok"
    frame.loc[frame[IRRADIANCE].isna().any(axis=1), "quality_flag"] = "incomplete"
    frame.loc[invalid.any(axis=1), "quality_flag"] = "invalid_irradiance"
    return frame


def load_folsom(path):
    frame = pd.read_csv(path, dtype=dict.fromkeys(["ghi", "dni", "dhi"], "float32"))
    time = pd.to_datetime(frame.pop("timeStamp"), format="%Y-%m-%d %H:%M:%S", utc=True)
    frame = frame.rename(columns=dict(zip(["ghi", "dni", "dhi"], IRRADIANCE, strict=True)))
    frame["timestamp_utc"] = time
    if time.duplicated().any():
        raise ValueError("Folsom timestamps must be unique")
    return provenance(irradiance_quality(frame), "folsom", "measured").assign(site_id="folsom")


def load_open_meteo(path):
    if path.suffix == ".json":
        payload = json.loads(path.read_text())
        metadata = payload
        units = payload["hourly_units"]
        frame = pd.DataFrame(payload["hourly"])
    else:
        metadata = pd.read_csv(path, nrows=1).iloc[0].to_dict()
        frame = pd.read_csv(path, skiprows=3)
        frame = frame.rename(columns={f"{name} ({unit})": name for name, (unit, _) in OPEN_FIELDS.items()})
        units = {name: unit for name, (unit, _) in OPEN_FIELDS.items()
                 if f"{name} ({unit})" in pd.read_csv(path, skiprows=3, nrows=0).columns}
    rename = {}
    for name, (expected_unit, canonical) in OPEN_FIELDS.items():
        if name in frame:
            if units.get(name) != expected_unit:
                raise ValueError(f"Expected {expected_unit} for {name}, found {units.get(name)}")
            rename[name] = canonical
    frame = frame.rename(columns=rename)
    offset = timezone(timedelta(seconds=int(metadata["utc_offset_seconds"])))
    frame["timestamp_utc"] = pd.to_datetime(frame.time).dt.tz_localize(offset).dt.tz_convert("UTC")
    if frame.timestamp_utc.duplicated().any():
        raise ValueError("Open-Meteo timestamps must be unique")
    if "ghi_wm2" not in frame:
        raise ValueError("Open-Meteo GHI is required")
    for field in IRRADIANCE:
        if field not in frame:
            frame[field] = float("nan")
    if "wind_speed_ms" in frame:
        frame["wind_speed_ms"] /= 3.6
    return provenance(irradiance_quality(frame), "open_meteo", "modeled").assign(
        latitude_deg=float(metadata["latitude"]), longitude_deg=float(metadata["longitude"]),
        elevation_m=float(metadata["elevation"]), site_id="open_meteo_grid", interval_minutes=60)

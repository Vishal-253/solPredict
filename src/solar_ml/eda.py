"""Generate split records and dataset-specific exploratory plots."""
import json

import numpy as np
import pandas as pd

from .plots import plot
from .splitting import BLOCKS, split_labels

SCHEMAS = {
    "kaggle_1": ("timestamp_local", ["irradiation_native", "ambient_temp_c", "panel_temp_c", "power_native"]),
    "kaggle_2": ("timestamp_local", ["irradiation_native", "ambient_temp_c", "panel_temp_c", "power_native"]),
    "orientation": ("ordinal_hour", ["day_of_year", "radiation_wm2", "cos_aoi", "surface_tilt_deg", "power_native"]),
    "folsom": ("timestamp_utc", ["ghi_wm2", "dni_wm2", "dhi_wm2"]),
    "open_meteo": ("timestamp_utc", ["ghi_wm2", "dni_wm2", "dhi_wm2"]),
}


def read_table(path, fields, time):
    frame = pd.read_csv(path, usecols=list(dict.fromkeys([time, *fields])))
    if time.startswith("timestamp"):
        frame[time] = pd.to_datetime(frame[time], utc=time.endswith("_utc"))
    return frame.sort_values(time, kind="stable").reset_index(drop=True)


def run(processed, reports, settings):
    splits = {}
    lines = ["# Exploratory data analysis", "",
             "Splits keep all rows of each day together. Figures show sampled data where labeled.", ""]
    for name, (clock, fields) in SCHEMAS.items():
        path = processed / f"{name}.csv.gz"
        if not path.exists():
            continue
        frame = read_table(path, fields, clock)
        time = frame[clock]
        group = frame.day_of_year if name == "orientation" else time.dt.floor("D")
        frame["split"] = split_labels(group, settings["split_fractions"])
        splits[name] = {}
        for block in BLOCKS:
            selected = time[frame.split.eq(block)]
            splits[name][block] = {"start": str(selected.min()), "end": str(selected.max()), "rows": len(selected)}
        lines.extend([f"## {name}", "", f"Fields missing: {frame[fields].isna().sum().to_dict()}", ""])
        figures = reports / "figures"
        if name.startswith("kaggle") or name == "orientation":
            x = "radiation_wm2" if name == "orientation" else "irradiation_native"
            sample = frame.sample(min(len(frame), 4000), random_state=settings["seed"])
            plot(figures / f"{name}_power.png", f"{name} irradiance and output", x,
                 "Measured output (native units)", sample[x], {"Sample": sample.power_native})
            if name == "orientation":
                daylight = sample[sample.radiation_wm2 > 50]
                plot(figures / "orientation_aoi.png", "Measured daylight output and incidence angle",
                     "Cosine of angle of incidence", "Measured output (native units)",
                     daylight.cos_aoi, {"Sample": daylight.power_native})
        else:
            points = 1440 if name == "folsom" else 168
            sample = frame.head(points)
            elapsed = (sample[clock] - sample[clock].iloc[0]).dt.total_seconds() / 3600
            plot(figures / f"{name}_irradiance.png", f"{name} irradiance over time", "Elapsed hours",
                 "Irradiance (W/m²)", elapsed, {k[:3].upper(): sample[k] for k in fields}, line=True)
            # Light threshold is an exploratory proxy, not a solar-position mask.
            daylight = frame.ghi_wm2 > 20
            lines += [f"Readings with GHI above 20 W/m²: {daylight.sum():,}. "
                      f"GHI 10th, median and 90th percentiles in those rows: "
                      f"{np.round(frame.loc[daylight, 'ghi_wm2'].quantile([.1, .5, .9]), 1).tolist()} W/m².", ""]
    (reports / "splits.json").write_text(json.dumps(splits, indent=2))
    (reports / "eda.md").write_text("\n".join(lines))

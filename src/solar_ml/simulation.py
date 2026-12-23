"""PVWatts angle sweeps driven by the exported Open-Meteo weather."""
from dataclasses import dataclass
from importlib.util import find_spec
import json

import numpy as np
import pandas as pd

from .data.loaders import IRRADIANCE


@dataclass(frozen=True)
class Geometry:
    axis_tilt_deg: float
    axis_azimuth_deg: float
    min_deg: float
    max_deg: float
    step_deg: float
    sign: int

    def candidates(self, current=None):
        values = (self.axis_tilt_deg, self.axis_azimuth_deg, self.min_deg, self.max_deg, self.step_deg)
        if (not np.isfinite(values).all() or not 0 <= self.axis_tilt_deg <= 90
                or not 0 <= self.axis_azimuth_deg < 360
                or not -90 <= self.min_deg < self.max_deg <= 90
                or not 0 < self.step_deg <= 180 or self.sign not in (-1, 1)):
            raise ValueError("Invalid tracker geometry")
        if current is not None and not self.min_deg <= current <= self.max_deg:
            raise ValueError("Current rotation is outside configured limits")
        grid = np.arange(self.min_deg, self.max_deg, self.step_deg)
        return np.unique(np.r_[grid, self.max_deg] if current is None else np.r_[grid, self.max_deg, current])


def require_pvlib():
    if find_spec("pvlib") is None:
        raise RuntimeError("Angle sweeps require pvlib. Install requirements-ml.txt and rerun simulate.")
    import pvlib

    return pvlib


def sweep(weather, geometry, panel, current=None):
    pvlib = require_pvlib()
    if not len(weather):
        raise ValueError("Simulation requires weather rows")
    required = ["ambient_temp_c", "wind_speed_ms", "ghi_wm2", "interval_minutes",
                "latitude_deg", "longitude_deg", "elevation_m"]
    filtered = weather.dropna(subset=required).copy()
    if filtered.empty:
        raise ValueError("Simulation has no weather rows with complete essential fields")
    lat, lon, altitude = (filtered[key].unique() for key in ("latitude_deg", "longitude_deg", "elevation_m"))
    if any(len(values) != 1 for values in (lat, lon, altitude)):
        raise ValueError("Simulation expects one verified weather site per sweep batch")
    rating, gamma, albedo = (panel[key] for key in ("rated_power_w", "gamma_pdc", "albedo"))
    if not np.isfinite([rating, gamma, albedo]).all() or rating <= 0 or not 0 <= albedo <= 1:
        raise ValueError("Invalid simulation-only panel parameters")
    time = pd.DatetimeIndex(filtered.timestamp_utc)
    if time.tz is None or time.has_duplicates or not time.is_monotonic_increasing:
        raise ValueError("Expected timezone-aware sorted unique weather timestamps")
    midpoint = time - pd.to_timedelta(filtered.interval_minutes.to_numpy() / 2, unit="min")
    solar = pvlib.solarposition.get_solarposition(midpoint, lat[0], lon[0], altitude=altitude[0])
    zenith = solar.apparent_zenith.to_numpy()
    azimuth = solar.azimuth.to_numpy()
    ghi, dni, dhi = filtered[IRRADIANCE].to_numpy().T.copy()
    estimated = ~np.isfinite(dni) | ~np.isfinite(dhi)
    if estimated.any():
        decomposition = pvlib.irradiance.erbs(ghi[estimated], solar.zenith.to_numpy()[estimated],
                                             midpoint.dayofyear.to_numpy()[estimated])
        dni[estimated], dhi[estimated] = decomposition["dni"], decomposition["dhi"]
    sun_up = zenith < 90
    closure = ghi - (dni * np.maximum(np.cos(np.deg2rad(zenith)), 0) + dhi)
    closure_flag = np.abs(closure) > np.maximum(75, .15 * ghi)
    angles = geometry.candidates(current)
    surface = pvlib.tracking.calc_surface_orientation(
        geometry.sign * angles, geometry.axis_tilt_deg, geometry.axis_azimuth_deg)
    tilt, bearing = surface["surface_tilt"], surface["surface_azimuth"]
    projection = pvlib.irradiance.aoi_projection(tilt, bearing, zenith[:, None], azimuth[:, None])
    irradiance = pvlib.irradiance.get_total_irradiance(
        tilt, bearing, zenith[:, None], azimuth[:, None], dni[:, None], ghi[:, None], dhi[:, None],
        albedo=albedo, model="isotropic")
    poa = np.where(sun_up[:, None], np.maximum(irradiance["poa_global"], 0), 0)
    cell = pvlib.temperature.faiman(poa, filtered.ambient_temp_c.to_numpy()[:, None],
                                   filtered.wind_speed_ms.to_numpy()[:, None])
    watts = np.maximum(pvlib.pvsystem.pvwatts_dc(poa, cell, rating, gamma), 0)
    if not np.isfinite(watts).all():
        raise ValueError("Nonfinite power produced by the sweep")
    filtered = filtered.assign(solar_zenith_deg=zenith, solar_azimuth_deg=azimuth,
                               timestamp_geometry_utc=midpoint, dni_wm2=dni, dhi_wm2=dhi,
                               irradiance_components_estimated=estimated, closure_flag=closure_flag)
    count = len(angles)
    long = filtered.iloc[np.repeat(np.arange(len(filtered)), count)].reset_index(drop=True)
    return long.assign(tracker_angle_deg=np.tile(angles, len(filtered)),
                       surface_tilt_deg=np.tile(tilt, len(filtered)),
                       surface_azimuth_deg=np.tile(bearing, len(filtered)),
                       cos_aoi=projection.ravel(), poa_wm2=poa.ravel(), cell_temp_c=cell.ravel(),
                       power_w=watts.ravel(), rated_power_w=rating, power_pu=watts.ravel() / rating,
                       simulated=True)


def run(processed, artifacts, reports, settings):
    require_pvlib()
    weather = pd.read_csv(processed / "open_meteo.csv.gz", parse_dates=["timestamp_utc"])
    weather = weather.sort_values("timestamp_utc")
    geometry = Geometry(**settings["geometry"])
    panel = settings["simulation_panel"]
    output = artifacts / "sweeps"
    output.mkdir(parents=True, exist_ok=True)
    counts = {"weather_rows": len(weather), "sweep_rows": 0, "closure_flags": 0}
    # One gzip stream with deterministic time ordering and bounded sweep memory.
    import gzip

    destination = output / "open_meteo.csv.gz"
    temporary = destination.with_suffix(".tmp")
    with gzip.open(temporary, "wt", compresslevel=2) as stream:
        for start in range(0, len(weather), 2048):
            batch = sweep(weather.iloc[start:start + 2048], geometry, panel)
            batch.to_csv(stream, index=False, header=start == 0)
            counts["sweep_rows"] += len(batch)
            counts["closure_flags"] += int(batch.closure_flag.sum()) // len(geometry.candidates())
    temporary.replace(destination)
    (reports / "simulation_manifest.json").write_text(json.dumps({
        **counts, "geometry": vars(geometry), "panel": panel,
        "solar_geometry_time": "preceding-hour midpoint", "poa": "isotropic, no IAM",
        "temperature": "Faiman, exported 10 m wind used as proxy",
    }, indent=2))

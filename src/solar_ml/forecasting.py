"""Direct Folsom forecasts with minute-exact lags and chronological targets."""
import json

import numpy as np
import pandas as pd

from .data.loaders import IRRADIANCE
from .eda import read_table
from .models import candidates, load_model, metrics, predict, save_model
from .plots import plot
from .splitting import split_labels
from .simulation import require_pvlib
from .uncertainty import interval_summary, upper_order_statistic

LAGS = (1, 5, 15)
CLOCK = "timestamp_utc"


def folsom_location(site):
    pvlib = require_pvlib()
    return pvlib.location.Location(site["latitude_deg"], site["longitude_deg"],
                                   altitude=site["elevation_m"], tz="UTC")


def smart_persistence(current, sky_now, sky_future):
    index = np.divide(current, sky_now, out=np.zeros_like(sky_now), where=sky_now > 20)
    return np.where(sky_now > 20, np.clip(index, 0, 1.5) * sky_future, current)


def minute_grid(frame):
    time = pd.DatetimeIndex(frame[CLOCK])
    if time.tz is None or time.has_duplicates or not time.is_monotonic_increasing:
        raise ValueError("Expected sorted, unique, timezone-aware observation timestamps")
    if not time.floor("min").equals(time):
        raise ValueError("Observation timestamps must be on exact minute boundaries")
    return frame.set_index(CLOCK).assign(observed=True).asfreq("min")


def features(grid):
    current = grid[IRRADIANCE].astype("float32")
    columns = {name: current[name] for name in IRRADIANCE}
    for lag in LAGS:
        for name in IRRADIANCE:
            columns[f"{name}_lag_{lag}"] = current[name].shift(lag)
    columns["ghi_trailing_5"] = current.ghi_wm2.rolling(5).mean()
    columns["ghi_ramp_5"] = current.ghi_wm2 - current.ghi_wm2.shift(5)
    for tag, phase in (("daily", (grid.index.hour * 60 + grid.index.minute) / 1440),
                       ("annual", (grid.index.dayofyear - 1) / 365.25)):
        columns[f"{tag}_sin"] = np.sin(2 * np.pi * phase)
        columns[f"{tag}_cos"] = np.cos(2 * np.pi * phase)
    constructed = pd.DataFrame(columns, index=grid.index, dtype="float32")
    continuous = grid.observed.notna().rolling(max(LAGS) + 1).sum().eq(max(LAGS) + 1)
    return constructed.where(continuous, axis=0)


def targets(grid, blocks, horizon):
    observed = grid.observed.notna().astype(int).cumsum()
    continuous = observed.shift(-horizon).sub(observed).eq(horizon)
    within = blocks.eq(blocks.shift(-horizon))
    return grid[IRRADIANCE].shift(-horizon).where(continuous & within, axis=0)


def forecast(history, artifact_dir, horizons):
    """Return point forecasts at horizons after the latest observed minute."""
    x = features(minute_grid(history)).iloc[[-1]]
    ghi = x.ghi_wm2.item()
    if not np.isfinite(x.to_numpy()).all():
        raise ValueError("Forecast requires complete recent observations on the minute grid")
    rows = []
    for horizon in horizons:
        row = {CLOCK: x.index[-1] + pd.Timedelta(minutes=horizon), "forecast_horizon_min": horizon}
        for variable in IRRADIANCE:
            model, metadata = load_model(artifact_dir / f"folsom_{variable}_{horizon}.json")
            value = float(predict(model, x[metadata["features"]].to_numpy())[0])
            site = metadata.get("solar_site")
            if site is not None:
                at = pd.DatetimeIndex([row[CLOCK]])
                dark = folsom_location(site).get_solarposition(at).apparent_zenith.iloc[0] >= 90
                if dark:
                    row[variable] = row[f"{variable}_lower"] = row[f"{variable}_upper"] = 0.
                    continue
            row[variable] = value
            regimes = metadata.get("interval_radius_wm2", {})
            radius = regimes.get(irradiance_regime(ghi))
            row[f"{variable}_lower"] = max(0., value - radius) if radius is not None else None
            row[f"{variable}_upper"] = value + radius if radius is not None else None
        rows.append(row)
    return pd.DataFrame(rows)


def irradiance_regime(ghi):
    if ghi < 20:
        return "low"
    if ghi < 400:
        return "medium"
    return "high"


def run(processed, artifacts, reports, settings):
    frame = read_table(processed / "folsom.csv.gz", IRRADIANCE, CLOCK)
    time = frame[CLOCK]
    labels = split_labels(time.dt.floor("D"), settings["split_fractions"])
    grid = minute_grid(frame)
    blocks = pd.Series(labels.to_numpy(), index=time).reindex(grid.index)
    x_frame = features(grid)
    ready = x_frame.notna().all(axis=1)
    x = x_frame.to_numpy()
    location = folsom_location(settings["replay_site"])
    position = location.get_solarposition(grid.index)
    daylight = position.apparent_zenith.lt(90)
    clear_sky = location.get_clearsky(grid.index, solar_position=position)
    ghi_observed, dni_observed, dhi_observed = grid[IRRADIANCE].to_numpy().T
    cosine_zenith = np.cos(np.deg2rad(position.apparent_zenith.to_numpy())).clip(0.)
    residual = np.abs(ghi_observed - dni_observed * cosine_zenith - dhi_observed)
    (reports / "folsom_closure.json").write_text(json.dumps({
        "complete_rows": int(np.isfinite(residual).sum()),
        "closure_flags": int((residual > np.maximum(75., .15 * ghi_observed)).sum()),
        "closure_rule": "absolute residual > max(75 W/m², 15% of GHI)",
        "below_horizon_ghi_gt_20": int((~daylight.to_numpy() & (ghi_observed > 20)).sum()),
        "action": "diagnostic; modeled predictions enforce night zero",
    }, indent=2) + "\n")
    comparison = []
    matrices, intervals = [], []
    coverage = settings.get("forecast_interval_coverage", .90)
    for horizon in settings["horizons_minutes"]:
        future = targets(grid, blocks, horizon)
        sun_up = daylight.shift(-horizon, fill_value=False).to_numpy()
        for variable in IRRADIANCE:
            valid = ready & future[variable].notna()
            training = np.flatnonzero(valid & blocks.eq("train"))
            cap = settings.get("forecast_train_cap")
            if cap and len(training) > cap:
                training = training[np.linspace(0, len(training) - 1, cap, dtype=int)]
            testing = (valid & blocks.eq("test")).to_numpy()
            calibration = (valid & blocks.eq("calibration")).to_numpy()
            validation = (valid & blocks.eq("validation")).to_numpy()
            y = future[variable].to_numpy()
            persistence = grid[variable].to_numpy()
            clear = clear_sky[variable[:3]]
            smart = np.where(sun_up, smart_persistence(
                persistence, clear.to_numpy(), clear.shift(-horizon).to_numpy()), 0.)
            base_rmse = metrics(y[testing], persistence[testing])["rmse"]
            validation_base = metrics(y[validation], persistence[validation])
            common = {"horizon_minutes": horizon, "target": variable, "units": "W/m²",
                      "train_rows": len(training)}
            comparison.append({**common, "model": "persistence", "split": "validation", **validation_base})
            comparison.append({**common, "model": "smart_persistence", "split": "validation",
                               **metrics(y[validation], smart[validation])})
            best = None
            for name, model in candidates(x[training], y[training], settings):
                scores = metrics(y[validation], predict(model, x[validation]) * sun_up[validation])
                comparison.append({**common, "model": name, "split": "validation", **scores})
                if best is None or scores["rmse"] < best[0]:
                    best = (scores["rmse"], name, model)
            _, name, model = best
            residuals = np.abs(y[calibration] - predict(model, x[calibration]) * sun_up[calibration])
            test_estimated = predict(model, x[testing]) * sun_up[testing]
            interval_radius = {}
            ghi = grid.ghi_wm2
            for regime, low, high in (("low", 0, 20), ("medium", 20, 400), ("high", 400, np.inf)):
                regime_mask = ghi.ge(low).to_numpy() & ghi.lt(high).to_numpy()
                subset = residuals[regime_mask[calibration]]
                radius = upper_order_statistic(subset, coverage)
                interval_radius[regime] = radius
                chosen = regime_mask[testing]
                if radius is not None and chosen.any():
                    intervals.append({**common, "regime": regime, "nominal_coverage": coverage,
                                      "calibration_rows": len(subset), **interval_summary(
                                          y[testing][chosen], test_estimated[chosen], radius)})
            path = artifacts / "models" / f"folsom_{variable}_{horizon}.json"
            save_model(path, model, {"features": list(x_frame.columns), "candidate": name,
                                    "dataset": "folsom", "target": variable, "horizon_minutes": horizon,
                                    "source": "https://doi.org/10.5281/zenodo.2826939", "cadence_minutes": 1,
                                    "units": "W/m²", "train_rows": len(training),
                                    "solar_site": settings["replay_site"], "interval_radius_wm2": interval_radius, "interval_nominal_coverage": coverage,
                                    "train_start": str(grid.index[training[0]]),
                                    "train_end": str(grid.index[training[-1]])})
            loaded, _ = load_model(path)
            predicted = predict(loaded, x[testing]) * sun_up[testing]
            result = pd.DataFrame({"issued_utc": grid.index[testing],
                                   "valid_utc": grid.index[testing] + pd.Timedelta(minutes=horizon),
                                   "actual": y[testing], "ml": predicted, "persistence": persistence[testing],
                                   "smart_persistence": smart[testing], "target": variable,
                                   "horizon_minutes": horizon, "daylight": sun_up[testing],
                                   "ghi_ramp_100": np.abs(future.ghi_wm2.to_numpy()[testing] -
                                                          grid.ghi_wm2.to_numpy()[testing]) >= 100})
            matrices.append(result)
            for name, column in ((name, "ml"), ("persistence", "persistence"),
                                 ("smart_persistence", "smart_persistence")):
                for split, sample in (("test", result), ("test_daylight", result[result.daylight]),
                                      ("test_ghi_ramp_100", result[result.ghi_ramp_100])):
                    scores = metrics(sample.actual.to_numpy(), sample[column].to_numpy())
                    reference = base_rmse if split == "test" else metrics(
                        sample.actual.to_numpy(), sample.persistence.to_numpy())["rmse"]
                    comparison.append({**common, "model": name, "split": split, **scores,
                                       "skill_vs_persistence": 1 - scores["rmse"] / reference})
            if variable == "ghi_wm2":
                daily = result[result.valid_utc.dt.date == result.valid_utc.iloc[0].date()]
                x_hours = daily.valid_utc.dt.hour + daily.valid_utc.dt.minute / 60
                plot(reports / "figures" / f"folsom_ghi_{horizon}min.png", f"GHI {horizon}-minute nowcast",
                     "UTC hour", "Irradiance (W/m²)", x_hours,
                     {"Observed": daily.actual, "ML": daily.ml, "Persistence": daily.persistence}, line=True)
    pd.DataFrame(intervals).to_csv(reports / "forecast_interval_metrics.csv", index=False)
    pd.DataFrame(comparison).to_csv(reports / "forecast_metrics.csv", index=False)
    pd.concat(matrices, ignore_index=True).to_csv(reports / "forecast_predictions.csv.gz", index=False)

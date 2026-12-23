"""Held-out Folsom policy replay with independent PVWatts energy accounting."""
from dataclasses import dataclass, replace
from datetime import timedelta
from time import perf_counter
import json

import numpy as np
import pandas as pd

from .data.loaders import IRRADIANCE
from .data.radar import NoRadar
from .eda import read_table
from .forecasting import CLOCK, features, minute_grid
from .models import load_model, predict
from .optimizer import Motor, Policy, choose
from .plots import plot
from .power import predict_pu
from .simulation import Geometry, require_pvlib, sweep
from .splitting import split_labels
from .uncertainty import PairedEnergyCalibration

METHODS = ("fixed", "astronomical", "physics_persistence", "ml_current_max",
           "ml_current_net", "ml_forecast_net", "ml_forecast_robust")


@dataclass
class Case:
    time: pd.Timestamp
    ghi: float
    ghi_change: float
    hours: np.ndarray
    physics_persistence: np.ndarray
    ml_current: np.ndarray
    ml_forecast: np.ndarray
    astronomical_angle: float
    realized_gross_wh: np.ndarray
    preparation_ms: float = 0.0
    forecast_fallback: bool = False


def replay(cases, geometry, motor, policy, calibration, methods=METHODS):
    """Evaluate policies over common indexed angle grids and non-overlapping windows."""
    angles = geometry.candidates(0.)
    if 0. not in geometry.candidates():
        raise ValueError("Replay geometry must include the fixed and starting angle of zero")
    rows, example = [], None
    for method in methods:
        current, last_move, due = 0., None, None
        for case in cases:
            started = perf_counter()
            evaluated = method != "fixed" and (due is None or case.time >= due)
            previous = current
            reason = "scheduled_hold" if method != "fixed" else "fixed"
            decision_log = {}
            if evaluated:
                model_values = {
                    "physics_persistence": case.physics_persistence,
                    "ml_current_max": case.ml_current,
                    "ml_current_net": case.ml_current,
                    "ml_forecast_net": case.ml_forecast,
                    "ml_forecast_robust": case.ml_forecast,
                }
                if method == "astronomical":
                    power = np.zeros((len(case.hours), len(angles)))
                    power[:, np.abs(angles - case.astronomical_angle).argmin()] = 100.
                else:
                    power = model_values[method]
                ignore_motor = method in {"astronomical", "ml_current_max"}
                robust = method == "ml_forecast_robust"
                bound = calibration.penalty(case.ghi) if robust and not case.forecast_fallback else None
                decision = choose(issued_at=case.time, observation_time=case.time, ghi=case.ghi,
                                  ghi_change=case.ghi_change, current=current, last_move=last_move,
                                  geometry=geometry, motor=Motor(0., 0.) if ignore_motor else motor,
                                  policy=replace(policy, min_gain_wh=0.) if ignore_motor else policy,
                                  hours=case.hours, power=power, penalty_wh=bound if robust else 0.,
                                  require_uncertainty=robust)
                decision_log = {k: v for k, v in decision.summary().items()
                                if k.startswith(("stay_", "selected_"))}
                current, reason = decision.recommended_deg, decision.reason
                if decision.move:
                    last_move = case.time
                if robust:
                    due = case.time + timedelta(minutes=decision.reevaluate_minutes)
                    if example is None and not decision.candidates.empty and case.ghi >= policy.low_light_wm2:
                        example = decision.candidates
            travel = abs(current - previous)
            index = np.flatnonzero(angles == current).item()
            stay = np.flatnonzero(angles == previous).item()
            gross = case.realized_gross_wh[index]
            cost = motor.energy(travel)
            rows.append(dict(policy=method, timestamp_utc=case.time, angle_deg=current,
                             previous_deg=previous, evaluated=evaluated, reason=reason,
                             move=bool(travel), travel_deg=travel, gross_wh=gross, motor_wh=cost,
                             net_wh=gross - cost,
                             unnecessary=bool(travel and gross - cost <= case.realized_gross_wh[stay]),
                             controller_ms=(perf_counter() - started) * 1000,
                             preparation_ms=case.preparation_ms, forecast_fallback=case.forecast_fallback,
                             radar_available=NoRadar().latest(case.time).available, **decision_log))
    return pd.DataFrame(rows), example


def calibrate(cases, min_light, coverage):
    errors, irradiance = [], []
    for case in cases:
        if case.ghi < min_light or case.forecast_fallback:
            continue
        error = case.hours @ case.ml_forecast - case.realized_gross_wh
        # Worst overestimated pairwise gain over the common grid, including every potential stay angle.
        errors.append(float(np.ptp(error)))
        irradiance.append(case.ghi)
    return PairedEnergyCalibration.fit(errors, irradiance, coverage)


def prepare_cases(grid, blocks, desired_block, forecast_models, power_model, settings, max_days):
    """Separate observed future outcomes from the causal arrays passed to policies."""
    pvlib = require_pvlib()
    horizons = np.asarray(sorted(settings["horizons_minutes"]))
    if horizons.tolist() != [5, 10, 15]:
        raise ValueError("Replay currently requires exactly the 5, 10 and 15 minute forecast horizons")
    hours = np.diff(np.r_[0, horizons]) / 60
    geometry = Geometry(**settings["geometry"])
    panel = settings["simulation_panel"]
    assumptions = settings["replay_site"]
    angles = geometry.candidates()
    block = grid.loc[blocks.eq(desired_block)]
    days = block.index.normalize().unique()
    if max_days and max_days < len(days):
        days = days[np.linspace(0, len(days) - 1, max_days, dtype=int)]
    forecast_features = features(grid)
    values = grid[IRRADIANCE].to_numpy()
    allowed_times = block.index[(block.index.minute % 15 == 0) & block.index.normalize().isin(days)]
    positions = grid.index.get_indexer(allowed_times)
    points = np.arange(1, horizons[-1] + 1)
    forecast_started = perf_counter()
    issue_features = forecast_features.iloc[positions]
    forecast_valid = np.isfinite(issue_features.to_numpy()).all(axis=1)
    forecasts = np.full((len(positions), len(horizons), len(IRRADIANCE)), np.nan)
    if forecast_valid.any():
        for j, h in enumerate(horizons):
            for k, component in enumerate(IRRADIANCE):
                model, metadata = forecast_models[h, component]
                sample = issue_features.loc[forecast_valid, metadata["features"]]
                forecasts[forecast_valid, j, k] = predict(model, sample.to_numpy())
    cases = []
    batch_ms_per_issue = (perf_counter() - forecast_started) * 1000 / max(1, len(positions))
    for row, i in enumerate(positions):
        if i == 0 or i + horizons[-1] >= len(grid) or blocks.iloc[i + horizons[-1]] != desired_block:
            continue
        observed = values[i]
        actual = values[i + points]
        if not np.isfinite(observed).all() or not np.isfinite(actual).all():
            continue
        started = perf_counter()
        predict_at = grid.index[i + horizons]
        fallback = not forecast_valid[row]
        persistence = np.tile(observed, (len(horizons), 1))
        estimates = persistence if fallback else forecasts[row]
        causal = pd.DataFrame(np.vstack([persistence, estimates]), columns=IRRADIANCE)
        # One batch with two independent weather trajectories to keep the timestamps unique per simulation.
        base, forecast = (sweep(
            causal.iloc[start:start + len(horizons)].assign(timestamp_utc=predict_at, interval_minutes=0.,
                                                            **assumptions),
            geometry, panel) for start in (0, len(horizons)))
        position = pvlib.solarposition.get_solarposition(
            pd.DatetimeIndex([grid.index[i]]), assumptions["latitude_deg"], assumptions["longitude_deg"],
            altitude=assumptions["elevation_m"])
        # pvlib azimuth geometry with isolated tracker and no backtracking.
        astronomy = pvlib.tracking.singleaxis(
            position.apparent_zenith, position.azimuth, axis_tilt=geometry.axis_tilt_deg,
            axis_azimuth=geometry.axis_azimuth_deg, max_angle=90, backtrack=False)
        target = astronomy.tracker_theta.iloc[0] * geometry.sign
        target = float(np.clip(target, geometry.min_deg, geometry.max_deg)) if np.isfinite(target) else 0.
        physics_power = base.power_w.to_numpy().reshape(-1, len(angles))
        current_sweep = sweep(pd.DataFrame([observed], columns=IRRADIANCE).assign(
            timestamp_utc=grid.index[i], interval_minutes=0., **assumptions), geometry, panel)
        ml_current = np.repeat(predict_pu(current_sweep, power_model)[None, :], len(horizons), axis=0)
        ml_forecast = predict_pu(forecast, power_model).reshape(-1, len(angles))
        prep_ms = (perf_counter() - started) * 1000 + batch_ms_per_issue
        realized = sweep(pd.DataFrame(actual, columns=IRRADIANCE).assign(
            timestamp_utc=grid.index[i + points], interval_minutes=0., **assumptions), geometry, panel)
        realized_wh = realized.power_w.to_numpy().reshape(-1, len(angles)).sum(axis=0) / 60
        change = float(observed[0] - values[i - 5, 0]) if i >= 5 else 0.
        cases.append(Case(grid.index[i], float(observed[0]), change, hours, physics_power,
                          ml_current * panel["rated_power_w"], ml_forecast * panel["rated_power_w"],
                          target, realized_wh, prep_ms, fallback))
    return cases


def run(artifacts, reports, settings):
    require_pvlib()
    models = artifacts / "models"
    power_model, metadata = load_model(models / "power_open_meteo.json")
    if metadata["geometry"] != settings["geometry"] or metadata["panel"] != settings["simulation_panel"]:
        raise ValueError("Regenerate sweeps and retrain power after changing geometry or panel parameters")
    # Small candidate batches avoid thread-launch overhead while preserving the fitted trees.
    if hasattr(power_model, "n_jobs"):
        power_model.n_jobs = 1
    forecast_models = {(h, key): load_model(models / f"folsom_{key}_{h}.json")
                       for h in settings["horizons_minutes"] for key in IRRADIANCE}
    raw = read_table(artifacts / "processed" / "folsom.csv.gz", IRRADIANCE, CLOCK)
    groups = raw[CLOCK].dt.floor("D")
    labels = split_labels(groups, settings["split_fractions"])
    grid = minute_grid(raw)
    blocks = pd.Series(labels.to_numpy(), index=raw[CLOCK]).reindex(grid.index)
    days = settings.get("replay_day_cap")
    validation = prepare_cases(grid, blocks, "calibration", forecast_models, power_model, settings, days)
    testing = prepare_cases(grid, blocks, "test", forecast_models, power_model, settings, days)
    if not testing:
        raise ValueError("Replay has no eligible held-out windows")
    geometry, motor, policy = Geometry(**settings["geometry"]), Motor(**settings["motor"]), Policy(**settings["policy"])
    calibration = calibrate(validation, policy.low_light_wm2, settings["energy_coverage"])
    metrics = []
    base_logs = None
    for multiplier in (0.5, 1., 2.):
        priced = Motor(motor.wh_per_degree * multiplier, motor.startup_wh * multiplier)
        logs, candidate = replay(testing, geometry, priced, policy, calibration)
        if multiplier == 1.:
            base_logs = logs
            if candidate is not None:
                candidate.to_csv(reports / "candidate_scores.csv")
                plot(reports / "figures" / "candidate_energy.png", "Example candidate energy", "Rotation (deg)",
                     "Energy (Wh)", candidate.index,
                     {"Gross": candidate.gross_wh, "Net": candidate.net_wh}, line=True)
                plot(reports / "figures" / "candidate_power.png", "Example candidate power", "Rotation (deg)",
                     "Mean forecast power (W)", candidate.index, {"Power": candidate.mean_power_w}, line=True)
        summary = logs.groupby("policy").agg(
            gross_wh=("gross_wh", "sum"), motor_wh=("motor_wh", "sum"), net_wh=("net_wh", "sum"),
            moves=("move", "sum"), travel_deg=("travel_deg", "sum"), unnecessary_moves=("unnecessary", "sum"),
            controller_ms=("controller_ms", "mean"), preparation_ms=("preparation_ms", "mean"))
        comparison = summary.net_wh.loc["astronomical"]
        summary["delta_vs_astronomical_wh"] = summary.net_wh - comparison
        summary["pct_vs_astronomical"] = 100 * (summary.net_wh / comparison - 1) if comparison > 0 else np.nan
        metrics.append(summary.assign(motor_multiplier=multiplier))
    pd.concat(metrics).to_csv(reports / "replay_metrics.csv")
    base_logs.to_csv(reports / "replay_decisions.csv.gz", index=False)
    daily = base_logs.assign(day=base_logs.timestamp_utc.dt.floor("D")).groupby(["day", "policy"])
    daily[["gross_wh", "motor_wh", "net_wh", "move", "travel_deg"]].sum().to_csv(reports / "replay_daily.csv")
    for subset in (["fixed", "astronomical", "physics_persistence"], ["ml_forecast_net", "ml_forecast_robust"]):
        selected = base_logs.loc[base_logs.policy.isin(subset)].copy()
        for metric, unit in (("net_wh", "Energy (Wh)"), ("gross_wh", "Energy (Wh)"), ("angle_deg", "Rotation (deg)")):
            if metric.endswith("_wh"):
                selected[metric] = selected.groupby("policy")[metric].cumsum()
            chart = selected.pivot(index="timestamp_utc", columns="policy", values=metric)
            x = (chart.index - chart.index.min()).total_seconds() / 3600
            plot(reports / "figures" / f"replay_{subset[0]}_{metric}.png", metric, "Elapsed hours", unit,
                 x, {name: chart[name] for name in chart}, line=True)
    sensitivity = pd.concat([
        replay(testing, geometry, motor, replace(policy, min_gain_wh=policy.min_gain_wh * multiplier),
               calibration, ("ml_forecast_net", "ml_forecast_robust"))[0].assign(
                   scenario=f"move_margin_x{multiplier:g}") for multiplier in (.5, 2.)
    ] + [
        replay([replace(case, ml_forecast=np.maximum(case.ml_forecast * multiplier, 0)) for case in testing],
               geometry, motor, policy, calibration, ("ml_forecast_net",))[0].assign(
                   scenario=f"forecast_power_x{multiplier:g}") for multiplier in (.8, 1.2)
    ])
    sensitivity.groupby(["scenario", "policy"])[["gross_wh", "motor_wh", "net_wh", "move"]].sum().to_csv(
        reports / "replay_sensitivity.csv")
    totals = daily.net_wh.sum().unstack("policy")
    totals.subtract(totals.astronomical, axis=0).to_csv(reports / "replay_paired_daily.csv")
    eligible = [c for c in testing if calibration.penalty(c.ghi) is not None and not c.forecast_fallback]
    coverage = float(np.mean([np.ptp(c.hours @ c.ml_forecast - c.realized_gross_wh)
                              <= calibration.penalty(c.ghi) for c in eligible])) if eligible else None
    (reports / "replay_manifest.json").write_text(json.dumps({
        "evaluation": "Simulated tracker driven by held-out Folsom irradiance",
        "windows": len(testing), "calibration_windows": len(validation), "hours_evaluated": len(testing) / 4,
        "first_issue": str(testing[0].time), "last_issue": str(testing[-1].time),
        "calibration": vars(calibration), "paired_test_coverage": coverage, "paired_test_cases": len(eligible),
        "site_and_assumed_weather": settings["replay_site"],
    }, indent=2))

"""Fit and invoke the simulator's angle-dependent power surrogate."""
import numpy as np
import pandas as pd

from .models import candidates, load_model, metrics, predict, save_model
from .splitting import split_labels
from .uncertainty import interval_summary, upper_order_statistic

FEATURES = ["poa_wm2", "ambient_temp_c", "cell_temp_c", "cos_aoi",
            "tracker_angle_deg", "solar_zenith_deg", "ghi_wm2", "dni_wm2", "dhi_wm2"]


def predict_pu(sweep, model):
    raw = predict(model, sweep[FEATURES].to_numpy())
    return raw * (sweep.solar_zenith_deg.to_numpy() < 90)


def fit(sweeps, settings):
    groups = pd.to_datetime(sweeps.timestamp_utc, utc=True).dt.floor("D")
    blocks = split_labels(groups, settings["split_fractions"])
    train, validation, calibration, test = (sweeps.loc[blocks.eq(block)]
                                             for block in ("train", "validation", "calibration", "test"))
    training = train[FEATURES].to_numpy()
    target = train.power_pu.to_numpy()
    best = None
    scores = []
    for name, model in candidates(training, target, settings):
        score = metrics(validation.power_pu.to_numpy(), predict_pu(validation, model))
        scores.append(dict(model=name, split="validation", **score))
        if best is None or score["rmse"] < best[0]:
            best = (score["rmse"], name, model)
    _, name, model = best
    predicted = predict_pu(test, model)
    ranked = test[["timestamp_utc", "tracker_angle_deg", "power_pu"]].assign(predicted_pu=predicted)
    by_time = ranked.groupby("timestamp_utc", sort=False)
    chosen = ranked.loc[by_time.predicted_pu.idxmax()]
    optimum = by_time.power_pu.max().reindex(chosen.timestamp_utc).to_numpy()
    actual = test.power_pu.to_numpy()
    result = dict(model=name, split="test", mean_angular_regret_pu=float(
        (optimum - chosen.power_pu.to_numpy()).mean()), **metrics(actual, predicted))
    coverage = settings.get("power_interval_coverage", .90)
    # One score per sweep because candidate angles share weather and are correlated.
    residuals = calibration.assign(error=np.abs(calibration.power_pu.to_numpy() -
                                          predict_pu(calibration, model)))
    radius = upper_order_statistic(residuals.groupby("timestamp_utc").error.max(), coverage)
    if radius is not None:
        interval = interval_summary(actual, predicted, radius)
        result.update(interval_radius_pu=radius, marginal_interval_coverage=interval["coverage"],
                      mean_interval_width_pu=interval["mean_width"], nominal_coverage=coverage)
    scores.append(result)
    # The physics reference is the label generator; these are identity checks, not independent validation.
    scores.append(dict(model="pvwatts_label_reference", split="test",
                       mean_angular_regret_pu=0., **metrics(actual, actual)))
    return name, model, scores, ranked


def run(artifacts, reports, settings):
    path = artifacts / "sweeps" / "open_meteo.csv.gz"
    if not path.exists():
        raise FileNotFoundError("Run simulate to generate the Open-Meteo sweep before training power.")
    data = pd.read_csv(path, usecols=[*FEATURES, "timestamp_utc", "power_pu"],
                       dtype=dict.fromkeys([*FEATURES, "power_pu"], "float32"))
    cap = settings.get("power_sweep_timestamp_stride", 3)
    if type(cap) is not int or cap < 1:
        raise ValueError("power_sweep_timestamp_stride must be a positive integer")
    retained = data.timestamp_utc.drop_duplicates().iloc[::cap]
    data = data.loc[data.timestamp_utc.isin(retained)].reset_index(drop=True)
    name, model, scores, ranked = fit(data, settings)
    if hasattr(model, "feature_importances_"):
        pd.DataFrame({"feature": FEATURES, "gain_or_impurity_importance": model.feature_importances_}).to_csv(
            reports / "power_feature_importance.csv", index=False)
    else:
        pd.DataFrame({"feature": FEATURES, "standardized_coefficient": model.coefficients}).to_csv(
            reports / "power_feature_importance.csv", index=False)
    model_path = artifacts / "models" / "power_open_meteo.json"
    save_model(model_path, model, {"candidate": name, "dataset": "open_meteo", "features": FEATURES,
                                  "target": "power_pu", "simulated": True,
                                  "geometry": settings["geometry"], "panel": settings["simulation_panel"]})
    loaded, _ = load_model(model_path)
    predict_pu(data.head(1), loaded)
    pd.DataFrame(scores).to_csv(reports / "power_metrics.csv", index=False)
    ranked.to_csv(reports / "power_test_predictions.csv.gz", index=False)

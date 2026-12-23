"""Fit measured power models with source-specific feature and target contracts."""
import pandas as pd

from .eda import read_table
from .models import candidates, load_model, metrics, predict, save_model
from .plots import plot
from .splitting import split_labels


def run(processed, artifacts, reports, settings):
    comparisons = []
    for dataset in ("kaggle_1", "kaggle_2", "orientation"):
        path = processed / f"{dataset}.csv.gz"
        if not path.exists():
            continue
        if dataset == "orientation":
            clock = "ordinal_hour"
            base = ["radiation_wm2", "ambient_temp_c"]
            variants = {"weather": base, "angle": [*base, "cos_aoi"],
                        "angle_and_tilt": [*base, "cos_aoi", "surface_tilt_deg"]}
            group_column = "day_of_year"
        else:
            clock = "timestamp_local"
            base = ["irradiation_native", "ambient_temp_c"]
            variants = {"ambient": base, "module": [*base, "panel_temp_c"]}
            group_column = clock
        fields = [*list(variants.values())[-1], "power_native", "quality_flag", group_column]
        frame = read_table(path, fields, clock)
        groups = frame[group_column] if dataset == "orientation" else frame[clock].dt.floor("D")
        frame["split"] = split_labels(groups, settings["split_fractions"])
        for variant, features in variants.items():
            data = frame.loc[frame.quality_flag.eq("ok")].dropna(subset=[*features, "power_native"])
            x = data[features].to_numpy()
            y = data.power_native.to_numpy()
            train, validation, test = (data.split.eq(block).to_numpy() for block in ("train", "validation", "test"))
            best = None
            for name, model in candidates(x[train], y[train], settings):
                validation_metrics = metrics(y[validation], predict(model, x[validation]))
                score = validation_metrics["rmse"]
                row = {"dataset": dataset, "variant": variant, "model": name, "split": "validation",
                       "target_units": "native", **validation_metrics}
                comparisons.append(row)
                if best is None or score < best[0]:
                    best = (score, name, model)
            _, name, model = best
            model_path = artifacts / "models" / f"{dataset}_{variant}.json"
            save_model(model_path, model, {"dataset": dataset, "features": features, "target": "power_native",
                                            "candidate": name, "target_units": "native",
                                            "module_temperature_measured": variant == "module"})
            loaded, _ = load_model(model_path)
            predicted = predict(loaded, x[test])
            comparisons.append({"dataset": dataset, "variant": variant, "model": name, "split": "test",
                                "target_units": "native", **metrics(y[test], predicted)})
            results = pd.DataFrame({"time": data.loc[test, clock], "actual": y[test], "predicted": predicted})
            results.to_csv(reports / f"{dataset}_{variant}_predictions.csv", index=False)
            plotted = results.iloc[::max(1, len(results) // 2500)]
            plot(reports / "figures" / f"{dataset}_{variant}_predictions.png",
                 f"{dataset} {variant} held-out output", "Observed output (native units)",
                 "Predicted output (native units)", plotted.actual, {name: plotted.predicted})
    pd.DataFrame(comparisons).to_csv(reports / "measured_metrics.csv", index=False)

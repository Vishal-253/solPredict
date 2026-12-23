"""Regression fitting and evaluation shared by the measured and forecast models."""
from dataclasses import dataclass
import importlib.util
import json

import numpy as np


@dataclass
class Ridge:
    mean: np.ndarray
    scale: np.ndarray
    intercept: float
    coefficients: np.ndarray

    @classmethod
    def fit(cls, x, y, alpha):
        mean = x.mean(axis=0)
        scale = x.std(axis=0)
        scale[scale == 0] = 1
        z = (x - mean) / scale
        center = y.mean()
        if alpha:
            weights = np.linalg.solve(z.T @ z + alpha * np.eye(z.shape[1]), z.T @ (y - center))
        else:
            weights = np.linalg.lstsq(z, y - center, rcond=None)[0]
        return cls(mean, scale, float(center), weights)

    def predict(self, x):
        return (x - self.mean) / self.scale @ self.coefficients + self.intercept


def predict(model, x):
    return np.maximum(model.predict(x), 0)


def candidates(train_x, train_y, settings):
    for alpha in settings["ridge_alpha"]:
        yield f"ridge_{alpha:g}", Ridge.fit(train_x, train_y, alpha)
    if importlib.util.find_spec("sklearn") is not None:
        from sklearn.ensemble import RandomForestRegressor

        model = RandomForestRegressor(n_estimators=40, max_depth=12, min_samples_leaf=6,
                                      n_jobs=2, random_state=settings["seed"])
        yield "random_forest", model.fit(train_x, train_y)
    if importlib.util.find_spec("xgboost") is not None:
        from xgboost import XGBRegressor

        model = XGBRegressor(n_estimators=120, max_depth=5, learning_rate=.08, n_jobs=2,
                            random_state=settings["seed"], tree_method="hist")
        yield "xgboost", model.fit(train_x, train_y)


def metrics(actual, predicted):
    error = predicted - actual
    rmse = float(np.sqrt(np.mean(error**2)))
    variance = np.var(actual)
    mean = float(np.mean(np.abs(actual)))
    return {"samples": len(actual), "mae": float(np.abs(error).mean()), "rmse": rmse,
            "r2": float(1 - rmse**2 / variance) if variance else None,
            "bias": float(error.mean()), "relative_mae": float(np.abs(error).mean() / mean) if mean else None,
            "max_absolute_error": float(np.max(np.abs(error)))}


def save_model(path, model, metadata):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(model, Ridge):
        parameters = {name: np.asarray(values).tolist() for name, values in vars(model).items()}
        metadata = {**metadata, "format": "ridge_json", "parameters": parameters}
    else:
        import joblib

        joblib.dump(model, path.with_suffix(".joblib"))
        metadata = {**metadata, "format": "joblib"}
    path.write_text(json.dumps(metadata, indent=2))


def load_model(path):
    metadata = json.loads(path.read_text())
    if metadata["format"] == "ridge_json":
        values = metadata["parameters"]
        model = Ridge(*(np.asarray(values[key]) for key in ("mean", "scale", "intercept", "coefficients")))
    elif metadata["format"] == "joblib":
        import joblib

        model = joblib.load(path.with_suffix(".joblib"))
    else:
        raise ValueError(f"Unknown model format: {metadata['format']}")
    return model, metadata

"""Bounded, fingerprint-cached read-only adapter for report JSON and CSV artifacts."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pandas as pd

from ..errors import ApiError
from ..settings import Settings
from .fs_utils import file_fingerprint


class ReportsAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._json_cache: dict[str, tuple[str, Any]] = {}
        self._df_cache: dict[str, tuple[str, pd.DataFrame]] = {}
        self._forecast_slice_cache: dict[tuple[str, int], tuple[str, pd.DataFrame]] = {}

    def _safe_report_path(self, filename: str) -> Path:
        try:
            path = self.settings.resolve_safe(self.settings.reports_dir, filename)
        except ValueError as exc:
            raise ApiError(404, "invalid_resource", "Requested report resource is not permitted") from exc
        if not path.is_file():
            raise ApiError(503, "missing_artifact", f"Required report artifact '{filename}' is unavailable")
        return path

    def has_file(self, filename: str) -> bool:
        try:
            path = self.settings.resolve_safe(self.settings.reports_dir, filename)
            return path.is_file()
        except ValueError:
            return False

    def fingerprint(self, filename: str) -> str:
        path = self._safe_report_path(filename)
        return file_fingerprint(path)

    def read_json(self, filename: str) -> Any:
        path = self._safe_report_path(filename)
        fp = file_fingerprint(path)
        with self._lock:
            cached = self._json_cache.get(filename)
            if cached and cached[0] == fp:
                return cached[1]
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ApiError(503, "corrupt_artifact", f"Report artifact '{filename}' could not be parsed") from exc
        with self._lock:
            self._json_cache[filename] = (fp, data)
        return data

    def read_csv(self, filename: str, parse_utc_cols: tuple[str, ...] = ()) -> pd.DataFrame:
        path = self._safe_report_path(filename)
        fp = file_fingerprint(path)
        with self._lock:
            cached = self._df_cache.get(filename)
            if cached and cached[0] == fp:
                return cached[1]
        try:
            df = pd.read_csv(path)
            for col in parse_utc_cols:
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], utc=True)
        except Exception as exc:
            raise ApiError(503, "corrupt_artifact", f"Report table '{filename}' could not be read") from exc
        with self._lock:
            self._df_cache[filename] = (fp, df)
        return df

    def read_forecast_predictions(self, target: str, horizon_minutes: int) -> tuple[pd.DataFrame, str]:
        """Load and cache one (target, horizon_minutes) slice of forecast_predictions.csv.gz."""
        filename = "forecast_predictions.csv.gz"
        path = self._safe_report_path(filename)
        fp = file_fingerprint(path)
        key = (target, horizon_minutes)
        with self._lock:
            cached = self._forecast_slice_cache.get(key)
            if cached and cached[0] == fp:
                return cached[1], fp
        try:
            chunks: list[pd.DataFrame] = []
            for chunk in pd.read_csv(path, chunksize=200_000):
                mask = (chunk["target"] == target) & (chunk["horizon_minutes"] == horizon_minutes)
                if mask.any():
                    chunks.append(chunk.loc[mask].copy())
            if chunks:
                df = pd.concat(chunks, ignore_index=True)
                df["issued_utc"] = pd.to_datetime(df["issued_utc"], utc=True)
                df["valid_utc"] = pd.to_datetime(df["valid_utc"], utc=True)
                df = df.sort_values(["valid_utc", "issued_utc"], kind="mergesort").reset_index(drop=True)
            else:
                df = pd.DataFrame(
                    columns=[
                        "issued_utc",
                        "valid_utc",
                        "actual",
                        "ml",
                        "persistence",
                        "smart_persistence",
                        "target",
                        "horizon_minutes",
                        "daylight",
                        "ghi_ramp_100",
                    ]
                )
        except Exception as exc:
            raise ApiError(503, "corrupt_artifact", "Forecast predictions table could not be read") from exc
        with self._lock:
            self._forecast_slice_cache[key] = (fp, df)
        return df, fp

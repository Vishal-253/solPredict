"""Read-only adapter for prepared datasets with bounded queries and binary-search slicing."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..catalog import DATASET_SPECS
from ..errors import ApiError
from ..settings import Settings
from .fs_utils import file_fingerprint


class DatasetsAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[str, pd.DataFrame]] = {}
        self._ts_ns_cache: dict[str, tuple[str, np.ndarray]] = {}

    def _safe_dataset_path(self, dataset_id: str) -> Path:
        spec = DATASET_SPECS.get(dataset_id)
        if spec is None:
            raise ApiError(404, "unknown_dataset", f"Unknown dataset '{dataset_id}'")
        try:
            path = self.settings.resolve_safe(self.settings.processed_dir, spec.processed_file)
        except ValueError as exc:
            raise ApiError(404, "invalid_resource", "Dataset resource is not permitted") from exc
        if not path.is_file():
            raise ApiError(503, "missing_artifact", f"Prepared dataset '{dataset_id}' is unavailable")
        return path

    def has_dataset(self, dataset_id: str) -> bool:
        try:
            spec = DATASET_SPECS.get(dataset_id)
            if spec is None:
                return False
            path = self.settings.resolve_safe(self.settings.processed_dir, spec.processed_file)
            return path.is_file()
        except ValueError:
            return False

    def fingerprint(self, dataset_id: str) -> str:
        return file_fingerprint(self._safe_dataset_path(dataset_id))

    def load(self, dataset_id: str) -> tuple[pd.DataFrame, str]:
        path = self._safe_dataset_path(dataset_id)
        fp = file_fingerprint(path)
        with self._lock:
            cached = self._cache.get(dataset_id)
            if cached and cached[0] == fp:
                return cached[1], fp
        try:
            if dataset_id == "folsom":
                df = pd.read_csv(
                    path,
                    dtype={
                        "ghi_wm2": "float32",
                        "dni_wm2": "float32",
                        "dhi_wm2": "float32",
                        "quality_flag": "category",
                        "site_id": "category",
                        "dataset_id": "category",
                        "source": "category",
                        "observation_kind": "category",
                    },
                )
                df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
                df = df.sort_values("timestamp_utc", kind="mergesort").reset_index(drop=True)
            elif dataset_id == "open_meteo":
                df = pd.read_csv(path)
                df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
                df = df.sort_values("timestamp_utc", kind="mergesort").reset_index(drop=True)
            elif dataset_id in ("kaggle_1", "kaggle_2"):
                df = pd.read_csv(path)
                df["timestamp_local"] = df["timestamp_local"].astype(str)
                df = df.sort_values(["timestamp_local", "inverter_id"], kind="mergesort").reset_index(drop=True)
            elif dataset_id == "orientation":
                df = pd.read_csv(path)
                df = df.sort_values(["ordinal_hour", "panel_id"], kind="mergesort").reset_index(drop=True)
            else:
                raise ApiError(404, "unknown_dataset", f"Unknown dataset '{dataset_id}'")
        except ApiError:
            raise
        except Exception as exc:
            raise ApiError(503, "corrupt_artifact", f"Prepared dataset '{dataset_id}' could not be read") from exc
        with self._lock:
            self._cache[dataset_id] = (fp, df)
            if dataset_id in ("folsom", "open_meteo"):
                self._ts_ns_cache[dataset_id] = (fp, df["timestamp_utc"].astype("int64").to_numpy())
        return df, fp

    def _get_ts_ns(self, dataset_id: str) -> tuple[pd.DataFrame, np.ndarray, str]:
        df, fp = self.load(dataset_id)
        with self._lock:
            cached = self._ts_ns_cache.get(dataset_id)
            if cached and cached[0] == fp:
                return df, cached[1], fp
            ts_ns = df["timestamp_utc"].astype("int64").to_numpy()
            self._ts_ns_cache[dataset_id] = (fp, ts_ns)
            return df, ts_ns, fp

    def slice_utc(
        self,
        dataset_id: str,
        start: pd.Timestamp | None,
        end: pd.Timestamp | None,
    ) -> tuple[pd.DataFrame, str]:
        df, ts_ns, fp = self._get_ts_ns(dataset_id)
        lo = 0
        hi = len(df)
        if start is not None:
            start_ns = int(start.tz_convert("UTC").as_unit("ns").value)
            lo = int(np.searchsorted(ts_ns, start_ns, side="left"))
        if end is not None:
            end_ns = int(end.tz_convert("UTC").as_unit("ns").value)
            hi = int(np.searchsorted(ts_ns, end_ns, side="left"))
        if hi < lo:
            hi = lo
        return df.iloc[lo:hi], fp

    def folsom_history_until(self, issued_at: pd.Timestamp, count: int = 16) -> pd.DataFrame:
        """Return up to `count` Folsom observations at or before `issued_at`, never future."""
        df, ts_ns, _ = self._get_ts_ns("folsom")
        target_ns = int(issued_at.tz_convert("UTC").as_unit("ns").value)
        idx = int(np.searchsorted(ts_ns, target_ns, side="right"))
        start = max(0, idx - count)
        subset = df.iloc[start:idx].copy()
        for col in ("ghi_wm2", "dni_wm2", "dhi_wm2"):
            subset[col] = subset[col].astype("float64")
        return subset

    def dataset_bounds(self, dataset_id: str) -> dict[str, Any]:
        df, _ = self.load(dataset_id)
        spec = DATASET_SPECS[dataset_id]
        if spec.time_basis == "utc":
            return {
                "start": df["timestamp_utc"].iloc[0].isoformat() if len(df) else None,
                "end": df["timestamp_utc"].iloc[-1].isoformat() if len(df) else None,
                "rows": len(df),
            }
        if spec.time_basis == "local_unresolved":
            return {
                "start": str(df["timestamp_local"].iloc[0]) if len(df) else None,
                "end": str(df["timestamp_local"].iloc[-1]) if len(df) else None,
                "rows": len(df),
            }
        return {
            "start": str(int(df["ordinal_hour"].iloc[0])) if len(df) else None,
            "end": str(int(df["ordinal_hour"].iloc[-1])) if len(df) else None,
            "rows": len(df),
        }

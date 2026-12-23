"""Trusted repository-only model metadata and binary cache adapter."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from ..catalog import ALL_MODEL_IDS
from ..errors import ApiError
from ..settings import Settings
from .fs_utils import file_fingerprint


class ModelsAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._meta_cache: dict[str, tuple[str, dict[str, Any]]] = {}
        self._model_cache: dict[str, tuple[str, Any, dict[str, Any]]] = {}

    def _model_json_path(self, model_id: str) -> Path:
        if model_id not in ALL_MODEL_IDS:
            raise ApiError(404, "unknown_model", f"Unknown model '{model_id}'")
        try:
            path = self.settings.resolve_safe(self.settings.models_dir, f"{model_id}.json")
        except ValueError as exc:
            raise ApiError(404, "invalid_resource", "Model resource is not permitted") from exc
        if not path.is_file():
            raise ApiError(503, "missing_artifact", f"Model metadata '{model_id}' is unavailable")
        return path

    def has_model(self, model_id: str) -> bool:
        if model_id not in ALL_MODEL_IDS:
            return False
        try:
            path = self.settings.resolve_safe(self.settings.models_dir, f"{model_id}.json")
            if not path.is_file():
                return False
            meta = json.loads(path.read_text(encoding="utf-8"))
            if meta.get("format") == "joblib":
                return path.with_suffix(".joblib").is_file()
            return meta.get("format") == "ridge_json"
        except Exception:
            return False

    def load_metadata(self, model_id: str) -> dict[str, Any]:
        path = self._model_json_path(model_id)
        fp = file_fingerprint(path)
        with self._lock:
            cached = self._meta_cache.get(model_id)
            if cached and cached[0] == fp:
                return cached[1]
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ApiError(503, "corrupt_artifact", f"Model metadata '{model_id}' could not be parsed") from exc
        if not isinstance(meta, dict) or "features" not in meta or "format" not in meta:
            raise ApiError(503, "incompatible_artifact", f"Model metadata '{model_id}' is incompatible")
        with self._lock:
            self._meta_cache[model_id] = (fp, meta)
        return meta

    def get_model(self, model_id: str) -> tuple[Any, dict[str, Any]]:
        path = self._model_json_path(model_id)
        fp = file_fingerprint(path)
        sidecar = path.with_suffix(".joblib")
        if sidecar.is_file():
            fp = f"{fp}|{file_fingerprint(sidecar)}"
        with self._lock:
            cached = self._model_cache.get(model_id)
            if cached and cached[0] == fp:
                return cached[1], cached[2]
        try:
            from solar_ml.models import load_model

            model, meta = load_model(path)
        except FileNotFoundError as exc:
            raise ApiError(503, "missing_artifact", f"Model binary for '{model_id}' is unavailable") from exc
        except Exception as exc:
            raise ApiError(503, "incompatible_artifact", f"Model '{model_id}' could not be loaded") from exc
        with self._lock:
            self._model_cache[model_id] = (fp, model, meta)
        return model, meta

    def list_public_models(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for model_id in ALL_MODEL_IDS:
            if not self.has_model(model_id):
                # Still report if metadata exists, with available=False
                try:
                    meta = self.load_metadata(model_id)
                except ApiError:
                    continue
                available = False
            else:
                meta = self.load_metadata(model_id)
                available = True
            target = str(meta.get("target", ""))
            raw_units = meta.get("units") or meta.get("target_units")
            if raw_units:
                units = str(raw_units)
            elif target == "power_pu":
                units = "per_unit"
            elif target in ("ghi_wm2", "dni_wm2", "dhi_wm2"):
                units = "W/m²"
            else:
                units = "native"
            items.append(
                {
                    "id": model_id,
                    "dataset": str(meta.get("dataset", "")),
                    "candidate": str(meta.get("candidate", "")),
                    "target": target,
                    "format": str(meta.get("format", "")),
                    "features": [str(f) for f in meta.get("features", [])],
                    "units": units,
                    "train_rows": int(meta["train_rows"]) if meta.get("train_rows") is not None else None,
                    "train_start": str(meta["train_start"]) if meta.get("train_start") is not None else None,
                    "train_end": str(meta["train_end"]) if meta.get("train_end") is not None else None,
                    "available": available,
                }
            )
        return items

"""Structured API errors and strict JSON serialization (no NaN/Infinity)."""
from __future__ import annotations

import json
import math
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def sanitize_json_value(value: Any) -> Any:
    """Recursively convert non-finite floats and numpy/pandas scalars to JSON-safe values."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return {str(k): sanitize_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json_value(v) for v in value]
    # Handle numpy/pandas scalars lazily without importing numpy at module load
    type_name = type(value).__name__
    if hasattr(value, "item") and callable(value.item):
        try:
            return sanitize_json_value(value.item())
        except Exception:
            pass
    if type_name in ("NaTType", "NAType"):
        return None
    if hasattr(value, "isoformat") and callable(value.isoformat):
        return value.isoformat()
    return str(value)


class StrictJSONResponse(JSONResponse):
    """JSONResponse enforcing allow_nan=False so NaN/Infinity can never leak."""

    def render(self, content: Any) -> bytes:
        cleaned = sanitize_json_value(content)
        return json.dumps(
            cleaned,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")


def error_response(status_code: int, code: str, message: str, details: Any = None) -> StrictJSONResponse:
    payload: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        payload["error"]["details"] = sanitize_json_value(details)
    return StrictJSONResponse(status_code=status_code, content=payload)


async def api_error_handler(_request: Request, exc: ApiError) -> StrictJSONResponse:
    return error_response(exc.status_code, exc.code, exc.message, exc.details)

"""Cursor encoding, strict timestamp parsing, file fingerprinting, and Meta helpers."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from ..errors import ApiError
from ..schemas.common import Meta, OriginType, TimeBasisType

_TZ_SUFFIX_RE = re.compile(r"(Z|[+-]\d{2}:?\d{2})$", re.IGNORECASE)


def file_fingerprint(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def hash_filters(filters: dict[str, Any]) -> str:
    encoded = json.dumps(filters, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def encode_cursor(source: str, filters_hash: str, snapshot: str, offset: int, sort: str = "asc") -> str:
    payload = {
        "s": source,
        "f": filters_hash,
        "v": snapshot,
        "o": offset,
        "k": sort,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(
    token: str,
    expected_source: str,
    expected_filters_hash: str,
    expected_snapshot: str,
    expected_sort: str = "asc",
) -> int:
    try:
        padded = token + "=" * (-len(token) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise ApiError(422, "invalid_cursor", "Cursor token is malformed") from exc
    if not isinstance(payload, dict):
        raise ApiError(422, "invalid_cursor", "Cursor payload is invalid")
    if (
        payload.get("s") != expected_source
        or payload.get("f") != expected_filters_hash
        or payload.get("v") != expected_snapshot
        or payload.get("k") != expected_sort
    ):
        raise ApiError(422, "invalid_cursor", "Cursor does not match current query or snapshot")
    offset = payload.get("o")
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise ApiError(422, "invalid_cursor", "Cursor offset is invalid")
    return offset


def parse_utc_timestamp(raw: str, field_name: str = "timestamp_utc") -> pd.Timestamp:
    """Require offset-bearing ISO 8601 timestamp and normalize to UTC."""
    if not isinstance(raw, str) or not raw.strip():
        raise ApiError(422, "invalid_timestamp", f"{field_name} must be a non-empty ISO 8601 string with timezone")
    cleaned = raw.strip()
    if not _TZ_SUFFIX_RE.search(cleaned):
        raise ApiError(
            422,
            "timezone_required",
            f"{field_name} must include an explicit timezone offset (e.g. Z or +00:00)",
        )
    try:
        ts = pd.Timestamp(cleaned)
    except Exception as exc:
        raise ApiError(422, "invalid_timestamp", f"Unable to parse {field_name}") from exc
    if pd.isna(ts) or ts.tzinfo is None:
        raise ApiError(422, "timezone_required", f"{field_name} must include an explicit timezone offset")
    return ts.tz_convert("UTC")


def parse_local_timestamp(raw: str, field_name: str = "timestamp_local") -> str:
    """Reject timezone offsets for unresolved local plant timestamps."""
    if not isinstance(raw, str) or not raw.strip():
        raise ApiError(422, "invalid_timestamp", f"{field_name} must be a non-empty local timestamp string")
    cleaned = raw.strip()
    if _TZ_SUFFIX_RE.search(cleaned):
        raise ApiError(
            422,
            "unexpected_timezone",
            f"{field_name} has an unresolved local time basis; do not attach a timezone offset",
        )
    try:
        ts = pd.Timestamp(cleaned)
    except Exception as exc:
        raise ApiError(422, "invalid_timestamp", f"Unable to parse {field_name}") from exc
    if pd.isna(ts) or ts.tzinfo is not None:
        raise ApiError(422, "invalid_timestamp", f"{field_name} must not include a timezone")
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def make_meta(
    origin: OriginType,
    source_ids: list[str],
    time_basis: TimeBasisType,
    units: dict[str, str] | None = None,
    aggregation: str | None = None,
    warnings: list[str] | None = None,
) -> Meta:
    return Meta(
        origin=origin,
        source_ids=source_ids,
        units=units or {},
        time_basis=time_basis,
        aggregation=aggregation,
        warnings=warnings or [],
    )

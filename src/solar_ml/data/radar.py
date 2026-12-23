"""Optional input availability contract."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class RadarSnapshot:
    available: bool
    available_at: datetime | None
    features: dict[str, float]
    reason: str


class RadarProvider(Protocol):
    def latest(self, issued_at: datetime) -> RadarSnapshot: ...


class NoRadar:
    def latest(self, issued_at: datetime) -> RadarSnapshot:
        return RadarSnapshot(False, None, {}, "no_radar_configured")

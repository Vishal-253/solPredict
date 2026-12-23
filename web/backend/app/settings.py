"""Environment-controlled settings with strict path resolution."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _default_project_root() -> Path:
    # web/backend/app/settings.py -> parents[3] is project root
    return Path(__file__).resolve().parents[3]


def _resolve_dir(env_value: str | None, fallback: Path) -> Path:
    raw = Path(env_value) if env_value else fallback
    return raw.expanduser().resolve()


@dataclass(frozen=True)
class Settings:
    project_root: Path
    artifacts_dir: Path
    reports_dir: Path
    config_path: Path
    cache_dir: Path
    allowed_origins: tuple[str, ...]
    max_concurrent_inference: int = 2
    _config_cache: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @property
    def processed_dir(self) -> Path:
        return (self.artifacts_dir / "processed").resolve()

    @property
    def models_dir(self) -> Path:
        return (self.artifacts_dir / "models").resolve()

    @property
    def sweeps_dir(self) -> Path:
        return (self.artifacts_dir / "sweeps").resolve()

    def load_config(self) -> dict[str, Any]:
        if not self.config_path.is_file():
            raise FileNotFoundError("Configuration file is unavailable")
        data = json.loads(self.config_path.read_text(encoding="utf-8"))
        return dict(data)

    def runtime_ml_settings(self) -> dict[str, Any]:
        cfg = self.load_config()
        cfg["artifacts"] = str(self.artifacts_dir)
        cfg["reports"] = str(self.reports_dir)
        return cfg

    def resolve_safe(self, base: Path, relative_name: str) -> Path:
        """Resolve relative_name strictly inside base, preventing traversal or symlink escape."""
        if not relative_name or "\x00" in relative_name:
            raise ValueError("Invalid resource name")
        rel = Path(relative_name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Path traversal is not permitted")
        base_resolved = base.resolve()
        candidate = (base_resolved / rel).resolve()
        try:
            candidate.relative_to(base_resolved)
        except ValueError as exc:
            raise ValueError("Resolved path escapes allowed directory") from exc
        return candidate


def load_settings() -> Settings:
    project_root = _resolve_dir(os.getenv("SOLAR_PROJECT_ROOT"), _default_project_root())
    artifacts_dir = _resolve_dir(os.getenv("SOLAR_ARTIFACTS_DIR"), project_root / "artifacts")
    reports_dir = _resolve_dir(os.getenv("SOLAR_REPORTS_DIR"), project_root / "reports")
    config_path = _resolve_dir(os.getenv("SOLAR_CONFIG_PATH"), project_root / "config" / "default.json")
    # Disposable cache strictly inside web/.cache
    web_dir = Path(__file__).resolve().parents[2]
    cache_dir = _resolve_dir(os.getenv("SOLAR_CACHE_DIR"), web_dir / ".cache")
    origins_env = os.getenv("SOLAR_ALLOWED_ORIGINS")
    if origins_env:
        allowed_origins = tuple(o.strip() for o in origins_env.split(",") if o.strip())
    else:
        allowed_origins = (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        )
    return Settings(
        project_root=project_root,
        artifacts_dir=artifacts_dir,
        reports_dir=reports_dir,
        config_path=config_path,
        cache_dir=cache_dir,
        allowed_origins=allowed_origins,
    )

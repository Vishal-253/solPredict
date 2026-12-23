"""Service container and dependency wiring."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from ..adapters.datasets import DatasetsAdapter
from ..adapters.models import ModelsAdapter
from ..adapters.reports import ReportsAdapter
from ..adapters.sweep import SweepAdapter
from ..settings import Settings


@dataclass
class AppServices:
    settings: Settings
    reports: ReportsAdapter
    datasets: DatasetsAdapter
    sweep: SweepAdapter
    models: ModelsAdapter
    inference_semaphore: asyncio.Semaphore = field(init=False)

    def __post_init__(self) -> None:
        self.inference_semaphore = asyncio.Semaphore(self.settings.max_concurrent_inference)

    @classmethod
    def create(cls, settings: Settings) -> "AppServices":
        return cls(
            settings=settings,
            reports=ReportsAdapter(settings),
            datasets=DatasetsAdapter(settings),
            sweep=SweepAdapter(settings),
            models=ModelsAdapter(settings),
        )

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from app.core.database import Database, db as default_db
from app.providers.llm import generate_json


class BaseAgent(ABC):
    """Abstract base class applying Template Method + DRY logging across all agents."""

    agent_name: str = "base_agent"

    def __init__(self, database: Database | None = None) -> None:
        self.db = database or default_db

    def call_llm_json(
        self, prompt: str, *, brand_id: str, operation: str,
        batch_id: str = "", reel_id: str = "", shot_id: str = "",
        image_paths: list[str] | None = None,
    ) -> tuple[Any, str] | None:
        return generate_json(
            prompt, brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
            agent=self.agent_name, operation=operation, image_paths=image_paths, database=self.db,
        )

    def log_local(
        self, *, brand_id: str, provider: str, model: str, operation: str,
        units: float, unit_type: str, started_at: float, status: str = "ok",
        batch_id: str = "", reel_id: str = "", shot_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.db.log_ai_call(
            brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
            agent=self.agent_name, provider=provider, model=model, operation=operation,
            units=units, unit_type=unit_type, latency_ms=int((time.monotonic() - started_at) * 1000),
            cost_usd=0.0, status=status, metadata=metadata,
        )

    @abstractmethod
    def run(self, *args: Any, **kwargs: Any) -> Any:
        """Execute this agent's single typed responsibility."""

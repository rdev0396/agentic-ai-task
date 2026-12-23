from __future__ import annotations

import operator
from dataclasses import dataclass
from typing import Annotated, Any, Callable, TypedDict

from app.core.database import Database


class SimulatedCrashError(RuntimeError):
    """Raised intentionally in tests to prove mid-batch crash & resume."""


class BatchState(TypedDict, total=False):
    batch_id: str
    brand_id: str
    brand_name: str
    accent_color: str
    target_count: int
    max_video_seconds: float
    max_video_credits: int
    reels: list[dict[str, Any]]
    directed_shots: Annotated[list[dict[str, Any]], operator.add]
    completed_reel_ids: Annotated[list[str], operator.add]
    status: str


class DirectorTask(TypedDict):
    batch_id: str
    brand_id: str
    brand_name: str
    reel: dict[str, Any]


class ReelTask(TypedDict):
    batch_id: str
    brand_id: str
    brand_name: str
    accent_color: str
    reel: dict[str, Any]


@dataclass
class GraphRuntime:
    """Non-serializable runtime dependencies injected into graph nodes."""
    db: Database
    prod_by_id: dict[str, dict[str, Any]]
    i2v_fn: Callable[[int], str] | None = None
    crash_after_reels: int | None = None
    _done_count: int = 0

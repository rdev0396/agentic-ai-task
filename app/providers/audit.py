from __future__ import annotations

import random
import time
from typing import Any, Callable, TypeVar

from app.core.config import settings
from app.core.database import Database, db as default_db

T = TypeVar("T")


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, retryable: bool = True, retry_after: float | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.retry_after = retry_after


class RateLimitError(ProviderError):
    def __init__(self, message: str = "429 Too Many Requests", retry_after: float | None = None):
        super().__init__(message, status_code=429, retryable=True, retry_after=retry_after)


def _classify_error(exc: Exception) -> tuple[str, bool, float | None]:
    if isinstance(exc, RateLimitError):
        return "rate_limited_429", True, exc.retry_after
    if isinstance(exc, ProviderError):
        return ("rate_limited_429" if exc.status_code == 429 else "error"), exc.retryable, exc.retry_after
    msg = str(exc).lower()
    if "429" in msg or "quota" in msg or "rate limit" in msg:
        return "rate_limited_429", True, None
    return "error", True, None


def call_with_retry(
    fn: Callable[[int], T], *, brand_id: str, agent: str, provider: str, model: str, operation: str,
    batch_id: str = "", reel_id: str = "", shot_id: str = "", units: float = 1.0,
    unit_type: str = "calls", cost_usd: float = 0.0, max_retries: int | None = None,
    backoff_base_sec: float | None = None, sleep_fn: Callable[[float], None] = time.sleep,
    database: Database | None = None, metadata: dict[str, Any] | None = None,
) -> T:
    """Invoke a provider with capped exponential backoff, 429 handling, and full audit logging."""
    target_db = database or default_db
    retries = settings.provider_max_retries if max_retries is None else max_retries
    base = settings.provider_backoff_base_sec if backoff_base_sec is None else backoff_base_sec
    last_exc: Exception | None = None

    for attempt in range(retries + 1):
        t0 = time.monotonic()
        try:
            result = fn(attempt)
            target_db.log_ai_call(
                brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
                agent=agent, provider=provider, model=model, operation=operation,
                units=units, unit_type=unit_type, latency_ms=int((time.monotonic() - t0) * 1000),
                cost_usd=cost_usd, status="ok", metadata={**(metadata or {}), "attempt": attempt + 1},
            )
            return result
        except Exception as exc:
            last_exc = exc
            status_label, retryable, retry_after = _classify_error(exc)
            target_db.log_ai_call(
                brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
                agent=agent, provider=provider, model=model, operation=operation,
                units=0.0, unit_type=unit_type, latency_ms=int((time.monotonic() - t0) * 1000),
                cost_usd=0.0, status=status_label, error=str(exc),
                metadata={**(metadata or {}), "attempt": attempt + 1, "max_attempts": retries + 1},
            )
            if not retryable or attempt >= retries:
                break
            delay = retry_after if retry_after is not None else min(15.0, base * (2 ** attempt) + random.uniform(0.0, 0.15))
            sleep_fn(delay)

    assert last_exc is not None
    raise last_exc

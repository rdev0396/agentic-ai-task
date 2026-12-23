from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class QuotaMixin:
    """Provider quota tracking and AI call audit logging mixin."""

    def ensure_default_quotas(self, brand_id: str) -> None:
        now = _now()
        defaults = [
            ("hf_zerogpu", "i2v_seconds", settings.max_video_seconds * 4, "sec", "batch/daily"),
            ("hf_zerogpu", "i2v_credits", settings.max_video_credits * 4, "credits", "batch/daily"),
            ("groq_free", "llm_requests", 1000, "req", "daily"),
            ("groq_free", "whisper_seconds", 7200, "sec", "daily"),
            ("gemini_free", "requests", 1500, "req", "daily"),
            ("edge_tts", "characters", 50000, "chars", "soft/unlimited"),
        ]
        with self.transaction(immediate=True) as conn:
            for provider, qname, limit_val, unit, resets in defaults:
                conn.execute(
                    "INSERT OR IGNORE INTO provider_quotas "
                    "(brand_id, provider, quota_name, limit_value, used_value, unit, resets_at, updated_at) "
                    "VALUES (?, ?, ?, ?, 0.0, ?, ?, ?)",
                    (brand_id, provider, qname, limit_val, unit, resets, now),
                )

    def increment_provider_quota(self, brand_id: str, provider: str, quota_name: str, amount: float) -> None:
        with self.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE provider_quotas SET used_value = MIN(limit_value, used_value + ?), updated_at = ? "
                "WHERE brand_id = ? AND provider = ? AND quota_name = ?",
                (max(0.0, amount), _now(), brand_id, provider, quota_name),
            )

    def log_ai_call(
        self, *, brand_id: str, agent: str, provider: str, model: str, operation: str,
        units: float, unit_type: str, latency_ms: int, cost_usd: float, status: str,
        batch_id: str = "", reel_id: str = "", shot_id: str = "", error: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        call_id = str(uuid.uuid4())
        with self.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO ai_calls (id, brand_id, batch_id, reel_id, shot_id, agent, provider, model, "
                "operation, units, unit_type, latency_ms, cost_usd, status, error, metadata_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (call_id, brand_id, batch_id, reel_id, shot_id, agent, provider, model, operation,
                 float(units), unit_type, int(latency_ms), float(cost_usd), status, error[:500],
                 json.dumps(metadata or {}), _now()),
            )
        return call_id

from __future__ import annotations

from pathlib import Path

import httpx

from app.core.config import settings
from app.core.database import Database, db as default_db
from app.core.models import WordTiming
from app.providers.audit import ProviderError, RateLimitError, call_with_retry


class GroqWhisperProvider:
    """Word-level timestamp transcription via Groq Whisper free tier."""

    def __init__(self, database: Database | None = None) -> None:
        self.db = database or default_db

    def _request(self, audio_path: str) -> list[WordTiming]:
        with open(audio_path, "rb") as fh:
            with httpx.Client(timeout=45.0) as client:
                resp = client.post(
                    settings.groq_whisper_url,
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    files={"file": (Path(audio_path).name, fh, "audio/mpeg")},
                    data={
                        "model": settings.groq_whisper_model,
                        "response_format": "verbose_json",
                        "timestamp_granularities[]": "word",
                    },
                )
        if resp.status_code == 429:
            raise RateLimitError("Groq Whisper 429")
        if resp.status_code >= 400:
            raise ProviderError(f"Groq Whisper HTTP {resp.status_code}", status_code=resp.status_code, retryable=resp.status_code >= 500)
        return [
            WordTiming(word=str(w["word"]).strip(), start=float(w["start"]), end=float(w["end"]))
            for w in resp.json().get("words", [])
            if str(w.get("word", "")).strip()
        ]

    def transcribe(self, audio_path: str, *, brand_id: str, duration_sec: float = 10.0, batch_id: str = "", reel_id: str = "") -> list[WordTiming] | None:
        if not settings.groq_api_key or not settings.groq_whisper_url or not Path(audio_path).exists():
            return None
        try:
            words = call_with_retry(
                lambda _a: self._request(audio_path),
                brand_id=brand_id, batch_id=batch_id, reel_id=reel_id,
                agent="caption_maker", provider="groq_free", model=settings.groq_whisper_model,
                operation="whisper_word_timestamps", units=duration_sec, unit_type="seconds",
                cost_usd=0.0, database=self.db,
            )
            self.db.increment_provider_quota(brand_id, "groq_free", "whisper_seconds", duration_sec)
            return words or None
        except Exception:
            return None

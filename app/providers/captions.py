from __future__ import annotations

from pathlib import Path

from app.core.database import Database
from app.core.models import WordTiming
from app.providers.ass_writer import AssCaptionWriter
from app.providers.whisper_provider import GroqWhisperProvider


def transcribe_word_timings_groq(
    audio_path: str, *, brand_id: str, batch_id: str = "", reel_id: str = "",
    duration_sec: float = 10.0, database: Database | None = None,
) -> list[WordTiming] | None:
    return GroqWhisperProvider(database).transcribe(audio_path, brand_id=brand_id, duration_sec=duration_sec, batch_id=batch_id, reel_id=reel_id)


def write_word_timed_ass(
    timings: list[WordTiming], output_path: Path, *, width: int = 720,
    height: int = 1280, accent_hex: str = "#8b5cf6",
) -> str:
    return AssCaptionWriter(width=width, height=height).write(timings, output_path, accent_hex=accent_hex)

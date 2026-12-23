from __future__ import annotations

import asyncio
import struct
import wave
from pathlib import Path

from app.core.config import settings
from app.core.database import Database, db as default_db
from app.core.models import WordTiming
from app.providers.audit import call_with_retry


class EdgeTTSProvider:
    """Zero-key neural voiceover synthesis via edge-tts with silent fallback."""

    def __init__(self, database: Database | None = None, voice: str | None = None) -> None:
        self.db = database or default_db
        self.voice = voice or settings.edge_tts_voice

    @staticmethod
    def estimate_timings(text: str, total_duration: float) -> list[WordTiming]:
        words = [w for w in text.strip().split() if w]
        if not words:
            return []
        total_w = float(sum(max(2, len(w)) for w in words))
        usable, cursor, out = max(0.5, total_duration - 0.15), 0.05, []
        for w in words:
            dur = usable * (max(2, len(w)) / total_w)
            out.append(WordTiming(word=w, start=round(cursor, 3), end=round(cursor + dur, 3)))
            cursor += dur
        return out

    async def _stream(self, text: str, output_path: Path) -> list[WordTiming]:
        import edge_tts

        timings: list[WordTiming] = []
        with open(output_path, "wb") as fh:
            async for chunk in edge_tts.Communicate(text, voice=self.voice, rate="+6%").stream():
                if chunk["type"] == "audio":
                    fh.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    st, dur = chunk["offset"] / 1e7, max(0.08, chunk["duration"] / 1e7)
                    timings.append(WordTiming(word=str(chunk["text"]), start=round(st, 3), end=round(st + dur, 3)))
        return timings

    @staticmethod
    def _write_silence(output_path: Path, duration_sec: float = 10.0, sr: int = 24000) -> None:
        n = int(duration_sec * sr)
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(struct.pack("<" + "h" * n, *([0] * n)))

    def synthesize(self, text: str, *, output_path: Path, brand_id: str, duration_hint: float = 10.0, batch_id: str = "", reel_id: str = "") -> tuple[str, list[WordTiming], str]:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        clean = " ".join(text.strip().split())
        try:
            timings = call_with_retry(
                lambda _a: asyncio.run(self._stream(clean, output_path)),
                brand_id=brand_id, batch_id=batch_id, reel_id=reel_id,
                agent="voice_maker", provider="edge_tts", model=self.voice,
                operation="tts_synthesize", units=float(len(clean)), unit_type="characters",
                cost_usd=0.0, max_retries=1, backoff_base_sec=0.5, database=self.db,
            ) or self.estimate_timings(clean, duration_hint)
            self.db.increment_provider_quota(brand_id, "edge_tts", "characters", float(len(clean)))
            return str(output_path), timings, f"edge_tts:{self.voice}"
        except Exception:
            wav = output_path.with_suffix(".wav")
            self._write_silence(wav, duration_sec=duration_hint)
            return str(wav), self.estimate_timings(clean, duration_hint), "silence_fallback"


def synthesize_voiceover(text: str, *, output_path: Path, duration_hint: float = 10.0, brand_id: str, batch_id: str = "", reel_id: str = "", database: Database | None = None) -> tuple[str, list[WordTiming], str]:
    return EdgeTTSProvider(database).synthesize(text, output_path=output_path, brand_id=brand_id, duration_hint=duration_hint, batch_id=batch_id, reel_id=reel_id)

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from app.core.config import settings
from app.core.database import Database, db as default_db
from app.providers.audit import ProviderError, RateLimitError, call_with_retry
from app.providers.i2v_spaces import run_hf_i2v_space


def generate_i2v_clip(
    *, image_path: str, prompt: str, output_path: Path, brand_id: str,
    duration_sec: float = 3.0, seed: int = 42, batch_id: str = "",
    reel_id: str = "", shot_id: str = "", database: Database | None = None,
    custom_fn: Callable[[int], str] | None = None,
) -> tuple[str, str]:
    """Generate a real image-to-video clip with retries across primary & fallback HF Spaces."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    target_db = database or default_db

    if custom_fn is not None:
        produced = call_with_retry(
            custom_fn, brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
            agent="video_maker", provider="hf_zerogpu", model="custom_i2v",
            operation="image_to_video", units=duration_sec, unit_type="seconds",
            cost_usd=0.0, database=target_db, metadata={"seed": seed},
        )
        shutil.copy2(produced, output_path)
        return str(output_path), "custom_i2v"

    last_err: Exception | None = None
    for space_id in (s for s in (settings.hf_i2v_primary_space, settings.hf_i2v_fallback_space) if s):
        try:
            def _invoke(attempt: int, _space: str = space_id) -> str:
                try:
                    return run_hf_i2v_space(image_path, prompt, seed + attempt, _space, duration_sec)
                except Exception as exc:
                    msg = str(exc).lower()
                    if "429" in msg or ("quota" in msg and "zerogpu" in msg):
                        raise RateLimitError(f"{_space} quota/429: {exc}") from exc
                    raise ProviderError(f"{_space} error: {exc}", retryable=True) from exc

            produced = call_with_retry(
                _invoke, brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
                agent="video_maker", provider="hf_zerogpu", model=space_id,
                operation="image_to_video", units=duration_sec, unit_type="seconds",
                cost_usd=0.0, max_retries=1, backoff_base_sec=1.5,
                database=target_db, metadata={"seed": seed, "space": space_id},
            )
            shutil.copy2(produced, output_path)
            return str(output_path), f"hf_zerogpu:{space_id}"
        except Exception as exc:
            last_err = exc
    raise last_err or ProviderError("All I2V providers failed", retryable=False)

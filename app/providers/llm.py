from __future__ import annotations

import json
import re
from typing import Any

from app.core.config import settings
from app.core.database import Database, db as default_db
from app.providers.audit import call_with_retry
from app.providers.llm_clients import call_gemini, call_openai_compat


def _extract_json(text: str) -> Any:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if match:
            return json.loads(match.group(1))
        raise


def _provider_chain(prompt: str, image_paths: list[str] | None) -> list[tuple[str, str, Any]]:
    chain: list[tuple[str, str, Any]] = []
    # Groq first for fast text/JSON agents; Gemini first for vision/image checks
    if settings.groq_api_key and settings.groq_chat_url and not image_paths:
        chain.append(("groq_free", settings.groq_llm_model, lambda _a: call_openai_compat(
            "Groq", settings.groq_chat_url,
            settings.groq_api_key, settings.groq_llm_model, prompt, json_mode=True,
        )))
    if settings.gemini_api_key and settings.gemini_api_base_url:
        chain.append(("gemini_free", settings.gemini_model, lambda _a: call_gemini(prompt, image_paths)))
    if settings.openrouter_api_key and settings.openrouter_chat_url:
        chain.append(("openrouter_free", settings.openrouter_model, lambda _a: call_openai_compat(
            "OpenRouter", settings.openrouter_chat_url,
            settings.openrouter_api_key, settings.openrouter_model, prompt, image_paths=image_paths,
        )))
    return chain


def generate_json(
    prompt: str, *, brand_id: str, agent: str, operation: str,
    batch_id: str = "", reel_id: str = "", shot_id: str = "",
    image_paths: list[str] | None = None, database: Database | None = None,
) -> tuple[Any, str] | None:
    """Try configured free LLM providers in priority order; returns (json_obj, label) or None."""
    target_db = database or default_db
    for provider, model, fn in _provider_chain(prompt, image_paths):
        try:
            text, _tokens = call_with_retry(
                fn, brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id,
                agent=agent, provider=provider, model=model, operation=operation,
                units=1.0, unit_type="requests", cost_usd=0.0, database=target_db,
            )
            quota_key = "llm_requests" if provider == "groq_free" else "requests"
            if provider in ("groq_free", "gemini_free"):
                target_db.increment_provider_quota(brand_id, provider, quota_key, 1.0)
            return _extract_json(text), f"{provider}:{model}"
        except Exception:
            continue
    return None

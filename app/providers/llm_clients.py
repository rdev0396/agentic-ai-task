from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.providers.audit import ProviderError, RateLimitError


def _retry_after(resp: httpx.Response) -> float | None:
    try:
        return min(20.0, max(0.2, float(resp.headers["retry-after"])))
    except Exception:
        return None


def _raise_for_provider(name: str, resp: httpx.Response) -> None:
    if resp.status_code == 429:
        raise RateLimitError(f"{name} 429 rate limit", retry_after=_retry_after(resp))
    if resp.status_code >= 400:
        raise ProviderError(
            f"{name} HTTP {resp.status_code}: {resp.text[:250]}",
            status_code=resp.status_code,
            retryable=resp.status_code >= 500,
        )


def _encode_image(path: str) -> tuple[str, str] | None:
    p = Path(path)
    if not p.exists():
        return None
    mime = mimetypes.guess_type(str(p))[0] or "image/jpeg"
    return mime, base64.b64encode(p.read_bytes()).decode("ascii")


def call_gemini(prompt: str, image_paths: list[str] | None = None) -> tuple[str, int]:
    parts: list[dict[str, Any]] = [{"text": prompt}]
    for ip in image_paths or []:
        enc = _encode_image(ip)
        if enc:
            parts.append({"inline_data": {"mime_type": enc[0], "data": enc[1]}})
    base = settings.gemini_api_base_url.rstrip("/")
    if not base:
        raise ProviderError("GEMINI_API_BASE_URL is not configured", retryable=False)
    url = f"{base}/{settings.gemini_model}:generateContent"
    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, params={"key": settings.gemini_api_key}, json={
            "contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
        })
    _raise_for_provider("Gemini", resp)
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return text, int((data.get("usageMetadata") or {}).get("totalTokenCount") or len(text) // 4)


def call_openai_compat(name: str, url: str, api_key: str, model: str, prompt: str, image_paths: list[str] | None = None, json_mode: bool = False) -> tuple[str, int]:
    """DRY helper shared by Groq and OpenRouter chat-completion APIs."""
    content: Any = prompt
    if image_paths:
        content = [{"type": "text", "text": prompt}]
        for ip in image_paths:
            enc = _encode_image(ip)
            if enc:
                content.append({"type": "image_url", "image_url": {"url": f"data:{enc[0]};base64,{enc[1]}"}})
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.3,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, json=payload)
    _raise_for_provider(name, resp)
    data = resp.json()
    text = data["choices"][0]["message"]["content"]
    return text, int((data.get("usage") or {}).get("total_tokens") or len(text) // 4)

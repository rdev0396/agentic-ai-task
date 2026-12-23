from __future__ import annotations

import hashlib
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.core.config import settings


def safe_filename(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def download_product_image(brand_id: str, external_id: str, image_url: str) -> str:
    if not image_url or not image_url.startswith(("http://", "https://")):
        return ""
    img_dir = settings.brand_dir(brand_id) / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    lower = image_url.lower().split("?")[0]
    ext = ".png" if lower.endswith(".png") else ".webp" if lower.endswith(".webp") else ".jpg"
    dest = img_dir / f"{safe_filename(external_id)}{ext}"
    if dest.exists() and dest.stat().st_size > 1000:
        return str(dest)
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(image_url)
            resp.raise_for_status()
            if len(resp.content) > 500:
                dest.write_bytes(resp.content)
                return str(dest)
    except Exception:
        pass
    return ""


def assert_in_brand_dir(brand_id: str, path_str: str) -> Path:
    if not path_str:
        raise HTTPException(status_code=404, detail="File not found")
    target = Path(path_str).resolve()
    if not target.is_relative_to(settings.brand_dir(brand_id).resolve()) or not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return target

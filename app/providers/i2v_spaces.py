from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from app.core.config import settings
from app.providers.audit import ProviderError

NEG_PROMPT = (
    "worst quality, inconsistent motion, distorted product, morphed logo, "
    "blurry, jittery, extra objects, changed color"
)


def extract_video_path(result: Any) -> str | None:
    if isinstance(result, str) and Path(result).exists():
        return result
    if isinstance(result, dict):
        vid = result.get("video") or result.get("path") or result.get("name")
        if isinstance(vid, str) and Path(vid).exists():
            return vid
        if isinstance(vid, dict) and vid.get("path") and Path(vid["path"]).exists():
            return vid["path"]
    if isinstance(result, (list, tuple)):
        for item in result:
            found = extract_video_path(item)
            if found:
                return found
    return None


def _aspect_dims(image_path: str, target_w: int = 512) -> tuple[int, int]:
    with Image.open(image_path) as im:
        iw, ih = im.size
    h = int(round((ih / max(1, iw)) * target_w / 32.0)) * 32
    return max(384, min(704, h)), target_w


def run_hf_i2v_space(image_path: str, prompt: str, seed: int, space_id: str, duration_sec: float) -> str:
    """Invoke a Hugging Face ZeroGPU I2V Space (LTX-Video or Wan 2.1 fast)."""
    from gradio_client import Client, handle_file

    kwargs = {"token": settings.hf_token} if settings.hf_token else {}
    client = Client(space_id, **kwargs)
    named = client.view_api(return_format="dict").get("named_endpoints", {})

    if "/image_to_video" in named:
        target_h, target_w = _aspect_dims(image_path)
        res = client.predict(
            prompt=prompt, negative_prompt=NEG_PROMPT,
            input_image_filepath=handle_file(image_path), input_video_filepath=None,
            height_ui=target_h, width_ui=target_w, mode="image-to-video",
            duration_ui=min(3.0, max(2.0, float(duration_sec))), ui_frames_to_use=9,
            seed_ui=int(seed), randomize_seed=False, ui_guidance_scale=1,
            improve_texture_flag=True, api_name="/image_to_video",
        )
    else:
        ep = next((n for n in ("/generate_video", "/generate", "/infer", "/predict") if n in named), None)
        if not ep:
            raise ProviderError(f"No callable endpoint on Space {space_id}", retryable=False)
        target_h, target_w = _aspect_dims(image_path, target_w=512)
        res = client.predict(
            input_image=handle_file(image_path), prompt=prompt,
            height=target_h, width=target_w, negative_prompt=NEG_PROMPT,
            # Request 2.0s to stay lean on ZeroGPU daily quota
            duration_seconds=2.0, guidance_scale=1.0, steps=4,
            seed=float(seed), randomize_seed=False, api_name=ep,
        )

    out_path = extract_video_path(res)
    if not out_path:
        raise ProviderError(f"Space {space_id} returned no video file: {res!r}", retryable=True)
    return out_path

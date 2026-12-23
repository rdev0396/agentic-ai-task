from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.video.motion_helpers import apply_3d_tilt, composite_with_shadow, encode_h264, fallback_product_image, motion_transform
from app.video.overlays import ShotOverlayRenderer
from app.video.visual_fx import FPS, HEIGHT, WIDTH, StudioBackdrop, ease_in_out, hex_to_rgb


class ShotVideoRenderer:
    """Renders dynamic 720x1280 30fps studio shots with 3D rotation, rays, motes, and sheen."""

    def __init__(self, brand_name: str, accent_hex: str = "#8b5cf6") -> None:
        self.brand_name = brand_name
        self.accent_hex = accent_hex
        self.accent_rgb = hex_to_rgb(accent_hex)
        self.overlays = ShotOverlayRenderer(brand_name, self.accent_rgb)

    def render_cheap_motion(
        self, *, image_path: str, output_mp4: Path, duration_sec: float, motion_mode: str,
        role: str, on_screen_text: str, price_label: str, raw_clean_out: Path | None = None,
        product_title: str = "", shot_index: int | None = None,
    ) -> str:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        img_p = Path(image_path) if (image_path and Path(image_path).exists()) else fallback_product_image(output_mp4.with_suffix(".png"), product_title or self.brand_name, self.accent_hex)
        s_idx = {"hook": 0, "hero_motion": 1, "cta": 2}.get(role, 0) if shot_index is None else int(shot_index)
        prod = Image.open(img_p).convert("RGB")
        backdrop, base_card = StudioBackdrop(prod, self.accent_rgb, role), StudioBackdrop.rounded_card(prod, 555, 575)
        tmp_raw, total = output_mp4.with_suffix(".tmp_raw.mp4"), max(15, int(round(duration_sec * FPS)))
        writer = cv2.VideoWriter(str(tmp_raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (WIDTH, HEIGHT))
        cleaner = cv2.VideoWriter(str(raw_clean_out), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (WIDTH, HEIGHT)) if raw_clean_out else None
        try:
            for i in range(total):
                p = i / max(1, total - 1)
                scale, yaw, pitch, roll, dx, dy = motion_transform(role, motion_mode, p)
                card = base_card.resize((max(10, int(base_card.width * scale)), max(10, int(base_card.height * scale))), Image.Resampling.LANCZOS)
                if cleaner:
                    sq = card.convert("RGB")
                    rf = min(WIDTH / sq.width, HEIGHT / sq.height)
                    fw, fh = max(1, int(sq.width * rf)), max(1, int(sq.height * rf))
                    canvas = Image.new("RGB", (WIDTH, HEIGHT), (245, 245, 245))
                    canvas.paste(sq.resize((fw, fh), Image.Resampling.LANCZOS), ((WIDTH - fw) // 2, (HEIGHT - fh) // 2))
                    cleaner.write(cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR))
                styled = apply_3d_tilt(backdrop.style_card(card, p), yaw_deg=yaw, pitch_deg=pitch, roll_deg=roll)
                comp = composite_with_shadow(backdrop.render_frame(p), styled, (WIDTH - styled.width) // 2 + dx, 555 - styled.height // 2 + dy, yaw_deg=yaw, float_amt=max(0.0, -dy / 20.0))
                final = self.overlays.render(comp, role=role, on_screen_text=on_screen_text, product_title=product_title, price_label=price_label, motion_badge=f"3D {motion_mode.replace('_', ' ').upper()}", progress=p, shot_index=s_idx)
                writer.write(cv2.cvtColor(np.asarray(final), cv2.COLOR_RGB2BGR))
        finally:
            writer.release()
            cleaner.release() if cleaner else None
        return encode_h264(tmp_raw, output_mp4)

    def style_i2v_clip(
        self, *, i2v_raw_mp4: str, reference_image_path: str, output_mp4: Path, duration_sec: float,
        role: str, on_screen_text: str, price_label: str, product_title: str = "", shot_index: int | None = None,
    ) -> str:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        s_idx = {"hook": 0, "hero_motion": 1, "cta": 2}.get(role, 1) if shot_index is None else int(shot_index)
        ref = Image.open(reference_image_path).convert("RGB") if (reference_image_path and Path(reference_image_path).exists()) else None
        backdrop, cap, frames = StudioBackdrop(ref, self.accent_rgb, role), cv2.VideoCapture(i2v_raw_mp4), []
        while (ok_fr := cap.read())[0]:
            frames.append(cv2.cvtColor(ok_fr[1], cv2.COLOR_BGR2RGB))
        cap.release()
        if not frames:
            raise RuntimeError(f"I2V clip had zero readable frames: {i2v_raw_mp4}")
        tmp_raw, total = output_mp4.with_suffix(".tmp_i2v.mp4"), max(15, int(round(duration_sec * FPS)))
        writer = cv2.VideoWriter(str(tmp_raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (WIDTH, HEIGHT))
        try:
            for i in range(total):
                p = i / max(1, total - 1)
                sc, yaw, pitch, roll, dx, dy = motion_transform(role, "ken_burns_zoom", p)
                src = Image.fromarray(frames[min(len(frames) - 1, int(round(p * (len(frames) - 1))))])
                card = apply_3d_tilt(backdrop.style_card(StudioBackdrop.rounded_card(src, int(555 * (0.94 + 0.08 * ease_in_out(p))), int(585 * (0.94 + 0.08 * ease_in_out(p)))), p), yaw_deg=yaw * 0.7, pitch_deg=pitch * 0.7, roll_deg=roll * 0.5)
                comp = composite_with_shadow(backdrop.render_frame(p), card, (WIDTH - card.width) // 2 + dx // 2, 558 - card.height // 2 + dy // 2, yaw_deg=yaw * 0.7)
                final = self.overlays.render(comp, role=role, on_screen_text=on_screen_text, product_title=product_title, price_label=price_label, motion_badge="REAL I2V + 3D", progress=p, shot_index=s_idx)
                writer.write(cv2.cvtColor(np.asarray(final), cv2.COLOR_RGB2BGR))
        finally:
            writer.release()
        return encode_h264(tmp_raw, output_mp4)


def render_cheap_motion_shot(*, image_path: str, output_mp4: Path, duration_sec: float, motion_mode: str, role: str, on_screen_text: str, brand_name: str, price_label: str, accent_hex: str = "#8b5cf6", raw_clean_out: Path | None = None, product_title: str = "", shot_index: int | None = None) -> str:
    return ShotVideoRenderer(brand_name, accent_hex).render_cheap_motion(image_path=image_path, output_mp4=output_mp4, duration_sec=duration_sec, motion_mode=motion_mode, role=role, on_screen_text=on_screen_text, price_label=price_label, raw_clean_out=raw_clean_out, product_title=product_title, shot_index=shot_index)


def style_i2v_clip_into_shot(*, i2v_raw_mp4: str, reference_image_path: str, output_mp4: Path, duration_sec: float, role: str, on_screen_text: str, brand_name: str, price_label: str, accent_hex: str = "#8b5cf6", product_title: str = "", shot_index: int | None = None) -> str:
    return ShotVideoRenderer(brand_name, accent_hex).style_i2v_clip(i2v_raw_mp4=i2v_raw_mp4, reference_image_path=reference_image_path, output_mp4=output_mp4, duration_sec=duration_sec, role=role, on_screen_text=on_screen_text, price_label=price_label, product_title=product_title, shot_index=shot_index)

from __future__ import annotations

import math
import textwrap
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.video.ffmpeg_util import run_ffmpeg
from app.video.visual_fx import FPS, ease_in_out, ease_out_back, hex_to_rgb, load_font


def fallback_product_image(out_path: Path, title: str, accent_hex: str) -> Path:
    im = Image.new("RGB", (800, 800), (30, 41, 59))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([140, 140, 660, 660], radius=64, fill=hex_to_rgb(accent_hex))
    font, y = load_font(42), 330
    for ln in textwrap.wrap(title, width=14)[:3]:
        bb = d.textbbox((0, 0), ln, font=font)
        d.text(((800 - (bb[2] - bb[0])) // 2, y), ln, font=font, fill=(255, 255, 255))
        y += 56
    im.save(out_path, quality=92)
    return out_path


def apply_3d_tilt(card_rgba: Image.Image, yaw_deg: float, pitch_deg: float = 0.0, roll_deg: float = 0.0) -> Image.Image:
    """Apply smooth 3D perspective rotation (turntable yaw + pitch + roll) via OpenCV."""
    if abs(roll_deg) > 0.08:
        card_rgba = card_rgba.rotate(roll_deg, resample=Image.Resampling.BICUBIC, expand=True)
    if abs(yaw_deg) < 0.15 and abs(pitch_deg) < 0.15:
        return card_rgba

    arr = np.asarray(card_rgba)
    h, w = arr.shape[:2]
    pad = int(max(w, h) * 0.18)
    canvas = np.zeros((h + 2 * pad, w + 2 * pad, 4), dtype=np.uint8)
    canvas[pad : pad + h, pad : pad + w] = arr
    ch, cw = canvas.shape[:2]

    # Perspective quad corners shifted by yaw (Y-axis) and pitch (X-axis)
    yw = math.sin(math.radians(max(-38.0, min(38.0, yaw_deg))))
    pt = math.sin(math.radians(max(-24.0, min(24.0, pitch_deg))))
    dx_side = yw * w * 0.16
    dy_yaw = abs(yw) * h * 0.09
    dy_top = pt * h * 0.10
    dx_pitch = abs(pt) * w * 0.06

    src = np.float32([[pad, pad], [pad + w, pad], [pad + w, pad + h], [pad, pad + h]])
    dst = np.float32([
        [pad + dx_pitch + (dx_side if yw > 0 else 0), pad + dy_top + (dy_yaw if yw > 0 else 0)],
        [pad + w - dx_pitch + (dx_side if yw < 0 else 0), pad + dy_top + (dy_yaw if yw < 0 else 0)],
        [pad + w - dx_pitch + (dx_side if yw < 0 else 0), pad + h - dy_top - (dy_yaw if yw < 0 else 0)],
        [pad + dx_pitch + (dx_side if yw > 0 else 0), pad + h - dy_top - (dy_yaw if yw > 0 else 0)],
    ])
    M = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(canvas, M, (cw, ch), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    # Trim excess transparent margin while keeping card crisp and centered
    alpha = warped[:, :, 3]
    ys, xs = np.where(alpha > 8)
    if len(xs) == 0:
        return card_rgba
    return Image.fromarray(warped[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1], mode="RGBA")


def composite_with_shadow(bg: Image.Image, card: Image.Image, cx: int, cy: int, yaw_deg: float = 0.0, float_amt: float = 0.0) -> Image.Image:
    """Composite card with a grounded 3D-responsive floor shadow + subtle ambient drop shadow."""
    comp = bg.convert("RGBA")
    # Dynamic floor shadow oval that shifts opposite to 3D yaw
    sh_w = int(card.width * (0.72 + 0.08 * float_amt))
    sh_off_x = int(-yaw_deg * 1.4)
    floor = Image.new("RGBA", comp.size, (0, 0, 0, 0))
    fx = cx + card.width // 2 + sh_off_x
    fy = min(comp.height - 60, cy + card.height + 16)
    ImageDraw.Draw(floor).ellipse([fx - sh_w // 2, fy - 18, fx + sh_w // 2, fy + 20], fill=(0, 0, 0, 125))
    comp.alpha_composite(floor.filter(ImageFilter.GaussianBlur(22)))

    sh = Image.new("RGBA", (card.width + 50, card.height + 50), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([25, 32, card.width + 25, card.height + 32], radius=40, fill=(0, 0, 0, 118))
    comp.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)), (cx - 25 + sh_off_x // 2, cy - 12))
    comp.alpha_composite(card, (cx, cy))
    return comp.convert("RGB")


def encode_h264(raw_mp4: Path, out_mp4: Path) -> str:
    run_ffmpeg(["-i", str(raw_mp4), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", str(FPS), str(out_mp4)])
    raw_mp4.unlink(missing_ok=True)
    return str(out_mp4)


def motion_transform(role: str, mode: str, p: float) -> tuple[float, float, float, float, int, int]:
    """Return (scale, yaw_deg, pitch_deg, roll_deg, dx, dy) for lively 3D ad choreography."""
    ease, pop = ease_in_out(p), ease_out_back(min(1.0, p * 3.0))
    bob = math.sin(p * math.pi * 2.5)
    if role == "hook":
        # Punchy 3D swivel-in from left + spin-bounce settle + slight float
        swivel = 1.0 - min(1.0, p * 2.6)
        return (0.72 + 0.28 * pop) + 0.05 * ease, -26.0 * (swivel ** 1.4) + 5.0 * math.sin(p * math.pi * 2), 6.0 * swivel, -7.5 * swivel, int(18 * math.sin(p * math.pi)), int(28 * (1 - min(1, pop)) - 10 * bob)
    if role == "cta":
        # Dynamic 3D tilt-back lockup with smooth breathing swing
        yaw = 18.0 * (1.0 - ease) * math.cos(p * math.pi * 2.0)
        return 0.94 + 0.06 * math.sin(p * math.pi), yaw, -5.0 * math.sin(p * math.pi), 2.5 * math.sin(p * math.pi * 2) * (1 - p), int(-16 + 32 * ease), int(-9 * bob)
    # Hero motion: continuous smooth 3D studio turntable sway!
    yaw = 18.0 * math.sin(p * math.pi * 2.0)
    pitch = 5.5 * math.cos(p * math.pi * 2.0)
    roll = 2.0 * math.sin(p * math.pi * 2.0)
    if mode == "pan_lr":
        return 0.94 + 0.06 * ease, yaw * 0.85, pitch, roll, int(-30 + 60 * ease), int(-8 * bob)
    return 0.90 + 0.14 * ease, yaw, pitch, roll, int(12 * math.sin(p * math.pi * 2)), int(-10 * bob)

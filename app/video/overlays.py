from __future__ import annotations

import math
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.video.visual_fx import WIDTH, ease_out_back, load_font


class ShotOverlayRenderer:
    """Draws distinct Hook / Hero / CTA typography, badges, progress bar, and transitions."""

    def __init__(self, brand_name: str, accent_rgb: tuple[int, int, int]) -> None:
        self.brand_name = brand_name.upper()
        self.accent_rgb = accent_rgb
        self.f_brand, self.f_badge, self.f_kick = load_font(20), load_font(16), load_font(18)
        self.f_title, self.f_sub, self.f_price, self.f_cta = load_font(40), load_font(26), load_font(34), load_font(28)

    @staticmethod
    def _centered(d: ImageDraw.ImageDraw, text: str, y: int, font, fill, shadow: int = 165) -> int:
        bb = d.textbbox((0, 0), text, font=font)
        lx = (WIDTH - (bb[2] - bb[0])) // 2
        d.text((lx + 2, y + 3), text, font=font, fill=(0, 0, 0, shadow))
        d.text((lx, y), text, font=font, fill=fill)
        return bb[3] - bb[1]

    @staticmethod
    def _pill(d: ImageDraw.ImageDraw, text: str, cx: int, y: int, font, fill, outline=None, px: int = 16, py: int = 8, r: int = 20, w: int = 2) -> None:
        bb = d.textbbox((0, 0), text, font=font)
        pw, ph = bb[2] - bb[0] + px * 2, bb[3] - bb[1] + py * 2
        d.rounded_rectangle([cx - pw // 2, y, cx + pw // 2, y + ph], radius=r, fill=fill, outline=outline, width=w)
        d.text((cx - pw // 2 + px, y + py), text, font=font, fill=(255, 255, 255, 248))

    def _chrome(self, d: ImageDraw.ImageDraw, shot_idx: int, p: float, badge: str) -> None:
        gap, mx = 8, 28
        sw = (WIDTH - 2 * mx - gap * 2) // 3
        for i in range(3):
            x0 = mx + i * (sw + gap)
            d.rounded_rectangle([x0, 20, x0 + sw, 25], radius=3, fill=(255, 255, 255, 70))
            if i < shot_idx:
                d.rounded_rectangle([x0, 20, x0 + sw, 25], radius=3, fill=(255, 255, 255, 240))
            elif i == shot_idx:
                d.rounded_rectangle([x0, 20, x0 + max(6, int(sw * min(1.0, max(0.0, p)))), 25], radius=3, fill=(*self.accent_rgb, 255))
        bb = d.textbbox((0, 0), self.brand_name, font=self.f_brand)
        d.rounded_rectangle([32, 42, 66 + bb[2] - bb[0], 84], radius=21, fill=(12, 16, 28, 210), outline=(*self.accent_rgb, 215), width=2)
        d.text((49, 52), self.brand_name, font=self.f_brand, fill=(255, 255, 255, 248))
        if badge:
            mb = d.textbbox((0, 0), badge, font=self.f_badge)
            mw = mb[2] - mb[0] + 24
            d.rounded_rectangle([WIDTH - 32 - mw, 45, WIDTH - 32, 81], radius=18, fill=(*self.accent_rgb, 232) if "I2V" in badge else (20, 28, 46, 200), outline=(255, 255, 255, 95), width=1)
            d.text((WIDTH - 20 - mw, 54), badge, font=self.f_badge, fill=(255, 255, 255, 248))

    def render(self, frame_rgb: Image.Image, *, role: str, on_screen_text: str, product_title: str, price_label: str, motion_badge: str, progress: float, shot_index: int = 0) -> Image.Image:
        out, overlay = frame_rgb.convert("RGBA"), Image.new("RGBA", frame_rgb.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        self._chrome(d, shot_index, progress, motion_badge)
        slide = int((1.0 - min(1.0, ease_out_back(min(1.0, progress * 3.4)))) * 30)
        alpha = int(255 * min(1.0, progress * 4.2 + 0.15))
        title = (product_title or on_screen_text.split("•")[0]).strip().upper()
        lines = textwrap.wrap(title, width=18)[:2]

        if role == "hook":
            self._pill(d, "JUST DROPPED", WIDTH // 2, 122 + slide, self.f_kick, (*self.accent_rgb, int(alpha * 0.92)), py=7, r=17)
            yc = 170 + slide
            for ln in lines:
                yc += self._centered(d, ln, yc, self.f_title, (255, 255, 255, alpha), int(alpha * 0.72)) + 10
            if (sub := on_screen_text.strip()[:34].upper()) and sub != title:
                self._pill(d, sub, WIDTH // 2, 892, self.f_kick, (12, 16, 28, 215), (255, 255, 255, 95))
        elif role == "hero_motion":
            self._centered(d, "FEATURED PICK", 124 + slide // 2, self.f_kick, (*self.accent_rgb, alpha), int(alpha * 0.5))
            yc = 154 + slide
            for ln in lines:
                yc += self._centered(d, ln, yc, self.f_title, (255, 255, 255, alpha), int(alpha * 0.72)) + 10
            if price_label:
                self._pill(d, f"•  {price_label}", WIDTH // 2, 886, self.f_price, (12, 16, 28, 228), (*self.accent_rgb, 235), px=26, py=11, r=30, w=3)
        else:
            yc = 132 + slide
            for ln in lines:
                yc += self._centered(d, ln, yc, self.f_title, (255, 255, 255, alpha), int(alpha * 0.72)) + 10
            if price_label:
                self._centered(d, f"ONLY {price_label}", yc + 4, self.f_sub, (226, 232, 240, alpha), int(alpha * 0.55))
            pulse = int(5 * math.sin(progress * math.pi * 5))
            glow = Image.new("RGBA", out.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).rounded_rectangle([180 - pulse, 872 - pulse, 540 + pulse, 956 + pulse], radius=40, fill=(*self.accent_rgb, 115))
            out = Image.alpha_composite(out, glow.filter(ImageFilter.GaussianBlur(14)))
            self._pill(d, "SHOP NOW  ->", WIDTH // 2, 880 - pulse, self.f_cta, (*self.accent_rgb, 250), (255, 255, 255, 235), px=36 + pulse, py=18 + pulse, r=36, w=3)

        combined = Image.alpha_composite(out, overlay).convert("RGB")
        if progress < 0.08 or progress > 0.94:
            arr = np.asarray(combined, dtype=np.float32)
            f = progress / 0.08 if progress < 0.08 else (1.0 - progress) / 0.06
            arr = arr * (0.35 + 0.65 * f) if (progress < 0.08 and role == "hook") else (arr * (1 - (1 - f) * 0.28) + 255 * ((1 - f) * 0.28) if progress < 0.08 else arr * (0.62 + 0.38 * f))
            return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        return combined


def draw_shot_overlay(frame_rgb: Image.Image, *, role: str, on_screen_text: str, product_title: str, brand_name: str, price_label: str, accent_rgb: tuple[int, int, int], motion_badge: str, progress: float, shot_index: int = 0) -> Image.Image:
    return ShotOverlayRenderer(brand_name, accent_rgb).render(frame_rgb, role=role, on_screen_text=on_screen_text, product_title=product_title, price_label=price_label, motion_badge=motion_badge, progress=progress, shot_index=shot_index)

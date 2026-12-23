from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT, FPS = 720, 1280, 30


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def hex_to_rgb(hx: str, default: tuple[int, int, int] = (139, 92, 246)) -> tuple[int, int, int]:
    c = hx.strip().lstrip("#")
    try:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)) if len(c) == 6 else default
    except ValueError:
        return default


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 + 2.70158 * ((t - 1.0) ** 3) + 1.70158 * ((t - 1.0) ** 2)


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


class StudioBackdrop:
    """Animated studio gradient with rotating light rays, bokeh depth, floating motes, and card sheen."""

    _MOTES = [(80 + (i * 97) % 560, (i * 173) % HEIGHT, 2 + (i % 4), 0.35 + (i % 5) * 0.14) for i in range(18)]

    def __init__(self, ref_img: Image.Image | None, accent_rgb: tuple[int, int, int], role: str) -> None:
        self.accent_rgb, self.role = accent_rgb, role
        self.top, self.bot, self.glow = self._palette(ref_img)
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
        yn, xn = yy / HEIGHT, xx / WIDTH
        mix = {"hook": 0.75 * yn + 0.25 * xn, "cta": 0.85 * (1 - yn) * 0.35 + yn * 0.65 + 0.2 * (1 - xn)}.get(role, yn)
        self.base = Image.fromarray((self.top * (1 - np.clip(mix, 0, 1)[:, :, None]) + self.bot * np.clip(mix, 0, 1)[:, :, None]).astype(np.uint8))

    def _palette(self, im: Image.Image | None) -> tuple[np.ndarray, np.ndarray, tuple[int, int, int]]:
        if im is None:
            return np.array([25, 32, 58], np.float32), np.array([10, 14, 26], np.float32), self.accent_rgb
        arr = np.asarray(im.resize((48, 48)), dtype=np.float32).reshape(-1, 3)
        mask = ((arr.max(1) - arr.min(1)) > 18) & (arr.mean(1) > 25) & (arr.mean(1) < 235)
        prod = arr[mask].mean(0) if mask.sum() > 25 else arr.mean(0)
        top = np.clip(prod * 0.34 + np.array(self.accent_rgb) * 0.28 + np.array([12, 16, 30]) * 0.38, 16, 134)
        bot = np.clip(prod * 0.14 + np.array([8, 11, 22]) * 0.86, 8, 52)
        return top, bot, tuple(int(np.clip(prod[i] * 0.55 + self.accent_rgb[i] * 0.45, 55, 248)) for i in range(3))  # type: ignore[return-value]

    def _draw_rotating_rays(self, out: Image.Image, p: float) -> Image.Image:
        rays = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        rd, cx, cy = ImageDraw.Draw(rays), WIDTH // 2, 568
        base_ang = p * 52.0 + {"hook": 15.0, "hero_motion": 0.0, "cta": 30.0}.get(self.role, 0.0)
        for k in range(6):
            a0 = math.radians(base_ang + k * 60.0)
            a1 = a0 + math.radians(16.0)
            pts = [(cx, cy), (cx + int(780 * math.cos(a0)), cy + int(780 * math.sin(a0))), (cx + int(780 * math.cos(a1)), cy + int(780 * math.sin(a1)))]
            rd.polygon(pts, fill=(*(self.accent_rgb if k % 2 == 0 else self.glow), 20))
        return Image.alpha_composite(out, rays.filter(ImageFilter.GaussianBlur(28)))

    def render_frame(self, p: float) -> Image.Image:
        fx, pulse = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0)), 1.0 + 0.10 * math.sin(p * math.pi * 2)
        d, cx, cy = ImageDraw.Draw(fx), int(WIDTH * 0.5 + 36 * math.sin(p * math.pi * 1.5)), int(575 + 22 * math.cos(p * math.pi * 2))
        d.ellipse([cx - int(300 * pulse), cy - int(330 * pulse), cx + int(300 * pulse), cy + int(330 * pulse)], fill=(*self.glow, 88))
        ph = {"hook": 0.0, "hero_motion": 1.7, "cta": 3.2}.get(self.role, 0.0)
        for ox, oy, rad, alpha, sx, sy in ((110, 260, 120, 52, 0.9, 1.0), (615, 420, 138, 44, -0.7, 0.8), (150, 950, 145, 46, 0.6, -1.1), (585, 1020, 105, 55, -1.0, -0.7)):
            px, py = int(ox + 52 * math.sin(p * math.pi * 2 * sx + ph)), int(oy + 42 * math.cos(p * math.pi * 2 * sy + ph))
            d.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(*(self.accent_rgb if ox > 300 else self.glow), alpha))
        out = self._draw_rotating_rays(Image.alpha_composite(self.base.convert("RGBA"), fx.filter(ImageFilter.GaussianBlur(70))), p)

        # Upward-drifting glowing dust motes
        motes = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        md = ImageDraw.Draw(motes)
        for mx, my, mr, spd in self._MOTES:
            py = int((my - p * 340 * spd) % HEIGHT)
            px = int(mx + 14 * math.sin(p * math.pi * 3 + my * 0.02))
            md.ellipse([px - mr, py - mr, px + mr, py + mr], fill=(255, 255, 255, 95))
        out = Image.alpha_composite(out, motes)
        gd = ImageDraw.Draw(out)
        gd.line([(36, 108), (118, 108)], fill=(*self.accent_rgb, 110), width=3)
        gd.line([(WIDTH - 118, 108), (WIDTH - 36, 108)], fill=(255, 255, 255, 65), width=2)
        return out.convert("RGB")

    @staticmethod
    def rounded_card(im: Image.Image, max_w: int, max_h: int, radius: int = 38) -> Image.Image:
        work = im.convert("RGB")
        r = min(max_w / work.width, max_h / work.height)
        resized = work.resize((max(1, int(work.width * r)), max(1, int(work.height * r))), Image.Resampling.LANCZOS)
        mask = Image.new("L", resized.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, resized.width, resized.height], radius=radius, fill=255)
        rgba = resized.convert("RGBA")
        rgba.putalpha(mask)
        return rgba

    def style_card(self, card: Image.Image, p: float) -> Image.Image:
        w, h, out = card.width, card.height, card.copy()
        if 0.0 <= (sp := p * 1.35 - 0.1) <= 1.15:
            sheen, sx = Image.new("RGBA", (w, h), (0, 0, 0, 0)), int(-180 + (w + 360) * sp)
            ImageDraw.Draw(sheen).polygon([(sx, 0), (sx + 84, 0), (sx - 125, h), (sx - 209, h)], fill=(255, 255, 255, 58))
            sheen = sheen.filter(ImageFilter.GaussianBlur(9))
            sheen.putalpha(Image.fromarray(np.minimum(np.asarray(sheen.split()[3]), np.asarray(out.split()[3]))))
            out = Image.alpha_composite(out, sheen)
        border = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(border)
        bd.rounded_rectangle([1, 1, w - 2, h - 2], radius=38, outline=(255, 255, 255, 130), width=3)
        bd.rounded_rectangle([5, 5, w - 6, h - 6], radius=34, outline=(*self.accent_rgb, 115 if self.role != "cta" else 185), width=2)
        return Image.alpha_composite(out, border)

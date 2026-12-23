from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.core.auth import seed_demo_brands
from app.core.config import settings
from app.core.database import Database


def make_product_photo(path: Path, color: tuple[int, int, int] = (50, 90, 210), shape: str = "hoodie") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (600, 600), (242, 244, 248))
    d = ImageDraw.Draw(im)
    if shape == "hoodie":
        d.rounded_rectangle([160, 140, 440, 480], radius=32, fill=color)
        d.rounded_rectangle([100, 165, 175, 360], radius=24, fill=color)
        d.rounded_rectangle([425, 165, 500, 360], radius=24, fill=color)
        d.ellipse([235, 95, 365, 195], fill=color)
        d.rectangle([250, 250, 350, 300], fill=(255, 255, 255))
    else:
        d.ellipse([140, 140, 460, 460], fill=color)
        d.rectangle([220, 260, 380, 340], fill=(255, 255, 255))
    im.save(path, quality=95)
    return path


def make_synthetic_clip(path: Path, frame_rgb: np.ndarray, num_frames: int = 18, fps: int = 12) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    h, w = frame_rgb.shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    for i in range(num_frames):
        # tiny natural brightness/shift shimmer
        shifted = np.roll(bgr, shift=(i % 3) - 1, axis=1)
        writer.write(shifted)
    writer.release()
    return path


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    test_db = Database(data_dir / "test.db")
    seed_demo_brands(test_db)
    return test_db

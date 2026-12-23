from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


def _center_crop(img_bgr: np.ndarray, size: int = 256) -> np.ndarray:
    h, w = img_bgr.shape[:2]
    side = int(min(h, w) * 0.72)
    y0, x0 = max(0, (h - side) // 2), max(0, (w - side) // 2)
    return cv2.resize(img_bgr[y0 : y0 + side, x0 : x0 + side], (size, size), interpolation=cv2.INTER_AREA)


def _phash(img_bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(cv2.resize(img_bgr, (32, 32), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    low = cv2.dct(np.float32(gray))[:8, :8]
    return (low > np.median(low[1:, :])).flatten()


def compare_frame_pair(ref_bgr: np.ndarray, frame_bgr: np.ndarray) -> tuple[float, float, float]:
    """Return (color_corr, edge_overlap, phash_similarity) normalized to [0, 1]."""
    ref_c, frm_c = _center_crop(ref_bgr), _center_crop(frame_bgr)
    hr = cv2.normalize(cv2.calcHist([cv2.cvtColor(ref_c, cv2.COLOR_BGR2HSV)], [0, 1], None, [24, 16], [0, 180, 0, 256]), None, 0, 1, cv2.NORM_MINMAX)
    hf = cv2.normalize(cv2.calcHist([cv2.cvtColor(frm_c, cv2.COLOR_BGR2HSV)], [0, 1], None, [24, 16], [0, 180, 0, 256]), None, 0, 1, cv2.NORM_MINMAX)
    color_corr = max(0.0, min(1.0, 1.0 - float(cv2.compareHist(hr, hf, cv2.HISTCMP_BHATTACHARYYA))))

    ref_e = cv2.GaussianBlur(cv2.dilate(cv2.Canny(cv2.cvtColor(ref_c, cv2.COLOR_BGR2GRAY), 50, 150), np.ones((7, 7), np.uint8)).astype(np.float32), (11, 11), 0)
    frm_e = cv2.GaussianBlur(cv2.dilate(cv2.Canny(cv2.cvtColor(frm_c, cv2.COLOR_BGR2GRAY), 50, 150), np.ones((7, 7), np.uint8)).astype(np.float32), (11, 11), 0)
    if ref_e.std() < 1e-3 or frm_e.std() < 1e-3:
        edge_overlap = 0.0
    else:
        edge_overlap = max(0.0, min(1.0, float(cv2.matchTemplate(cv2.copyMakeBorder(frm_e, 18, 18, 18, 18, cv2.BORDER_CONSTANT, value=0), ref_e, cv2.TM_CCOEFF_NORMED).max())))

    h1, h2 = _phash(ref_c), _phash(frm_c)
    return color_corr, edge_overlap, max(0.0, min(1.0, 1.0 - float(np.count_nonzero(h1 != h2)) / len(h1)))


def extract_keyframes(video_path: str, out_dir: Path, count: int = 3) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    paths: list[str] = []
    if total > 0:
        for i, pos in enumerate(int(total * f) for f in np.linspace(0.15, 0.85, count)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(max(0, pos), total - 1))
            ok, frame = cap.read()
            if ok and frame is not None:
                p = out_dir / f"frame_{i + 1}.jpg"
                cv2.imwrite(str(p), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                paths.append(str(p))
    cap.release()
    return paths


def save_comparison_sheet(ref_path: str, frame_paths: list[str], out_path: Path, verdict_label: str, score_line: str) -> str:
    tile_w, tile_h, header_h = 260, 320, 68
    canvas = Image.new("RGB", ((1 + len(frame_paths)) * tile_w + (2 + len(frame_paths)) * 14, tile_h + header_h + 24), (15, 23, 42))
    draw = ImageDraw.Draw(canvas)
    color = (34, 197, 94) if "PASS" in verdict_label else (239, 68, 68)
    draw.rectangle([14, 12, canvas.width - 14, 54], fill=(30, 41, 59))
    draw.text((26, 20), f"CRITIC VERDICT: {verdict_label}", fill=color)
    draw.text((26, 36), score_line, fill=(226, 232, 240))
    for i, (label, path) in enumerate([("REAL PRODUCT PHOTO", ref_path)] + [(f"VIDEO FRAME {j + 1}", fp) for j, fp in enumerate(frame_paths)]):
        x = 14 + i * (tile_w + 14)
        try:
            im = Image.open(path).convert("RGB")
            im.thumbnail((tile_w, tile_h - 26))
            box = Image.new("RGB", (tile_w, tile_h - 26), (30, 41, 59))
            box.paste(im, ((tile_w - im.width) // 2, (tile_h - 26 - im.height) // 2))
            canvas.paste(box, (x, header_h))
        except Exception:
            draw.rectangle([x, header_h, x + tile_w, header_h + tile_h - 26], fill=(51, 65, 85))
        draw.text((x + 8, header_h + tile_h - 20), label, fill=(203, 213, 225))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=90)
    return str(out_path)

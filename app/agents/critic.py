from __future__ import annotations

import time
from pathlib import Path

import cv2

from app.agents.base import BaseAgent
from app.agents.critic_metrics import compare_frame_pair, extract_keyframes, save_comparison_sheet
from app.core.database import Database
from app.core.models import CriticVerdict


class CriticAgent(BaseAgent):
    """Compares generated clip keyframes against the real product photo to detect drift."""

    agent_name = "critic_agent"

    def run(
        self, *, reference_image_path: str, clip_video_path: str, out_dir: Path,
        motion_mode: str, brand_id: str, attempt_number: int = 1,
        batch_id: str = "", reel_id: str = "", shot_id: str = "",
    ) -> CriticVerdict:
        t0, ref_bgr = time.monotonic(), cv2.imread(reference_image_path)
        if ref_bgr is None:
            return CriticVerdict(status="needs_person", shape_ok=False, color_ok=False, logo_text_ok=False, similarity_score=0.0, color_corr=0.0, edge_overlap=0.0, phash_similarity=0.0, drifted_aspects=["missing_reference_photo"], explanation="Reference photo unreadable.")
        frames = extract_keyframes(clip_video_path, out_dir / "critic_frames", count=3)
        if not frames:
            return CriticVerdict(status="retry" if attempt_number == 1 else "needs_person", shape_ok=False, color_ok=False, logo_text_ok=False, similarity_score=0.0, color_corr=0.0, edge_overlap=0.0, phash_similarity=0.0, drifted_aspects=["unreadable_video_clip"], explanation="No frames decoded.")

        pairs = [compare_frame_pair(ref_bgr, fb) for fp in frames if (fb := cv2.imread(fp)) is not None]
        blend = lambda i: round(0.45 * (sum(p[i] for p in pairs) / len(pairs)) + 0.55 * min(p[i] for p in pairs), 3)
        color_s, edge_s, phash_s = blend(0), blend(1), blend(2)
        sim = round(0.40 * color_s + 0.25 * edge_s + 0.35 * phash_s, 3)
        color_ok, shape_ok, logo_ok = color_s >= 0.42, edge_s >= 0.22, phash_s >= 0.54
        drifted = [k for ok, k in ((color_ok, "color"), (shape_ok, "shape"), (logo_ok, "logo_or_composition")) if not ok]
        used_vllm, vnote, comp_path = False, "", out_dir / "critic_comparison.jpg"

        if motion_mode == "i2v_video":
            save_comparison_sheet(reference_image_path, frames, comp_path, "CHECKING...", f"color={color_s:.2f} shape={edge_s:.2f} phash={phash_s:.2f}")
            llm = self.call_llm_json('Tile 1 is REAL PHOTO, tiles 2-4 are video frames. Did shape, color, logo, or text change? Return JSON: {"shape_ok":true,"color_ok":true,"logo_text_ok":true,"drifted_aspects":[],"explanation":"one sentence"}', brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id, operation="vision_drift_check", image_paths=[str(comp_path)])
            if llm and isinstance(llm[0], dict):
                used_vllm, d = True, llm[0]
                shape_ok, color_ok, logo_ok = shape_ok and bool(d.get("shape_ok", True)), color_ok and bool(d.get("color_ok", True)), logo_ok and bool(d.get("logo_text_ok", True))
                drifted = list(dict.fromkeys(drifted + [str(x) for x in d.get("drifted_aspects", [])]))
                vnote = f" Vision LLM ({llm[1]}): {d.get('explanation', '')}"

        passed = color_ok and shape_ok and logo_ok and sim >= 0.44
        status = "pass" if passed else ("retry" if attempt_number == 1 else "needs_person")
        label = "PASS" if passed else ("FAIL -> RETRY" if status == "retry" else "NEEDS A PERSON")
        exp = f"Product matches photo (score {sim:.2f}).{vnote}" if passed else f"Drift ({', '.join(drifted) or 'low similarity'}): score {sim:.2f}.{vnote}"
        save_comparison_sheet(reference_image_path, frames, comp_path, label, f"score={sim:.2f} | color={color_s:.2f} | shape={edge_s:.2f} | phash={phash_s:.2f}")
        self.log_local(brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id, provider="local_cv" + ("+vision_llm" if used_vllm else ""), model="hsv-canny-phash-v1", operation="compare_frames_vs_photo", units=float(len(frames)), unit_type="frames", started_at=t0, status="ok" if passed else "drift_detected", metadata={"similarity": sim, "verdict": status})
        return CriticVerdict(status=status, shape_ok=shape_ok, color_ok=color_ok, logo_text_ok=logo_ok, similarity_score=sim, color_corr=color_s, edge_overlap=edge_s, phash_similarity=phash_s, drifted_aspects=drifted, explanation=exp, used_vision_llm=used_vllm, frame_paths=frames, comparison_image_path=str(comp_path), checked_by="cv+vision_llm" if used_vllm else "cv_critic")  # type: ignore[arg-type]


def run_critic_agent(*, reference_image_path: str, clip_video_path: str, out_dir: Path, motion_mode: str, brand_id: str, attempt_number: int = 1, batch_id: str = "", reel_id: str = "", shot_id: str = "", database: Database | None = None) -> CriticVerdict:
    return CriticAgent(database).run(reference_image_path=reference_image_path, clip_video_path=clip_video_path, out_dir=out_dir, motion_mode=motion_mode, brand_id=brand_id, attempt_number=attempt_number, batch_id=batch_id, reel_id=reel_id, shot_id=shot_id)

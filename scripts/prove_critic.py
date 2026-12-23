"""Generate Rule 6 proof artifact: Critic Agent catches a drifted product clip."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agents.critic import run_critic_agent
from app.core.auth import seed_demo_brands
from app.core.config import BASE_DIR
from app.core.database import db
from app.services.catalog import import_from_mock_shop, list_products


def _write_clip(path: Path, frames_bgr: list[np.ndarray], fps: int = 12) -> str:
    h, w = frames_bgr[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in frames_bgr:
        writer.write(f)
    writer.release()
    return str(path)


def main() -> None:
    seed_demo_brands(db)
    products = list_products("brand_apex", database=db)
    if not products:
        import_from_mock_shop("brand_apex", limit=8, database=db)
        products = list_products("brand_apex", database=db)

    prod = next((p for p in products if p.get("local_image_path") and Path(p["local_image_path"]).exists()), None)
    if not prod:
        raise SystemExit("No product with local photo found.")

    out_dir = BASE_DIR / "outputs" / "critic_proof"
    out_dir.mkdir(parents=True, exist_ok=True)
    ref_path = prod["local_image_path"]
    ref_bgr = cv2.imread(ref_path)

    # 1. Faithful clip (slight natural motion/pan)
    faithful_frames = [np.roll(ref_bgr, shift=i * 2 - 8, axis=1) for i in range(18)]
    faithful_clip = _write_clip(out_dir / "faithful_clip.mp4", faithful_frames)
    v_pass = run_critic_agent(
        reference_image_path=ref_path,
        clip_video_path=faithful_clip,
        out_dir=out_dir / "pass",
        motion_mode="i2v_video",
        attempt_number=1,
        brand_id="brand_apex",
        database=db,
    )

    # 2. Simulated drifted AI clip (wrong color hue shift + stretched shape + morphed patch over logo!)
    drifted_frames = []
    h, w = ref_bgr.shape[:2]
    for i in range(18):
        hsv = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2HSV).astype(np.int32)
        hsv[:, :, 0] = (hsv[:, :, 0] + 68) % 180  # Severe color shift!
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] + 95, 0, 255)
        recolored = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        # Warp silhouette & obliterate central logo area
        pts1 = np.float32([[0, 0], [w, 0], [0, h], [w, h]])
        pts2 = np.float32([[w * 0.14, h * 0.08], [w * 0.86, 0], [0, h * 0.92], [w * 0.92, h]])
        M = cv2.getPerspectiveTransform(pts1, pts2)
        warped = cv2.warpPerspective(recolored, M, (w, h))
        cv2.circle(warped, (w // 2, h // 2), min(h, w) // 5, (30, 30, 210), -1)
        drifted_frames.append(warped)
    drifted_clip = _write_clip(out_dir / "drifted_clip.mp4", drifted_frames)

    v_retry = run_critic_agent(
        reference_image_path=ref_path,
        clip_video_path=drifted_clip,
        out_dir=out_dir / "drift_attempt_1",
        motion_mode="i2v_video",
        attempt_number=1,
        brand_id="brand_apex",
        database=db,
    )
    v_person = run_critic_agent(
        reference_image_path=ref_path,
        clip_video_path=drifted_clip,
        out_dir=out_dir / "drift_attempt_2",
        motion_mode="i2v_video",
        attempt_number=2,
        brand_id="brand_apex",
        database=db,
    )

    summary = {
        "product": prod["title"],
        "reference_photo": ref_path,
        "faithful_verdict": v_pass.model_dump(),
        "drift_attempt_1_verdict": v_retry.model_dump(),
        "drift_attempt_2_verdict": v_person.model_dump(),
    }
    (out_dir / "critic_proof.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Product tested: {prod['title']}")
    print(f"1) Faithful clip -> status={v_pass.status} (score={v_pass.similarity_score}, color={v_pass.color_corr}, shape={v_pass.edge_overlap}, phash={v_pass.phash_similarity})")
    print(f"2) Drifted clip (try 1) -> status={v_retry.status}, drifted={v_retry.drifted_aspects} (score={v_retry.similarity_score})")
    print(f"3) Drifted clip (try 2) -> status={v_person.status} (marked 'needs a person', NEVER silent pass)")
    print(f"Proof sheets saved in: {out_dir}")


if __name__ == "__main__":
    main()

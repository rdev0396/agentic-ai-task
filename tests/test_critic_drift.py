"""Rule 6 Proof: Critic catches drifted/altered product clips (shape/color/wrong product)."""
from __future__ import annotations

import numpy as np
from PIL import Image

from app.agents.critic import run_critic_agent
from app.core.config import settings
from tests.conftest import make_product_photo, make_synthetic_clip


def test_critic_passes_faithful_and_catches_drifted_product(temp_db, tmp_path):
    brand_dir = settings.brand_dir("brand_apex")
    ref_photo = make_product_photo(brand_dir / "images" / "blue_hoodie.jpg", color=(35, 95, 220), shape="hoodie")

    # 1. Faithful video matches the real blue hoodie
    faithful_arr = np.asarray(Image.open(ref_photo).convert("RGB"))
    faithful_clip = make_synthetic_clip(tmp_path / "faithful.mp4", faithful_arr)
    v_pass = run_critic_agent(
        reference_image_path=str(ref_photo),
        clip_video_path=str(faithful_clip),
        out_dir=tmp_path / "out_pass",
        motion_mode="i2v_video",
        attempt_number=1,
        brand_id="brand_apex",
        database=temp_db,
    )
    assert v_pass.status == "pass", f"Expected pass on faithful clip, got {v_pass}"
    assert v_pass.color_ok and v_pass.shape_ok and v_pass.logo_text_ok

    # 2. Drifted video: wrong color (bright red) + wrong shape (circle)
    drifted_photo = make_product_photo(tmp_path / "red_circle.jpg", color=(230, 35, 45), shape="circle")
    drifted_arr = np.asarray(Image.open(drifted_photo).convert("RGB"))
    drifted_clip = make_synthetic_clip(tmp_path / "drifted.mp4", drifted_arr)
    v_retry = run_critic_agent(
        reference_image_path=str(ref_photo),
        clip_video_path=str(drifted_clip),
        out_dir=tmp_path / "out_retry",
        motion_mode="i2v_video",
        attempt_number=1,
        brand_id="brand_apex",
        database=temp_db,
    )
    assert v_retry.status == "retry", f"Expected retry on first drift, got {v_retry}"
    assert "color" in v_retry.drifted_aspects

    # 3. Still drifted on second attempt -> marked needs_person (never silent pass!)
    v_person = run_critic_agent(
        reference_image_path=str(ref_photo),
        clip_video_path=str(drifted_clip),
        out_dir=tmp_path / "out_person",
        motion_mode="i2v_video",
        attempt_number=2,
        brand_id="brand_apex",
        database=temp_db,
    )
    assert v_person.status == "needs_person"

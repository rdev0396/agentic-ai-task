"""Product Proof: Commenting on one shot redoes ONLY that shot (other 2 clips keep exact original mtime)."""
from __future__ import annotations

import os
import time

from app.core.config import settings
from app.services.batch_repo import create_or_get_batch
from app.services.catalog import upsert_products
from app.services.orchestrator import redo_single_shot, run_batch
from tests.conftest import make_product_photo


def test_redo_only_commented_shot(temp_db):
    img = make_product_photo(settings.brand_dir("brand_apex") / "images" / "redo.jpg", color=(60, 120, 200))
    upsert_products(
        "brand_apex",
        [{"external_id": "redo-1", "title": "Studio Tee", "price": 45.0, "tags": ["tee"], "local_image_path": str(img)}],
        database=temp_db,
    )
    batch, _ = create_or_get_batch(
        brand_id="brand_apex",
        target_count=1,
        max_video_seconds=0.0,
        max_video_credits=0,
        database=temp_db,
    )
    run_batch(batch["id"], "brand_apex", database=temp_db)

    with temp_db.readonly() as conn:
        reel = conn.execute("SELECT id FROM reels WHERE batch_id = ?", (batch["id"],)).fetchone()
        shots = conn.execute("SELECT shot_index, clip_path, on_screen_text FROM shots WHERE reel_id = ? ORDER BY shot_index", (reel["id"],)).fetchall()
    assert len(shots) == 3
    mtimes_before = {s["shot_index"]: os.path.getmtime(s["clip_path"]) for s in shots}

    time.sleep(0.05)
    redo_single_shot(
        brand_id="brand_apex",
        reel_id=reel["id"],
        shot_index=0,
        comment="NEW DROP TODAY",
        database=temp_db,
    )

    with temp_db.readonly() as conn:
        shots_after = conn.execute("SELECT shot_index, clip_path, on_screen_text, user_comment FROM shots WHERE reel_id = ? ORDER BY shot_index", (reel["id"],)).fetchall()

    # Shot 0 MUST be updated
    assert shots_after[0]["user_comment"] == "NEW DROP TODAY"
    assert "NEW DROP TODAY" in shots_after[0]["on_screen_text"]
    assert os.path.getmtime(shots_after[0]["clip_path"]) > mtimes_before[0]

    # Shots 1 and 2 MUST be untouched (exact same file mtime!)
    assert os.path.getmtime(shots_after[1]["clip_path"]) == mtimes_before[1]
    assert os.path.getmtime(shots_after[2]["clip_path"]) == mtimes_before[2]

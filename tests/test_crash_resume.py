"""Rule 4 Proof: Crash mid-batch, then restart -> resumes and finished clips are NOT made again."""
from __future__ import annotations

import os
import pytest

from app.core.config import settings
from app.services.batch_repo import create_or_get_batch
from app.services.catalog import upsert_products
from app.services.orchestrator import SimulatedCrashError, run_batch
from tests.conftest import make_product_photo


def test_crash_mid_batch_resumes_without_remaking_finished_clips(temp_db):
    img = make_product_photo(settings.brand_dir("brand_apex") / "images" / "resume.jpg")
    upsert_products(
        "brand_apex",
        [{"external_id": f"r-{i}", "title": f"Resume Item {i}", "price": 60.0 + i, "tags": ["drop"], "local_image_path": str(img)} for i in range(4)],
        database=temp_db,
    )
    batch, _ = create_or_get_batch(
        brand_id="brand_apex",
        target_count=4,
        max_video_seconds=0.0,
        max_video_credits=0,
        database=temp_db,
    )
    bid = batch["id"]

    # Crash intentionally after 2 of 4 reels finish
    with pytest.raises(SimulatedCrashError):
        run_batch(bid, "brand_apex", database=temp_db, crash_after_reels=2)

    with temp_db.readonly() as conn:
        done_shots = conn.execute(
            "SELECT id, clip_path FROM shots WHERE batch_id = ? AND status = 'done'",
            (bid,),
        ).fetchall()
        ready_reels = conn.execute(
            "SELECT id, final_video_path FROM reels WHERE batch_id = ? AND status = 'ready'",
            (bid,),
        ).fetchall()

    assert len(ready_reels) == 2
    assert len(done_shots) == 6
    mtimes_before = {r["id"]: os.path.getmtime(r["clip_path"]) for r in done_shots}

    # Restart / resume the batch
    final = run_batch(bid, "brand_apex", database=temp_db, max_workers=2)
    assert final["status"] == "completed"

    with temp_db.readonly() as conn:
        all_ready = conn.execute("SELECT COUNT(*) FROM reels WHERE batch_id = ? AND status = 'ready'", (bid,)).fetchone()[0]
        resumed_shots = conn.execute("SELECT id, clip_path FROM shots WHERE batch_id = ?", (bid,)).fetchall()
    assert all_ready == 4
    # Verify previously finished clips kept their EXACT original mtime (never regenerated!)
    for sr in resumed_shots:
        if sr["id"] in mtimes_before:
            assert os.path.getmtime(sr["clip_path"]) == mtimes_before[sr["id"]]

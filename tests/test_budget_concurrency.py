"""Rule 3 Proof: Hard budget (seconds & credits) NEVER goes over limit even under concurrent execution."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from app.services.batch_repo import create_or_get_batch
from app.services.catalog import upsert_products


def test_hard_budget_never_exceeded_under_concurrency(temp_db):
    upsert_products(
        "brand_apex",
        [{"external_id": f"item-{i}", "title": f"Item {i}", "price": 49.0} for i in range(5)],
        database=temp_db,
    )
    # Hard limit: 6.0 seconds and 2 credits (each shot requests 3.0s / 1 credit)
    batch, _ = create_or_get_batch(
        brand_id="brand_apex",
        target_count=5,
        max_video_seconds=6.0,
        max_video_credits=2,
        database=temp_db,
    )
    bid = batch["id"]

    barrier = threading.Barrier(8)
    granted: list[int] = []
    lock = threading.Lock()

    def worker(idx: int) -> None:
        barrier.wait()  # Release all 8 threads at the EXACT same instant!
        ok = temp_db.try_reserve_video_budget(
            brand_id="brand_apex",
            batch_id=bid,
            reel_id=f"reel_{idx}",
            shot_id=f"shot_{idx}",
            video_seconds=3.0,
            video_credits=1,
            reason=f"concurrent try {idx}",
        )
        if ok:
            time.sleep(0.03)
            temp_db.commit_video_budget(
                brand_id="brand_apex",
                batch_id=bid,
                reel_id=f"reel_{idx}",
                shot_id=f"shot_{idx}",
                video_seconds=3.0,
                video_credits=1,
            )
            with lock:
                granted.append(idx)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))

    assert len(granted) == 2, f"Expected strictly 2 grants within 6s/2cr budget, got {len(granted)}"
    with temp_db.readonly() as conn:
        row = conn.execute("SELECT used_video_seconds, used_video_credits, reserved_video_seconds, reserved_video_credits FROM batches WHERE id = ?", (bid,)).fetchone()
    assert float(row["used_video_seconds"]) == 6.0
    assert int(row["used_video_credits"]) == 2
    assert float(row["reserved_video_seconds"]) == 0.0
    assert int(row["reserved_video_credits"]) == 0

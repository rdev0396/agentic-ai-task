"""Rule 2 Proof: Re-submitting the same batch (or a double-click) creates NO duplicate jobs or AI calls."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.services.batch_repo import create_or_get_batch
from app.services.catalog import upsert_products
from app.services.orchestrator import run_batch
from tests.conftest import make_product_photo


def test_batch_idempotency_no_duplicate_jobs_or_ai_calls(temp_db):
    img = make_product_photo(settings.brand_dir("brand_apex") / "images" / "p1.jpg")
    upsert_products(
        "brand_apex",
        [{"external_id": f"sku-{i}", "title": f"Product {i}", "price": 55.0 + i, "tags": ["apparel"], "local_image_path": str(img)} for i in range(5)],
        database=temp_db,
    )

    # Simulate 6 concurrent double-clicks hitting create_or_get_batch at once
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: create_or_get_batch(brand_id="brand_apex", target_count=5, max_video_seconds=0.0, max_video_credits=0, database=temp_db), range(6)))

    batch_ids = {b["id"] for b, _created in results}
    created_count = sum(1 for _b, created in results if created)

    assert len(batch_ids) == 1, f"Expected 1 unique batch ID, got {batch_ids}"
    assert created_count == 1, f"Expected exactly 1 creation, got {created_count}"

    bid = next(iter(batch_ids))
    # Verify running again does not create duplicate planner/director/budget AI calls
    run_batch(bid, "brand_apex", database=temp_db, max_workers=2)
    with temp_db.readonly() as conn:
        calls_first = conn.execute("SELECT COUNT(*) FROM ai_calls WHERE batch_id = ?", (bid,)).fetchone()[0]
        reels_first = conn.execute("SELECT COUNT(*) FROM reels WHERE batch_id = ?", (bid,)).fetchone()[0]

    # Re-submit & re-run the exact same batch
    b2, created2 = create_or_get_batch(brand_id="brand_apex", target_count=5, max_video_seconds=0.0, max_video_credits=0, database=temp_db)
    assert created2 is False
    assert b2["id"] == bid
    run_batch(b2["id"], "brand_apex", database=temp_db, max_workers=2)

    with temp_db.readonly() as conn:
        calls_second = conn.execute("SELECT COUNT(*) FROM ai_calls WHERE batch_id = ?", (bid,)).fetchone()[0]
        reels_second = conn.execute("SELECT COUNT(*) FROM reels WHERE batch_id = ?", (bid,)).fetchone()[0]

    assert reels_first == reels_second == 5
    assert calls_second == calls_first, f"Duplicate AI calls occurred on resubmit: {calls_first} -> {calls_second}"

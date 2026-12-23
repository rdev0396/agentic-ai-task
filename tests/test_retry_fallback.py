"""Rule 5 Proof: Provider failure or 429 backs off and retries with a cap, then falls back — never silent pass."""
from __future__ import annotations

from app.core.config import settings
from app.providers.audit import RateLimitError, call_with_retry
from app.services.batch_repo import create_or_get_batch
from app.services.catalog import upsert_products
from app.services.orchestrator import run_batch
from tests.conftest import make_product_photo


def test_429_backoff_cap_and_explicit_fallback(temp_db):
    # Part A: Unit proof of capped exponential backoff on 429
    sleep_delays: list[float] = []
    attempts_seen = 0

    def always_429(_attempt: int):
        nonlocal attempts_seen
        attempts_seen += 1
        raise RateLimitError("HTTP 429 Too Many Requests")

    try:
        call_with_retry(
            always_429,
            brand_id="brand_apex",
            agent="video_maker",
            provider="hf_zerogpu",
            model="test-i2v",
            operation="image_to_video",
            max_retries=2,
            backoff_base_sec=0.25,
            sleep_fn=lambda d: sleep_delays.append(d),
            database=temp_db,
        )
        assert False, "Expected RateLimitError to propagate after capped retries"
    except RateLimitError:
        pass

    assert attempts_seen == 3  # 1 initial + 2 retries
    assert len(sleep_delays) == 2
    assert sleep_delays[1] > sleep_delays[0]  # Exponential backoff grew

    # Part B: End-to-end orchestrator falls back to cheap motion (never silent pass!) and refunds budget
    img = make_product_photo(settings.brand_dir("brand_apex") / "images" / "fallback.jpg")
    upsert_products(
        "brand_apex",
        [{"external_id": "fb-1", "title": "Fallback Hoodie", "price": 88.0, "tags": ["hoodie"], "local_image_path": str(img)}],
        database=temp_db,
    )
    batch, _ = create_or_get_batch(
        brand_id="brand_apex",
        target_count=1,
        max_video_seconds=3.0,
        max_video_credits=1,
        database=temp_db,
    )
    run_batch(batch["id"], "brand_apex", database=temp_db, i2v_fn=always_429)

    with temp_db.readonly() as conn:
        b = conn.execute("SELECT used_video_seconds, used_video_credits FROM batches WHERE id = ?", (batch["id"],)).fetchone()
        hero = conn.execute("SELECT motion_mode, critic_status, error, budget_reason FROM shots WHERE batch_id = ? AND role = 'hero_motion'", (batch["id"],)).fetchone()
        rate_limited = conn.execute("SELECT COUNT(*) FROM ai_calls WHERE batch_id = ? AND status = 'rate_limited_429'", (batch["id"],)).fetchone()[0]

    assert float(b["used_video_seconds"]) == 0.0  # Refunded!
    assert int(b["used_video_credits"]) == 0
    assert hero["motion_mode"] == "ken_burns_zoom"
    assert hero["critic_status"] == "fallback_cheap_motion" or "fell back" in hero["error"].lower()
    assert "429" in hero["error"]
    assert rate_limited >= 3

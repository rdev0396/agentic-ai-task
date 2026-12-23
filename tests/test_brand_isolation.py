"""Rule 1 Proof: Two brands never see each other's catalog, reels, or files.
Brand identity comes strictly from the signed session cookie, NEVER from the request.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import create_app
from app.services.catalog import upsert_products
from tests.conftest import make_product_photo


def test_strict_brand_isolation(temp_db):
    # Create a real photo & dummy reel strictly inside Brand B's tenant folder
    img_b = make_product_photo(settings.brand_dir("brand_luma") / "images" / "luma_secret.jpg", color=(240, 100, 30))
    prods_b = upsert_products(
        "brand_luma",
        [{
            "external_id": "luma-secret-1",
            "title": "Luma Secret Jacket",
            "price": 199.0,
            "currency": "USD",
            "tags": ["exclusive"],
            "local_image_path": str(img_b),
        }],
        database=temp_db,
    )
    prod_b_id = prods_b[0]["id"]

    # Insert a Brand B reel & file
    reel_b_file = settings.brand_dir("brand_luma") / "secret_reel.mp4"
    reel_b_file.write_bytes(b"fake-mp4-bytes-luma")
    with temp_db.transaction(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO batches (id, brand_id, idempotency_key, status, target_count, max_video_seconds, max_video_credits, created_at, updated_at)
            VALUES ('batch_b', 'brand_luma', 'idem_b', 'completed', 1, 9.0, 3, '2026-01-01', '2026-01-01')
            """
        )
        conn.execute(
            """
            INSERT INTO reels (id, brand_id, batch_id, product_id, pick_rank, title, status, final_video_path, created_at, updated_at)
            VALUES ('reel_b_secret', 'brand_luma', 'batch_b', ?, 1, 'Luma Secret Reel', 'ready', ?, '2026-01-01', '2026-01-01')
            """,
            (prod_b_id, str(reel_b_file)),
        )

    app = create_app(database=temp_db)
    client_a = TestClient(app)
    client_b = TestClient(app)

    # Unauthenticated access is blocked
    assert client_a.get("/api/catalog").status_code == 401
    assert client_a.get("/api/media/reel/reel_b_secret").status_code == 401

    # Login as Brand A (Apex) and Brand B (Luma)
    assert client_a.post("/api/auth/login", json={"email": "apex@demo.local", "password": "apex-demo-123"}).status_code == 200
    assert client_b.post("/api/auth/login", json={"email": "luma@demo.local", "password": "luma-demo-123"}).status_code == 200

    # Brand B sees its own data
    assert len(client_b.get("/api/catalog").json()["products"]) == 1
    assert client_b.get("/api/media/reel/reel_b_secret").status_code == 200
    assert client_b.get(f"/api/media/product/{prod_b_id}").status_code == 200

    # Brand A sees ZERO of Brand B's data — even if it tries spoofing brand_id in query/header!
    cat_a = client_a.get("/api/catalog?brand_id=brand_luma", headers={"X-Brand-Id": "brand_luma"}).json()
    assert cat_a["brand_id"] == "brand_apex"
    assert cat_a["products"] == []
    assert client_a.get("/api/reels").json()["reels"] == []
    assert client_a.get("/api/reels/reel_b_secret").status_code == 404
    assert client_a.get("/api/media/reel/reel_b_secret").status_code == 404
    assert client_a.get(f"/api/media/product/{prod_b_id}").status_code == 404
    assert client_a.post("/api/reels/reel_b_secret/review", json={"review_status": "rejected"}).status_code == 404

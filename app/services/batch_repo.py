from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.database import Database, db as default_db, utc_now
from app.services.catalog import list_products


def compute_idempotency_key(brand_id: str, products: list[dict[str, Any]], target_count: int, max_sec: float, max_cred: int, explicit: str | None = None) -> tuple[str, str]:
    cat_hash = hashlib.sha256(json.dumps(sorted((p["id"], p["external_id"], p["title"], float(p.get("price") or 0)) for p in products)).encode()).hexdigest()[:16]
    if explicit and explicit.strip():
        return cat_hash, explicit.strip()[:120]
    return cat_hash, "batch_" + hashlib.sha256(f"{brand_id}:{cat_hash}:{target_count}:{max_sec:.2f}:{max_cred}".encode()).hexdigest()[:20]


def create_or_get_batch(*, brand_id: str, target_count: int = 5, max_video_seconds: float | None = None, max_video_credits: int | None = None, idempotency_key: str | None = None, database: Database | None = None) -> tuple[dict[str, Any], bool]:
    target = database or default_db
    products = list_products(brand_id, database=target)
    if not products:
        raise ValueError("Import a catalog before starting a batch.")
    max_sec = settings.max_video_seconds if max_video_seconds is None else float(max_video_seconds)
    max_cred = settings.max_video_credits if max_video_credits is None else int(max_video_credits)
    cat_hash, idem_key = compute_idempotency_key(brand_id, products, target_count, max_sec, max_cred, idempotency_key)
    now, new_id = utc_now(), str(uuid.uuid4())
    with target.transaction(immediate=True) as conn:
        if ex := conn.execute("SELECT * FROM batches WHERE brand_id = ? AND idempotency_key = ?", (brand_id, idem_key)).fetchone():
            return dict(ex), False
        conn.execute(
            "INSERT INTO batches (id, brand_id, idempotency_key, status, target_count, max_video_seconds, max_video_credits, catalog_hash, created_at, updated_at) "
            "VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?)",
            (new_id, brand_id, idem_key, target_count, max_sec, max_cred, cat_hash, now, now),
        )
        return dict(conn.execute("SELECT * FROM batches WHERE id = ?", (new_id,)).fetchone()), True


def build_dashboard_payload(active_db: Database, brand_id: str, brand_name: str, accent_color: str, batch_id: str | None = None) -> dict[str, Any]:
    active_db.ensure_default_quotas(brand_id)
    with active_db.readonly() as conn:
        b_row = (conn.execute("SELECT * FROM batches WHERE id = ? AND brand_id = ?", (batch_id, brand_id)).fetchone()
                 if batch_id else conn.execute("SELECT * FROM batches WHERE brand_id = ? ORDER BY created_at DESC LIMIT 1", (brand_id,)).fetchone())
        batch, reels_out = (dict(b_row) if b_row else None), []
        if batch:
            for rr in conn.execute("SELECT r.*, p.price, p.currency, p.image_url, p.local_image_path, p.tags_json FROM reels r JOIN products p ON p.id = r.product_id WHERE r.batch_id = ? AND r.brand_id = ? ORDER BY r.pick_rank ASC", (batch["id"], brand_id)).fetchall():
                rd = dict(rr)
                rd["score_breakdown"] = json.loads(rd.pop("score_breakdown_json", "{}") or "{}")
                rd["tags"] = json.loads(rd.pop("tags_json", "[]") or "[]")
                rd["has_video"] = bool(rd.get("final_video_path") and Path(rd["final_video_path"]).exists())
                rd["video_url"] = f"/api/media/reel/{rd['id']}" if rd["has_video"] else None
                rd["image_thumb_url"] = f"/api/media/product/{rd['product_id']}"
                shots_out = []
                for sr in conn.execute("SELECT * FROM shots WHERE reel_id = ? AND brand_id = ? ORDER BY shot_index ASC", (rd["id"], brand_id)).fetchall():
                    sd = dict(sr)
                    sd["critic_report"] = json.loads(sd.pop("critic_report_json", "{}") or "{}")
                    comp = sd["critic_report"].get("comparison_image_path", "")
                    sd["critic_image_url"] = f"/api/media/critic/{sd['id']}" if (comp and Path(comp).exists()) else None
                    shots_out.append(sd)
                rd["shots"] = shots_out
                reels_out.append(rd)
        quotas = [dict(q) for q in conn.execute("SELECT * FROM provider_quotas WHERE brand_id = ? ORDER BY provider, quota_name", (brand_id,)).fetchall()]
        ai_sum = conn.execute("SELECT COUNT(*) AS total_calls, COALESCE(SUM(cost_usd),0) AS total_cost_usd, SUM(CASE WHEN status='rate_limited_429' THEN 1 ELSE 0 END) AS rate_limited_calls, SUM(CASE WHEN status='drift_detected' THEN 1 ELSE 0 END) AS drift_flags FROM ai_calls WHERE brand_id = ?", (brand_id,)).fetchone()
        ledger = [dict(l) for l in conn.execute("SELECT * FROM budget_ledger WHERE brand_id = ? AND batch_id = ? ORDER BY created_at DESC LIMIT 30", (brand_id, batch["id"] if batch else "")).fetchall()]
    return {"brand": {"id": brand_id, "name": brand_name, "accent_color": accent_color}, "batch": batch, "reels": reels_out, "quotas": quotas, "ai_summary": dict(ai_sum) if ai_sum else {}, "budget_ledger": ledger, "product_count": len(list_products(brand_id, database=active_db))}

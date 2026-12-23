from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_db
from app.core.auth import SessionUser
from app.services.batch_repo import build_dashboard_payload, create_or_get_batch
from app.services.orchestrator import start_batch_async

router = APIRouter(prefix="/api", tags=["batches"])


class BatchCreateRequest(BaseModel):
    target_count: int = Field(default=5, ge=1, le=10)
    max_video_seconds: float | None = Field(default=None, ge=0.0, le=60.0)
    max_video_credits: int | None = Field(default=None, ge=0, le=20)
    idempotency_key: str | None = None


@router.post("/batches")
def trigger_batch(body: BatchCreateRequest, request: Request, user: SessionUser = Depends(get_current_user)):
    try:
        batch, created = create_or_get_batch(
            brand_id=user.brand_id, target_count=body.target_count,
            max_video_seconds=body.max_video_seconds, max_video_credits=body.max_video_credits,
            idempotency_key=body.idempotency_key, database=get_db(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if created or batch["status"] in ("pending", "failed"):
        start_batch_async(batch["id"], user.brand_id)
    return {"batch": batch, "created": created, "deduplicated": not created}


@router.get("/batches")
def list_batches(request: Request, user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        rows = conn.execute("SELECT * FROM batches WHERE brand_id = ? ORDER BY created_at DESC LIMIT 20", (user.brand_id,)).fetchall()
    return {"batches": [dict(r) for r in rows]}


@router.get("/dashboard")
def dashboard(request: Request, batch_id: str | None = Query(default=None), user: SessionUser = Depends(get_current_user)):
    return build_dashboard_payload(get_db(request), user.brand_id, user.brand_name, user.accent_color, batch_id)


@router.get("/audit/ai-calls")
def list_ai_calls(request: Request, limit: int = Query(default=100, ge=1, le=500), user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        rows = conn.execute("SELECT * FROM ai_calls WHERE brand_id = ? ORDER BY created_at DESC LIMIT ?", (user.brand_id, limit)).fetchall()
    return {"calls": [{**dict(r), "metadata": json.loads(r["metadata_json"] or "{}")} for r in rows]}

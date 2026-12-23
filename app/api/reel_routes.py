from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_db
from app.core.auth import SessionUser
from app.core.database import utc_now
from app.services.orchestrator import redo_single_shot

router = APIRouter(prefix="/api/reels", tags=["reels"])


class ReviewRequest(BaseModel):
    review_status: str = Field(pattern="^(approved|rejected|pending)$")
    review_note: str = ""


class RedoShotRequest(BaseModel):
    comment: str = Field(min_length=1, max_length=300)


@router.get("")
def list_reels(request: Request, user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        rows = conn.execute("SELECT * FROM reels WHERE brand_id = ? ORDER BY created_at DESC, pick_rank ASC", (user.brand_id,)).fetchall()
    return {"reels": [dict(r) for r in rows]}


@router.get("/{reel_id}")
def get_reel(reel_id: str, request: Request, user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        row = conn.execute("SELECT * FROM reels WHERE id = ? AND brand_id = ?", (reel_id, user.brand_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Reel not found")
        shots = [dict(s) for s in conn.execute("SELECT * FROM shots WHERE reel_id = ? AND brand_id = ? ORDER BY shot_index ASC", (reel_id, user.brand_id)).fetchall()]
    return {"reel": dict(row), "shots": shots}


@router.post("/{reel_id}/review")
def review_reel(reel_id: str, body: ReviewRequest, request: Request, user: SessionUser = Depends(get_current_user)):
    with get_db(request).transaction(immediate=True) as conn:
        if not conn.execute("SELECT id FROM reels WHERE id = ? AND brand_id = ?", (reel_id, user.brand_id)).fetchone():
            raise HTTPException(status_code=404, detail="Reel not found")
        conn.execute("UPDATE reels SET review_status = ?, review_note = ?, updated_at = ? WHERE id = ? AND brand_id = ?", (body.review_status, body.review_note[:400], utc_now(), reel_id, user.brand_id))
        return {"reel": dict(conn.execute("SELECT * FROM reels WHERE id = ?", (reel_id,)).fetchone())}


@router.post("/{reel_id}/shots/{shot_index}/redo")
def redo_shot(reel_id: str, shot_index: int, body: RedoShotRequest, request: Request, user: SessionUser = Depends(get_current_user)):
    try:
        return {"reel": redo_single_shot(brand_id=user.brand_id, reel_id=reel_id, shot_index=shot_index, comment=body.comment, database=get_db(request)), "redone_shot_index": shot_index}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Shot redo failed: {exc}")

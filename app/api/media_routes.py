from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import get_current_user, get_db
from app.core.auth import SessionUser
from app.services.media import assert_in_brand_dir

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("/reel/{reel_id}")
def serve_reel(reel_id: str, request: Request, download: int = Query(default=0), user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        row = conn.execute("SELECT title, final_video_path FROM reels WHERE id = ? AND brand_id = ?", (reel_id, user.brand_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Reel not found")
    path = assert_in_brand_dir(user.brand_id, row["final_video_path"])
    safe = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in row["title"]).strip("_") or "reel"
    return FileResponse(path, media_type="video/mp4", headers={"Content-Disposition": f'attachment; filename="{safe}.mp4"'} if download else {})


@router.get("/product/{product_id}")
def serve_product_image(product_id: str, request: Request, user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        row = conn.execute("SELECT local_image_path FROM products WHERE id = ? AND brand_id = ?", (product_id, user.brand_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Product not found")
    path = assert_in_brand_dir(user.brand_id, row["local_image_path"])
    media = "image/png" if path.suffix.lower() == ".png" else "image/webp" if path.suffix.lower() == ".webp" else "image/jpeg"
    return FileResponse(path, media_type=media)


@router.get("/critic/{shot_id}")
def serve_critic_image(shot_id: str, request: Request, user: SessionUser = Depends(get_current_user)):
    with get_db(request).readonly() as conn:
        row = conn.execute("SELECT critic_report_json FROM shots WHERE id = ? AND brand_id = ?", (shot_id, user.brand_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Shot not found")
    path = assert_in_brand_dir(user.brand_id, json.loads(row["critic_report_json"] or "{}").get("comparison_image_path", ""))
    return FileResponse(path, media_type="image/jpeg")

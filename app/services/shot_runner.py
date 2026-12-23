from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from app.agents.critic import run_critic_agent
from app.agents.director import format_price
from app.core.config import settings
from app.core.database import Database, utc_now
from app.providers.i2v import generate_i2v_clip
from app.video.motion import render_cheap_motion_shot, style_i2v_clip_into_shot


def _try_i2v_with_critic(
    *, shot: dict[str, Any], reel: dict[str, Any], product: dict[str, Any],
    shot_dir: Path, final_mp4: Path, brand_name: str, accent: str,
    brand_id: str, batch_id: str, database: Database, i2v_fn: Callable[[int], str] | None,
) -> tuple[bool, int, int, str, dict[str, Any], str]:
    req_sec, req_cred = settings.shot_i2v_seconds, settings.shot_i2v_credits
    ref_img, price_lbl = product.get("local_image_path") or "", format_price(float(product.get("price") or 0), product.get("currency", "USD"))
    seed, attempts, c_status, report, err = int(shot.get("seed") or 42), int(shot.get("attempts") or 0), "pending", {}, ""
    raw_i2v = shot_dir / "i2v_raw.mp4"
    for retry_idx in range(2):
        cur_seed, attempts = seed + retry_idx * 101, attempts + 1
        try:
            raw_path, model_used = generate_i2v_clip(image_path=ref_img, prompt=shot["motion_prompt"], output_path=raw_i2v, duration_sec=req_sec, seed=cur_seed, brand_id=brand_id, batch_id=batch_id, reel_id=reel["id"], shot_id=shot["id"], database=database, custom_fn=i2v_fn)
            verdict = run_critic_agent(reference_image_path=ref_img, clip_video_path=raw_path, out_dir=shot_dir, motion_mode="i2v_video", attempt_number=retry_idx + 1, brand_id=brand_id, batch_id=batch_id, reel_id=reel["id"], shot_id=shot["id"], database=database)
            report, c_status = verdict.model_dump(), verdict.status
            if verdict.status == "pass":
                style_i2v_clip_into_shot(i2v_raw_mp4=raw_path, reference_image_path=ref_img, output_mp4=final_mp4, duration_sec=float(shot["duration_sec"]), role=shot["role"], on_screen_text=shot["on_screen_text"], brand_name=brand_name, price_label=price_lbl, accent_hex=accent, product_title=product["title"], shot_index=int(shot["shot_index"]))
                database.commit_video_budget(brand_id=brand_id, batch_id=batch_id, reel_id=reel["id"], shot_id=shot["id"], video_seconds=req_sec, video_credits=req_cred, reason=f"I2V clip verified ({model_used})")
                return True, cur_seed, attempts, c_status, report, err
            if verdict.status == "retry" and retry_idx == 0:
                err = f"Critic detected drift on try 1; retrying with seed {cur_seed + 101}."
                continue
            err, c_status = f"Critic still detected drift after retry: {verdict.explanation}", "needs_person"
            break
        except Exception as exc:
            err = f"I2V provider failed/429 after capped retries ({exc}) -> fell back to cheap motion."
            break
    database.refund_video_budget(brand_id=brand_id, batch_id=batch_id, reel_id=reel["id"], shot_id=shot["id"], video_seconds=req_sec, video_credits=req_cred, reason=err or "I2V failed")
    return False, seed, attempts, c_status, report, err


def process_single_shot(
    *, shot: dict[str, Any], reel: dict[str, Any], product: dict[str, Any],
    brand_name: str, accent_color: str, brand_id: str, batch_id: str,
    database: Database, i2v_fn: Callable[[int], str] | None = None, force_regenerate: bool = False,
) -> dict[str, Any]:
    if not force_regenerate and shot["status"] == "done" and shot.get("clip_path") and Path(shot["clip_path"]).exists():
        return shot
    shot_dir = settings.brand_dir(brand_id) / "batches" / batch_id / "reels" / reel["id"] / f"shot_{shot['shot_index']}"
    shot_dir.mkdir(parents=True, exist_ok=True)
    final_mp4, raw_clean = shot_dir / "shot_final.mp4", shot_dir / "shot_clean.mp4"
    with database.transaction(immediate=True) as conn:
        conn.execute("UPDATE shots SET status='rendering', updated_at=? WHERE id=? AND brand_id=?", (utc_now(), shot["id"], brand_id))

    mode, reason, seed, attempts, c_status, report, err, ok_i2v = shot["motion_mode"], shot["budget_reason"], int(shot.get("seed") or 42), int(shot.get("attempts") or 0), "pending", {}, "", False
    if mode == "i2v_video":
        if database.try_reserve_video_budget(brand_id=brand_id, batch_id=batch_id, reel_id=reel["id"], shot_id=shot["id"], video_seconds=settings.shot_i2v_seconds, video_credits=settings.shot_i2v_credits, reason=f"Reserve shot {shot['shot_index']+1}"):
            ok_i2v, seed, attempts, c_status, report, err = _try_i2v_with_critic(shot=shot, reel=reel, product=product, shot_dir=shot_dir, final_mp4=final_mp4, brand_name=brand_name, accent=accent_color, brand_id=brand_id, batch_id=batch_id, database=database, i2v_fn=i2v_fn)
            if not ok_i2v:
                mode, reason = "ken_burns_zoom", f"{reason} | Fallback: {err}"
                c_status = c_status if c_status == "needs_person" else "fallback_cheap_motion"
        else:
            mode, reason = "ken_burns_zoom", f"Shot {shot['shot_index']+1} downgraded to cheap motion: hard budget exhausted under concurrency."

    if not ok_i2v:
        attempts += 1 if attempts == 0 else 0
        ref_img = product.get("local_image_path") or ""
        render_cheap_motion_shot(image_path=ref_img, output_mp4=final_mp4, duration_sec=float(shot["duration_sec"]), motion_mode=mode, role=shot["role"], on_screen_text=shot["on_screen_text"], brand_name=brand_name, price_label=format_price(float(product.get("price") or 0), product.get("currency", "USD")), accent_hex=accent_color, raw_clean_out=raw_clean, product_title=product["title"], shot_index=int(shot["shot_index"]))
        if c_status != "needs_person" and ref_img and Path(ref_img).exists():
            verdict = run_critic_agent(reference_image_path=ref_img, clip_video_path=str(raw_clean if raw_clean.exists() else final_mp4), out_dir=shot_dir, motion_mode=mode, attempt_number=1, brand_id=brand_id, batch_id=batch_id, reel_id=reel["id"], shot_id=shot["id"], database=database)
            report = verdict.model_dump()
            if c_status == "fallback_cheap_motion":
                report["fallback_note"] = err
            else:
                c_status = verdict.status if verdict.status != "retry" else "needs_person"
        elif not report:
            c_status, report = ("needs_person" if err else "pass"), {"status": c_status, "explanation": err or "Rendered."}

    with database.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE shots SET motion_mode=?, budget_reason=?, seed=?, status=?, attempts=?, clip_path=?, critic_status=?, critic_report_json=?, error=?, updated_at=? WHERE id=? AND brand_id=?",
            (mode, reason, seed, "needs_person" if c_status == "needs_person" else "done", attempts, str(final_mp4), c_status, json.dumps(report), err, utc_now(), shot["id"], brand_id),
        )
        return dict(conn.execute("SELECT * FROM shots WHERE id=?", (shot["id"],)).fetchone())

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.database import Database, utc_now
from app.providers.captions import transcribe_word_timings_groq, write_word_timed_ass
from app.providers.tts import synthesize_voiceover
from app.video.assembler import assemble_reel


def assemble_reel_from_shots(
    *, reel: dict[str, Any], brand_id: str, accent_color: str,
    database: Database, skip_tts_if_exists: bool = False,
) -> dict[str, Any]:
    reel_dir = settings.brand_dir(brand_id) / "batches" / reel["batch_id"] / "reels" / reel["id"]
    reel_dir.mkdir(parents=True, exist_ok=True)
    with database.readonly() as conn:
        shots = [dict(r) for r in conn.execute("SELECT * FROM shots WHERE reel_id=? AND brand_id=? ORDER BY shot_index ASC", (reel["id"], brand_id)).fetchall()]
    clips = [s["clip_path"] for s in shots if s.get("clip_path") and Path(s["clip_path"]).exists()]
    if len(clips) < 3:
        raise RuntimeError(f"Reel {reel['id']} missing shot clips ({len(clips)}/3)")

    vo_script = " ".join(s["voiceover_line"].strip() for s in shots if s.get("voiceover_line"))
    vo_path, ass_path, hint = reel_dir / "voiceover.mp3", reel_dir / "captions.ass", sum(float(s["duration_sec"]) for s in shots)
    if skip_tts_if_exists and (vo_path.exists() or vo_path.with_suffix(".wav").exists()) and ass_path.exists():
        actual_vo = str(vo_path if vo_path.exists() else vo_path.with_suffix(".wav"))
    else:
        actual_vo, timings, _ = synthesize_voiceover(vo_script, output_path=vo_path, duration_hint=hint, brand_id=brand_id, batch_id=reel["batch_id"], reel_id=reel["id"], database=database)
        whisper = transcribe_word_timings_groq(actual_vo, brand_id=brand_id, batch_id=reel["batch_id"], reel_id=reel["id"], duration_sec=hint, database=database)
        write_word_timed_ass(whisper or timings, ass_path, accent_hex=accent_color)

    saved_mp4, dur = assemble_reel(shot_clip_paths=clips, voiceover_path=actual_vo, captions_ass_path=str(ass_path), output_mp4=reel_dir / "final_reel.mp4", music_seed=abs(hash(reel["id"])) % 1000)
    used_i2v = any(s["motion_mode"] == "i2v_video" for s in shots)
    needs_person = any(s["critic_status"] == "needs_person" for s in shots)
    summary = "Needs a person (product drift flagged)" if needs_person else ("All shots verified" + (" (includes real I2V clip)" if used_i2v else " (cheap motion)"))
    with database.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE reels SET status=?, final_video_path=?, audio_path=?, captions_path=?, duration_sec=?, used_i2v=?, vo_script=?, critic_summary=?, updated_at=? WHERE id=? AND brand_id=?",
            ("needs_person" if needs_person else "ready", saved_mp4, actual_vo, str(ass_path), dur, 1 if used_i2v else 0, vo_script, summary, utc_now(), reel["id"], brand_id),
        )
        return dict(conn.execute("SELECT * FROM reels WHERE id=?", (reel["id"],)).fetchone())

from __future__ import annotations

import threading
from typing import Any, Callable

from app.core.database import Database, db as default_db, utc_now
from app.graph.runner import run_batch_graph
from app.graph.state import SimulatedCrashError  # noqa: F401 (re-exported for tests)
from app.services.reel_assembly import assemble_reel_from_shots
from app.services.shot_runner import process_single_shot

_ACTIVE: dict[str, threading.Thread] = {}
_ACTIVE_LOCK = threading.Lock()


def run_batch(
    batch_id: str,
    brand_id: str,
    *,
    database: Database | None = None,
    max_workers: int = 3,
    i2v_fn: Callable[[int], str] | None = None,
    crash_after_reels: int | None = None,
) -> dict[str, Any]:
    """Run (or resume) a batch through the LangGraph parallel DAG."""
    return run_batch_graph(
        batch_id,
        brand_id,
        database=database or default_db,
        max_workers=max_workers,
        i2v_fn=i2v_fn,
        crash_after_reels=crash_after_reels,
    )


def start_batch_async(batch_id: str, brand_id: str) -> bool:
    """Launch the LangGraph batch DAG in a background daemon thread."""
    with _ACTIVE_LOCK:
        if (ex := _ACTIVE.get(batch_id)) and ex.is_alive():
            return False

        def _worker() -> None:
            try:
                run_batch(batch_id, brand_id)
            finally:
                with _ACTIVE_LOCK:
                    _ACTIVE.pop(batch_id, None)

        t = threading.Thread(target=_worker, name=f"lg-batch-{batch_id[:8]}", daemon=True)
        _ACTIVE[batch_id] = t
        t.start()
        return True


def redo_single_shot(
    *, brand_id: str, reel_id: str, shot_index: int, comment: str,
    database: Database | None = None, i2v_fn: Callable[[int], str] | None = None,
) -> dict[str, Any]:
    """Regenerate ONLY the commented shot (other 2 clips untouched) and re-assemble."""
    target = database or default_db
    with target.readonly() as conn:
        reel_r = conn.execute("SELECT * FROM reels WHERE id=? AND brand_id=?", (reel_id, brand_id)).fetchone()
        shot_r = conn.execute("SELECT * FROM shots WHERE reel_id=? AND shot_index=? AND brand_id=?", (reel_id, shot_index, brand_id)).fetchone()
        if not reel_r or not shot_r:
            raise ValueError("Reel or shot not found")
        prod = dict(conn.execute("SELECT * FROM products WHERE id=? AND brand_id=?", (reel_r["product_id"], brand_id)).fetchone())
        brand = dict(conn.execute("SELECT * FROM brands WHERE id=?", (brand_id,)).fetchone())
    clean = comment.strip()
    with target.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE shots SET user_comment=?, on_screen_text=?, motion_prompt=?, seed=?, status='rendering', updated_at=? WHERE id=? AND brand_id=?",
            (clean, (clean.upper()[:34] or shot_r["on_screen_text"]), f"{shot_r['motion_prompt']} Note: {clean}", int(shot_r["seed"]) + 77, utc_now(), shot_r["id"], brand_id),
        )
        shot = dict(conn.execute("SELECT * FROM shots WHERE id=?", (shot_r["id"],)).fetchone())
    process_single_shot(shot=shot, reel=dict(reel_r), product=prod, brand_name=brand["name"], accent_color=brand["accent_color"], brand_id=brand_id, batch_id=reel_r["batch_id"], database=target, i2v_fn=i2v_fn, force_regenerate=True)
    return assemble_reel_from_shots(reel=dict(reel_r), brand_id=brand_id, accent_color=brand["accent_color"], database=target, skip_tts_if_exists=True)

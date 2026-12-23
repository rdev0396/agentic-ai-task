from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Callable

from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.database import Database, utc_now
from app.graph.builder import build_batch_graph
from app.graph.state import BatchState, GraphRuntime
from app.services.catalog import list_products


def run_batch_graph(
    batch_id: str,
    brand_id: str,
    *,
    database: Database,
    max_workers: int = 3,
    i2v_fn: Callable[[int], str] | None = None,
    crash_after_reels: int | None = None,
) -> dict[str, Any]:
    """Execute a batch through the compiled LangGraph parallel DAG with SQLite checkpointing."""
    database.ensure_default_quotas(brand_id)
    with database.readonly() as conn:
        batch_row = conn.execute("SELECT * FROM batches WHERE id=? AND brand_id=?", (batch_id, brand_id)).fetchone()
        brand_row = conn.execute("SELECT * FROM brands WHERE id=?", (brand_id,)).fetchone()
    if not batch_row or not brand_row:
        raise ValueError(f"Batch {batch_id} not found for brand {brand_id}")

    with database.transaction(immediate=True) as conn:
        conn.execute("UPDATE batches SET status='running', error='', updated_at=? WHERE id=?", (utc_now(), batch_id))

    prod_by_id = {p["id"]: p for p in list_products(brand_id, database=database)}
    rt = GraphRuntime(db=database, prod_by_id=prod_by_id, i2v_fn=i2v_fn, crash_after_reels=crash_after_reels)
    ckpt_path = Path(database.db_path).parent / "langgraph_checkpoints.db"
    ckpt_conn = sqlite3.connect(str(ckpt_path), check_same_thread=False)

    try:
        saver = SqliteSaver(ckpt_conn)
        compiled = build_batch_graph(rt, checkpointer=saver)
        initial: BatchState = {
            "batch_id": batch_id,
            "brand_id": brand_id,
            "brand_name": brand_row["name"],
            "accent_color": brand_row["accent_color"],
            "target_count": int(batch_row["target_count"]),
            "max_video_seconds": float(batch_row["max_video_seconds"]),
            "max_video_credits": int(batch_row["max_video_credits"]),
        }
        # Deterministic single-thread mode only for crash-resume proof; parallel fan-out otherwise
        conc = 1 if crash_after_reels is not None else max(1, max_workers)
        compiled.invoke(initial, config={"configurable": {"thread_id": f"{brand_id}:{batch_id}"}, "max_concurrency": conc})
        with database.readonly() as conn:
            return dict(conn.execute("SELECT * FROM batches WHERE id=?", (batch_id,)).fetchone())
    except Exception as exc:
        with database.transaction(immediate=True) as conn:
            conn.execute("UPDATE batches SET status='failed', error=?, updated_at=? WHERE id=?", (str(exc)[:500], utc_now(), batch_id))
        raise
    finally:
        ckpt_conn.close()

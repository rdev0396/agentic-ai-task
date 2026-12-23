"""Generate the 5 deliverable reels from Shopify mock.shop into outputs/reels/."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.auth import seed_demo_brands
from app.core.config import BASE_DIR
from app.core.database import db
from app.services.batch_repo import create_or_get_batch
from app.services.catalog import import_from_mock_shop
from app.services.orchestrator import run_batch


def main() -> None:
    seed_demo_brands(db)
    print("Importing real products & photos from Shopify mock.shop...")
    items = import_from_mock_shop("brand_apex", download_images=True, database=db)
    print(f"Imported {len(items)} products for brand_apex (Apex Studio).")

    # Budget allows up to 3 real I2V hero clips (9.0s / 3 credits) across 5 reels!
    batch, created = create_or_get_batch(
        brand_id="brand_apex",
        target_count=5,
        max_video_seconds=9.0,
        max_video_credits=3,
        database=db,
    )
    print(f"Batch {batch['id']} ({'created' if created else 'reused existing'}). Running pipeline...")
    final_batch = run_batch(batch["id"], "brand_apex", database=db, max_workers=2)
    print(f"Batch completed! Status={final_batch['status']}, used_i2v_sec={final_batch['used_video_seconds']}, used_credits={final_batch['used_video_credits']}")

    out_dir = BASE_DIR / "outputs" / "reels"
    out_dir.mkdir(parents=True, exist_ok=True)
    with db.readonly() as conn:
        reels = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM reels WHERE batch_id = ? AND brand_id = 'brand_apex' ORDER BY pick_rank ASC",
                (batch["id"],),
            ).fetchall()
        ]
        manifest = []
        for r in reels:
            shots = [
                dict(s)
                for s in conn.execute(
                    "SELECT shot_index, role, motion_mode, planned_mode, budget_reason, critic_status, error FROM shots WHERE reel_id = ? ORDER BY shot_index ASC",
                    (r["id"],),
                ).fetchall()
            ]
            src = Path(r["final_video_path"])
            safe = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in r["title"]).strip("_")
            dest = out_dir / f"reel_{r['pick_rank']}_{safe}.mp4"
            if src.exists():
                shutil.copy2(src, dest)
            manifest.append(
                {
                    "rank": r["pick_rank"],
                    "title": r["title"],
                    "pick_reason": r["pick_reason"],
                    "duration_sec": r["duration_sec"],
                    "used_i2v": bool(r["used_i2v"]),
                    "status": r["status"],
                    "critic_summary": r["critic_summary"],
                    "file": str(dest.relative_to(BASE_DIR)),
                    "shots": shots,
                }
            )
            print(f"  Reel #{r['pick_rank']}: {r['title']} | {r['duration_sec']}s | real_i2v={bool(r['used_i2v'])} | status={r['status']} -> {dest.name}")

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    i2v_count = sum(1 for m in manifest if m["used_i2v"])
    print(f"\nSummary: {len(manifest)} finished reels exported to {out_dir} ({i2v_count} with REAL image-to-video clip).")


if __name__ == "__main__":
    main()

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.quotas import QuotaMixin


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LedgerMixin(QuotaMixin):
    """Atomic hard-budget RESERVE / COMMIT / REFUND operations under BEGIN IMMEDIATE."""

    def _entry(self, conn, brand_id: str, batch_id: str, reel_id: str, shot_id: str, action: str, sec: float, cred: int, reason: str) -> None:
        conn.execute(
            "INSERT INTO budget_ledger (id, brand_id, batch_id, reel_id, shot_id, action, video_seconds, video_credits, reason, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), brand_id, batch_id, reel_id, shot_id, action, sec, cred, reason, _now()),
        )

    def try_reserve_video_budget(self, *, brand_id: str, batch_id: str, reel_id: str, shot_id: str, video_seconds: float, video_credits: int, reason: str) -> bool:
        with self._lock:
            with self.transaction(immediate=True) as conn:
                row = conn.execute(
                    "SELECT max_video_seconds, max_video_credits, used_video_seconds, used_video_credits, "
                    "reserved_video_seconds, reserved_video_credits FROM batches WHERE id=? AND brand_id=?",
                    (batch_id, brand_id),
                ).fetchone()
                if not row:
                    return False
                if float(row["used_video_seconds"]) + float(row["reserved_video_seconds"]) + video_seconds > float(row["max_video_seconds"]) + 1e-6:
                    return False
                if int(row["used_video_credits"]) + int(row["reserved_video_credits"]) + video_credits > int(row["max_video_credits"]):
                    return False
                conn.execute(
                    "UPDATE batches SET reserved_video_seconds=reserved_video_seconds+?, "
                    "reserved_video_credits=reserved_video_credits+?, updated_at=? WHERE id=? AND brand_id=?",
                    (video_seconds, video_credits, _now(), batch_id, brand_id),
                )
                self._entry(conn, brand_id, batch_id, reel_id, shot_id, "RESERVE", video_seconds, video_credits, reason)
                return True

    def commit_video_budget(self, *, brand_id: str, batch_id: str, reel_id: str, shot_id: str, video_seconds: float, video_credits: int, reason: str = "I2V clip succeeded") -> None:
        with self._lock:
            with self.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE batches SET reserved_video_seconds=MAX(0,reserved_video_seconds-?), "
                    "reserved_video_credits=MAX(0,reserved_video_credits-?), used_video_seconds=used_video_seconds+?, "
                    "used_video_credits=used_video_credits+?, updated_at=? WHERE id=? AND brand_id=?",
                    (video_seconds, video_credits, video_seconds, video_credits, _now(), batch_id, brand_id),
                )
                self._entry(conn, brand_id, batch_id, reel_id, shot_id, "COMMIT", video_seconds, video_credits, reason)
                for qname, val in (("i2v_seconds", video_seconds), ("i2v_credits", float(video_credits))):
                    conn.execute(
                        "UPDATE provider_quotas SET used_value=used_value+?, updated_at=? "
                        "WHERE brand_id=? AND provider='hf_zerogpu' AND quota_name=?",
                        (val, _now(), brand_id, qname),
                    )

    def refund_video_budget(self, *, brand_id: str, batch_id: str, reel_id: str, shot_id: str, video_seconds: float, video_credits: int, reason: str = "I2V failed; refunded") -> None:
        with self._lock:
            with self.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE batches SET reserved_video_seconds=MAX(0,reserved_video_seconds-?), "
                    "reserved_video_credits=MAX(0,reserved_video_credits-?), updated_at=? WHERE id=? AND brand_id=?",
                    (video_seconds, video_credits, _now(), batch_id, brand_id),
                )
                self._entry(conn, brand_id, batch_id, reel_id, shot_id, "REFUND", video_seconds, video_credits, reason)
